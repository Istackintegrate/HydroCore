# WATERFLOW AI — Backend

Production, inventory, sales, finance and security-intelligence API for a sachet water factory.
Python 3.13 · Flask · Pydantic · PostgreSQL (psycopg 3, Neon-ready) · PyJWT · pytest.

## Setup

```bash
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt          # add gunicorn for production: pip install gunicorn
cp .env.example .env                          # then fill in every value
python -m app.cli gen-key                     # paste into MFA_ENCRYPTION_KEY
set -a && . ./.env && set +a
python -m app.cli migrate
python -m app.cli create-admin --email you@company.ng --name "Your Name"   # password is prompted
```

## Run

```bash
flask --app wsgi run --port 8000              # development
gunicorn -w 1 -b 0.0.0.0:8000 wsgi:app        # production (one worker: see "Known limitations")
```

The first admin must turn on two-factor authentication (`POST /api/v1/auth/mfa/enroll`, then `/mfa/confirm`)
and sign in again with a code before creating staff or managing security.
`REQUIRE_MFA_FOR_PRIVILEGED=true` is the default.

## Test

```bash
python -m pytest            # 135 tests: unit and integration, each on a fresh database
python -m mypy app --strict --ignore-missing-imports
```

## Migrate

Schema changes are numbered SQL files in `app/migrations/` (`0003_description.sql`). `python -m app.cli migrate`
applies each one once, records it in `schema_migrations`, then syncs the role catalogue from
`app/core/permissions.py`. Never edit the production schema by hand.

## Scheduled jobs

Run `python -m app.cli run-jobs` hourly from cron. It sends reminders for overdue invoices, service that is due,
and raw material lots expiring within 30 days. Each reminder is sent once a day (expiry: once a week). A failing
job is logged, raised as a security event and reported to security staff, and the other jobs still run.

## Environment variables

| Variable | Purpose |
|---|---|
| `APP_ENV` | `development`, `test` or `production` (enables HSTS and stricter checks) |
| `DATABASE_URL` | PostgreSQL connection string (Neon: use the pooled URL) |
| `JWT_SECRET` | ≥ 32 random characters |
| `JWT_ISSUER`, `ACCESS_TOKEN_MINUTES` (15), `REFRESH_TOKEN_DAYS` (7) | Token settings |
| `MFA_ENCRYPTION_KEY` | Fernet key that encrypts authenticator secrets at rest |
| `REQUIRE_MFA_FOR_PRIVILEGED` | Staff and security administration need an MFA session (default `true`) |
| `CORS_ORIGINS` | Comma-separated exact origins of the frontend; `*` is refused |
| `TRUSTED_PROXY_COUNT` | Reverse proxies in front of the API that set `X-Forwarded-For` (default 0; the Next.js frontend counts as 1) |
| `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD` | Optional, set both. On startup, creates the first admin **only if no users exist**. Remove both after the first sign-in. Password: 12+ characters with letters and digits |
| `BOOTSTRAP_RESET_PASSWORD` | Recovery only. Set to `true` together with the two above to give that admin a new password (also unlocks the account and ends its sessions). Remove all three after signing in |
| `PASSWORD_SCRYPT_N` | scrypt cost, power of two, ≥ 32768 in production |
| `LOGIN_MAX_FAILURES` (5), `LOGIN_WINDOW_MINUTES` (15), `LOCKOUT_MINUTES` (15), `LOGIN_RATE_LIMIT_PER_MINUTE` (10) | Sign-in protection |
| `LARGE_ADJUSTMENT_VALUE_KOBO` | Stock adjustments and off-hours payments at or above this raise an alert |
| `BUSINESS_HOURS_START`, `BUSINESS_HOURS_END`, `BUSINESS_UTC_OFFSET_HOURS` | Local business day and hours (Lagos = 1) |
| `ANTHROPIC_API_KEY` | Optional. Enables AI answers and AI alert summaries; without it the built-in rules answer |
| `ASSISTANT_MODEL`, `ASSISTANT_TIMEOUT_SECONDS` | AI model and timeout |

The app validates all of these at startup and exits with a clear message if one is missing or invalid.

## API reference

`GET /api/v1/openapi.json` serves an OpenAPI 3.1 document generated from the route declarations; a copy is in
`openapi.json`. Each operation lists its required permission (`x-required-permission`). Conventions:

- Money is integer **kobo** (₦1 = 100). Quantities are integers in each item's unit. Times are UTC ISO-8601;
  business dates (production, expense, due date) are local dates.
- Errors: `{"error": {"code", "message", "details?"}}` with 400/401/403/404/409/422/423/429.
- Lists: `?page=&page_size=` (max 100) → `{items, page, page_size, total}`.
- Payments take an `idempotency_key`: retrying the same request never records the money twice.

## How it is built

```
app/
  api/           thin handlers: validate, call a service, return a response schema
  services/      business rules (no Flask objects; testable directly)
  repositories/  SQL only, always parameterized
  schemas/       Pydantic request schemas (unknown fields rejected) and response schemas
  core/          config, errors, logging, db, security, permissions, routing, rate limiting
  migrations/    numbered SQL
tests/unit, tests/integration
```

- **Default deny.** Every route declares a permission. Only login, refresh, `/health` and the OpenAPI
  document are public.
- **Stock is a ledger.** Raw materials and finished goods change only through movements (receipt,
  consumption, issue, sale, return, adjustment, damage). Balances are sums, never overwritten.
- **Quality gate.** Completing a batch consumes materials. Bags reach sellable stock only when a quality
  officer approves a batch whose latest test passed. Pass or fail is computed on the server.
- **Segregation of duties.** A purchase order can't be approved by its creator, and a batch can't be
  approved by whoever ran it.
- **Transactions.** Confirming a sale checks stock and credit, removes stock, raises the invoice and records
  any upfront payment in one transaction, so a failure changes nothing.

## Security intelligence

Every sign-in, permission denial, token problem, role change, stock adjustment and payment is a
`security_event`. A deterministic rule engine evaluates each event as it is stored, with no external
service involved:

| Rule | Trigger | Automatic response |
|---|---|---|
| BRUTE_FORCE | ≥ 5 failed sign-ins on an account in 15 min | Timed account lock |
| IP_SPRAY | One address failing on ≥ 5 accounts | Timed IP block |
| FAIL_THEN_SUCCESS | Sign-in after ≥ 3 failures | Alert only |
| REFRESH_TOKEN_REUSE | A used refresh token is replayed | All the user's sessions revoked |
| AUTHZ_DENIED_BURST | ≥ 5 permission denials in 10 min | Alert only |
| PRIVILEGE_CHANGE / ESCALATION | Any role change; to admin/manager is high | Alert only |
| LARGE_STOCK_ADJUSTMENT | Adjustment value ≥ threshold | Alert only |
| ANOMALOUS_STOCK_ADJUSTMENT | z-score ≥ 3 against the item's history | Alert only |
| OFF_HOURS_LARGE_PAYMENT | Large payment outside business hours | Alert only |
| RATE_LIMIT_ABUSE | ≥ 3 rate-limit hits from one address in 10 min | Alert only |

Risk scores (0–100 → informational/low/medium/high/critical) add frequency, resource sensitivity, off-hours,
authorization and privileged-account factors to a base score per rule. Repeat events join the open alert
rather than creating new ones. High and critical alerts notify everyone with `security:read`. Automated
responses are temporary and reversible, and each one is logged in `security_actions`. The engine never
deletes records, permanently disables accounts or changes financial data. Investigators work alerts through
`open → investigating → resolved/dismissed` with notes and a timeline. `POST /security/alerts/{id}/analysis`
returns the rule engine's findings and, when an API key is set, an AI summary. The AI receives only the rule,
scores, event types and timestamps.

## AI business assistant

`POST /api/v1/assistant/ask` answers questions such as "How many bags did we produce today?", "Which
customers owe us?" and "What should we reorder?". Each answer comes from read-only tools over the real
tables, and each tool requires the same permission as the matching screen, so the assistant can't reveal
what the user can't already see. With `ANTHROPIC_API_KEY` set, Claude picks the tools and writes the
answer; it is offered only the tools the user may use, and a call to any other tool is refused. Without
a key, or when the AI service fails, a built-in router answers from the same tools. Responses return the
tool data in `sources`, so every figure can be checked.

## Known limitations and pending configuration

- **Frontend.** Lives in `../frontend` and reaches this API through its own server-side proxy. Set `TRUSTED_PROXY_COUNT=1` and `CORS_ORIGINS` to match.
- **Rate limiter.** The login/abuse limiter is in memory per instance. Account lockout is stored in the database
  and holds across instances; for strict global limits move the limiter to Redis.
- **Hosting.** Deploys to Vercel as a Python function (`api/index.py`, `vercel.json`) with Neon PostgreSQL.
  Set `DATABASE_URL` (Neon pooled URL), `JWT_SECRET`, `MFA_ENCRYPTION_KEY`, `CORS_ORIGINS`, `TRUSTED_PROXY_COUNT=1`,
  `APP_ENV=production`. Migrations run on cold start. Hourly jobs (`python -m app.cli run-jobs`) need a scheduler.
- **Tests.** Run against a real PostgreSQL (`TEST_DATABASE_URL`, default `postgresql://postgres@127.0.0.1:55432/postgres`);
  each test gets its own schema.
- **Backups.** Use Neon point-in-time restore / branching. Backup failures are not monitored yet.
- **Email alerts.** Notifications are in-app only; SMTP delivery is not wired yet.
- **Refunds.** Returns credit only the unpaid part of an invoice. Cash refunds are recorded outside the system.
- **Quality limits.** pH 6.5–8.5, TDS ≤ 500 mg/L, turbidity ≤ 5 NTU, no coliform. The quality officer must
  confirm these against the factory's NAFDAC certification (`app/services/quality_rules.py`).
- **Password hashing** uses scrypt (memory-hard; from the standard library) because bcrypt/argon2 packages
  could not be installed. Hashes are self-describing, so a later switch to argon2 can rehash at sign-in.

## Companies (multi-tenant)

Each company that registers gets its own PostgreSQL schema (`<PLATFORM_SCHEMA>_c_<id>`), so one company can never read another's rows. The original data is the owner's home company. `PLATFORM_SCHEMA` holds the company list and an email directory used to route sign-in.

- `POST /api/v1/companies/apply` (public, 5 per hour per IP) records an application with the details the owner needs to verify the company (CAC number, address, phone, what it does, who is applying). Nothing is created yet. The applicant's password is stored hashed, never in plain text.
- `GET /api/v1/platform/applications`, `POST /api/v1/platform/applications/<id>/approve|reject` let the owner decide. Approving creates the private workspace and its first administrator; rejecting needs a reason. Until approval, signing in shows that the application is under review.
- `GET /api/v1/platform/summary`, `GET /api/v1/platform/companies`, `POST /api/v1/platform/companies/<id>/suspend|reactivate` need the `platform:manage` permission, which only the home company's administrator holds.
- A suspended company cannot sign in and its live sessions stop working at once.
- `python -m app.cli migrate` migrates the home schema and every company schema.
- `POST /api/v1/platform/demo` (owner only) creates or refreshes a demo company filled with sample stock, suppliers, customers, orders, expenses and equipment, and returns its sign-in once. Creating a company runs the database migrations, so the API function is allowed up to 60 seconds (`vercel.json`).

## Wallets

Every company has a wallet kept on the platform (tables `wallets`, `wallet_entries`, `wallet_requests` in the platform schema). All amounts are integer kobo and a balance can never go below zero.

Company endpoints (`wallet:view` to read, `wallet:manage` to move money; admins have both, managers can only view):

- `GET /api/v1/wallet`: balance, the company's 10-digit wallet code, pending requests.
- `GET /api/v1/wallet/entries`: the ledger, newest first, filter by `kind`.
- `GET /api/v1/wallet/lookup?code=`: the company name that owns a code, so a sender can check before paying.
- `POST /api/v1/wallet/transfer`: send money to another company at once. Needs an `idempotency_key`; repeating a request with the same key moves the money only once.
- `GET` and `POST /api/v1/wallet/requests`, `POST /api/v1/wallet/requests/<id>/cancel`: ask to add money or withdraw money.

Platform owner endpoints (`platform:manage`, home company only): `POST /api/v1/platform/companies/<id>/wallet/credit` and `/debit` (a reason of at least 5 characters is required and kept), `GET /api/v1/platform/companies/<id>/wallet/entries`, `GET /api/v1/platform/wallet-requests`, and `POST /api/v1/platform/wallet-requests/<id>/approve` or `/reject`.

There is no payment gateway. A deposit or withdrawal is a request: the owner approves it only after the cash has really moved outside the app, and approving updates the wallet and the ledger together. Every money action is written to the audit log and the security events.

## Staff pay

Each company keeps its own staff list (`employees`, `payroll_runs`, `payslips`, created by migration `0004_payroll.sql`). Permissions: `payroll:view` and `payroll:manage` (admin and accountant).

- `GET` and `POST /api/v1/payroll/employees`, `PATCH /api/v1/payroll/employees/<id>`: salary and 10-digit bank account for each person; set `is_active` to false to stop paying someone.
- `GET /api/v1/payroll/preview?period=YYYY-MM`: staff count, total, wallet balance, whether the month is already paid.
- `POST /api/v1/payroll/runs` with `{"period": "YYYY-MM"}`: one transaction that debits the company wallet for the total and stores a payslip per person. A month can be paid once; if the wallet is short nothing is paid.
- `GET /api/v1/payroll/runs` and `/runs/<id>`: past runs and their payslips (bank details), used for the payout list download.

No payment provider is connected yet, so the run records the payment and produces a payout list; the company sends the transfers from its bank. Connecting Paystack or Flutterwave bulk transfers would make the last step automatic.

## Settings

`PATCH /api/v1/auth/profile` (anyone signed in) changes your own name and department. `GET /api/v1/company` returns your company's profile; `PATCH /api/v1/company` (`settings:manage`, admins only) edits its name, phone, address, city, state, website and a short description.

## Subscriptions

Every new company gets a free trial (30 days by default). After that it pays per company, not per user, for a plan:
Starter, Business or Pro. Prices, staff limits, the trial length, the grace period and the bank account companies pay
into are all edited by the platform owner on the Subscriptions page; nothing is hard-coded. The default prices are
Starter ₦10,000, Business ₦25,000 and Pro ₦50,000 a month, with a yearly price of ten months.

How a payment works: the company chooses a plan and sends a bank transfer, then enters the transfer reference
(`POST /api/v1/subscription/payments`). The amount comes from the plan on the server, never from the client. The platform
owner confirms the money arrived (`/admin/payments/<id>/approve`), and the paid-until date moves forward from whatever
the company already has, so paying during a trial loses no days.

Access rules: trial or paid, then a grace period (default 7 days, everything works with a warning), then the company is
read-only: every create, update or delete returns `403 SUBSCRIPTION_EXPIRED`, while reading, signing in, notifications
and the Subscription page stay open so the company can always pay. The platform owner's workspace and demo companies
are never charged or locked. A paid plan's staff limit is enforced when adding staff (`PLAN_USER_LIMIT`); trials have no
limit. Companies that existed before this feature were given a fresh trial from the day it was added.

Permissions: `subscription:manage` (company administrator) to pay; `platform:manage` for everything under `/admin`.
The owner can also restrict a company by hand (`POST /admin/companies/<id>/restrict`), which makes it read-only exactly like an
expired plan until the limit is lifted. The owner's workspace never holds `subscription:manage`, so it has no Subscription
page; the platform summary counts subscribed, trial, payment-due and restricted companies.
Not built yet: a card or online payment gateway (payments are confirmed by hand), and reminder notifications before a
plan ends (the banner in the app covers the last 7 days).
