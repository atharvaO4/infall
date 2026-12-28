# ADR 0004: Authentication — GitHub OAuth with Server-Side Sessions

## Status
Accepted — the provider choice (GitHub) is superseded by [ADR 0006](0006-google-oauth.md); sessions, cookies and CSRF below still apply.

## Context
The MVP needs authentication for voting, commenting, and summarizing. The design doc mentions email + OAuth (Google/GitHub). For MVP simplicity, we use a single OAuth provider.

## Decision
- **GitHub OAuth** as the single login method
- Server-side sessions stored in **Redis** (already in docker-compose, no new infrastructure)
- Session cookie: `httpOnly`, `Secure` (in production), `SameSite=Lax`
- CSRF protection on all state-changing requests (POST, DELETE)
- Anonymous users can read everything (feed, papers, cached summaries, comments) but cannot vote, comment, or request summaries

### Endpoints
- `GET /auth/login` — Redirects to GitHub OAuth
- `GET /auth/callback` — Handles OAuth callback, creates/finds user, creates session
- `POST /auth/logout` — Destroys session
- `GET /me` — Returns current user info (or 401)

### Users table
- `id` (BIGINT, PK)
- `oauth_provider` (VARCHAR) — e.g., `'github'`
- `oauth_subject` (VARCHAR) — provider's user ID
- `username` (VARCHAR)
- `created_at` (TIMESTAMPTZ)
- UNIQUE constraint on `(oauth_provider, oauth_subject)`

### Credentials needed
- `GITHUB_CLIENT_ID` — OAuth app client ID
- `GITHUB_CLIENT_SECRET` — OAuth app client secret
- `SESSION_SECRET` — Random string for signing session cookies

### OAuth callback URL
To be agreed with the owner before implementation. Proposed: `http://localhost:3000/api/auth/callback` (development).

## Consequences
- Simple, well-understood auth flow
- Redis sessions avoid JWT complexity and allow server-side revocation
- Adding Google OAuth later is straightforward (same users table supports multiple providers)
- Email login deferred to TODO
