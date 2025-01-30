"""Financial operations. Caller holds the transaction lock until the receipt commits."""

import ctypes as c
from storage import now

I = c.c_int64
Row = I * 4
Fill = I * 3
lib = c.CDLL("./build/engine.so")
lib.match.argtypes = [I] * 5 + [c.POINTER(Row), I, c.POINTER(Fill), c.POINTER(I)]
lib.match.restype = I
lib.value.argtypes = [I, c.POINTER(Row), I, c.POINTER(I)]
OPEN = "status in ('PENDING','PARTIAL')"
FUND = 10_000_000


def quote(d, m, s):
    return d.one(
        "select * from prices where market=? and symbol=? order by tick desc "
        + ("fetch first 1 rows only" if d.oracle else "limit 1"),
        m,
        s,
    )


def position(d, a, s):
    return d.one("select * from positions where aid=? and symbol=?", a, s)


def wallet(d, a):
    return d.one("select * from accounts where id=?", a)


def portfolio(d, a):
    w = wallet(d, a)
    rows = d.all("select * from positions where aid=? order by symbol", a)
    for r in rows:
        r["mark"] = quote(d, w["market"], r["symbol"])["mark"]
        r["average"] = (r["basis"] + r["qty"] // 2) // r["qty"] if r["qty"] else 0
        r["unrealised"] = r["mark"] * r["qty"] - r["basis"]
    inputs = (Row * len(rows))(
        *(Row(r["qty"], r["mark"], r["basis"], r["realised"]) for r in rows)
    )
    out = (I * 6)()
    if lib.value(w["cash"] + w["held"], inputs, len(rows), out):
        raise OverflowError
    return dict(
        w,
        positions=rows,
        **dict(
            zip(
                (
                    "equity",
                    "invested",
                    "realised",
                    "unrealised",
                    "exposureBps",
                    "concentrationBps",
                ),
                out,
            )
        ),
    )


def sample(d, a):
    v = portfolio(d, a)
    d.run("insert into samples values(?,?,?,?)", d.new(), a, v["equity"], now())


def cancel(d, o, reason):
    left = o["qty"] - o["filled"]
    if o["side"] == "BUY":
        d.transfer(
            o["aid"], o["aid"], "held", "cash", left * o["cap"], "Release", o["id"]
        )
    else:
        d.run(
            "update positions set held=held-? where aid=? and symbol=?",
            left,
            o["aid"],
            o["symbol"],
        )
    d.run("update orders set status='CANCELLED',reason=? where id=?", reason, o["id"])


def execute(d, m, s, buy, sell, q, p):
    # Account -market is the synthetic counterparty. Market zero uses account zero.
    tid = d.trade(
        buy and buy["id"],
        sell and sell["id"],
        q,
        p,
        buy["aid"] if buy else -m,
        sell["aid"] if sell else -m,
    )
    if buy:
        a = buy["aid"]
        d.transfer(a, a, "held", "cash", (buy["cap"] - p) * q, "Improvement", tid)
        if not position(d, a, s):
            d.run("insert into positions(aid,symbol) values(?,?)", a, s)
        d.run(
            "update positions set qty=qty+?,basis=basis+? where aid=? and symbol=?",
            q,
            q * p,
            a,
            s,
        )
    if sell:
        a = sell["aid"]
        r = position(d, a, s)
        cost = (r["basis"] * q + r["qty"] // 2) // r["qty"]
        d.run(
            "update positions set qty=qty-?,held=held-?,basis=basis-?,realised=realised+? where aid=? and symbol=?",
            q,
            q,
            cost,
            p * q - cost,
            a,
            s,
        )
    for o in (buy, sell):
        if o:
            o["filled"] += q
            d.run(
                "update orders set filled=?,status=? where id=?",
                o["filled"],
                "FILLED" if o["filled"] == o["qty"] else "PARTIAL",
                o["id"],
            )
            sample(d, o["aid"])


def cross(d, m, t, buy, order=None):
    # A fresh quote crosses resting user orders. An incoming user can also hit
    # the residual quote. Its sequence is the tick ID, so ties respect arrival.
    s = t["symbol"]
    other = "SELL" if buy else "BUY"
    rows = d.all(
        f"select o.* from orders o join accounts a on o.aid=a.id where market=? and symbol=? and side=? and {OPEN} order by o.id",
        m,
        s,
        other,
    )
    field = "ask_left" if buy else "bid_left"
    if order:
        owner = order["aid"]
        limit = order["cap"]
        qty = order["qty"]
        if t[field]:
            rows.append(
                dict(
                    id=t["tick"],
                    aid=-m,
                    cap=t["mark"] + (1 if buy else -1),
                    qty=t[field],
                    filled=0,
                )
            )
    else:
        field = "bid_left" if buy else "ask_left"
        owner = -m
        limit = t["mark"] + (-1 if buy else 1)
        qty = t[field]
    rows.sort(key=lambda r: r["id"])
    n = len(rows)
    book = (Row * n)(
        *(Row(r["id"], r["aid"], r["cap"], r["qty"] - r["filled"]) for r in rows)
    )
    by_id = {r["id"]: r for r in rows}
    self_hit = I()
    out = (Fill * n)()
    count = lib.match(m, int(buy), owner, limit, qty, book, n, out, c.byref(self_hit))
    if count < 0:
        raise MemoryError
    for i in range(count):
        seq, q, p = out[i]
        maker = by_id[seq]
        if maker["aid"] == -m:
            maker = None
        if not maker or not order:
            t[field] -= q
            d.run(
                f"update prices set {field}=? where market=? and symbol=? and tick=?",
                t[field],
                m,
                s,
                t["tick"],
            )
        b, a = (order, maker) if buy else (maker, order)
        execute(d, m, s, b, a, q, p)
    if (
        order
        and order["filled"] < qty
        and (self_hit.value or order["kind"] == "MARKET")
    ):
        cancel(
            d,
            order,
            "Self-cross prevented" if self_hit.value else "Liquidity exhausted",
        )


def tick(d, m, s, p, depth=50):
    assert 2 <= p <= 100_000_000
    d.run(
        "insert into prices values(?,?,?,?,?,?,?)",
        m,
        s,
        d.new(),
        p,
        now(),
        depth,
        depth,
    )
    t = quote(d, m, s)
    cross(d, m, t, True)
    cross(d, m, t, False)


def place(d, a, s, side, kind, q, limit, key):
    w = wallet(d, a)
    m = w["market"]
    t = quote(d, m, s)
    buy = side == "BUY"
    cap = (
        limit
        if kind == "LIMIT"
        else (t["mark"] * 102 // 100 if buy else (t["mark"] * 98 + 99) // 100)
    )
    reason = None
    if not m and now() - t["stamp"] > 60:
        reason = "Stale quote"
    elif buy and cap * q > w["cash"]:
        reason = "Insufficient cash"
    elif not buy:
        r = position(d, a, s)
        if not r or r["qty"] - r["held"] < q:
            reason = "Insufficient shares"
    oid = d.new()
    d.run(
        "insert into orders values(?,?,?,?,?,?,?,?,?,?,?,?)",
        oid,
        a,
        s,
        side,
        kind,
        q,
        cap,
        0,
        "REJECTED" if reason else "PENDING",
        reason,
        key,
        now(),
    )
    if not reason:
        if buy:
            d.transfer(a, a, "cash", "held", cap * q, "Reserve", oid)
        else:
            d.run("update positions set held=held+? where aid=? and symbol=?", q, a, s)
        if cap * q >= FUND // 2:
            d.run(
                "insert into flags values(?,?,?,?)",
                d.new(),
                a,
                "v1 • Order ≥ 50% of initial funds",
                now(),
            )
        cross(d, m, t, buy, d.one("select * from orders where id=?", oid))
    return d.one("select * from orders where id=?", oid)
