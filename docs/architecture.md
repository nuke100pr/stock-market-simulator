# Architecture and execution model

> **Original design milestone.** This document records the initial proposal and future targets. The [README](../README.md) describes the shipped implementation, measured results and differences from this plan.

## Runtime boundaries

```mermaid
flowchart LR
  Browser -->|HTTPS JSON| Gateway[Caddy]
  Gateway --> API[C++ REST service]
  Generator[Synthetic source] -->|TCP| Feed[C feed process]
  Feed -->|Unix socket| API
  API --> Queue[Bounded command queues]
  Queue --> Engine[C++ book and risk workers]
  Engine -->|OCI| DB[(Oracle and PL/SQL)]
  API -->|Read views and auth| DB
  Import[Historical importer] --> DB
  DB -->|Immutable events| Replay[Replay worker]
  Replay -->|Isolated session| Queue
```

Start with one service process owning the live books. Keep C ingestion in a separate process so malformed feed traffic cannot corrupt book memory. The importer runs offline. The browser polls versioned snapshots with pagination and backs off on errors. Serve static files and API from one origin.

## One incoming order

```mermaid
sequenceDiagram
  actor L as Learner
  participant A as API
  participant W as Symbol worker
  participant D as Oracle
  L->>A: POST /orders with idempotency key
  A->>A: Authenticate, validate and derive owner
  A->>W: Enqueue by session and symbol
  W->>D: Lock book version and check request key
  W->>W: Identify candidate counterparties
  W->>D: Lock accounts in ascending ID order and reserve
  W->>W: Compute fills and book delta
  W->>D: Apply fills, release excess, journal and bump version
  D-->>W: Commit confirmed
  W->>W: Publish committed delta
  W-->>A: Order and executions
  A-->>L: Receipt and balance version
```

## Low-level contracts

**Feed.** Use a 32-byte network-order frame with version and type (1 byte each), length (2), instrument ID (4), sequence (8), UTC microseconds (8) and paise (8). Parse fields via byte copies and endian conversion. Per-connection buffers retain split frames and drain coalesced frames. Bound connection count and memory. Reject unknown versions, lengths and invalid prices. Track per-instrument sequence, ignore duplicates and require a fresh snapshot after a gap. Synthetic maker orders enter the ordinary command path against funded inventory. Price ticks alone never constitute fills.

**Sequencing.** Hash (session, instrument) to a bounded single-consumer queue. Assign arrival sequence in dequeue order under the database book lock. Include cancellations and maker commands. Concurrent arrivals are ordered by acceptance, independent of client clocks. Independent symbols can progress concurrently. Lock the book first, accounts by ID next, positions last. Never wait on another worker inside a transaction. A version mismatch forces reload before planning.

**Matching.** Descending bid and ascending ask maps hold FIFO lists per price. An order-ID hash index stores stable level and list iterators. Walk the best opposite level while the protection or limit price permits. Execute min(incoming, resting) at the resting price. Partial makers retain their place. Remove exhausted nodes and empty levels. Append eligible limit residue at the tail. Use the same traversal for candidate discovery and fill planning. Validate IDs and quantities again in settlement.

For L levels and F maker visits, insertion costs O(log L), best price O(1), traversal O(F + 1) with amortised constant iterator erasure. Indexed cancellation is expected O(1) with worst-case linear hash lookup. Memory is O(open orders + L), plus O(F) temporary plan storage. Account lock ordering adds O(A log A) for A counterparties. Bound open orders per book. A heap alone makes arbitrary cancellation harder.

**Failure handling.** A worker never exposes speculative changes. On rollback discard the plan. On an ambiguous commit or failed memory update stop the partition, reconnect, resolve the request key and reconstruct from committed open rows sorted by level and sequence. Read a consistent snapshot including book version. Resume only after verifying reservations and index totals. Persist business rejections without holds. Infrastructure failures return a retryable error. Clients retry with the original key. Reject key reuse with different payloads.

**Replay.** Validate monotonic event IDs, symbol, timestamp, tick and volume before importing a checksummed dataset. Drive a virtual clock by event index. At each step replace synthetic quotes using recorded marks and a versioned spread and depth model, then accept learner commands in recorded order. Save seed, model version and command log. Never expose later events. Reset creates a fresh session. Recorded prices do not establish actual historical queue positions.

## Planned HTTP contract

JSON uses integer paise, whole shares and ISO 8601 UTC timestamps. IDs are strings. Protected calls derive account from the session and validated simulation membership. Use HttpOnly Secure SameSite cookies and CSRF tokens on mutations. Lists return items and nextCursor. A full OpenAPI file ships alongside each endpoint.

| Method and path | Request → success |
| --- | --- |
| POST /auth/register, /auth/login | login, password → user, session cookie and CSRF token |
| POST /auth/logout | revoke session → 204 |
| GET, PATCH /profile | optional displayName on patch → own profile |
| GET /stocks, /stocks/{symbol} | query q or chart interval → labelled quotes or detail with history |
| POST /orders | Idempotency-Key header, symbol, side, type, quantity, optional limitPaise → 201 order with fills and reason |
| GET /orders, /orders/{id} | optional status or ID → own orders or detail |
| DELETE /orders/{id} | cancel open quantity → latest order |
| GET /portfolio, /wallet, /transactions | own holdings and risk, cash breakdown or cursor history |
| GET, POST /watchlist, DELETE /watchlist/{symbol} | list, add by symbol or remove → favourites |
| POST /replays, /replays/{id}/commands | dataset ID or action and step → session and current clock |

Errors contain code, message and requestId. Use 400 for malformed input, 401 for expired sessions, 403 for CSRF, 404 for missing or inaccessible resources, 409 for state conflicts, 422 for business rejection with order ID, 429 for throttling and 503 for unavailable partitions.
