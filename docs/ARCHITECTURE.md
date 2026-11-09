# Architecture (As Built)

> This documents what is actually implemented. For the long-term vision, see `docs/InFall_System_Design.md`.

## Overview

InFall provides a research paper feed pipeline: arXiv ingestion → AI summarization worker → community API → Next.js web frontend. Backed by PostgreSQL (pgvector), Redis (sessions/cache), and LocalStack (SNS/SQS).

```
┌─────────────┐     ┌──────────────┐     ┌────────────────┐
│  arXiv API  │────▶│  Ingestion   │────▶│  SNS/SQS       │
│  (external) │     │  Service     │     │  (LocalStack)  │
└─────────────┘     └──────┬───────┘     └───────┬────────┘
                           │                     │
                           ▼                     ▼
                    ┌──────────────┐     ┌────────────────┐
                    │  Postgres    │     │  Processing    │
                    │  (papers,    │◀────│  Service       │
                    │   users,     │     │  (LLM adapter) │
                    │   votes,     │     └────────────────┘
                    │   comments)  │
                    └──────┬───────┘
                           │
                           ▼
                    ┌──────────────┐
                    │  API Service │
                    │  (FastAPI)   │
                    │  GET /health │
                    │  GET /papers │
                    └──────┬───────┘
                           │ (HTTP/JSON + CORS)
                           ▼
                    ┌──────────────┐
                    │ Web Frontend │
                    │ (Next.js 14) │
                    │ :3000        │
                    └──────────────┘
```

## Services

### Ingestion (`services/ingestion`)
- Polls arXiv API for papers in cs.AI, cs.LG, cs.CL
- Parses Atom XML responses
- Deduplicates by `arxiv_id` against Postgres
- Inserts new papers and publishes `paper.discovered` events to SNS
- Entry point: `python -m infall_ingestion.main` (or `make ingest`)

### Processing (`services/processing`)
- Consumes `paper.discovered` events from SQS
- Consumes `summarize.requested` events from SQS to process on-demand and featured paper requests
- Queries paper metadata from Postgres, generates hook and summary using `LLMAdapter`, and updates `papers` table (`hook`, `summary`, `summary_status = 'ready'/'failed'`, `summary_model`, `summarized_at`)
- Featured job CLI (`infall_processing.featured` / `make featured`): selects top N unsummarized papers, marks them as featured & pending, and publishes `summarize.requested` events
- Isolates LLM interactions behind provider-neutral adapter (`llm_adapter.py`) per ADR 0002
- Neutral environment variables: `LLM_API_KEY`, `LLM_MODEL`, `LLM_DAILY_CAP`, `LLM_BASE_URL`
- Entry points:
  - `python -m infall_processing.main` (or `make worker`)
  - `python -m infall_processing.featured` (or `make featured`)

### API (`services/api`)
- FastAPI application on port 8000
- Endpoints:
  - `GET /health` → `{"status": "ok"}`
  - `GET /papers?sort=new|hot&limit=25&offset=0` → paginated list of papers with vote/comment counts and hot ranking
  - `GET /papers/{arxiv_id}` → detail view with metadata and full abstract
  - `GET /auth/login` → initiates GitHub OAuth authorization redirect with sanitized `redirect_url`
  - `GET /auth/callback` → exchanges code for token, upserts `User`, creates Redis session, sets `infall_session` and `infall_csrf` cookies, redirects to frontend
  - `POST /auth/logout` → destroys session in Redis, clears cookies
  - `GET /me` → returns current authenticated user info (`CurrentUserResponse`) or 401 Unauthorized
  - `POST /papers/{arxiv_id}/vote` → toggles upvote on/off for authenticated user; returns updated vote status and count
  - `GET /papers/{arxiv_id}/comments` → lists flat comments for paper; flags comments authored by the current user (`is_own`)
  - `POST /papers/{arxiv_id}/comments` → creates new comment on paper; requires login + CSRF token
  - `DELETE /comments/{comment_id}` → deletes comment owned by current user; requires login + CSRF token
  - `POST /papers/{arxiv_id}/summarize` → requests on-demand summarization; requires login + CSRF token; atomic conditional claim prevents duplicate runs; per-user 24h rate limiting (default 10 requests); publishes `summarize.requested` event
- Authentication & Sessions:
  - Server-side Redis sessions (`session:{session_id}`) with 7-day TTL
  - Session cookie (`infall_session`): `HttpOnly`, `SameSite=Lax`, `Path=/`
  - CSRF cookie (`infall_csrf`): JS-readable, `SameSite=Lax`, `Path=/`, validated against session via `require_csrf` on mutating requests
- CORS middleware allowlisting frontend origins
- Owns Alembic migrations

### Web Frontend (`web/`)
- Next.js 14 (App Router) + TypeScript strict mode + Tailwind CSS
- Design tokens defined as CSS custom properties in `web/styles/tokens.css` per ADR 0003 and Rule 14
- System font stack, neutral grays, single accent color (`#2563eb`), light mode only
- Pages & Components:
  - `/feed` — sort tabs (Hot, New), paper cards with vote/comment counts and featured badge, pagination controls
  - `/papers/[arxiv_id]` — paper detail view with original abstract, links to arXiv/PDF, interactive `VoteButton`, `CommentSection`, and dynamic `SummarySection`
  - `SummarySection` — client component displaying AI summary when ready, on-demand "Summarize Paper" button when none, "Summarizing..." with 3s auto-polling when pending, and retry button when failed
  - `Header` & `UserNav` — dynamic auth state displaying "Log in with GitHub" when unauthenticated, and `{username}` + "Log out" button with CSRF handling when logged in
  - `VoteButton` — toggle upvote button with optimistic/confirmed state and auth redirect on anonymous click
  - `CommentSection` — discussion thread with creation form, character counter, delete option for own comments, and login prompt for anonymous visitors

## Shared Packages

### `packages/shared-python`
- `PaperDiscoveredEvent` — Pydantic model for ingestion event (versioned, frozen)
- `SummarizeRequestedEvent` — Pydantic model for summarization request event (versioned, frozen)
- `event_bus` — SNS/SQS event publishing, queue creation, policy configuration, and message consumption
- `event_bus` — SNS/SQS setup, publish, consume helpers

## Database

PostgreSQL 16 with pgvector extension.

### Schema Migrations (`services/api/alembic/versions/`)
1. `819cee6461ec_create_papers_table.py`: Initial `papers` table.
2. `a1b2c3d4e5f6_add_community_and_summarization_schema.py`:
   - `papers` columns: `hook`, `summary`, `summarized_at`, `summary_status`, `summary_model`, `summary_prompt_version`, `is_featured`, `source_type`.
   - `users`: `id`, `oauth_provider`, `oauth_subject`, `username`, `created_at`, `updated_at`.
   - `votes`: `id`, `user_id`, `paper_id`, `created_at`.
   - `comments`: `id`, `paper_id`, `user_id`, `parent_id`, `body`, `created_at`, `updated_at`.
   - `summarize_requests`: `id`, `user_id`, `paper_id`, `requested_at`.

## Hot Ranking Formula (ADR 0005)
Computed at query time in PostgreSQL:
$$\text{score} = \frac{\text{votes}}{(\text{age\_hours} + 2)^{1.5}}$$
where `age_hours` is hours since `submitted_date`. Ties broken by newest `submitted_date`.
