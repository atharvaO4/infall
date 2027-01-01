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
                    │  REST + auth │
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
- Enforces `LLM_DAILY_CAP` (default 200 calls per UTC day, shared by all workers) through an atomic upsert on the `llm_usage` table before each LLM call; when the budget is spent the paper is marked `failed` (ADR 0008)
- Entry points:
  - `python -m infall_processing.main` (or `make worker`)
  - `python -m infall_processing.featured` (or `make featured`)

### API (`services/api`)
- FastAPI application on port 8000. Closes its Redis client and DB pool on shutdown (lifespan).
- Endpoints:
  - `GET /health` → `{"status": "ok"}`
  - `GET /papers?sort=new|hot&category=<arXiv code>&limit=25&offset=0` → paginated papers with `vote_score`, `up_count`, `down_count`, `comment_count`, and the viewer's `user_vote_direction`; optional category filter (validated against the arXiv code pattern, uses array containment `@>`)
  - `GET /categories` → the 12 most common categories with paper counts (feed filters)
  - `GET /papers/{arxiv_id}` → detail view with metadata, full abstract, summary fields
  - `GET /auth/login` → redirects to Google with a single-use `state` (10 min) and a sanitized post-login path
  - `GET /auth/callback` → exchanges the code, fetches the Google profile, creates the user on first sign-in (username from display name, never email), creates the Redis session, sets cookies, redirects to the frontend. Every failure redirects to `/login/error?reason=<code>` (ADR 0006)
  - `POST /auth/logout` → destroys session in Redis, clears cookies
  - `GET /me` (and `GET /auth/me`) → current user or 401
  - `POST /papers/{arxiv_id}/vote?direction=up|down` → cast, flip or clear a vote; race-safe single statements (ADR 0007)
  - `GET /papers/{arxiv_id}/comments` → all comments oldest-first (default 500, max 1000); deleted comments with replies come back as tombstones (`is_deleted`, no author/body); `total` counts visible comments
  - `POST /papers/{arxiv_id}/comments` → create a comment or reply (`parent_id`); 1–5000 chars after trimming; at most `COMMENT_RATE_LIMIT` (default 20) per user per 10 minutes (429); login + CSRF
  - `DELETE /comments/{comment_id}` → owner only; soft delete if it has replies, hard delete otherwise; login + CSRF
  - `POST /papers/{arxiv_id}/summarize` → on-demand summarization; login + CSRF; atomic conditional claim; per-user 24h limit (default 10). The event is published off the event loop; if publishing fails the claim is released (`failed`), the request is refunded and 503 is returned
- Authentication & Sessions:
  - Server-side Redis sessions (`session:{session_id}`) with 7-day TTL
  - Session cookie (`infall_session`): `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` when `COOKIE_SECURE=true`
  - CSRF cookie (`infall_csrf`): JS-readable, validated against the session (`X-CSRF-Token`) by `require_csrf` on mutating requests
- CORS: origins from `CORS_ORIGINS`; methods `GET, POST, DELETE, OPTIONS`; headers `Content-Type, X-CSRF-Token`
- Shared SQL building blocks (vote totals, visible comment counts) live in `infall_api/queries.py`
- Owns Alembic migrations

### Web Frontend (`web/`)
- Next.js 14 (App Router) + TypeScript strict mode + Tailwind CSS; design tokens in `web/styles/tokens.css` (ADR 0003, look per ADR 0009): dark teal ground, cream focus colour, orange for the reader's own state, Plus Jakarta Sans via `next/font`, subtle motion off under reduced-motion
- Data access:
  - `lib/server-api.ts` — used by server components; forwards the visitor's `infall_session` cookie so server-rendered pages show the signed-in header and the viewer's own votes. `API_INTERNAL_URL` can override the API address on the server
  - `lib/api.ts` — browser client; sends cookies and the CSRF header; throws `ApiError` with the HTTP status
- Pages:
  - `/feed` — Hot/New tabs, category filter chips (from `/categories`), paper cards with inline voting, comment counts, featured label, pagination that keeps sort and category
  - `/papers/[arxiv_id]` — metadata, links, voting, `SummarySection`, abstract, `CommentSection`; page title and description from the paper
  - `/about` — what InFall is, how summaries are made, what account data is stored, arXiv acknowledgement
  - `/login/error` — human-readable sign-in failure for each API reason code
  - `not-found` and `error` boundaries for missing papers and API outages
- Components:
  - `Header` (server) + `NavLinks` and `UserNav` (client) — signed-in state rendered on the server, no loading flash; `NavLinks` marks the current page
  - `FeedControls` — `SortToggle` (Hot/New) and `CategoryChips`; `CategoryTag` links a category to the filtered feed; `icons.tsx` holds the inline SVG icons
  - `VoteButton` — up/down/clear with counts and net score; redirects to Google sign-in on 401
  - `SummarySection` — shows the summary, requests one, polls every 3 s while pending and stops after 2 minutes with a message instead of polling forever
  - `CommentSection` — threaded discussion built client-side; replies and deletes update in place without reloading; tombstones without remaining replies are hidden; indentation stops after 4 levels

## Shared Packages

### `packages/shared-python`
- `PaperDiscoveredEvent` — Pydantic model for ingestion event (versioned, frozen)
- `SummarizeRequestedEvent` — Pydantic model for summarization request event (versioned, frozen)
- `event_bus` — SNS/SQS setup (topics, queues, policies), publish and consume helpers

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
3. `d43093e349df_add_vote_value_column_for_up_down_votes.py`: `votes.value` (existing votes became `1`).
4. `cb0cb660e2f2_vote_check_comment_soft_delete_llm_usage.py`:
   - `ck_votes_value` check constraint (`value IN (-1, 1)`).
   - `comments.deleted_at` and index `ix_comments_parent_id`.
   - `llm_usage`: `day` (PK), `calls`.

## Hot Ranking Formula (ADR 0005, amended by ADR 0007)
Computed at query time in PostgreSQL:

```
hot = vote_score / (age_hours + 2) ^ 1.5      -- vote_score = upvotes - downvotes
```

`age_hours` is hours since `submitted_date` (clamped at 0). Ties broken by newest `submitted_date`, then id.
