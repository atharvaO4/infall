# Progress Log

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
