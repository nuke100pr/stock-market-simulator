"""Single transaction boundary shared by Oracle and the local SQLite runner."""

import os, sqlite3, re, time
from contextlib import contextmanager
from pathlib import Path


def now():
    return int(time.time())


class DB:
    def __init__(self):
        self.oracle = bool(os.getenv("ORACLE_DSN"))
        if self.oracle:
            import oracledb

            self.conn = oracledb.connect(
                user=os.environ["ORACLE_USER"],
                password=os.environ["ORACLE_PASSWORD"],
                dsn=os.environ["ORACLE_DSN"],
            )
        else:
            self.conn = sqlite3.connect(os.getenv("MARKET_DB", "market.db"), timeout=15)
            self.conn.execute("pragma foreign_keys=on")

    def run(self, sql, *args):
        if self.oracle:
            indexes = iter(range(1, len(args) + 1))
            sql = re.sub(r"\?", lambda _: ":" + str(next(indexes)), sql)
        return self.conn.cursor().execute(sql, args)

    def all(self, sql, *args):
        c = self.run(sql, *args)
        keys = [i[0].lower() for i in c.description]
        return [dict(zip(keys, r)) for r in c]

    def one(self, sql, *args):
        rows = self.all(sql, *args)
        return rows[0] if rows else None

    def new(self):
        self.counter += 1
        return self.counter

    def transfer(self, src, dst, a, b, amount, memo, ref=None):
        if not amount:
            return
        args = (self.new(), src, dst, a, b, amount, memo, ref, now())
        if self.oracle:
            self.conn.cursor().callproc("post_transfer", args)
        else:
            assert a in ("held", "cash") and b in ("held", "cash")
            self.run("insert into cash_ledger values(?,?,?,?,?,?,?,?,?)", *args)
            self.run(f"update accounts set {a}={a}-? where id=?", amount, src)
            self.run(f"update accounts set {b}={b}+? where id=?", amount, dst)

    def trade(self, buy, sell, q, p, buyer, seller):
        args = (self.new(), buy, sell, q, p, now())
        if self.oracle:
            self.conn.cursor().callproc(
                "settle_fill", (*args, buyer, seller, self.new())
            )
        else:
            self.run("insert into trades values(?,?,?,?,?,?)", *args)
            self.transfer(
                buyer,
                seller,
                "held" if buy else "cash",
                "cash",
                q * p,
                "Execution",
                args[0],
            )
        return args[0]


@contextmanager
def transaction():
    d = DB()
    try:
        if not d.oracle:
            d.run("begin immediate")
        d.counter = d.one(
            "select counter from sequencer where id=1"
            + (" for update" if d.oracle else "")
        )["counter"]
        start = d.counter
        yield d
        if start != d.counter:
            d.run("update sequencer set counter=? where id=1", d.counter)
        d.conn.commit()
    finally:
        d.conn.close()


def init():
    d = DB()
    try:
        if d.oracle:
            if d.one("select table_name from user_tables where table_name='SEQUENCER'"):
                return
        elif d.one("select name from sqlite_master where name='sequencer'"):
            return
        for s in Path("db/schema.sql").read_text().split(";"):
            if s.strip():
                d.run(s)
        if d.oracle:
            for s in Path("db/oracle.sql").read_text().split("\n/"):
                if s.strip():
                    d.run(s.strip())
            if errors := d.all("select text from user_errors"):
                raise RuntimeError(errors)
        d.conn.commit()
    finally:
        d.conn.close()
