# ScholarAI Frontend Setup

> **Status:** The frontend (`apps/web/`) now includes the accessible shell, authentication/session UI, profile/records/documents/fields/languages forms, notifications, and real-data `/dashboard*` pages in addition to the API client and test/build tooling. See [FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md) for audit status and runtime gaps.

## 1. Prerequisites

| Requirement | Version / note |
|---|---|
| Node.js | 20 LTS or newer (local development verified on Node 24) |
| npm | 10 or newer (uses `package-lock.json`) |
| Git | For branch workflow |

Run the commands below from `apps/web/` unless noted otherwise.

## 2. Environment configuration

The canonical variable list is root `.env.example`. For the frontend, copy it to root `.env` and keep the public API base URL:

| Variable | Example | Notes |
|---|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000` | Public API origin; `lib/api-client.ts` appends `/api/v1`. Embedded in the browser bundle, so never place secrets in `NEXT_PUBLIC_*`. |

- The Next.js dev server reads `.env*` files from `apps/web/`; either set `NEXT_PUBLIC_API_BASE_URL` in the shell (or `apps/web/.env.local`, which is git-ignored) or use the Docker Compose web build arg documented in [WORKER_AND_INFRASTRUCTURE_SETUP.md](WORKER_AND_INFRASTRUCTURE_SETUP.md).
- Other variables in root `.env.example` are read by the backend/workers, not exposed to the browser.
- No `.env` file or secret is committed; see `.gitignore`.

## 3. Install and run

```powershell
cd apps/web
npm ci
$env:NEXT_PUBLIC_API_BASE_URL = "http://localhost:8000"
npm run dev
```

Open `http://localhost:3000`. Hot module replacement is enabled by default.

## 4. Scripts

| Script | Purpose |
|---|---|
| `npm run dev` | Start the Next.js development server. |
| `npm run build` | Create the production build (standalone output for containers). |
| `npm run start` | Serve the production build locally after `npm run build`. |
| `npm run lint` | ESLint (`next/core-web-vitals`) with `--max-warnings=0`. |
| `npm run format` / `npm run format:check` | Write / verify Prettier formatting. |
| `npm run typecheck` | Strict TypeScript check (`tsc --noEmit`). |
| `npm test` / `npm run test:unit` | Vitest + React Testing Library + axe checks. |

Verified commands on `develop` (2026-12-30): `npm run typecheck`, `npm run lint`, `npm test` (**28 passed**, 4 files), and `npm run build` (20 static pages) with `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`. `npm run format:check` currently exits 1 on 62 pre-existing files (Windows CRLF checkout plus existing style drift); no frontend source was changed in the latest audit pass, and `npx prettier --check --end-of-line auto .` still flags 20 untouched files.

## 5. Structure

```text
apps/web/
├── app/
│   ├── layout.tsx                 # Root layout: skip link, navigation, <main>, lang="en"
│   ├── page.tsx                   # Dashboard overview placeholder (/)
│   ├── loading.tsx                # Route loading state
│   ├── error.tsx                  # Client error boundary
│   ├── not-found.tsx              # 404 state
│   ├── global.css                 # Tailwind directives, design tokens, focus/target/reduced-motion rules
│   ├── login/page.tsx
│   ├── profile/page.tsx
│   ├── academic-information/page.tsx
│   ├── preferred-fields/page.tsx
│   ├── documents/page.tsx
│   ├── scholarships/page.tsx
│   ├── applications/page.tsx
│   ├── notifications/page.tsx
│   └── settings/page.tsx
├── components/
│   ├── navigation.tsx             # Responsive shell/sidebar navigation with active state
│   ├── page-header.tsx            # Reusable page heading
│   └── foundation-placeholder.tsx # Honest "foundation only" placeholder block
├── lib/
│   └── api-client.ts              # Typed API client, RFC 7807 ApiError, request ID, get/post/put/del helpers
├── tests/                         # Vitest setup, axe helper, API client/navigation/page tests
└── public/                        # Static assets
```

All 10 routes are intentionally static placeholders: they render accessible headings, landmarks, and a clear foundation notice, with no fake data, statistics, or implemented business behavior.

## 6. API client

`lib/api-client.ts` provides:

- Lazy `NEXT_PUBLIC_API_BASE_URL` resolution (safe for tests and runtime configuration).
- `ApiError` carrying RFC 7807 problem fields (`type`, `title`, `status`, `detail`, `instance`, `code`, `errors`) and request ID when present.
- `X-Request-Id` generation/propagation and JSON request helpers `getApi`, `postApi`, `putApi`, `delApi`.

The client only talks to `/api/v1` endpoints and never contains credentials.

## 7. Accessibility and design baseline

- Tailwind CSS tokens: light theme, primary blue `#2563EB`, orange reserved for the primary action, Plus Jakarta Sans with readable system fallbacks.
- Visible focus styles, minimum 44px interactive target sizes, skip link, semantic landmarks, `lang="en"`, and reduced-motion handling in `app/global.css`.
- Tests use `vitest-axe`/`axe-core`; jsdom has no layout engine, so the `color-contrast` rule is disabled in automated tests and contrast is governed by the documented token pairs instead.
- Loading, error boundary, and not-found states are covered by tests.

## 8. Testing

```powershell
npm test
```

Tests live in `apps/web/tests/` and cover route rendering, navigation/active state, reusable components, loading/error/not-found states, API client behavior, and accessibility checks.

Browser end-to-end tests are not implemented or run in this environment; a live browser journey (`register → verify → apply → submit`) against PostgreSQL/Redis is NOT VERIFIED. Service-level HTTP tests and Vitest/RTL/axe component tests cover the implemented flows.

## 9. Known limitations

- No browser E2E test suite against a live API/database has been run; frontend tests use mocked API responses.
- The Chrome extension exists under `extension/` with manifest/security invariant tests, but it was not loaded in a real Chrome browser.
- Production deployment of the Next.js app against live PostgreSQL/Redis has not been smoke-tested.
- Color-contrast is verified through token design review rather than jsdom axe execution.

## 10. References

- [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md) — repository layout and frontend rules.
- [DEVELOPMENT_STANDARDS.md](DEVELOPMENT_STANDARDS.md) — coding, testing, and workflow standards.
- [08 — Deployment architecture](../architecture/08-deployment-architecture.md) — web container and public environment rules.
