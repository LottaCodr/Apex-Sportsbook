# Apex Sportsbook — Sports Betting Platform

A complete sports-betting platform: Python API + web frontend, built with a
layered (hexagonal / clean) architecture. Demo only — no real money, no real
gambling. Includes responsible-gambling controls (deposit limits,
self-exclusion).

## Features

| Area | What's included |
|---|---|
| **Accounts** | Register / login (JWT + bcrypt), roles (user / admin), ₦100 welcome bonus |
| **Sportsbook** | Events by sport, markets (Match Winner, Over/Under, BTTS), live odds board |
| **Betting** | Singles & accumulators, odds locked at placement, bet slip UI |
| **Wallet** | Append-only ledger, deposits, withdrawals, full transaction history |
| **Cash out** | Margin-based cash-out offers on open bets |
| **Settlement** | Admin settles events → automatic payout/refund of all affected bets |
| **Live simulation** | Background engine moves live odds & scores, pushed to clients via SSE |
| **Admin console** | Create events, edit odds, settle events, GGR / liability stats |
| **Responsible gambling** | Daily deposit limits, self-exclusion |

## Architecture

```
sportsbook/
├── backend/
│   ├── app/
│   │   ├── main.py                  # wiring: lifespan, router, static frontend
│   │   ├── core/                    # config, security (JWT/bcrypt), exceptions, deps
│   │   ├── domain/                  # PURE business rules (no framework imports)
│   │   │   ├── entities.py          #   dataclasses: User, Bet, BetLeg, Wallet…
│   │   │   ├── enums.py
│   │   │   ├── services.py          #   settlement, payout maths, cash-out pricing
│   │   │   └── ports.py             #   repository interfaces (hexagonal ports)
│   │   ├── application/
│   │   │   └── use_cases.py         #   one transaction per operation
│   │   ├── infrastructure/
│   │   │   ├── database.py          #   engine/session (SQLite ⇄ Postgres via env)
│   │   │   ├── models.py            #   SQLAlchemy ORM (storage detail only)
│   │   │   ├── repositories.py      #   ORM ⇄ entity adapters
│   │   │   ├── seed.py              #   demo users + fixtures
│   │   │   └── live_sim.py          #   odds engine + SSE pub/sub hub
│   │   └── api/
│   │       ├── schemas.py           #   Pydantic contracts + mappers
│   │       └── routes/              #   thin HTTP adapters
│   ├── static/                      # SPA (vanilla JS, zero build step)
│   ├── alembic/                     # production migrations
│   └── tests/                       # domain unit tests + API integration tests
└── docker-compose.yml               # api + postgres
```

**Dependency rule:** `api → application → domain`. The domain layer knows
nothing about FastAPI, SQLAlchemy, or HTTP, so settlement/payout rules are
unit-testable in milliseconds with no database.

## Money safety (the important part)

1. **Append-only ledger.** Every kobo that moves is an immutable
   `ledger_entries` row. `wallets.balance_cents` is a materialised cache of
   the ledger sum — the legacy `_cents` API/database field names represent
   NGN minor units (kobo) in this deployment. Any balance can be reconstructed
   and audited at any point in time.
2. **One transaction per money operation.** Bet placement locks the wallet
   row (`SELECT … FOR UPDATE` on Postgres), checks funds, debits, writes
   the ledger entry, and persists the bet with **odds snapshots** — all
   atomically. A failure anywhere rolls back everything. No double-spend,
   no half-written bets.
3. **Odds snapshots.** A bet's payout is fixed by the odds at placement
   time. Later odds moves can never change what a bet pays.
4. **Integer minor units everywhere.** No floats touch money; payout maths
   uses `Decimal` with half-up rounding. The current deployment currency is
   NGN, with two decimal places (kobo).

## Quickstart

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
# open http://localhost:8000
```

Demo accounts (seeded automatically):

| Role  | Email                  | Password   |
|-------|------------------------|------------|
| Admin | `admin@sportsbook.com` | `Admin123!` |
| User  | `demo@sportsbook.com`  | `Demo123!`  |

### Docker (Postgres)

```bash
docker compose up --build
```

### Production database

```bash
export DATABASE_URL=postgresql+psycopg://user:pass@host:5432/sportsbook
alembic upgrade head   # then remove the create_all() call in app/main.py
```

### Tests

```bash
cd backend && python -m pytest tests/ -q
```

## API overview

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/auth/register` | — | Register (+ welcome bonus) |
| POST | `/api/auth/login` | — | JWT access token |
| GET | `/api/auth/me` | ✓ | Current user |
| POST | `/api/auth/deposit-limit` | ✓ | Set daily deposit limit |
| POST | `/api/auth/self-exclude` | ✓ | Self-exclude N days |
| GET | `/api/events?sport=&status=` | — | Event list with markets/odds |
| GET | `/api/events/{id}` | — | Single event |
| POST | `/api/bets` | ✓ | Place single / accumulator |
| GET | `/api/bets` | ✓ | My bets (with cash-out values) |
| POST | `/api/bets/{id}/cashout` | ✓ | Cash out an open bet |
| GET | `/api/wallet` | ✓ | Balance |
| POST | `/api/wallet/deposit` | ✓ | Deposit (limit-checked) |
| POST | `/api/wallet/withdraw` | ✓ | Withdraw |
| GET | `/api/wallet/transactions` | ✓ | Ledger history |
| POST | `/api/admin/events` | admin | Create event + markets |
| PATCH | `/api/admin/selections/{id}/odds` | admin | Update odds (broadcast live) |
| POST | `/api/admin/events/{id}/settle` | admin | Settle event → pay out bets |
| GET | `/api/admin/stats` | admin | GGR, liability, handle |
| GET | `/api/live/stream?token=` | ✓ | SSE: live odds/scores |

Interactive docs: `http://localhost:8000/docs`

## Roadmap to production

- Redis pub/sub for the odds feed (multi-instance), Postgres row locks
  already in place for the wallet
- Separate React/TypeScript frontend behind a CDN; cookie sessions instead
  of query-param tokens for SSE
- Payment gateway integration (replace mock deposit/withdraw)
- KYC/AML checks, odds-feed provider integration, audit log export
- Rate limiting, idempotency keys on bet placement, observability
  (OpenTelemetry, structured logs)
