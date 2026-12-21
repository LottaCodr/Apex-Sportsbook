# Apex Sportsbook — feature gap and implementation review

**Review date:** 2026-12-21

**Scope:** repository source, API contracts, database models/migrations, web UI, provider adapters and automated tests. This is a codebase audit, not legal advice or a live provider-account verification.

## Executive summary

The repository is a useful demo/MVP scaffold, but it is not ready to operate a real-money sportsbook. It has account/login, an event/market model, bet placement and settlement, a double-entry-style append-only ledger convention, a web UI, sandbox Stripe Checkout, and Sportradar schedule ingestion. The payment adapter is intentionally test-only; no payout path exists. Sportradar currently imports fixture/status/score data only: it does not publish odds or create markets, so provider-imported fixtures cannot be bet on. Authentication, compliance, production operations and end-to-end/mobile workflows still need substantial work.

Do not enable real-money play until jurisdiction/licensing, provider permission, identity/age checks, payment/payout, market rules, security, auditability and operational controls have been designed and independently reviewed for the actual launch market.

## Implemented today (and limits)

| Area | Present | Important limitation |
|---|---|---|
| Accounts | Email/password registration and login; bcrypt; JWT; user/admin roles (`backend/app/api/routes/auth.py`, `backend/app/core/security.py`) | No email verification, password recovery, MFA, refresh/revocation, login throttling, or consent/profile lifecycle. Seeded demo admin credentials are in `backend/app/infrastructure/seed.py`; default JWT secret is unsafe for deployment. |
| Events and markets | Admin can create events and markets; event list/detail endpoints (`backend/app/api/routes/events.py`, `admin.py`) | No search, pagination, market suspend/close lifecycle, event correction workflow, provider odds mapping, or feed freshness policy. |
| Bets | Singles/accumulators, odds snapshots, wallet debit and ledger record; cash-out calculation | Accumulator compatibility/correlation rules and same-event selections are not constrained. No acceptance-time odds change confirmation, stake/payout caps, exposure controls, or demonstrated concurrent idempotency behavior. |
| Settlement | Admin score settlement and payout/refund use cases | Provider completion is not reconciled to bet settlement; manual score entry is a high-risk path. Common void/push/abandonment/retirement rules and corrections are not comprehensively covered. |
| Wallet | Integer minor-unit fields and ledger convention; NGN/kobo UI; daily deposit limit | The database/API still name amounts `_cents`. There is no ledger reconciliation job, immutable DB enforcement, currency-per-account support, withdrawal/payout workflow, or production accounting/reporting. |
| Stripe | NGN Checkout in test mode; webhook signature verification; payment idempotency; direct credit disabled by default (`backend/app/infrastructure/stripe_payments.py`) | **Test mode only.** It does not implement payouts, production dispute/refund/reconciliation handling, or live-money readiness. This code does not establish Stripe approval for sportsbook activity or Nigerian business/settlement eligibility. |
| Sportradar | Schedule poll and manual admin sync for fixture, score, status (`backend/app/infrastructure/sportradar.py`) | No odds/market feed, market normalization, price lifecycle, automatic settlement, feed entitlement validation, rate-limit/backoff strategy, or live provider verification. Imported events intentionally have no selections. |
| Live updates | SSE and in-process broadcast; simulator in demo mode | Subscriber state is process-local; no Redis/pub-sub, bounded queues, reconnect/replay protocol, or cross-instance consistency. JWT is passed in the SSE URL query. |
| Responsible gambling | Daily deposit limit and self-exclusion duration | No cooling-off, loss/wager/time limits, self-exclusion lock semantics, session reminders, account closure, affordability/escalation, or responsible-gambling audit trail. Limits can be changed without a cooling-off policy. |
| Admin | Event creation, odds edit, settlement and basic GGR counters | No least-privilege admin roles, maker-checker approvals, auditable change history, risk/exposure dashboard, reconciliation queue, or operational incident tooling. GGR calculation is simplistic and should be validated against cash-outs, refunds, voids and accounting policy. |
| Web UI | Vanilla-JS desktop/mobile-browser UI; betting slip; wallet and admin views | No native mobile app existed at review start. Accessibility, offline/error recovery, device security and formal design-system coverage are limited. |
| Quality/operations | Domain and API tests; SQLite/Postgres setup; Alembic | Test set is small and mostly happy-path. No load/concurrency/property tests, CI quality/security suite, health/readiness endpoints, metrics/tracing, structured audit logs, backup/restore drill or disaster-recovery plan. Startup still calls `create_all`, which should not replace migrations in production. |

## Priority implementation plan

### P0 — before any real-money pilot

1. **Launch-market legal and provider readiness:** confirm the operating licence, permitted sports products, geolocation rules, age/KYC obligations, local data/privacy obligations, and explicit written approval from payment and data providers for the intended business model. Keep Stripe in test mode until verified; never treat the current code as authorization to accept real wagers.
2. **Identity, account security and access:** remove seeded production credentials; require a high-entropy secret from deployment; add email verification, reset/recovery, MFA for admins, token rotation/revocation, rate limiting, session/device management and account deactivation flows.
3. **Money controls:** implement a real payout/withdrawal provider or keep withdrawals unavailable; preserve provider event IDs for exactly-once crediting; reconcile provider balances against ledger/wallet; define refunds/chargebacks and pending-payment expiry; add immutable audit records and strong concurrency tests.
4. **Market and bet safety:** define a canonical market taxonomy and settlement rules; reject incompatible/correlated accumulator legs; enforce max stake, max payout and exposure limits; suspend betting when prices are stale or feeds fail; require re-acceptance when odds change.
5. **Responsible-gambling controls:** add cooling-off, loss/wager/time limits, durable self-exclusion enforcement across all gambling actions, and clear support/escalation flows. Make protective limits harder to raise than to lower.

### P1 — before public launch

1. **Complete sports-data integration:** implement the licensed Sportradar odds product and map provider event/market/selection IDs to internal entities. Build freshness monitoring, idempotent updates, suspension/settlement handling, provider outage fallback and replay/reconciliation. Validate mappings with provider fixtures and account entitlements.
2. **Reliable realtime:** replace per-process SSE subscriber state with Redis or a managed message bus; add event sequence numbers, reconnect recovery, backpressure, token-safe ticket/cookie authentication and multi-instance tests.
3. **Admin/risk tooling:** maker-checker approval for results/odds/refunds, immutable operator audit log, user support and account tools, liability/exposure, event/market suspension, reconciliation and incident dashboards.
4. **Product completeness:** event search/filter/sort, competition pages, bet history filters, clear settlement explanations, promotions with eligibility/abuse rules, and multilingual NGN formatting.
5. **Mobile release readiness:** native navigation, secure token storage, app links, network retry/error handling, accessibility, push notifications, release signing and iOS/Android device testing.

### P2 — scale and retention

- Redis-backed caching and feed fan-out; queue-based jobs; Postgres migration/connection-pool tuning.
- Observability (metrics, tracing, alerting), rate/cost budgets and provider SLA dashboards.
- Data retention/privacy workflows, export/delete requests where applicable, incident response, backup/restore and DR exercises.
- A/B-safe, audited promotions/loyalty features only after fraud and RG controls exist.

## Mobile app created in this branch

A cross-platform Expo/React Native app is provided under `mobile/`. It targets Android and iOS and reuses the existing FastAPI API. It is a companion client, not a substitute for the launch/security work above. It supports sign-in, browsing available event markets, bet-slip placement, bet history/cash-out, wallet view, Stripe **test** Checkout handoff, and responsible-gambling settings. Provider-imported fixtures without markets display as information-only. Release signing, payout flows and return-to-app payment deep links remain unfinished.

## Verification limits

This review is based on source inspection and the repository's test suite. **Verification in this workspace:** backend `pytest` reports 16 passed (one Starlette/httpx deprecation warning); mobile TypeScript check passed; Expo bundled both iOS and Android targets successfully. `npm audit --omit=dev` found three moderate `minimatch` advisories in the Expo dependency chain and no high-severity findings at the selected threshold; re-audit/update before release. Provider integrations have not been exercised with live Stripe or Sportradar accounts, and this review does not verify current regulatory/provider eligibility. The features recommended above require product, compliance, operations and provider decisions in addition to code.
