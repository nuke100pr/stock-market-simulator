"""Use only on a disposable Oracle application schema. Creates a test learner."""

import os
import secrets

from fastapi.testclient import TestClient
from app import app
from storage import transaction
from reconcile import audit

if __name__ == "__main__":
    if not os.environ.get("ORACLE_DSN"):
        raise SystemExit("ORACLE_DSN must point to a disposable Oracle service")
    os.environ["NO_FEED"] = "1"
    with TestClient(app, headers={"X-Paper": "1"}) as c:
        c.post(
            "/auth/register",
            json={
                "login": "test" + secrets.token_hex(6),
                "password": secrets.token_hex(15),
            },
        ).raise_for_status()
        c.headers["X-Market"] = str(c.post("/replays").json()["market"])
        order = c.post(
            "/orders",
            headers={"Idempotency-Key": "smoke-001"},
            json={
                "symbol": "NILA",
                "side": "BUY",
                "kind": "LIMIT",
                "qty": 60,
                "limit": 10010,
            },
        )
        order.raise_for_status()
        assert order.json()["filled"] == 50
        c.delete("/orders/" + str(order.json()["id"])).raise_for_status()
        wallet = c.get("/wallet").json()
        assert wallet["cash"] == 9499950 and wallet["held"] == 0
        with transaction() as d:
            assert (
                d.one("select available_cash(?) as balance from dual", wallet["id"])[
                    "balance"
                ]
                == 9499950
            )
            audit(d)
    print("Oracle partial fill, release and audit passed.")
