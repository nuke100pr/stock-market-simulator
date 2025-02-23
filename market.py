"""Seed an offline session and stream synthetic ticks through the C decoder."""

import csv, os, random, socket, struct, subprocess, logging, threading, time, hashlib
from pathlib import Path
from storage import init, transaction, now
from trading import tick, quote, sample, FUND

NAMES = dict(
    NILA="Nila Energy",
    TARA="Tara Mobility",
    BANYAN="Banyan Finance",
    KITE="Kite Networks",
    MINT="Mint Foods",
    ORBIT="Orbit Systems",
)
BASE = [10000, 32415, 8120, 55000, 15400, 23050]


def load(path):
    with open(path) as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["minute", *NAMES]:
            raise ValueError("Unexpected instruments")
        rows = []
        for i, r in enumerate(reader):
            prices = [int(r[s]) for s in NAMES]
            if int(r["minute"]) != i or not all(100 <= p <= 100000000 for p in prices):
                raise ValueError("Bad minute or price")
            rows.append(prices)
        if len(rows) < 2:
            raise ValueError("Session too short")
        return rows


def generate():
    rng = random.Random(713)
    prices = BASE[:]
    with open("data/session.csv", "w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["minute", *NAMES])
        for i in range(120):
            w.writerow([i, *prices])
            prices = [p + p * rng.randint(-85, 85) // 10000 for p in prices]


if __name__ == "__main__":
    generate()
HISTORY = load("data/session.csv")
VERSION = hashlib.sha256(Path("data/session.csv").read_bytes()).hexdigest()


def advance(d, m, i):
    for s, p in zip(NAMES, HISTORY[i]):
        tick(d, m, s, p)
    d.run("update markets set step_no=? where id=?", i, m)
    for r in d.all("select id from accounts where market=? and uid_ref is not null", m):
        sample(d, r["id"])


def create_market(d, m, owner):
    d.run("insert into markets values(?,?,0,?)", m, owner, VERSION)
    d.run("insert into accounts(id,market) values(?,?)", -m, m)
    advance(d, m, 0)


def fund(d, u, m):
    a = d.new()
    d.run("insert into accounts(id,uid_ref,market) values(?,?,?)", a, u, m)
    d.transfer(-m, a, "cash", "cash", FUND, "Opening funds")
    sample(d, a)
    return a


def bootstrap():
    init()
    with transaction() as d:
        if not d.one("select id from markets where id=0"):
            for s, name in NAMES.items():
                d.run("insert into instruments values(?,?)", s, name)
            create_market(d, 0, None)
            for i in range(1, 31):
                advance(d, 0, i)


def stream(stop):
    port = int(os.getenv("FEED_PORT", "9941"))
    while not stop.is_set():
        proc = subprocess.Popen(["build/feed", str(port)], stdout=subprocess.PIPE)
        try:
            stop.wait(0.15)
            if proc.poll() is not None:
                raise RuntimeError("Feed port unavailable")
            with socket.create_connection(("127.0.0.1", port), timeout=2) as conn:
                seq = 0
                while not stop.is_set():
                    seq += 1
                    with transaction() as d:
                        marks = [quote(d, 0, s)["mark"] for s in NAMES]
                    frames = [
                        (
                            j,
                            seq,
                            time.time_ns() // 1000,
                            max(
                                100,
                                min(
                                    100000000, p + p * random.randint(-35, 35) // 10000
                                ),
                            ),
                        )
                        for j, p in enumerate(marks, 1)
                    ]
                    conn.sendall(
                        b"".join(struct.pack("!BBHIQQQ", 1, 1, 32, *x) for x in frames)
                    )
                    batch = [
                        tuple(map(int, proc.stdout.readline().split())) for _ in frames
                    ]
                    if batch != frames:
                        raise ValueError("Feed discontinuity")
                    with transaction() as d:
                        for s, x in zip(NAMES, batch):
                            tick(d, 0, s, x[-1])
                        d.run("update markets set step_no=step_no+1 where id=0")
                        if seq % 6 == 0:
                            for r in d.all(
                                "select distinct aid from positions join accounts on aid=accounts.id where market=0 and qty>0"
                            ):
                                sample(d, r["aid"])
                    stop.wait(10)
        except Exception:
            logging.exception("Restarting feed")
            stop.wait(3)
        finally:
            proc.terminate()
            proc.wait()
            proc.stdout.close()
