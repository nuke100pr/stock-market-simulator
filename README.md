# Nila · Stock Market Simulator

A paper exchange for learning how orders become trades. Start with **₹1,00,000** in virtual cash, trade six fictional companies against other learners and synthetic quotes, or repeat a recorded session in a private wallet.

**Simulation only.** Every price is generated. There are no deposits, withdrawals, brokerage connections or real trades. The KYC scenarios and risk alerts are educational.

[Run locally](#run-locally) · [First trade](#first-trade) · [Design decisions](#design-decisions) · [API](#http-api) · [Verification](#verification) · [Deployment](#deployment) · [Interview guide](#interview-guide)

![Nila trading screen showing a limit order, price history and available cash](docs/exchange.png)

## Run locally

Use Linux x86-64, Python 3.12, Make, GCC and G++ with C++20 support. On Debian or Ubuntu install the build-essential and python3-venv packages. Run from the repository root.

```bash
git clone https://github.com/nuke100pr/stock-market-simulator.git
cd stock-market-simulator
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
make run
```

Open [localhost:8000](http://localhost:8000). The first start compiles the native modules, creates market.db, loads a synthetic chart and starts the loopback feed on TCP 9941. Use one Uvicorn process without reload. Stop with Ctrl+C. Restarting preserves accounts, open limits, fills and replays. Optional environment variables include MARKET_DB, FEED_PORT and HTTPS=1 for secure cookies behind TLS.

Alternatively run `docker compose up --build` for the local SQLite profile. Compose persists data in the state volume. See [Oracle setup](#oracle-setup) for the PL/SQL path.

**Verification scope** — The native build, SQLite application, integration suite, desktop and mobile browser flows and balance audit have run locally. Oracle and a public HTTPS installation still need validation. This is an educational single-instance application.

## First trade

1. Create a fictional username and a password of at least ten characters. Star NILA to save it.
2. Choose **+ Replay**. A separate wallet opens at minute zero with NILA marked at ₹100.00. Keep playback paused.
3. Submit a limit buy for 60 shares at ₹100.10. The synthetic ask supplies 50 at ₹100.01. Inspect the remaining bid in learner depth.
4. Open **Orders**, select the order ID to see its fill, then cancel the remaining ten. Inspect **Ledger** and **Portfolio**.
5. Select **Step** to advance one minute, or **Play** to advance automatically. Switch back to the live simulation to confirm its wallet is unchanged.

| Point in the transaction | Spendable | Held | Shares | Cost basis |
| --- | ---: | ---: | ---: | ---: |
| Opening | ₹1,00,000 | ₹0 | 0 | ₹0 |
| Reserve 60 × ₹100.10 | ₹93,994 | ₹6,006 | 0 | ₹0 |
| Fill 50 and refund ₹4.50 | ₹93,998.50 | ₹1,001 | 50 | ₹5,000.50 |
| Cancel ten | ₹94,999.50 | ₹0 | 50 | ₹5,000.50 |

The reservation and immediate fill commit together. The ledger shows both steps. At the initial mark, equity is ₹99,999.50 because the buyer crossed the spread.

## Design decisions

### 1. Keep native trading code independent of HTTP

```mermaid
flowchart LR
  UI[HTML · CSS · JavaScript] -->|same-origin JSON| API[FastAPI]
  Generator[Python synthetic producer] -->|TCP| C[C17 epoll decoder]
  C -->|validated frames over stdout| Ingest[Feed thread]
  CSV[Recorded synthetic CSV] --> Replay[Replay controller]
  API --> Trading[Transaction coordinator]
  API --> Replay
  Replay --> Trading
  Ingest --> Trading
  Trading -->|ctypes| Native[C++20 matching and valuation]
  Trading --> DB[(Oracle or SQLite)]
  DB --> PLSQL[Oracle transfer and fill procedures]
```

| Component | Decision and consequence |
| --- | --- |
| [Web](web/) | Semantic HTML, CSS grids, SVG charts and plain JavaScript keep setup small. Five-second dashboard polling trades freshness for simplicity. The committed receipt determines the actual fill. |
| [HTTP](app.py) | Python FastAPI handles validation, sessions, routing and generated OpenAPI. This avoids writing password and HTTP parsers in C++. Synchronous handlers use a worker pool. |
| [Feed](native/feed.c) | Linux C exposes file descriptors, partial reads, epoll and explicit allocation. A separate process isolates decoder failure. The loopback endpoint is for the bundled producer only. |
| [Engine](native/engine.cpp) | C++20 uses RAII containers, ordered levels, checked wide intermediates and a small C ABI. ctypes passes contiguous arrays without launching a new process per order. A native crash can still terminate the API process. |
| [Coordinator](trading.py) | Python owns the transaction and translates fill plans into cash, order and position changes. Both storage profiles run the same matching code. |
| [Persistence](storage.py) | Oracle provides database locking and PL/SQL. SQLite lets a learner run the project without an Oracle server. The SQLite profile executes equivalent transfer SQL in Python. |
| [History](market.py) | A validated CSV makes the exercise repeatable without external price licensing or credentials. The generator and fixture ship together. |

### 2. Use explicit framing and bounded memory

TCP is a byte stream. One read may contain only part of a tick. The C service uses level-triggered epoll, nonblocking sockets and one 32-byte buffer per connection, with a maximum of 16 clients. Each read requests only the missing bytes. A complete frame resets the offset and remaining bytes stay in the kernel for the next read. Disconnects and malformed frames release the buffer and descriptor.

| Bytes | Network-order field |
| --- | --- |
| 0–3 | Version 1, type 1 and two-byte length 32 |
| 4–7 | Instrument ID 1 through 6 |
| 8–15 | Producer sequence |
| 16–23 | Unix microseconds |
| 24–31 | Price in paise |

The producer compares the entire decoded batch with its source before writing quotes. Mismatch restarts the feed. Sequence numbers restart with the producer connection. Database tick IDs provide durable priority. Every ten seconds each symbol receives 50 shares per side, bid one paisa below the mark and ask one above. Unused synthetic depth expires on replacement. A live mark older than 60 seconds causes new orders to be rejected.

### 3. Sequence orders before matching

```mermaid
sequenceDiagram
  actor U as Learner
  participant A as API
  participant D as Database
  participant E as C++ engine
  U->>A: Order and idempotency key
  A->>D: Lock sequencer and resolve session and account
  A->>D: Check duplicate, quote and resources
  A->>D: Record order and reserve cash or shares
  A->>E: Opposite orders and remaining quote in arrival order
  E-->>A: Ordered fill plan and self-cross flag
  A->>D: Journal trades, update basis, release surplus
  A->>D: Commit
  A-->>U: Order ID, status and filled amount
```

Arrival means database sequence order, independent of browser clocks. The live market is shared. Every replay has its own market ID. The coordinator loads eligible open orders for the opposite side, adds the finite quote with its tick ID and sorts by sequence. An ordered C++ map groups by ascending ask or negative bid. Per-level vectors preserve FIFO. The buyer and seller trade at the resting price. A partial maker keeps its original ID.

A hash table maps emitted sequence IDs back to order records. A heap would complicate arbitrary lookup. Cancellation updates the indexed order row and releases holds. The next snapshot excludes it. Rebuilding the book avoids synchronising a permanent in-memory replica with Oracle after a crash.

For N opposite orders, L price levels and F fills, Python sorting costs O(N log N) worst case, native grouping O(N log L), traversal O(F + 1) and extra space O(N + L). SQL lookup, transfers and valuation add separate costs. A persistent indexed book would be faster at depth but would require versioned recovery.

### 4. Define the full order lifecycle

| Condition | Outcome |
| --- | --- |
| Invalid schema, quantity or symbol | HTTP 422 before placement |
| Stale price, insufficient cash or shares | REJECTED row with reason, no hold |
| Unmatched limit | PENDING until filled or cancelled |
| Partially matched limit | PARTIAL with remaining hold |
| Fully matched | FILLED |
| Market remainder or incoming self-cross | CANCELLED with earlier fills retained |
| Owner cancels open remainder | CANCELLED and only the outstanding hold released |

Whole shares only. Price tick is one paisa. Market orders use immediate-or-cancel with a buy ceiling of 102% of mark rounded down or sell floor of 98% rounded up. A buy reserves its full protected cost even if the visible ask is cheaper. A seller must own every unreserved share. A self-cross cancels the aggressor remainder to avoid bypassing priority. No short selling, leverage, commissions, dividends or corporate actions.

### 5. Make one database transaction authoritative

Oracle locks the sequencer row with SELECT FOR UPDATE. SQLite uses BEGIN IMMEDIATE. Both serialize application transactions, including dashboard reads, to give each request a consistent view. Concurrent requests cannot spend the same rupee twice. The feed thread uses the same boundary. C++ also guards matching lanes with striped mutexes for independent native callers. The global database lock limits throughput even with several API threads.

Order keys are unique per wallet. Reusing the same key returns the current order. Changing the payload gives HTTP 409. Before commit, a failed transaction rolls back on connection close. After a lost reply, retry with the original key or check Orders before submitting again. The UI generates a new key for each manual submission. No in-memory fills are replayed on restart.

To scale, first measure lock waiting and move read-only dashboards to consistent snapshots. Next partition by market and symbol, lock affected accounts in ascending ID order, and version each book. Preserve cross-symbol cash checks. Running multiple feed publishers against one database would duplicate liquidity.

### 6. Store money as paired transfers

```mermaid
erDiagram
  USERS ||--o{ SESSIONS : authenticates
  USERS ||--o{ ACCOUNTS : owns
  USERS ||--o{ WATCHLISTS : saves
  INSTRUMENTS ||--o{ WATCHLISTS : appears
  MARKETS ||--o{ ACCOUNTS : scopes
  MARKETS ||--o{ PRICES : records
  INSTRUMENTS ||--o{ PRICES : quotes
  ACCOUNTS ||--o{ ORDERS : places
  INSTRUMENTS ||--o{ ORDERS : identifies
  ORDERS ||--o| CANCELLATIONS : cancels
  ORDERS o|--o{ TRADES : buys
  ORDERS o|--o{ TRADES : sells
  ACCOUNTS ||--o{ POSITIONS : owns
  INSTRUMENTS ||--o{ POSITIONS : values
  ACCOUNTS ||--o{ CASH_LEDGER : debits
  ACCOUNTS ||--o{ CASH_LEDGER : credits
  ACCOUNTS ||--o{ FLAGS : triggers
  ACCOUNTS ||--o{ SAMPLES : measures
```

[DDL](db/schema.sql) defines keys, checks and indexes. Each ledger row is a two-sided entry with one positive amount, a source bucket and a destination bucket. Both legs necessarily have the same value. Opening funds come from a synthetic treasury per market. This system account can run negative and supplies virtual shares without an inventory constraint. A missing buy or sell order ID on a trade identifies the synthetic side.

- Reserve a buy by moving limit × quantity from available to held. For a sale, increase reserved shares within the position.
- On execution transfer held buyer cash to seller cash. Return the difference between cap and execution price to spendable cash. Synthetic buys pay directly from treasury cash.
- Update shares, cost, realised gain, remaining reservations and order status in the same transaction. Release unused holds on cancellation.
- [PL/SQL](db/oracle.sql) implements post_transfer and settle_fill, an available_cash function and a trigger blocking ledger mutation. The application owns commit. SQLite relies on the application for ledger immutability.

### 7. Explain returns and educational risk

Position cost accumulates actual purchase amounts. A sale removes its proportional cost rounded half up to the nearest paisa. A final sale consumes the residual basis. Average cost is rounded for display only. Realised gain equals sale proceeds less removed cost. Unrealised gain equals marked value less remaining basis.

C++ computes equity as available cash plus held cash plus marked holdings. Invested amount is remaining basis. Return uses the original ₹1 lakh. Exposure divides total holdings by equity. Concentration divides the largest holding by equity. Ratios use basis points, with zero for zero equity. The chart shows up to 100 recent samples from fills, replay steps and periodic live marks.

A large order at or above half the starting balance and five user cancellations within 60 seconds generate versioned alerts. Profile choices simulate review states. These flags neither verify customers nor prevent trading. No legal identity data is collected.

### 8. Separate replay from live prices

[session.csv](data/session.csv) contains 120 synthetic minutes generated with seed 713. The importer checks headers, sequential minutes and price bounds. Run `python3 market.py` to regenerate it. Each replay stores a SHA-256 digest and refuses further steps if the file changes. Playback advances the same step endpoint every 1.5 seconds. Pause stops the browser timer. A new replay resets the experiment without deleting the old wallet.

Repeat the same commands at the same steps to compare fills. IDs, timestamps and wall-clock risk alerts can differ. The historical marks drive new synthetic liquidity. They do not reconstruct historical queue positions. Only introduce external datasets after verifying storage, replay and redistribution rights and adding accurate source labels.

### 9. Protect the learner account

Argon2id hashes passwords. A bounded semaphore limits concurrent hashing. Authentication attempts are throttled per observed client IP. Sessions use random 256-bit tokens with only digests stored, 12-hour expiry, HttpOnly and SameSite Strict cookies and optional Secure transport. Mutations require a custom header and the app grants no cross-origin access. Session membership determines wallet access. The client cannot supply an arbitrary account ID. Order and replay lookups are scoped to that wallet.

Use a trusted TLS proxy before exposing the application. The process-local rate limiter is insufficient for a distributed service. Configure trusted proxy addresses and independent edge limits before public traffic. Keep secrets out of source control.

## HTTP API

Use the browser at [/docs](http://localhost:8000/docs) to inspect routes and [/openapi.json](http://localhost:8000/openapi.json) for the generated schema. Use the app or a client that can send the required headers for mutations. JSON amounts are integer paise, timestamps are Unix seconds and the UI displays IST.

All mutations require `X-Paper: 1`. Except for authentication and public quotes, include the sid cookie. The optional X-Market header selects an owned replay, default 0 for shared simulation. Watchlists and profiles span all markets.

| Route | Input and result |
| --- | --- |
| POST /auth/register or /auth/login | login and password → login and session cookie |
| POST /auth/logout | Revokes cookie → ok |
| GET or PATCH /profile | Read profile or send name and scenario |
| GET /stocks?q=nila or /stocks/NILA | Live marks, remaining depth and up to 120 chart points |
| POST /orders | Unique Idempotency-Key header and ticket → 201 order with ID, bound, filled, status and reason |
| GET /orders or /orders/{id} | Own order list or one order with fills |
| DELETE /orders/{id} | Cancel outstanding quantity → updated order |
| GET /portfolio or /wallet | Holdings and risk metrics or available and held balances |
| GET /transactions | Paired cash transfers with reference IDs |
| GET or POST /watchlist | List symbols or add by symbol |
| DELETE /watchlist/{symbol} | Remove and return updated list |
| POST /replays or /replays/step | Create a private market or advance the selected replay |
| GET /dashboard | Consistent snapshot including learner depth, quotes, samples, flags and replay list |

Orders and transactions return the latest 100 rows. Pass the last ID as the exclusive before query parameter for older pages. An execution reference points to a trade. Reserve and release references point to orders.

```bash
base=http://127.0.0.1:8000
jar=$(mktemp)
curl -sS -c "$jar" -H 'X-Paper: 1' -H 'Content-Type: application/json' \
  -d '{"login":"practice01","password":"local-demo-only-123"}' "$base/auth/register"
curl -sS -b "$jar" -H 'X-Paper: 1' -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: practice-0001' \
  -d '{"symbol":"NILA","side":"BUY","kind":"LIMIT","qty":10,"limit":10000}' "$base/orders"
curl -sS -b "$jar" "$base/portfolio"
curl -sS -b "$jar" -H 'X-Paper: 1' -X POST "$base/auth/logout"
```

For MARKET omit limit. A key has 8–80 letters, digits, underscores or hyphens. Errors include 400 invalid market, 401 invalid session, 403 missing mutation header, 404 inaccessible resource, 409 conflicting key or state, 422 invalid ticket or rejected order and 429 authentication throttling. Validation failures include detail. Persisted rejections include status and reason. Treat a network timeout as an uncertain outcome.

## Oracle setup

Use a fresh application schema with tablespace quota and privileges to create tables, procedures and triggers. The default local path requires no Oracle credentials. For Oracle Database Free on a Linux development host with Docker and sufficient disk, review the [image documentation](https://github.com/gvenzl/oci-oracle-free) and licence first. Run the API on the host for this example.

```bash
make all
read -rsp 'Oracle admin password: ' ORACLE_ADMIN_PASSWORD
read -rsp 'Nila app password: ' ORACLE_PASSWORD
export ORACLE_PASSWORD ORACLE_ADMIN_PASSWORD
sh deploy/oracle.sh
unset ORACLE_ADMIN_PASSWORD
docker logs -f nila-oracle
# After DATABASE IS READY TO USE, exit the log viewer with Ctrl+C.
export ORACLE_USER=nila ORACLE_DSN=127.0.0.1:1521/FREEPDB1
python3 oracle_smoke.py
make run
```

The first start applies the DDL and Oracle objects automatically. Use the smoke test only on a disposable schema. It creates a user, fills 50 of 60 shares in a replay, releases the remainder, calls available_cash and audits the balances. For an existing server set the three ORACLE variables directly. An application container needs a DSN reachable from inside its network.

Oracle DDL commits implicitly. If bootstrap fails, inspect USER_ERRORS and repair the incomplete schema before restarting. The sequencer table is the installation sentinel. There is no automatic schema upgrade. Back up before changing versions. Do not expose port 1521 publicly.

## Verification

```bash
make test
make bench
# After starting the app, run in another activated shell
python3 reconcile.py
python3 -m pip install playwright
CHROMIUM=/usr/bin/chromium python3 tests/browser.py
```

Use a disposable server for browser tests. Set BASE_URL if using a different port. The tests register accounts. The SQLite suite uses temporary files and a stationary feed. Unset ORACLE_DSN for that suite.

| Check | Evidence |
| --- | --- |
| [Trading tests](tests/test_exchange.py) | Eight cases covering price-time priority, competing cash reservations, rejection, partial cancellation, realised P&L, retries, owner isolation, rollback, sessions and independent replays |
| [TCP test](tests/test_feed.py) | Split and coalesced frames plus invalid header disconnect |
| [Browser test](tests/browser.py) | Chromium at 1440 and 390 px, registration through replay, purchase, portfolio, step and sign-out |
| [Reconciliation](reconcile.py) | Recompute both cash buckets from all ledger legs and compare outstanding buy and sell holds |

### Measured matching performance

One local run on a shared Linux AMD EPYC 7763 environment using GCC 14.2, C++20 and -O3. Four native threads use distinct lanes. Each performs 100 warm-up calls then 5,000 timed matches, consuming one share at every level. Values include map construction and destruction. A steady clock records 20,000 samples per depth. Throughput includes warm-up and thread startup.

| Price levels | p50 µs | p95 µs | p99 µs | Calls/s |
| ---: | ---: | ---: | ---: | ---: |
| 10 | 0.921 | 0.992 | 1.132 | 2,696,559 |
| 100 | 11.883 | 12.604 | 69.751 | 178,526 |
| 1,000 | 131.767 | 777.569 | 5,820.074 | 7,217 |

These figures measure the C++ function alone. They exclude Python sorting, database locks, settlement, HTTP and browser time. The long tail at 1,000 levels warrants repeated measurements on dedicated hardware. No speedup or end-to-end capacity claim follows from one run.

## Deployment

1. Use a Linux host with persistent storage and a domain pointing to it. Keep database and feed ports private. Validate configuration with `docker compose config -q`.
2. Run `HTTPS=1 docker compose up --build -d` behind a host TLS proxy. Configure DOMAIN for [Caddy](deploy/Caddyfile) and serve that configuration on ports 80 and 443. Secure cookies require HTTPS.
3. Check the /stocks timestamp, compose health, feed errors, request failures and disk growth. The proxy must enforce request limits and a trusted client-IP policy. The container disables forwarded headers, so clients behind a proxy share the login throttle until configured.
4. Stop writers before taking a SQLite volume snapshot. For Oracle use database-native backups. Restore to an isolated instance, run reconciliation, check open orders and verify session revocation before reopening. A failed audit requires taking the service offline and investigating the ledger.
5. Before public release, test the Oracle path, HTTPS, backups and restore, isolate runtime database privileges, implement retention and monitoring, review privacy notices and load-test the intended user count. Quotes and ledger history grow over time. No public installation is provisioned by this repository.

## Interview guide

| Question | Short answer |
| --- | --- |
| Why pair C with C++? | C makes frame boundaries and descriptor lifetimes visible. C++ provides scoped memory and ordered containers for deterministic matching. |
| Why does a lower-priced seller execute first? | Asks are traversed in ascending order. Within a price level, insertion follows committed sequence. |
| What prevents double spending? | A transaction locks the sequencer before checking the wallet, reserving resources and posting transfers. Competing requests see the committed remainder. |
| What happens after a crash? | Uncommitted writes roll back. Rebuild the next snapshot from open rows and resolve uncertain replies by request key. |
| Why measure tail latency? | A median hides slow matches under contention. The benchmark reports three percentiles and explicitly bounds what it measures. |
| How would you scale? | Separate consistent reads, then partition books while retaining ordered account locks and idempotent settlement. Measure again before changing allocation strategy. |

**Resume summary** — Built an INR paper exchange with a Linux C TCP feed, a C++20 price-time matcher and risk calculator, FastAPI, transactional wallets, Oracle PL/SQL settlement routines and deterministic synthetic replay. Tested concurrent reservations, partial fills and recovery on SQLite and benchmarked native matching across three book depths.

### Project references

The [requirements](docs/requirements.md), [architecture proposal](docs/architecture.md), [database proposal](docs/database.md), [18-skill matrix](docs/stack.md), [initial layout](docs/layout.md) and [four-stage roadmap](docs/roadmap.md) preserve the original planning milestone. This README documents the running version. Key simplifications include FastAPI in place of Drogon, a transaction snapshot in place of persistent books and a single sequencer in place of distributed partitions.
