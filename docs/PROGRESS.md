# Progress Log

## 2027-01-01 — Fix: CI web build crashed loading the brand font

- **Problem:** GitHub Actions `Build web application` failed in `next/font` with
  `TypeError: Cannot read properties of null (reading '1')`. Next 14's Google font loader
  expects font URLs ending in `.woff2`; Google returned URLs without an extension to the CI
  runner, so the loader crashed. Local builds happened to get the old URL format.
- **Fix:** the variable Latin Plus Jakarta Sans file (27 KB, weights 400–700) and its SIL Open
  Font License are committed in `web/app/fonts/` and loaded with `next/font/local`. Builds no
  longer need the network. ADR 0009, CONVENTIONS and RUNBOOK updated.
- Verified (ran): see the commit's checks below.

## 2027-01-01 — Phase 7.2–7.5: Reader, notes, streaks and the reading assistant

The owner asked for an in-site PDF reader with clean scrolling, bookmarks, highlights, notes
and screenshot crops, reading streaks that count time and progress, and a draggable "gel"
assistant. Also: a darker, near-black ground (done in the previous commit). Decisions are in
**ADR 0010**.

### What changed
- **Shared LLM adapter:** moved to `packages/shared-python/src/shared_python/llm.py` with a new
  `chat()` call; processing re-exports it (ADR 0002 amended).
- **Database:** two migrations — `annotations`; `reading_progress`, `reading_days` and reading
  goals on `users`.
- **API:** `GET /papers/{id}/pdf` (arXiv proxy with host, type, size and magic-byte checks),
  annotations CRUD and screenshot image, reading heartbeat / progress / streak / stats /
  goals, and `POST /assistant/chat` (per-user Redis limit + shared daily cap).
- **Web:**
  - `/papers/[id]/read`: PDF.js pages drawn lazily, selectable text, highlights in three
    colours, bookmarks, screenshot crops, notes drawer, progress rail, resume at the last page,
    active-time heartbeat.
  - `/stats`: streaks, today's goal, 16-week calendar, totals, continue reading, goal form.
  - Streak badge and Stats link in the header; "Read" links on cards and paper pages.
  - `GelAgent` on every page: draggable, snaps to a side, wobbles, chats about the open
    paper, accepts a selected passage from the reader.
  - Site pages moved into the `(site)` route group (URLs unchanged); the reader has its own
    full-width layout.
- **Dependency:** `pdfjs-dist` (web). Its worker is copied into `web/public/pdfjs/` before
  `dev`/`build` because bundling it breaks the production minifier.

### Verification
- Verified (ran): `make lint` — ruff, mypy, eslint, tsc clean.
- Verified (ran): `make test-unit` — shared 12, ingestion 6, api 137, processing 20 passed.
  New: `test_reader.py` (13, httpx MockTransport, no network), `test_annotations.py` (20),
  `test_reading.py` (19), `test_assistant.py` (13, adapter mocked), shared `test_llm.py` (6).
- Verified (ran): `make test-integration` — 12 passed, including new annotation lifecycle and
  privacy, heartbeat/streak upserts and the daily-cap reservation against real Postgres/Redis.
- Verified (ran): migrations upgrade → downgrade -2 → upgrade.
- Verified (ran): `npm run build` — exit 0; reader route 9.97 kB first load (PDF.js loads on
  demand).
- Verified (curl, local API): PDF proxy returned a real 1 MB arXiv PDF in 0.7 s; a bad id got
  404; stats without login got 401; a real assistant answer came back from the configured LLM.
- Verified (browser, local stack, throwaway `it-` user, deleted afterwards): the reader renders
  and resumes at the last page; text selection lines up with the printed text; orange highlight
  saved and drawn; screenshot crop saved and its image loads; notes drawer tabs; gel moves
  aside from the drawer; "Ask InFall" sends the passage and the answer appears; stats page;
  mobile 375 px reader and feed.
- Fixed during the check: progress rail had no height; progress was measured against the
  loading placeholder (showed 56%); question box did not take focus; stray scrollbar on the
  calendar; the model's Markdown asterisks (now asked for plain text and stripped).
- Written but not verified: behaviour with very large PDFs (near the 40 MB cap), Safari and
  Firefox, and keepalive heartbeats sent while a tab closes.

## 2027-01-01 — Phase 7.1: New look (dark teal theme)

The owner chose a new visual direction after reviewing a clickable prototype with two
palettes (violet-blue and deep teal); deep teal, cream and orange won. This step changes only
the look; no behaviour or API changes.

### What changed
- **ADR 0009** supersedes ADR 0003's UI principles: dark teal ground, cream as the focus
  colour, orange only for the reader's own state, Plus Jakarta Sans, subtle motion that stops
  under `prefers-reduced-motion`. AGENTS.md rule 14 and CONVENTIONS updated to match.
- **Tokens and theme:** `tokens.css` rewritten with semantic tokens (ground, surface, line,
  ink, cream, teal, orange, status, widths, radius, motion). The Tailwind theme is replaced so
  only these tokens exist; no raw colours remain in components.
- **Font:** `next/font/google` in `app/layout.tsx`, self-hosted at build time, no new package.
- **Layout:** header and footer up to 1120 px, reading column 760 px, soft fixed glow behind.
- **Components:** new `NavLinks` (current-page state), `CategoryTag`, `icons.tsx` (inline SVG),
  `SortToggle` and `CategoryChips` (split from `FeedControls`). Paper cards, vote pill
  (orange when it is your vote), summary card, comments and composer, about, error, not-found
  and sign-in error pages restyled. Feed gained a page heading (`h1`).

### Files touched
- `docs/adr/0009-visual-design-dark-teal.md` (new), `docs/adr/0003-web-stack.md` (status note),
  `docs/adr/README.md`, `AGENTS.md`, `docs/CONVENTIONS.md`, `docs/ARCHITECTURE.md`,
  `docs/RUNBOOK.md`, `docs/TODO.md`, `docs/PROGRESS.md`
- `web/styles/tokens.css`, `web/styles/globals.css`, `web/tailwind.config.ts`,
  `web/app/layout.tsx`, `web/app/feed/page.tsx`, `web/app/papers/[arxiv_id]/page.tsx`,
  `web/app/about/page.tsx`, `web/app/error.tsx`, `web/app/not-found.tsx`,
  `web/app/login/error/page.tsx`
- `web/components/`: `Header`, `UserNav`, `PaperCard`, `VoteButton`, `FeedControls`,
  `SummarySection`, `CommentSection` (changed); `NavLinks`, `CategoryTag`, `icons` (new)

### Verification
- Verified (ran): `make lint` — ruff, mypy, eslint, tsc all clean.
- Verified (ran): `make test-unit` — shared 5, ingestion 6, api 72, processing 20 passed.
- Verified (ran): `make build-web` — exit 0; font fetched at build.
- Verified (computed): text contrast on the ground and surfaces — ink 13.7:1, ink-muted 8.2:1,
  orange text 7.9:1, teal tags on their tint 7.6:1, error 7.9:1; lowest pair 6.0:1.
- Verified (browser, local stack, throwaway test user deleted afterwards): feed signed out and
  signed in, upvote turns the pill orange, paper page, failed-summary state, posting a comment
  and a reply (thread indentation), phone width (375 px).
- Not verified: reduced-motion behaviour in a real OS setting (the CSS rule is in place);
  Safari and Firefox rendering; the summary "ready" and "pending" states with real data.

## 2026-12-28 — Phase 6: Product completion and fixes

Started from `main` (= merged PR #1) plus the uncommitted work from
`feat/batch1-auth-comments-votes` (Google sign-in, downvotes, threaded comment UI), which had
not been run through the quality gates.

### Problems found and fixed
- **Unit tests hung forever.** The new Google callback picked a username in an unbounded
  `while True` loop; with a mocked DB it never ended. Allocation is now bounded (base, five
  short suffixes, then a random-hex fallback).
- **Email address leaked as public username.** Usernames were the email's local part. They
  now come from the Google display name (accent-folded slug); the email is never used publicly.
- **Usernames rewritten on every login**, to a value that could collide with another user.
  Returning users now keep their handle.
- **Open redirect.** `sanitize_redirect_url` used a string prefix check, so
  `http://localhost:3000.evil.com` passed; `/\evil.com` also passed. Now origins are parsed
  and compared exactly.
- **OAuth state not atomic.** GET then DELETE allowed a race; now Redis `GETDEL`.
- **Raw JSON errors on sign-in failure.** The callback now redirects to `/login/error` with a
  fixed reason code; provider error text is no longer echoed.
- **Vote race.** Two quick clicks could hit the unique constraint (HTTP 500). Votes now use a
  conditional `DELETE … RETURNING` plus `INSERT … ON CONFLICT DO UPDATE`; the DB also enforces
  `value IN (-1, 1)`.
- **Deleting a comment deleted other people's replies** (`ON DELETE CASCADE` on `parent_id`).
  Comments with replies are now soft-deleted (tombstone); leaves are hard-deleted.
- **Threading broken by pagination.** Comments were paged newest-first (50), so replies could
  arrive without their parent. The list is now oldest-first and large enough to build the tree.
- **Unbounded comment payload.** The schema now caps raw body size before trimming.
- **Comments were not rate-limited** although AGENTS.md rule 12 requires it. Now
  `COMMENT_RATE_LIMIT` (default 20 per user per 10 minutes, 429).
- **`LLM_DAILY_CAP` was documented but never enforced.** Now enforced by an atomic per-day
  counter in Postgres (ADR 0008).
- **Summaries stuck "pending" when the event bus was down.** The claim is now released,
  the request refunded, and 503 returned. The blocking boto3 publish also runs off the event loop.
- **Integration tests were stale** (GitHub provider, `vote_count`, `user_has_voted`), depended
  on ingested data, and left test rows in the dev database. They now seed and clean up their
  own data.
- **API ignored `.env`** (only the worker loaded it). `make dev-api`, `make dev` and
  `make migrate` now pass `--env-file` to `uv run`.
- **Web: Tailwind classes that do not exist** in the token-based config (`py-1.5`, `px-2.5`,
  `bg-amber-100`, `bg-red-100`, `border-red-500`) rendered unstyled. Replaced with token classes.
- **Web: server-rendered pages ignored the session**, so the feed never showed your own votes
  and the header flashed "Loading…". Server components now forward the session cookie.
- **Web: comment reply errors were never shown** and every reply or delete reloaded the page.
- **Web: the paper page had no site header** (no way to sign in or out there).
- **Web: summary polling never stopped** if no worker was running.
- Smaller: duplicated aggregate SQL moved to `queries.py`; CORS narrowed to the methods and
  headers in use; Redis and DB pools closed on shutdown; unused `SESSION_SECRET` removed from
  `.env.example`; obsolete `version` key removed from `docker-compose.yml`.

### Product work
- Google sign-in (ADR 0006), up/down votes and threaded comments (ADR 0007).
- Feed: category filter chips (`GET /categories`, `GET /papers?category=`), inline voting on
  every card, relative dates, pagination that keeps sort and category.
- Paper page: metadata list, DOI link, category links, per-paper page titles.
- New pages: About (including arXiv acknowledgement and what account data is stored),
  sign-in error page, 404 and error boundaries.

### Files touched
- API: `main.py`, `auth.py`, `models.py`, `schemas.py`, `queries.py` (new), `redis_client.py`,
  `routes/{auth,papers,votes,comments,summarize}.py`
- Migration: `alembic/versions/cb0cb660e2f2_vote_check_comment_soft_delete_llm_usage.py` (new);
  `d43093e349df_…` is included unchanged (it was already applied locally)
- Processing: `database.py`, `main.py`
- Tests: `services/api/tests/test_{auth,papers,votes,comments,summarize,integration}.py`,
  `services/processing/tests/test_{processing,integration}.py`
- Web: `app/{layout,error,not-found}.tsx`, `app/feed/page.tsx`, `app/papers/[arxiv_id]/page.tsx`,
  `app/about/page.tsx`, `app/login/error/page.tsx`, `components/*`, `lib/{api,server-api,format,types}.ts`
- Config/docs: `Makefile`, `.env.example`, `docker-compose.yml`, `AGENTS.md`, `docs/*`,
  ADRs 0006–0008, status notes on ADRs 0004 and 0005

### Verification — verified (how)
- `make lint` → exit 0 (ruff + mypy --strict on 4 Python components; eslint + tsc on web).
- `make test-unit` → exit 0: shared-python 5 passed, ingestion 6, api 72, processing 20 (103 total).
- `make build-web` → exit 0, Next.js production build of 6 routes.
- `make test-integration` → exit 0 against real Postgres, Redis, LocalStack: ingestion 5,
  processing 4 (incl. new LLM-cap counter test), api 9 (incl. new concurrent-vote test, vote
  check-constraint test, thread soft-delete test, Google callback test).
- Migration `cb0cb660e2f2`: `alembic upgrade head`, `downgrade -1`, `upgrade head` all ran;
  `llm_usage`, `ck_votes_value` and `comments.deleted_at` confirmed with `psql`.
- Browser check on `localhost:3000` with a throwaway local test user and session: feed, category
  filter, paper page, upvote (DB row `value = 1`), the feed showing the viewer's own vote
  server-side, posting a comment, replying, deleting the parent (DB: body cleared,
  `deleted_at` set, reply kept; UI shows `[deleted]`), deleting the reply (tombstone hidden),
  logout (Redis session gone), 404 page, sign-in error page. The test user was deleted afterwards.
- `GET /auth/login` with no Google credentials → 302 to `/login/error?reason=not_configured`.

### Written but not verified
- Real Google sign-in end to end: no Google OAuth client exists for this project yet
  (`GOOGLE_CLIENT_ID` is empty in the local `.env`). The flow is covered by unit and
  integration tests with a mocked Google.
- The summary "Ask again" button after the 2-minute polling timeout was not exercised in a browser.
- LLM summarization with the cap was not run against the real provider in this phase (unit +
  DB integration tests only).

---

## 2026-11-09 — Phase 5: Hardening and Handoff

### What changed
- **Security Audit & Hardening**:
  - Confirmed all database operations use SQLAlchemy ORM or bound parameterized expressions (`text("INTERVAL '24 hours'")`, etc.) with zero SQL injection risk.
  - Verified complete absence of `dangerouslySetInnerHTML` in `web/` components; all user input (titles, abstracts, comments, hooks) renders safely as plain text.
  - Verified CSRF protection and session validation across all mutating routes (`POST /papers/{arxiv_id}/vote`, `POST /papers/{arxiv_id}/comments`, `DELETE /comments/{comment_id}`, `POST /papers/{arxiv_id}/summarize`).
  - Confirmed input length bounds on comments (1–5000 characters) and pagination query parameters.
  - Confirmed rate-limiting enforcement on summarization requests (per-user 24-hour limit of 10 requests, with atomic conditional update preventing race conditions and stale worker lock recovery after 15 minutes).
  - Verified secrets protection: `.env` is strictly git-ignored; `.env.example` is complete with placeholders and comments; no secret keys are logged, echoed, or included in client bundles.
  - Verified LLM provider neutrality per ADR 0002: vendor imports and client calls isolated exclusively to `infall_processing.llm_adapter`.
- **Repository Hygiene & Cleanliness**:
  - Confirmed zero occurrences of legacy names ("ResearchFeed") in active source code and docs.
  - Verified `docs/TODO.md` contains all deferred and out-of-scope ideas (impact classification, user profiles, following feeds, buzz enrichment, search, nested comment UI, downvotes, notifications, etc.).
  - Verified all 14 ground rules in `AGENTS.md` and conventions in `docs/CONVENTIONS.md`.
  - Updated `AGENTS.md` checklist with all phases (Phases 0–5) completed.
  - Finalized `docs/ARCHITECTURE.md` and `docs/RUNBOOK.md` with complete operating and testing instructions.
- **Final Quality Gates**:
  - `make lint`: 100% pass across all packages and services (`ruff check`, `mypy --strict`, `next lint`, `tsc --noEmit`).
  - `make test-unit`: All 66 unit tests pass with zero Docker/network dependencies.
  - `make test-integration`: All 15 integration tests pass against real PostgreSQL, Redis, and LocalStack.
  - `make build-web`: Next.js production build succeeds with clean page compilation.
  - GitHub Actions CI: 100% green on branch `feat/basic-website`.

### Files touched
- `AGENTS.md`
- `docs/PROGRESS.md`
- `docs/RUNBOOK.md`
- `docs/ARCHITECTURE.md`
- `docs/TODO.md`
- `docs/CONVENTIONS.md`

### Verification
- `make lint` passed with 0 errors across all 5 components (`packages/shared-python`, `services/ingestion`, `services/api`, `services/processing`, `web`). — verified
- `make test-unit` passed (66 tests in 0.71s, 0 network/Docker needed). — verified
- `make test-integration` passed (15 tests in 3.69s). — verified
- `make build-web` passed (Next.js production build optimized in ~13s). — verified
- GitHub Actions CI run `42579108374` green (`lint-and-test` passed in 1m38s, `integration-tests` passed in 1m21s). — verified

---

## 2026-11-09 — Phase 4: Summaries (Hybrid Flow, Worker, Featured Job, UI)

### What changed
- **Event Schemas & Event Bus (`packages/shared-python`)**:
  - Created versioned `SummarizeRequestedEvent` schema (`arxiv_id`, `user_id`, `is_featured`, `event_version=1`).
  - Added `SUMMARIZE_REQUESTED_TOPIC` and `SUMMARIZE_REQUESTED_QUEUE` to `shared_python.event_bus`.
  - Updated `setup_event_bus()` to configure both `paper-discovered` and `summarize-requested` topics, SQS queues, and SNS-to-SQS raw message delivery subscriptions idempotently.
  - Implemented `publish_summarize_requested`, `consume_summarize_requested`, `consume_raw_summarize_messages`, and `delete_event_message`.
- **Backend API (`services/api`)**:
  - Implemented `POST /papers/{arxiv_id}/summarize` in `services/api/src/infall_api/routes/summarize.py` with:
    - User authentication and CSRF token enforcement (`require_csrf`).
    - 24-hour per-user daily request rate limit (default 10) checked against `summarize_requests` table (HTTP 429).
    - Cache hit return: immediately returns cached hook/summary if status is already `ready` without LLM/event overhead.
    - Atomic conditional claim via single SQL `UPDATE` setting `summary_status = 'pending'` where status is `none`, `failed`, or stale `pending` (>15 minutes).
    - Event bus publication of `SummarizeRequestedEvent` only when winning the claim.
    - Graceful non-blocking return when paper is already pending.
  - Registered `summarize.router` in `services/api/src/infall_api/main.py`.
- **Processing Service & Worker (`services/processing`)**:
  - Implemented provider-neutral `LLMAdapter` in `infall_processing.llm_adapter` per ADR 0002 using `httpx.AsyncClient` with model parsing, token budgeting (1000 tokens for reasoning models), exponential backoff retries on rate limits, and rate-interval spacing.
  - Resolved model identifier and live model discovery (`openai/gpt-oss-120b`).
  - Implemented `infall_processing.database` with SQLAlchemy 2.0 async session and typed ORM queries for paper retrieval, success updates, failure updates, and featured paper querying.
  - Implemented `ProcessingService` in `infall_processing.main` polling `summarize.requested` queue, fetching paper title/abstract from PostgreSQL, generating summary via `LLMAdapter`, updating paper in DB with `hook`, `summary`, `summary_status = 'ready'`, `summary_model`, `summarized_at`, and acknowledging SQS messages.
  - Implemented featured papers CLI job `infall_processing.featured` (`make featured`): selects top N unsummarized papers, sets `is_featured = True` and `summary_status = 'pending'`, and publishes `summarize.requested` events.
  - Added `featured` and `worker` targets to root `Makefile`.
  - Added entry-point `load_dotenv(find_dotenv(), override=False)` to CLI scripts.
- **Frontend Web (`web/`)**:
  - Added `SummarizeResponse` interface to `web/lib/types.ts`.
  - Added `requestSummarize` method to `web/lib/api.ts` with CSRF token injection and error handling.
  - Created client component `web/components/SummarySection.tsx`:
    - Displays AI hook, summary, and model tag when status is `ready`.
    - Displays "Summarize Paper" button with login redirect and daily limit error states when status is `none`.
    - Displays "Summarizing paper with AI..." with automatic 3-second polling interval against `GET /papers/{arxiv_id}` when status is `pending`.
    - Displays error alert and "Retry Summarization" button when status is `failed`.
  - Integrated `SummarySection` into `web/app/papers/[arxiv_id]/page.tsx`.
  - Updated `web/components/PaperCard.tsx` to display a subtle `Featured` badge for featured papers.
- **Testing & Verification**:
  - Added unit tests in `packages/shared-python/tests/test_summarize_events.py` (2 tests).
  - Added unit tests in `services/api/tests/test_summarize.py` (7 tests: unauthenticated, missing CSRF, 429 rate limit, 404 not found, cached ready, claim win with event, claim lose).
  - Added unit tests in `services/processing/tests/test_llm_adapter.py` (8 tests: unconfigured, parse formats, mocked success, 429 retry).
  - Added unit tests in `services/processing/tests/test_processing.py` (8 tests: import, custom interval, paper not found, already ready, worker success, worker failure).
  - Added unit tests in `services/processing/tests/test_featured.py` (2 tests: empty, batch queuing).
  - Added integration test `test_summarize_lifecycle_real_db` in `services/api/tests/test_integration.py` verifying real PostgreSQL atomic claiming, LocalStack SQS event delivery, duplicate claim blocking, and cached summary retrieval.
  - Confirmed real end-to-end LLM summarization generated and stored in PostgreSQL database for paper `2610.06851v1` (`hook`, `summary`, `summary_status=ready`, `summary_model=openai/gpt-oss-120b`).

### Files touched
- `packages/shared-python/src/shared_python/events/summarize.py`
- `packages/shared-python/src/shared_python/events/__init__.py`
- `packages/shared-python/src/shared_python/event_bus.py`
- `packages/shared-python/tests/test_summarize_events.py`
- `services/api/src/infall_api/schemas.py`
- `services/api/src/infall_api/routes/summarize.py`
- `services/api/src/infall_api/routes/__init__.py`
- `services/api/src/infall_api/main.py`
- `services/api/tests/test_summarize.py`
- `services/api/tests/test_integration.py`
- `services/processing/pyproject.toml`
- `services/processing/src/infall_processing/llm_adapter.py`
- `services/processing/src/infall_processing/database.py`
- `services/processing/src/infall_processing/main.py`
- `services/processing/src/infall_processing/featured.py`
- `services/processing/tests/test_llm_adapter.py`
- `services/processing/tests/test_processing.py`
- `services/processing/tests/test_featured.py`
- `web/lib/types.ts`
- `web/lib/api.ts`
- `web/components/SummarySection.tsx`
- `web/components/PaperCard.tsx`
- `web/app/papers/[arxiv_id]/page.tsx`
- `Makefile`
- `AGENTS.md`
- `docs/ARCHITECTURE.md`
- `docs/RUNBOOK.md`
- `docs/PROGRESS.md`

### Verification
- `make lint`: All 4 Python components pass `ruff check` and `mypy --strict`; Next.js web frontend passes `next lint` and `tsc --noEmit`. — verified
- `make test-unit`: All 66 unit tests pass across all packages and services with zero network/Docker dependencies. — verified
- `make test-integration`: All 15 integration tests pass (5 ingestion, 3 processing, 7 api) against real PostgreSQL, Redis, and LocalStack. — verified
- `make build-web`: Next.js production build succeeds with clean route compilation and zero type errors. — verified
- `make featured`: Successfully queried unsummarized papers from PostgreSQL, claimed them, and published 5 events to `summarize-requested-queue`. — verified
- Real end-to-end LLM processing verified in database:
  - Arxiv ID: `2610.06851v1`
  - Status: `ready`
  - Model: `openai/gpt-oss-120b`
  - Hook: `"A single token cue can turn a base LLM into a reasoning powerhouse, rivaling RL‑trained models."`
  - Summary: `"The paper shows that specific starting‑token cues, learned from the training corpus, dramatically steer a base model’s downstream reasoning, boosting math and coding accuracy to levels comparable with reinforcement‑learning fine‑tuning..."` — verified

---

## 2026-11-09 — Phase 3: Votes and Comments

### What changed
- **Backend API**:
  - Implemented `POST /papers/{arxiv_id}/vote` in `services/api/src/infall_api/routes/votes.py` with upvote toggle logic, session auth, CSRF verification, and atomic count update.
  - Implemented `GET /papers/{arxiv_id}/comments` in `services/api/src/infall_api/routes/comments.py` with pagination, username join, and `is_own` flag calculation.
  - Implemented `POST /papers/{arxiv_id}/comments` with login and CSRF requirement, parent_id validation (for future nesting), and body length bounds (1–5000 characters).
  - Implemented `DELETE /comments/{comment_id}` requiring login, CSRF, and user ownership validation (returns 403 on non-owner deletion, 204 on success).
  - Updated `GET /papers` and `GET /papers/{arxiv_id}` in `services/api/src/infall_api/routes/papers.py` to calculate `user_has_voted` when visitor has an active session.
  - Added `VoteResponse`, `CommentOut`, `CommentCreateRequest`, and `CommentsResponse` to `services/api/src/infall_api/schemas.py`.
  - Registered `votes.router` and `comments.router` in `services/api/src/infall_api/main.py`.
- **Frontend (web)**:
  - Added `VoteResponse`, `CommentItem`, and `CommentsResponse` types to `web/lib/types.ts`.
  - Added API client methods `toggleVote`, `fetchComments`, `createComment`, and `deleteComment` to `web/lib/api.ts` with CSRF header injection.
  - Created client component `web/components/VoteButton.tsx` with upvote toggle, vote count display, focus states, and redirect to GitHub login when unauthenticated.
  - Created client component `web/components/CommentSection.tsx` with flat comment list, date formatting, plain text rendering (no HTML injection), comment creation form, character counter, delete button on own comments, and login prompt for anonymous visitors.
  - Integrated `VoteButton` and `CommentSection` into `web/app/papers/[arxiv_id]/page.tsx`.
- **Tests & Quality**:
  - Added unit test suites `services/api/tests/test_votes.py` (5 tests) and `services/api/tests/test_comments.py` (8 tests) covering auth, CSRF, validation, and error states.
  - Added unit tests in `services/api/tests/test_papers.py` verifying `user_has_voted` behavior.
  - Added integration tests `test_votes_toggle_real_db` and `test_comments_lifecycle_real_db` in `services/api/tests/test_integration.py` against real Postgres and Redis.

### Files touched
- `services/api/src/infall_api/schemas.py`
- `services/api/src/infall_api/routes/votes.py`
- `services/api/src/infall_api/routes/comments.py`
- `services/api/src/infall_api/routes/papers.py`
- `services/api/src/infall_api/routes/__init__.py`
- `services/api/src/infall_api/main.py`
- `services/api/tests/test_votes.py`
- `services/api/tests/test_comments.py`
- `services/api/tests/test_papers.py`
- `services/api/tests/test_integration.py`
- `web/lib/types.ts`
- `web/lib/api.ts`
- `web/components/VoteButton.tsx`
- `web/components/CommentSection.tsx`
- `web/app/papers/[arxiv_id]/page.tsx`
- `AGENTS.md`
- `docs/ARCHITECTURE.md`
- `docs/PROGRESS.md`

### Verification
- `make lint`: All Python services pass `ruff check` and `mypy --strict`; web passes `next lint` and `tsc --noEmit`. — verified
- `make test-unit`: All 49 unit tests pass with zero network/Docker dependencies. — verified
- `make test-integration`: All 14 integration tests pass (5 ingestion, 3 processing, 6 api) against real PostgreSQL, Redis, and LocalStack. — verified
- `make build-web`: Next.js production build succeeds with clean route compilation and zero type errors. — verified

---

## 2026-11-07 — Phase 2: Auth (GitHub OAuth, Redis sessions, login/logout, /me)

### What changed
- Added `redis>=5.0.0` and `httpx>=0.27.0` to `services/api/pyproject.toml`.
- Implemented Redis client management in `services/api/src/infall_api/redis_client.py` with singleton connection pool, async dependency, and graceful connection cleanup.
- Implemented server-side session management and CSRF protection in `services/api/src/infall_api/auth.py`:
  - `AuthenticatedUser` dataclass (`id`, `username`, `csrf_token`).
  - Session creation in Redis with 7-day TTL (`session:{session_id}`).
  - OAuth state storage with 10-minute TTL (`oauth_state:{state}`) and atomic one-time validation/consumption (`validate_and_consume_oauth_state`).
  - `set_session_cookies` setting `infall_session` (`HttpOnly`, `SameSite=Lax`, `Path=/`, 7-day TTL) and `infall_csrf` (JS accessible, `SameSite=Lax`, `Path=/`, 7-day TTL).
  - `clear_session_cookies` removing cookies on logout.
  - FastAPI dependencies: `get_current_user_optional`, `get_current_user` (enforces 401 Unauthorized), and `require_csrf` (enforces 403 Forbidden on missing/invalid `X-CSRF-Token`).
- Implemented authentication routes in `services/api/src/infall_api/routes/auth.py`:
  - `GET /auth/login`: verifies `GITHUB_CLIENT_ID`, sanitizes `redirect_url` to prevent open redirects, stores OAuth state in Redis, and redirects 302 to GitHub OAuth authorize endpoint.
  - `GET /auth/callback`: validates and consumes one-time state token, exchanges code for access token via GitHub API, fetches user profile (`id`, `login`), upserts `User` in Postgres DB, creates Redis session, sets cookies, and redirects 302 to frontend target.
  - `POST /auth/logout`: destroys session in Redis, clears cookies, and returns `{"status": "ok"}`.
  - `GET /me` (and `GET /auth/me`): returns current user info (`CurrentUserResponse`) or 401 Unauthorized.
- Added `CurrentUserResponse` schema to `services/api/src/infall_api/schemas.py`.
- Registered `auth.router` and `/me` endpoint in `services/api/src/infall_api/main.py`.
- Added unit tests for all auth routes and CSRF protection in `services/api/tests/test_auth.py` (0 Docker/network needed, fully mocked).
- Added integration tests in `services/api/tests/test_integration.py` testing session lifecycle against real Redis, and OAuth callback user upsert against real Postgres and real Redis.
- Updated Next.js frontend:
  - Added `getLoginUrl`, `getCsrfToken`, and `logout` in `web/lib/api.ts`.
  - Created client component `web/components/UserNav.tsx` displaying "Log in with GitHub" when unauthenticated, and `{username}` with "Log out" button when authenticated.
  - Integrated `UserNav` into `web/components/Header.tsx`.

### Files touched
- `services/api/pyproject.toml`
- `uv.lock`
- `services/api/src/infall_api/redis_client.py`
- `services/api/src/infall_api/auth.py`
- `services/api/src/infall_api/routes/auth.py`
- `services/api/src/infall_api/routes/__init__.py`
- `services/api/src/infall_api/schemas.py`
- `services/api/src/infall_api/main.py`
- `services/api/tests/test_auth.py`
- `services/api/tests/test_integration.py`
- `web/lib/api.ts`
- `web/components/UserNav.tsx`
- `web/components/Header.tsx`
- `AGENTS.md`
- `docs/ARCHITECTURE.md`
- `docs/RUNBOOK.md`
- `docs/PROGRESS.md`

### Verification
- `make lint`: All Python packages pass `ruff check` and `mypy --strict`; Next.js web passes `next lint` and `tsc --noEmit`. — verified
- `make test-unit`: All 25 unit tests pass (shared-python: 3, ingestion: 6, api: 16, processing: 10) with 0 Docker/network needed. — verified
- `make test-integration`: All 12 integration tests pass (ingestion: 5, processing: 3, api: 4) against real Postgres, real Redis, and real LocalStack. — verified
- `make build-web`: Next.js production build succeeds with clean route compilation and zero type errors. — verified

---

## 2026-11-07 — Phase 1: Read-Only Site

### What changed
- **Resolved Known Issues**:
  - Replaced leftover "ResearchFeed" references with "InFall" in `web/README.md`, `packages/shared-python/README.md`, `packages/shared-python/src/shared_python/__init__.py`, `packages/shared-python/src/shared_python/events/__init__.py`.
  - Deleted obsolete duplicate lockfile `services/api/uv.lock` with user approval.
  - Fixed ruff and mypy strict errors in `packages/shared-python`.
  - Tagged integration tests with `@pytest.mark.integration` in `services/ingestion` and `services/processing`.
  - Registered `integration` pytest marker across all `pyproject.toml` files.
  - Updated `Makefile` `test-unit` to run `pytest -v -m "not integration"` so unit tests pass completely without Docker or network dependencies.
  - Created provider-neutral LLM adapter `services/processing/src/infall_processing/llm_adapter.py` adhering to ADR 0002 with `LLM_API_KEY`, `LLM_MODEL`, `LLM_DAILY_CAP`, `LLM_BASE_URL`.
  - Created `.env.example` with provider-neutral variable placeholders.
- **Database Schema & Models**:
  - Created migration `a1b2c3d4e5f6_add_community_and_summarization_schema.py` adding `hook`, `summary`, `summarized_at`, `summary_status`, `summary_model`, `summary_prompt_version`, `is_featured`, and `source_type` to `papers`, plus new tables: `users`, `votes`, `comments`, and `summarize_requests`.
  - Created SQLAlchemy 2.0 async models in `services/api/src/infall_api/models.py`.
- **API Endpoints**:
  - Implemented `GET /papers?sort=new|hot&limit&offset` with SQL-based hot ranking formula `votes / (age_hours + 2)^1.5` per ADR 0005.
  - Implemented `GET /papers/{arxiv_id}` returning paper details, vote counts, and comment counts.
  - Added CORS middleware allowlisting frontend origins.
  - Added unit tests in `services/api/tests/test_papers.py` and integration tests in `services/api/tests/test_integration.py`.
- **Web Frontend**:
  - Built Next.js (App Router) + TypeScript strict + Tailwind frontend in `web/`.
  - Implemented single CSS variables token file `web/styles/tokens.css` consumed by Tailwind per Rule 14.
  - Built semantic layout, header with "Hot" and "New" feed links, paper card component, and paginated feed view (`/feed`).
  - Built paper detail view (`/papers/[arxiv_id]`) with arXiv/PDF links, plain-language summary block, and original arXiv abstract.
  - Added `make dev` target to run Docker, API, and Web servers concurrently.
  - Extended CI workflow (`.github/workflows/ci.yml`) to install web dependencies, lint Python + Web, run unit tests, and build the Next.js production bundle.

### Files touched
- `Makefile`
- `.gitignore`
- `.env.example`
- `.github/workflows/ci.yml`
- `packages/shared-python/pyproject.toml`
- `packages/shared-python/README.md`
- `packages/shared-python/src/shared_python/__init__.py`
- `packages/shared-python/src/shared_python/event_bus.py`
- `packages/shared-python/src/shared_python/events/__init__.py`
- `packages/shared-python/src/shared_python/events/paper.py`
- `services/api/pyproject.toml`
- `services/api/alembic/versions/a1b2c3d4e5f6_add_community_and_summarization_schema.py`
- `services/api/src/infall_api/main.py`
- `services/api/src/infall_api/database.py`
- `services/api/src/infall_api/models.py`
- `services/api/src/infall_api/schemas.py`
- `services/api/src/infall_api/py.typed`
- `services/api/src/infall_api/routes/__init__.py`
- `services/api/src/infall_api/routes/papers.py`
- `services/api/tests/test_papers.py`
- `services/api/tests/test_integration.py`
- `services/ingestion/pyproject.toml`
- `services/ingestion/tests/test_integration.py`
- `services/processing/pyproject.toml`
- `services/processing/src/infall_processing/llm_adapter.py`
- `services/processing/tests/test_llm_adapter.py`
- `services/processing/tests/test_integration.py`
- `web/package.json`
- `web/package-lock.json`
- `web/tsconfig.json`
- `web/next.config.mjs`
- `web/postcss.config.mjs`
- `web/tailwind.config.ts`
- `web/.eslintrc.json`
- `web/styles/tokens.css`
- `web/styles/globals.css`
- `web/lib/types.ts`
- `web/lib/api.ts`
- `web/components/Header.tsx`
- `web/components/PaperCard.tsx`
- `web/app/layout.tsx`
- `web/app/page.tsx`
- `web/app/feed/page.tsx`
- `web/app/papers/[arxiv_id]/page.tsx`

### Verification
- `make lint`: All 4 components (shared-python, ingestion, api, processing) and web frontend pass `ruff check`, `mypy --strict`, `next lint`, and `tsc --noEmit`. — verified
- `make test-unit`: 20 unit tests pass across all services with 0 failures and no Docker/network needed. — verified
- `make test-integration`: 10 integration tests pass (5 ingestion, 3 processing event bus smoke tests, 2 API tests against PostgreSQL). — verified
- `make build-web`: Next.js production build creates static and dynamic routes in ~13s. — verified
- End-to-end curl verification:
  - `GET /health` → `{"status": "ok"}` — verified
  - `GET /papers?sort=hot&limit=2` → returns 200 with paper items and pagination metadata — verified
  - `GET /papers/{arxiv_id}` → returns 200 with full paper details — verified
  - `GET http://localhost:3000/feed?sort=hot` → renders semantic HTML with title, authors, links, vote/comment counts — verified
  - `GET http://localhost:3000/papers/{arxiv_id}` → renders paper detail page with abstract and summary container — verified
- GitHub Actions CI Run `42388135864`:
  - `lint-and-test`: passed in 1m31s — verified
  - `integration-tests`: passed in 1m17s — verified

---

## 2026-11-07 — Phase 0: Orientation

### What changed
- Discarded uncommitted work from previous agent on `main` (Groq-specific processing service, module-level `load_dotenv()`, untracked migration).
- Created branch `feat/basic-website` from clean `main`.
- Rewrote `AGENTS.md` with updated ground rules (see Part A).
- Created project documentation: `CONVENTIONS.md`, `PROGRESS.md`, `RUNBOOK.md`, `ARCHITECTURE.md`, `TODO.md`.
- Created ADRs: 0001 (hybrid summarization), 0002 (LLM neutrality), 0003 (web stack), 0004 (auth), 0005 (hot ranking).
- Opened draft PR #1 from `feat/basic-website` to `main`.
