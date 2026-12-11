# WATERFLOW AI — Frontend

Next.js (App Router) · TypeScript · Tailwind CSS · Vitest. Talks to the Flask API in `../backend`.

## Setup

```bash
cd frontend
npm install
cp .env.example .env.local        # BACKEND_URL, COOKIE_SECURE
npm run dev                       # http://localhost:3000
npm test                          # unit and component tests
npm run typecheck && npm run lint
npm run build && npm start        # production
```

Start the backend first (`../backend/README.md`) and set its `CORS_ORIGINS` to the frontend origin and
`TRUSTED_PROXY_COUNT=1` (see below).

## How it talks to the API

The browser never sees a token. Sign-in goes to `/bff/auth/login`, which calls the API and stores the access and
refresh tokens in **httpOnly, SameSite=Strict** cookies. Every other call goes to `/bff/<path>`, a server-side proxy
that adds the `Authorization` header and forwards to `BACKEND_URL/api/v1/<path>`.

- Mutating requests must come from the same origin (checked on `Origin`).
- Paths are validated; the proxy cannot be pointed at other API routes than `/api/v1/*`.
- Refresh tokens are single-use and a replay revokes the user's sessions, so simultaneous requests that find an
  expired access cookie share one refresh.
- Set `COOKIE_SECURE=true` behind HTTPS.
- The API sees the Next.js server as the client. Set `TRUSTED_PROXY_COUNT=1` on the API so per-IP lockouts and
  rate limits use the real client address from `X-Forwarded-For`.

## Screens (shown by permission)

Dashboard · AI assistant · Raw materials (ledger, issue, adjust, count) · Suppliers · Purchase orders (approve,
receive) · Finished goods · Production batches (start, complete, quality tests, approve/reject) · Products ·
Equipment · Customers (statement, special prices) · Sales orders · Invoices and payments · Deliveries · Finance ·
Expenses · Security centre (alerts, notes, status, analysis) · Staff · Audit log · My account (two-factor, password).

The sidebar and buttons follow the signed-in user's permissions; the API remains the authority and refuses
anything the role cannot do.

## Conventions

- Money is integer kobo end to end; amounts typed in naira are converted without floating-point error
  (`src/lib/format.ts`). pH, turbidity and chlorine are integers ×100 (`src/lib/quality.ts`).
- Payments, supplier payments and order confirmations send an idempotency key created when the dialog opens.
- Server error messages are shown as returned; validation details map to the fields.

## Not covered yet

- No browser end-to-end test suite (the workspace could not install a headless browser). The pages were checked
  by typecheck, lint, build, component tests, and a script that exercised every API flow through the proxy.
- The OpenAPI document is not used to generate types; response types are written by hand in each screen.
- Light theme only; no printing layouts for invoices or delivery notes.
