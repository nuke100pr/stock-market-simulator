# Implementation roadmap

> **Original design milestone.** This document records the initial proposal and future targets. The [README](../README.md) describes the shipped implementation, measured results and differences from this plan.

Each numbered module extends the preceding build. Tag a stage only after its end-to-end scenario passes. For each module publish prerequisites, exact build and run commands, example inputs, expected outputs, tests and failure modes. Update the README and API contract in the same change.

## Stage 1 · Working paper account

1. Bootstrap CMake, Linux CI, local Oracle, migrations and a C++ health endpoint. Verify a clean database install and restart.
2. Add registration, profile, session revocation and one-time treasury funding. Connect the web forms and wallet. Test concurrent registration and access isolation.
3. Seed fictional quotes and finite maker inventory. Add symbol search, chart, watchlist and a clearly labelled market-only executor using the settlement package.
4. Add buy and sell forms, transaction history and portfolio totals. Test rejection and retry paths.

**Release test** — Register, buy four shares at ₹98 and sell two at ₹101. Verify ₹99,810 cash, ₹196 remaining cost, ₹6 realised gain and ₹1,00,012 equity at ₹101. Restart and confirm the same history.

## Stage 2 · Shared exchange

5. Replace seeded updates with the C TCP receiver and synthetic publisher. Test fragmented reads, disconnect, sequence gaps and resynchronisation.
6. Implement and compare the C++ book with a reference matcher. Add limit entry, depth, partial fills, cancellation and protected market execution.
7. Integrate Oracle reservations, fill plans, journal checks, recovery and lifecycle screens. Add fictional KYC cases and initial alert rules.

**Release test** — Reproduce the README example with two accounts. Verify FIFO with a second maker, then cancel the remainder. Force failures on both sides of commit. Confirm zero duplicate fills or unbalanced journals.

## Stage 3 · Replay, concurrency and measurement

8. Partition workers and add cross-symbol cash contention tests. Run race, memory and fault-injection suites.
9. Import versioned synthetic history. Add replay controls, strategy command logs, equity charts, exposure and explainable alerts. Verify deterministic reruns and live-account isolation.
10. Benchmark the engine and integrated API separately. Compare pooled and default allocation using the same trace.

**Measurement protocol** — Record commit, CPU, OS, compiler flags, Oracle version, thread affinity and seed. Warm up with 100,000 commands. Run five trials of one million commands each using a 60/20/20 limit, market and cancellation mix. Report actual accepted, rejected and filled counts. Sweep 10, 100 and 1,000 levels. Use a monotonic clock and report sample counts, throughput, p50/p95/p99, peak RSS and allocation counts. For HTTP use fixed arrival rates and include queue time, commit, errors and timeouts. Publish raw results and reproduction commands. No benchmarks have run yet.

**Release test** — Repeated replay hashes agree, race tests preserve funds and each published measurement can be reproduced from its trace.

## Stage 4 · Public release

11. Provision a Linux host, private Oracle network, persistent storage, secrets, DNS and HTTPS. Restrict public ingress to the web proxy. Test backup restore and migrations in staging.
12. Add structured request logs, readiness checks and alerts for feed age, queue saturation, failed reconciliation and database errors. Exercise session expiry, throttling, keyboard navigation and mobile layouts.
13. Review data rights, privacy and disclaimers. Run a public smoke test with fictional accounts. Document rollback, operator procedures, interview questions and a resume summary based on verified features and measured results.

**Release test** — A new learner can register over HTTPS, trade, cancel, inspect history and complete replay without touching real funds. Stop writes on reconciliation failure. Roll back application versions only against compatible schemas and rehearse recovery before launch.
