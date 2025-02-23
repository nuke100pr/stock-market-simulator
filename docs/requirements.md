# Software requirements specification

> **Original design milestone.** This document records the initial proposal and future targets. The [README](../README.md) describes the shipped implementation, measured results and differences from this plan.

## Scope and actors

Guests can browse labelled synthetic prices and learning material. A registered learner owns one live simulation account and separate replay accounts. A restricted operator imports datasets, manages fictional liquidity and reviews synthetic alerts. No operator can send funds or instructions to a broker. The initial market supports whole shares, INR, immediate settlement, no fees, no leverage and no short sales.

## Functional acceptance criteria

| ID | Capability | Observable pass condition |
| --- | --- | --- |
| F01 | Identity | Register a unique normalised login, sign in, edit display name and sign out. Concurrent duplicate registrations fund exactly one account with 10,000,000 paise. A revoked session fails immediately. |
| F02 | Discovery | Search by symbol or company, open a price chart with timestamps, source and change from previous close, add and remove persistent favourites. Missing prior close displays unavailable. |
| F03 | Trading | Preview side, quantity, estimated value and exposure. Submit market or limit buys and sells. Reject invalid ticks, inactive instruments, stale quotes, insufficient cash or shares. Explain each decision. |
| F04 | Lifecycle | Show pending, partial, filled, rejected and cancelled orders with timestamped fills and remaining quantity. Only the owner can cancel an open remainder. |
| F05 | Accounting | Display available and held cash, holdings, average cost, invested basis, market value, equity, realised and unrealised P&L, return since funding and equity history. Paginate all transfers and executions. |
| F06 | Education | Show anonymised depth, FIFO examples, slippage and partial-fill explanations. Clearly label virtual money and price provenance on every trading screen. |
| F07 | Replay | Select a versioned dataset, pause, step, resume and reset. Same input events and learner commands at the same steps produce identical fills. Live balances never change. |
| F08 | Risk | Show largest holding as a share of equity, gross exposure and proposed trade value. Flag fictional KYC state, rapid turnover and repeated cancellations with rule version and reason. Never request identity documents or claim legal verification. |
| F09 | Data rights | Start with generated sessions. Require recorded permission for storage, replay and redistribution before enabling external data. Show delayed time and provider when applicable. |

## Execution policy

Limit orders rest until cancelled. Market orders are immediate-or-cancel with a displayed protection price fixed at acceptance (initial proposal ±2% from fresh mark, rounded inward to tick). Reserve the entire buy at its cap or the entire sell quantity. Reject underfunded orders before matching. Cancel unfilled market quantity even when zero shares trade. Preserve all fills on a cancelled order. Cancel the incoming remainder at a self-cross. Never skip a better eligible price. Stage 1 offers market orders only against finite synthetic quotes.

## Quality gates

- Reject cross-account reads and writes. Rotate opaque sessions on login, enforce expiry, CSRF protection and login throttling. Keep secrets, cookies and passwords out of logs.
- A forced crash before commit leaves no financial effects. After commit a retry returns the same order. Reconcile every account and journal after restart.
- Validate positive bounded integer quantities and paise, check products before narrowing, and use UTC storage with IST display. Freeze trading on feed gaps until resynchronised.
- Test keyboard navigation, readable labels, non-colour status cues and layouts from 360 px to desktop. Show stale, empty, loading and failure states.
- Measure latency distributions, throughput, memory and queue depth under disclosed workloads. Set service targets after the baseline. Bound queues and reject overload before accepting an order.
- Public launch requires HTTPS, tested restore, monitoring, privacy and retention notices, dependency review and passing end-to-end tests. No financial advice or real trading.
