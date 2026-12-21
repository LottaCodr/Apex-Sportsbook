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
| **Wallet** | Append-only ledger, Stripe test-mode deposits, transaction history |
| **Bet placement** | Idempotency key support for safe request retries |
| **Cash out** | Margin-based cash-out offers on open bets |
| **Settlement** | Admin settles events → automatic payout/refund of all affected bets |
| **Live data** | Sportradar schedule/status/score sync; random simulator when no feed is configured |
| **Admin console** | Create events, edit odds, settle events, GGR / liability stats |
| **Mobile app** | Cross-platform Expo app for iOS and Android in `mobile/` |
| **Responsible gambling** | Daily deposit limits, self-exclusion |

> This is a demonstration application. Stripe is restricted to test mode;
> withdrawals, KYC/AML, licensing checks, Sportradar odds/markets, and production
> gambling compliance are not implemented. Do not use for real-money betting.

## Architecture

```
sportsbook/
├── backend/
│   ├── app/
│   │   ├── main.py                  # wiring: lifespan, router, static frontend
│   │   ├── core/                    # config, security (JWT/bcrypt), exceptions, deps
│   │   ├── domain/                  # PURE business rules (no framework imports)
│   │   │   ├── entities.py          # dataclasses: User, Bet, BetLeg, Wallet…
│   │   │   ├── enums.py
│   │   │   ├── services.py          # settlement, payout maths, cash-out pricing
│   │   │   └── ports.py             # repository interfaces (hexagonal ports)
│   │   ├── application/
│   │   │   └── use_cases.py         # one transaction per operation
│   │   ├── infrastructure/
│   │   │   ├── database.py          # engine/session (SQLite ⇄ Postgres via env)
│   │   │   ├── models.py            # SQLAlchemy ORM (storage detail only)
│   │   │   ├── repositories.py      # ORM ⇄ entity adapters
│   │   │   ├── seed.py              # demo users + fixtures
│   │   │   ├── live_sim.py          # demo odds engine + SSE pub/sub hub
│   │   │   ├── stripe_payments.py   # test Checkout + signed webhook processing
│   │   │   └── sportradar.py        # daily fixture/status/score ingestion
│   │   └── api/
│   │       ├── schemas.py           # Pydantic contracts + mappers
│   │       └── routes/              # thin HTTP adapters
│   ├── static/                      # SPA (vanilla JS, no build step)
│   ├── alembic/                     # database migrations
│   └── tests/                       # domain unit tests + API integration tests
└── docker-compose.yml               # api + postgres
```

**Dependency rule:** `api → application → domain`. The domain layer knows
nothing about FastAPI, SQLAlchemy, or HTTP, so settlement/payout rules are
unit-testable in milliseconds with no database.

## Money safety

1. **Append-only ledger.** Every kobo that moves is an immutable
   `ledger_entries` row. `wallets.balance_cents` is a materialised cache of
   the ledger sum — the legacy `_cents` API/database field names represent
   NGN minor units (kobo) in this deployment.
2. **One transaction per money operation.** Bet placement locks the wallet
   row (`SELECT … FOR UPDATE` on Postgres), checks funds, debits, writes the
   ledger entry, and persists the bet with odds snapshots atomically.
3. **Odds snapshots.** A bet's payout is fixed by the odds at placement
   time. Later odds moves can never change what a bet pays.
4. **Integer minor units.** No floats touch money; payout maths uses
   `Decimal` with half-up rounding. NGN has two decimal places (kobo).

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

### Stripe test deposits

Copy `.env.example` to `.env`, configure `STRIPE_SECRET_KEY` with a Stripe
**test** secret (`sk_test_…`), `STRIPE_WEBHOOK_SECRET`, and `APP_BASE_URL`. The
webhook is `POST /api/payments/stripe/webhook`; use Stripe CLI's `stripe listen`
forwarding to that URL during local testing. The wallet is credited only after
a correctly signed `checkout.session.completed` webhook confirms a paid NGN
checkout. `STRIPE_MODE` is deliberately locked to `test` in this implementation;
real-money mode is not supported. Direct simulated wallet credits and simulated
withdrawals are disabled by default outside tests.

### Sportradar fixture / score sync

Set `SPORTRADAR_API_KEY` and configure `SPORTRADAR_API_BASE_URL` to the schedule
API product and access level enabled for your Sportradar account. The default
base is the soccer trial v4 endpoint. When configured, the app polls today's
schedule every 60 seconds and administrators can also trigger a manual sync via
`POST /api/admin/sports-data/sportradar/sync?schedule_date=YYYY-MM-DD`.
Fixture identity, teams, league, start time, status, and scores are synchronized.
It does **not** import odds or create markets: those require an entitled odds
product and a verified mapping, and no prices are fabricated. Until such a
mapping is implemented, provider-imported events have no bet selections.

### Docker (Postgres)

```bash
docker compose up --build
```

### Database migrations

```bash
cd backend
alembic upgrade head
```

### Tests

```bash
cd backend && python -m pytest tests/ -q
```

### Mobile app (iOS and Android)

The React Native / Expo client is in `mobile/`. It includes secure token storage,
sports and bet-slip screens, bet history, NGN wallet view, Stripe **test-mode**
checkout handoff, and account/responsible-gambling settings.

```bash
cd mobile
npm install
cp .env.example .env
# Edit EXPO_PUBLIC_API_URL to an address the simulator/device can reach.
npm start
```

Then open the project in an iOS Simulator or Android Emulator with Expo Go, or
use a development build. For a physical device, use your computer's LAN IP and
serve the backend on `0.0.0.0:8000`; do not use `localhost` from a phone. See
[`mobile/README.md`](mobile/README.md) for details. Production builds must use
HTTPS and a properly configured API origin.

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
| POST | `/api/bets` | ✓ | Place single / accumulator (`Idempotency-Key` supported) |
| GET | `/api/bets` | ✓ | My bets (with cash-out values) |
| POST | `/api/bets/{id}/cashout` | ✓ | Cash out an open bet |
| GET | `/api/wallet` | ✓ | Balance |
| POST | `/api/wallet/deposit/checkout` | ✓ | Start Stripe test-mode Checkout |
| POST | `/api/payments/stripe/webhook` | Stripe signature | Confirm test deposit |
| POST | `/api/admin/sports-data/sportradar/sync` | admin | Import Sportradar daily schedule |
| POST | `/api/wallet/withdraw` | ✓ | Demo only; disabled by default |
| GET | `/api/wallet/transactions` | ✓ | Ledger history |
| POST | `/api/admin/events` | admin | Create event + markets |
| PATCH | `/api/admin/selections/{id}/odds` | admin | Update odds (broadcast live) |
| POST | `/api/admin/events/{id}/settle` | admin | Settle event → pay out bets |
| GET | `/api/admin/stats` | admin | GGR, liability, handle |
| GET | `/api/live/stream?token=` | ✓ | SSE: live odds/scores |

Interactive docs: `http://localhost:8000/docs`

## Remaining production work

- Verify Stripe explicitly permits the licensed Nigerian sportsbook account and
  NGN flow before considering any live processing; this code has no live mode.
- Add a payout provider/approved payout path for withdrawals.
- Integrate the Sportradar odds product and map provider markets to settlement
  rules before accepting bets on provider-imported fixtures.
- Add KYC/AML, age and location checks, licensing controls, rate limiting,
  operational audit logs, and production-grade observability.
- Replace in-process SSE pub/sub with Redis for multi-instance deployments.
