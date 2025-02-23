# Oracle logical design

> **Original design milestone.** This document records the initial proposal and future targets. The [README](../README.md) describes the shipped implementation, measured results and differences from this plan.

The schema below defines keys and invariants for the versioned migrations. Use generated NUMBER(19,0) identifiers, NUMBER(19,0) monetary amounts bounded to signed 64-bit range, positive integer quantities, VARCHAR2 codes with checks and TIMESTAMP WITH TIME ZONE. Compute intermediate products in wider arithmetic. All references below are foreign keys unless identified as external labels.

```mermaid
erDiagram
  USERS ||--o{ AUTH_SESSIONS : owns
  USERS ||--o{ ACCOUNTS : controls
  SIMULATIONS ||--o{ ACCOUNTS : scopes
  DATASETS ||--o{ MARKET_PRICES : contains
  DATASETS ||--o{ SIMULATIONS : drives
  INSTRUMENTS ||--o{ MARKET_PRICES : quotes
  SIMULATIONS ||--o{ BOOKS : contains
  INSTRUMENTS ||--o{ BOOKS : identifies
  BOOKS ||--o{ ORDERS : sequences
  ACCOUNTS ||--o{ ORDERS : places
  ORDERS ||--o{ TRADES : buys
  ORDERS ||--o{ TRADES : sells
  ACCOUNTS ||--o{ POSITIONS : holds
  INSTRUMENTS ||--o{ POSITIONS : identifies
  ACCOUNTS ||--o{ LEDGER_ENTRIES : owns
  JOURNALS ||--|{ LEDGER_ENTRIES : balances
  USERS ||--o{ WATCHLISTS : saves
  INSTRUMENTS ||--o{ WATCHLISTS : appears
  ACCOUNTS ||--o{ COMPLIANCE_FLAGS : triggers
```

## Relations

| Relation | Key and attributes |
| --- | --- |
| users | user_id, unique login_norm, password_hash, display_name, role, created_at |
| auth_sessions | token_digest PK, user_id, csrf_digest, expires_at, revoked_at |
| datasets | dataset_id, unique checksum, source, rights_record, data_kind, model_version |
| simulations | simulation_id, dataset_id, mode, seed, event_cursor, owner_user_id nullable for shared live market |
| accounts | account_id, unique (simulation_id, user_id), kind, available_paise, held_paise, version |
| instruments | instrument_id, unique symbol, company_name, tick_paise, active |
| books | PK (simulation_id, instrument_id), last_sequence, version |
| market_prices | PK (dataset_id, instrument_id, event_no), observed_at, price_paise, volume |
| orders | order_id, account_id, book key, request_key, payload_hash, arrival_seq, side, kind, protection_or_limit_paise, quantity, filled_qty, cancelled_qty, status, reason, submitted_at |
| order_events | PK (order_id, event_seq), action, quantity, occurred_at, request_id |
| trades | trade_id, buy_order_id, sell_order_id, maker_order_id, execution_no, quantity, price_paise, executed_at |
| positions | PK (account_id, instrument_id), quantity, held_qty, cost_paise, realised_paise |
| journals | journal_id, unique event_key, kind, trade_id nullable, order_id nullable, posted_at |
| ledger_entries | PK (journal_id, line_no), account_id, bucket, signed_paise |
| watchlists | PK (user_id, instrument_id), added_at |
| equity_samples | PK (account_id, sample_no), observed_at, equity_paise, mark_event |
| kyc_cases | case_id, user_id, fictional_scenario, review_state, reviewed_at |
| compliance_flags | flag_id, account_id, optional order_id, rule_code, rule_version, evidence, review_state, created_at |
| replay_commands | PK (simulation_id, command_no), event_cursor, payload, accepted_at |

Use unique keys on (account_id, request_key), (book key, arrival_seq) and (buy_order_id, sell_order_id, execution_no). Enforce account and book simulation agreement by composite foreign key. Validate opposite sides, common book and maker membership inside settlement. Index foreign keys, account history by time and ID, book recovery by status, price and sequence, and market history by instrument, dataset and time. Keep journals immutable. Treat positions and balances as transactionally maintained projections.

## PL/SQL package contract

The API owns commit and rollback. Give the runtime role package execution and scoped reads only. Do not commit inside procedures or use autonomous financial triggers.

1. **open_account** creates the learner and posts a unique funding journal from a simulation treasury. Only the treasury may have a negative funding balance. Synthetic makers have separate prefunded cash and inventory.
2. **reserve_order** locks rows, checks account status and available resources, inserts the order and moves buy cap × quantity from available to held. A sell increases held quantity within total shares. Record each transition in order_events.
3. **settle_fill** verifies remaining quantities and unique execution identity. For q shares at p with buyer cap c, post buyer held −cq, seller available +pq and buyer available +(c−p)q. Omit zero lines. Decrease seller quantity and held quantity by q. Increase buyer quantity and basis by q and pq respectively. Update both orders and append the trade.
4. **cancel_remainder** moves cap × open quantity back to available or releases held shares. Record cancelled quantity once. A filled order cannot be cancelled.
5. **post_journal** rejects nonzero sums, mixed simulations and invalid buckets. **reconcile_account** compares bucket totals with cached balances and outstanding holds with open quantities. Use a trigger to reject updates and deletes on posted entries. Corrections require reversing journals.
6. **evaluate_flags** records educational review signals such as five cancellations within one virtual minute. Store the threshold and observation with the rule version. Use fictional scenarios only.

## Invariants and reporting

Open quantity equals original less filled and cancelled quantities for accepted orders. Rejected orders have no open quantity or holds. Available and held learner cash stay nonnegative. Held shares lie between zero and total shares. Preserve realised P&L on flat positions.

Allocate sale basis by rounding half up the fraction of remaining basis sold. A final sale consumes all residual basis. Realised gain equals proceeds less allocated basis. Unrealised gain equals marked value less remaining basis. Equity includes both cash buckets plus marked holdings. Exposure divides total marked holdings by equity. Concentration uses the largest position over equity. Report unavailable for missing marks or nonpositive denominators. Round only display ratios and allocated sale basis.
