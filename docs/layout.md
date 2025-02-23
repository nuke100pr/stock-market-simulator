# Repository layout

> **Original design milestone.** This document records the initial proposal and future targets. The [README](../README.md) describes the shipped implementation, measured results and differences from this plan.

The README and six design guides are present at the design milestone. The remaining paths are the intended ownership boundaries. Add each directory with its first working implementation.

```text
stock-market-simulator/
├── README.md
├── CMakeLists.txt
├── CMakePresets.json
├── compose.yaml
├── .env.example
├── .github/workflows/ci.yml
├── docs/
│   ├── requirements.md
│   ├── architecture.md
│   ├── stack.md
│   ├── database.md
│   ├── layout.md
│   ├── roadmap.md
│   ├── openapi.yaml
│   ├── operations.md
│   └── interview.md
├── web/                 HTML, CSS, JS and accessible charts
├── services/
│   ├── api/             REST handlers, sessions and OCI adapters
│   ├── feed/            C socket loop and frame decoder
│   └── import/          dataset validation and loading
├── libs/
│   ├── protocol/        shared wire constants and test vectors
│   ├── engine/          C++ books, commands and fill plans
│   ├── portfolio/       valuation and risk
│   └── replay/          virtual clock and event scheduler
├── db/
│   ├── migrations/      ordered Oracle DDL
│   ├── packages/        PL/SQL specifications and bodies
│   └── seed/            fictional users and quotes
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── e2e/
│   └── fixtures/
├── benchmarks/          trace generator, runner and measured reports
├── scripts/             bootstrap, reconciliation and restore checks
└── deploy/              reverse proxy and deployment configuration
```

Keep public library headers under include/ and implementation under src/. The engine consumes domain values and returns plans. It cannot issue SQL or HTTP calls. The API adapter translates plans to package calls. Never commit real credentials, Oracle client binaries, database volumes or restricted datasets.
