import hashlib, os, secrets, threading
from collections import defaultdict, deque
from contextlib import asynccontextmanager, contextmanager
from typing import Literal
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import FastAPI, Request, Response, HTTPException, Header
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from market import (
    bootstrap,
    stream,
    create_market,
    fund,
    advance,
    HISTORY,
    NAMES,
    VERSION,
)
from storage import transaction, now
from trading import portfolio, place, cancel, OPEN


@asynccontextmanager
async def life(app):
    bootstrap()
    stop = threading.Event()
    t = threading.Thread(target=stream, args=(stop,), daemon=True)
    if not os.getenv("NO_FEED"):
        t.start()
    yield
    stop.set()
    if t.is_alive():
        t.join(5)


app = FastAPI(title="Nila • paper trading", lifespan=life)
ph = PasswordHasher()
dummy = ph.hash(secrets.token_hex())
attempts = defaultdict(deque)
lock = threading.Lock()
auth_slots = threading.BoundedSemaphore(3)


def require(ok, code=404, msg="Not found"):
    if not ok:
        raise HTTPException(code, msg)


@app.exception_handler(RequestValidationError)
async def validation_error(r, exc):
    return JSONResponse(
        {"detail": "Invalid request", "fields": [e["loc"] for e in exc.errors()]}, 422
    )


@app.middleware("http")
async def guard(r: Request, call_next):
    if r.method not in ("GET", "HEAD", "OPTIONS") and r.headers.get("x-paper") != "1":
        return JSONResponse({"detail": "Missing X-Paper header"}, 403)
    response = await call_next(r)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if r.url.path != "/docs":
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; object-src 'none'"
        )
    return response


def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()


@contextmanager
def account(r):
    with transaction() as d:
        auth = d.one(
            "select uid_ref from sessions where token=? and expires>?",
            digest(r.cookies.get("sid", "")),
            now(),
        )
        require(auth, 401, "Sign in again")
        m = r.headers.get("x-market", "0")
        require(m.isdigit() and len(m) < 18, 400, "Invalid market")
        a = d.one(
            "select * from accounts where uid_ref=? and market=?",
            auth["uid_ref"],
            int(m),
        )
        require(a)
        yield d, a


class Login(BaseModel):
    login: str = Field(pattern="^[a-zA-Z0-9_]{3,32}$")
    password: str = Field(min_length=10, max_length=128)


@app.post("/auth/register")
@app.post("/auth/login")
def login(r: Request, b: Login, response: Response):
    name = b.login.lower()
    with lock:
        q = attempts[r.client.host]
        while q and q[0] < now() - 60:
            q.popleft()
        require(len(q) < 15, 429, "Try again in one minute")
        q.append(now())
    with auth_slots:
        if r.url.path.endswith("register"):
            hashed = ph.hash(b.password)
            with transaction() as d:
                require(
                    not d.one("select id from users where login=?", name),
                    409,
                    "Name taken",
                )
                u = d.new()
                d.run(
                    "insert into users values(?,?,?,?,?)",
                    u,
                    name,
                    hashed,
                    name,
                    "UNREVIEWED",
                )
                fund(d, u, 0)
        else:
            with transaction() as d:
                user = d.one("select * from users where login=?", name)
            try:
                ph.verify(user["digest"] if user else dummy, b.password)
            except VerifyMismatchError:
                raise HTTPException(401, "Invalid credentials")
            require(user, 401)
            u = user["id"]
    sid = secrets.token_urlsafe(32)
    with transaction() as d:
        d.run(
            "delete from sessions where expires<=? or token=?",
            now(),
            digest(r.cookies.get("sid", "")),
        )
        d.run("insert into sessions values(?,?,?)", digest(sid), u, now() + 43200)
    response.set_cookie(
        "sid",
        sid,
        httponly=True,
        secure=os.getenv("HTTPS") == "1",
        samesite="strict",
        max_age=43200,
    )
    return {"login": name}


@app.post("/auth/logout")
def logout(r: Request, response: Response):
    with transaction() as d:
        d.run("delete from sessions where token=?", digest(r.cookies.get("sid", "")))
    response.delete_cookie("sid")
    return {"ok": True}


class Profile(BaseModel):
    name: str = Field(pattern="^[A-Za-z0-9 _.-]{1,40}$")
    scenario: Literal["UNREVIEWED", "FICTIONAL_PASS", "FICTIONAL_REVIEW"]


@app.patch("/profile")
def edit(r: Request, b: Profile):
    with account(r) as (d, a):
        d.run(
            "update users set display_name=?,kyc=? where id=?",
            b.name,
            b.scenario,
            a["uid_ref"],
        )
        return b


def stocks(d, m):
    rows = []
    for s, name in NAMES.items():
        history = d.all(
            "select mark,stamp,bid_left,ask_left from prices where market=? and symbol=? order by tick desc "
            + ("fetch first 120 rows only" if d.oracle else "limit 120"),
            m,
            s,
        )
        rows.append(
            dict(
                symbol=s,
                name=name,
                history=[p["mark"] for p in reversed(history)],
                **history[0],
            )
        )
    return rows


@app.get("/stocks")
def listing(q: str = ""):
    with transaction() as d:
        return [
            s
            for s in stocks(d, 0)
            if q.lower() in (s["symbol"] + " " + s["name"]).lower()
        ]


@app.get("/stocks/{symbol}")
def detail(symbol: str):
    require(symbol in NAMES)
    return next(s for s in listing() if s["symbol"] == symbol)


class Order(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL"]
    kind: Literal["LIMIT", "MARKET"]
    qty: int = Field(strict=True, ge=1, le=100000)
    limit: int | None = Field(default=None, strict=True, ge=1, le=100000000)


@app.post("/orders", status_code=201)
def submit(
    r: Request,
    b: Order,
    response: Response,
    idempotency_key: str = Header(
        min_length=8, max_length=80, pattern="^[A-Za-z0-9_-]+$"
    ),
):
    require(
        b.symbol in NAMES and (b.kind == "LIMIT") == (b.limit is not None),
        422,
        "Check symbol and limit",
    )
    with account(r) as (d, a):
        o = d.one(
            "select * from orders where aid=? and request_key=?",
            a["id"],
            idempotency_key,
        )
        if o:
            require(
                all(o[k] == getattr(b, k) for k in ("symbol", "side", "kind", "qty"))
                and (b.limit is None or o["cap"] == b.limit),
                409,
                "Key reused",
            )
        else:
            o = place(
                d, a["id"], b.symbol, b.side, b.kind, b.qty, b.limit, idempotency_key
            )
        if o["status"] == "REJECTED":
            response.status_code = 422
        return o


@app.get("/orders/{oid}")
def get_order(r: Request, oid: int):
    with account(r) as (d, a):
        o = d.one("select * from orders where id=? and aid=?", oid, a["id"])
        require(o)
        return dict(
            o,
            fills=d.all(
                "select * from trades where buy_id=? or sell_id=? order by id", oid, oid
            ),
        )


@app.delete("/orders/{oid}")
def remove(r: Request, oid: int):
    with account(r) as (d, a):
        o = d.one("select * from orders where id=? and aid=?", oid, a["id"])
        require(o)
        require(o["status"] in ("PENDING", "PARTIAL"), 409, "Order closed")
        cancel(d, o, "User cancelled")
        d.run("insert into cancellations values(?,?)", oid, now())
        if (
            d.one(
                "select count(*) as n from cancellations c join orders o on c.order_id=o.id where aid=? and c.stamp>=?",
                a["id"],
                now() - 60,
            )["n"]
            >= 5
        ):
            d.run(
                "insert into flags values(?,?,?,?)",
                d.new(),
                a["id"],
                "v1 • Rapid cancellations",
                now(),
            )
        return d.one("select * from orders where id=?", oid)


def watches(d, u):
    return [
        x["symbol"] for x in d.all("select symbol from watchlists where uid_ref=?", u)
    ]


class Watch(BaseModel):
    symbol: str


@app.post("/watchlist")
def add(r: Request, b: Watch):
    require(b.symbol in NAMES)
    with account(r) as (d, a):
        u = a["uid_ref"]
        if b.symbol not in watches(d, u):
            d.run("insert into watchlists values(?,?)", u, b.symbol)
        return watches(d, u)


@app.delete("/watchlist/{symbol}")
def unwatch(r: Request, symbol: str):
    with account(r) as (d, a):
        d.run(
            "delete from watchlists where uid_ref=? and symbol=?", a["uid_ref"], symbol
        )
        return watches(d, a["uid_ref"])


@app.post("/replays")
def replay(r: Request):
    with account(r) as (d, a):
        m = d.new()
        create_market(d, m, a["uid_ref"])
        fund(d, a["uid_ref"], m)
        return {"market": m, "sha256": VERSION}


@app.post("/replays/step")
def step(r: Request):
    with account(r) as (d, a):
        m = a["market"]
        require(m, 409, "Choose a replay")
        session = d.one("select step_no,dataset_hash from markets where id=?", m)
        require(session["dataset_hash"] == VERSION, 409, "Replay dataset changed")
        i = session["step_no"] + 1
        require(i < len(HISTORY), 409, "Session complete")
        advance(d, m, i)
        return {"step": i}


def history(d, a, table, before):
    cond = "(src=? or dst=?)" if table == "cash_ledger" else "aid=?"
    args = [a, a] if table == "cash_ledger" else [a]
    return d.all(
        f"select * from {table} where {cond} and id<? order by id desc "
        + ("fetch first 100 rows only" if d.oracle else "limit 100"),
        *args,
        before,
    )


@app.get("/wallet")
@app.get("/watchlist")
@app.get("/profile")
@app.get("/orders")
@app.get("/transactions")
@app.get("/portfolio")
@app.get("/dashboard")
def read(r: Request, before: int = 9007199254740991):
    with account(r) as (d, a):
        aid = a["id"]
        u = a["uid_ref"]
        m = a["market"]
        result = {}
        for k, fn in {
            "wallet": lambda: a,
            "profile": lambda: d.one(
                "select login,display_name,kyc from users where id=?", u
            ),
            "orders": lambda: history(d, aid, "orders", before),
            "transactions": lambda: history(d, aid, "cash_ledger", before),
            "portfolio": lambda: portfolio(d, aid),
            "watchlist": lambda: watches(d, u),
        }.items():
            if r.url.path == "/" + k:
                return fn()
            if r.url.path == "/dashboard":
                result[k] = fn()
        return dict(
            result,
            stocks=stocks(d, m),
            book=d.all(
                f"""select symbol,side,cap,sum(qty-filled) as remaining,count(*) as orders_at_price
               from orders o join accounts a on a.id=o.aid
               where a.market=? and {OPEN} group by symbol,side,cap
               order by symbol,side,case when side='BUY' then -cap else cap end""",
                m,
            ),
            samples=history(d, aid, "samples", before),
            flags=history(d, aid, "flags", before),
            step=d.one("select step_no from markets where id=?", m)["step_no"],
            sessions=d.all(
                "select id,step_no from markets where owner_id=? order by id desc", u
            ),
        )


app.mount("/", StaticFiles(directory="web", html=True))
