"""Read-only audit. Exit nonzero on any broken wallet or position invariant."""

from collections import defaultdict
from storage import transaction


def audit(d):
    balances = defaultdict(int)
    for row in d.all("select * from cash_ledger"):
        balances[row["src"], row["src_bucket"]] -= row["amount"]
        balances[row["dst"], row["dst_bucket"]] += row["amount"]
    errors = []
    for w in d.all("select * from accounts"):
        aid = w["id"]
        for bucket in ["cash", "held"]:
            if balances[aid, bucket] != w[bucket]:
                errors.append((aid, bucket))
        outstanding = d.all(
            "select * from orders where aid=? and status in ('PENDING','PARTIAL')", aid
        )
        if (
            sum(
                (o["qty"] - o["filled"]) * o["cap"]
                for o in outstanding
                if o["side"] == "BUY"
            )
            != w["held"]
        ):
            errors.append((aid, "buy holds"))
        for p in d.all("select * from positions where aid=?", aid):
            if (
                sum(
                    o["qty"] - o["filled"]
                    for o in outstanding
                    if o["side"] == "SELL" and o["symbol"] == p["symbol"]
                )
                != p["held"]
            ):
                errors.append((aid, p["symbol"], "sell holds"))
    if errors:
        raise RuntimeError(errors)


if __name__ == "__main__":
    with transaction() as d:
        audit(d)
    print("Cash balances and outstanding holds reconcile.")
