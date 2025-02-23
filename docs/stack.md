# Technology choices and skills map

> **Original design milestone.** This document records the initial proposal and future targets. The [README](../README.md) describes the shipped implementation, measured results and differences from this plan.

These are planned implementation choices and experiments. The roadmap defines when each becomes demonstrable.

| Skill | Engineering decision | Evidence to produce |
| --- | --- | --- |
| C17 | Decode TCP without a runtime or implicit object layout | Fragmented and merged frame fixtures |
| C++20 | RAII for database leases, transactions and order ownership | Exception and rollback tests |
| PL/SQL | Centralise reservation, release and settlement in packages | SQL integration tests for duplicate execution |
| Oracle Database | Use exact NUMBER integers, constraints, row locks and consistent reads | Two-session race and restart tests |
| Operating systems | Linux nonblocking sockets, epoll, timerfd and graceful shutdown | Reconnect and idle-client tests |
| System software | Versioned binary protocol and local Unix sockets | Cross-process compatibility fixtures |
| Data structures and algorithms | Ordered levels, FIFO lists and hash index | Compare against a slow sorted-vector reference |
| Complexity analysis | Separate level count, maker visits and account count | Sweep depth, cancellations and fill sizes |
| Concurrency | Single writer per partition plus ordered account locks | Race two symbols for the same cash |
| Memory management | Bounded C buffers and worker-local C++ pools | ASan, UBSan and allocation counts |
| Performance optimisation | Compare ordinary allocation with pooled nodes | Paired runs on identical traces |
| Low-latency engineering | Separate queue, match and commit timing | p50, p95 and p99 with warmup disclosed |
| Deterministic systems | Persist arrival sequence and replay seed | Compare canonical execution hashes |
| Risk analytics | Integer exposure and concentration ratios | Zero-equity and concentrated portfolio fixtures |
| Banking and fintech | Balanced transfers and explicit holds | Daily reconciliation report |
| Financial services | Weighted cost, realised gains and marked equity | Hand-calculated sale and rounding cases |
| Trading systems | Price-time priority and protected market orders | Partial fill, cancellation and slippage scenarios |
| KYC and AML concepts | Fictional onboarding and rules with review outcomes | Synthetic alert scenarios and false-positive discussion |

## Supporting tools

- CMake and CTest build and test the C and C++ libraries independently on Linux. Pin compiler and dependency versions in the first build. Use perf for CPU sampling and a separate ThreadSanitizer build for races.
- Drogon supplies C++ HTTP routing and JSON. Run blocking Oracle work off the event loop through bounded workers. Oracle Instant Client OCI provides explicit connection and transaction control. Use Oracle Database Free for local integration, subject to Oracle licence terms.
- libsodium supplies Argon2id password hashing and cryptographic randomness. Store only token digests. Tune hashing against measured host memory and cap concurrent authentication work.
- Semantic HTML, CSS and browser JavaScript keep the UI inspectable. Use SVG charts with accessible tabular equivalents. Caddy handles HTTPS and same-origin routing. Docker Compose will reproduce local integration with persistent database storage.
