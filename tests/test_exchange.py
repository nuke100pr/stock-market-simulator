import os, tempfile, unittest, secrets
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from app import app, attempts
from storage import transaction
from trading import tick, FUND


class Exchange(unittest.TestCase):
    def setUp(self):
        if os.getenv("ORACLE_DSN"):
            self.skipTest("Use the separate Oracle smoke test with a disposable schema")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ.update(NO_FEED="1", MARKET_DB=self.tmp.name + "/test.db")
        attempts.clear()
        self.client = TestClient(app, headers={"X-Paper": "1"})
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.register(self.client)
        with transaction() as d:
            tick(d, 0, "NILA", 10000, 50)

    def register(self, c):
        name = "t" + secrets.token_hex(8)
        self.assertEqual(
            c.post(
                "/auth/register", json=dict(login=name, password="testing-1234")
            ).status_code,
            200,
        )

    def order(self, q, p=None, side="BUY", client=None, key=None, symbol="NILA"):
        return (client or self.client).post(
            "/orders",
            headers={"Idempotency-Key": key or secrets.token_hex(8)},
            json=dict(
                symbol=symbol,
                side=side,
                qty=q,
                kind="LIMIT" if p else "MARKET",
                limit=p,
            ),
        )

    def wallet(self):
        return self.client.get("/wallet").json()

    def test_partial_cancel_and_reconcile(self):
        o = self.order(60, 10010).json()
        self.assertEqual((o["status"], o["filled"]), ("PARTIAL", 50))
        self.assertEqual(self.wallet()["held"], 100100)
        self.assertEqual(self.client.delete("/orders/" + str(o["id"])).status_code, 200)
        self.assertEqual(self.wallet()["cash"], FUND - 500050)
        self.assertEqual(self.wallet()["held"], 0)
        total = {"held": 0, "cash": 0}
        a = self.wallet()["id"]
        for x in self.client.get("/transactions").json():
            if x["src"] == a:
                total[x["src_bucket"]] -= x["amount"]
            if x["dst"] == a:
                total[x["dst_bucket"]] += x["amount"]
        for bucket in total:
            self.assertEqual(total[bucket], self.wallet()[bucket])

    def test_ioc_sell_and_rejection(self):
        o = self.order(52).json()
        self.assertEqual((o["status"], o["filled"]), ("CANCELLED", 50))
        self.assertEqual(self.order(51, None, "SELL").status_code, 422)
        self.order(30, 12000, "SELL")
        self.assertEqual(self.order(21, None, "SELL").status_code, 422)
        self.order(20, None, "SELL")
        p = self.client.get("/portfolio").json()
        self.assertEqual(
            (p["invested"], p["realised"], p["unrealised"]), (300030, -40, -30)
        )

    def test_concurrent(self):
        with ThreadPoolExecutor(2) as pool:
            responses = list(
                pool.map(lambda _: self.order(800, 9900).status_code, range(2))
            )
        self.assertEqual(sorted(responses), [201, 422])
        self.assertEqual(self.wallet()["held"], 7920000)

    def test_retry(self):
        first = self.order(2, key="original")
        self.assertEqual(first.json(), self.order(2, key="original").json())
        self.assertEqual(self.order(3, key="original").status_code, 409)
        self.assertEqual(len(self.client.get("/orders").json()), 1)

    def test_fifo_price_and_ownership(self):
        clients = [TestClient(app, headers={"X-Paper": "1"}) for _ in range(3)]
        for c in clients:
            self.register(c)
        self.order(10)
        for c, p in zip(clients, [10000, 10000, 10001]):
            self.order(4, p, client=c)
        # The older ask at 10001 trades against the third buyer. Replace
        # remaining synthetic liquidity with a new zero-depth tick.
        with transaction() as d:
            tick(d, 0, "NILA", 10000, 0)
        self.order(2, 10001, client=clients[2])
        sell = self.order(7, 9999, "SELL").json()
        detail = "/orders/" + str(sell["id"])
        self.assertEqual(
            [x["qty"] for x in self.client.get(detail).json()["fills"]], [2, 4, 1]
        )
        self.assertEqual(clients[0].get(detail).status_code, 404)
        self.assertEqual(clients[1].get("/orders").json()[0]["filled"], 1)

    def test_rollback(self):
        w = self.wallet()
        with self.assertRaises(RuntimeError):
            with transaction() as d:
                d.transfer(w["id"], w["id"], "cash", "held", 500, "Fault")
                raise RuntimeError()
        self.assertEqual(w, self.wallet())

    def test_replay(self):
        results = []
        for _ in range(2):
            m = self.client.post("/replays").json()["market"]
            self.client.headers["x-market"] = str(m)
            self.order(3)
            self.client.post("/replays/step")
            results.append(self.client.get("/portfolio").json()["equity"])
        self.assertEqual(*results)
        self.client.headers["x-market"] = "0"
        self.assertEqual(self.wallet()["cash"], FUND)

    def test_security(self):
        self.assertEqual(
            self.client.post("/watchlist", json={"symbol": "NILA"}).json(), ["NILA"]
        )
        self.client.post("/auth/logout")
        self.assertEqual(self.client.get("/portfolio").status_code, 401)
        self.assertEqual(TestClient(app).post("/auth/login").status_code, 403)
