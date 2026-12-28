# ADR 0006: Google as the Sign-In Provider

## Status
Accepted — supersedes the provider choice in [ADR 0004](0004-auth-approach.md). The session,
cookie and CSRF design of ADR 0004 is unchanged.

## Context
ADR 0004 chose GitHub OAuth. InFall's readers are researchers and students, many of whom do
not have GitHub accounts; nearly all have a Google account. The owner switched the provider
to Google.

## Decision
- **Google OAuth 2.0 (OpenID Connect scopes `openid email profile`)** is the single sign-in
  method. Users are keyed by `(oauth_provider='google', oauth_subject=<Google "sub">)`.
- No refresh token is requested (`access_type=offline` / `prompt=consent` are not used):
  InFall only needs the profile once, at sign-in.
- **Public username is derived from the Google display name**, accent-folded and slugged
  (`"Zoë Núñez"` → `zoe-nunez`), max 30 characters, fallback `reader`. The **email address is
  never used for anything public**. Collisions get a short random numeric suffix; the number of
  lookups is bounded, with a final random-hex fallback.
- A returning user keeps their username even if their Google name changes.
- Every callback failure redirects to the frontend page `/login/error?reason=<code>` with a
  fixed set of codes (`denied`, `invalid_state`, `invalid_request`, `provider_error`,
  `not_configured`). Provider error text is never echoed to the user.
- OAuth `state` is single-use and consumed atomically with Redis `GETDEL`.
- Post-login redirects only go to site-relative paths or the exact frontend origin
  (scheme + host + port compared after parsing; prefix matching is not used).

### Credentials
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_CALLBACK_URL`
- `SESSION_SECRET` from ADR 0004 is dropped: sessions are random server-side IDs in Redis and
  nothing is signed.

## Consequences
- Existing GitHub-created user rows remain valid but can no longer sign in; there were only
  local development accounts at the time of the switch.
- Adding another provider later only needs a new pair of routes; the users table already
  supports multiple providers.
