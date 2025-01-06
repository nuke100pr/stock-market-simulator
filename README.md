# Stock Market Simulator

Practice trading Indian equities with **₹1,00,000 of virtual cash**. Follow a synthetic market, inspect the queue ahead of an order and replay a session to see how changing a limit price affects execution.

**Status · Design milestone** — This repository contains the specification and engineering plan. There is no runnable exchange or public service yet. All examples use fictional instruments. No broker connection, deposits, withdrawals or real orders are planned.

## Start here

| Question | Guide |
| --- | --- |
| What must a learner be able to do? | [Requirements and acceptance tests](docs/requirements.md) |
| What happens between clicking Buy and receiving a fill? | [Architecture and execution sequence](docs/architecture.md) |
| Where do C, C++, Linux and Oracle fit? | [Technology and skills](docs/stack.md) |
| How do we prevent double spending? | [Database, ER diagram and accounting](docs/database.md) |
| Where will the code live? | [Repository layout](docs/layout.md) |
| What ships first? | [Implementation roadmap](docs/roadmap.md) |

## Follow a trade

A learner bids ₹100 for 10 shares of fictional NILA. The best offer is four shares at ₹98. The engine fills four at the resting price and queues six at ₹100.

| State | Spendable cash | Reserved cash | Shares | Cost basis |
| --- | ---: | ---: | ---: | ---: |
| Funded | ₹1,00,000 | ₹0 | 0 | ₹0 |
| Accepted | ₹99,000 | ₹1,000 | 0 | ₹0 |
| Partial fill | ₹99,008 | ₹600 | 4 | ₹392 |
| Remainder cancelled | ₹99,608 | ₹0 | 4 | ₹392 |

The ₹8 price improvement becomes spendable immediately. Cancellation releases only the ₹600 still held. At a mark of ₹101 the position is worth ₹404 and unrealised gain is ₹12.

## Development approach

Deliver a working vertical slice first. Replace the initial quote executor with a shared order book, then add replay, profiling and deployment. Each release must include runnable setup, tests and evidence for any performance claims. See the roadmap for release gates.
