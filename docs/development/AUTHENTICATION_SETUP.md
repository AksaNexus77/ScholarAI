# ScholarAI Authentication Setup

Model 03 implements identity and authentication for the modular monolith.

## Architecture

- `identity` owns accounts, roles, sessions, one-time tokens, password hashing,
  and authentication use cases.
- SQLAlchemy persistence remains in `identity/infrastructure`.
- Authentication API routes live in `identity/api`.
- Argon2id password hashing uses `argon2-cffi`.
- Access and refresh tokens are opaque, random, server-side tokens.
- Only HMAC-SHA256 token hashes are stored in PostgreSQL.
- Session cookies are `HttpOnly`, `Secure` in production, `SameSite=Lax`, and
  scoped to `/`.
- State-changing browser requests require `X-CSRF-Token`.

## Configuration

Required variables:

```text
SESSION_PEPPER
CSRF_SECRET
SESSION_IDLE_TTL
AUTH_ACCESS_TOKEN_TTL
AUTH_REFRESH_TOKEN_TTL
EMAIL_VERIFICATION_TTL
PASSWORD_RESET_TTL
EMAIL_FROM
SMTP_HOST
SMTP_PORT
SMTP_USERNAME
SMTP_PASSWORD
SMTP_USE_TLS
```

Use `.env.example` as the safe local template. Production must use a non-local
TLS SMTP endpoint and a secret manager for SMTP credentials and auth secrets.

## Endpoints

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/auth/register` | Create a pending student account |
| `POST /api/v1/auth/email-verifications` | Resend verification email |
| `POST /api/v1/auth/email-verifications/confirm` | Activate account |
| `POST /api/v1/auth/login` | Issue access/refresh session cookies |
| `POST /api/v1/auth/refresh` | Rotate access and refresh tokens |
| `GET /api/v1/auth/session` | Return current user and CSRF token |
| `POST /api/v1/auth/reauth` | Record fresh sign-in |
| `POST /api/v1/auth/logout` | Revoke current session |
| `POST /api/v1/auth/password-resets` | Request reset email |
| `POST /api/v1/auth/password-resets/confirm` | Replace password and revoke sessions |
| `DELETE /api/v1/auth/account` | Delete account after fresh sign-in |

The web dashboard exposes login and registration forms under `/login` and
`/register`. The browser sends credentials with `credentials: include`.

## Session lifecycle

- Access tokens expire after `AUTH_ACCESS_TOKEN_TTL` (maximum 15 minutes).
- Refresh tokens expire after `AUTH_REFRESH_TOKEN_TTL` (maximum 30 days).
- Idle and absolute session expiration are stored in PostgreSQL.
- Refresh rotation stores the previous refresh hash to detect replay.
- A replay revokes the session before returning `401`.
- Logout and password reset revoke sessions immediately.
- Account deletion requires a fresh sign-in within 15 minutes and confirmation
  text `DELETE`.

## RLS and security-definer lookups

Alembic revision `0002` adds security-definer functions for public lookups:

- registration
- login identity
- email lookup
- access-session lookup
- refresh-session lookup
- one-time-token lookup

These functions are executable only by `scholar_app`. The application sets
`app.user_id` transaction-locally before owner-scoped queries. Repository
predicates remain required; RLS is defense in depth.

## Email delivery

`SMTPEmailProvider` sends verification and reset links. The API commits the
database transaction before sending email. Email delivery failures return a
server error after the account/token state has been committed.

## Rate limiting

Authentication endpoints use Redis fixed-window limits:

- login: 5/minute per IP/email
- registration: 5/hour per IP
- verification/reset requests: 5/hour per IP/email

Redis failures are not silently downgraded.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_identity_auth.py
.\.venv\Scripts\python.exe -m pytest -q apps/api/tests/test_migrations.py
cd apps/web
npm run typecheck
npm run lint
npm run test
```

Live PostgreSQL and real SMTP integration tests were not available in this
environment. PostgreSQL upgrade/downgrade SQL and schema metadata were
validated offline.
