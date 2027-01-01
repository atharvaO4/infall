# InFall

**New research, explained.** InFall is a social reading platform for research papers. It
pulls new papers from arXiv, writes plain-language summaries with an LLM, and gives readers
one place to discuss, read and remember them: up/down votes and threaded comments, an in-site
PDF reader with highlights and notes, daily reading streaks, and an AI reading assistant.

[![CI](https://github.com/atharvaO4/infall/actions/workflows/ci.yml/badge.svg)](https://github.com/atharvaO4/infall/actions/workflows/ci.yml)

---

## Features

**Discover**
- **Feed** of new arXiv papers (cs.AI, cs.LG, cs.CL), sorted by *Hot* or *New*, filterable by category.
- **Plain-language summaries**: a one-line hook and a short summary for each paper, written by an LLM. Featured papers are summarized up front; any reader can request a summary for the rest.

**Discuss**
- **Up/down votes** and **threaded comments** with replies, soft delete and rate limits.
- **Google sign-in** with server-side sessions and CSRF protection.

**Read**
- **In-site PDF reader** with smooth scrolling. Pages render only near the viewport and pick up where you stopped.
- **Highlights** in three colours, **bookmarks**, **notes**, and **screenshot crops** of figures saved with your notes. All of them are private to you.

**Build a habit**
- **Reading streaks**: a day counts when you read for your goal time *and* get your goal percentage through a paper (default 20 minutes and 40%, adjustable).
- **Stats page** with a 16-week calendar, weekly minutes, papers finished and "continue reading".

**Ask**
- **Reading assistant**: a floating, draggable gel that answers questions about the paper you have open. Select a passage and press *Ask InFall*.

## Architecture

```
 arXiv API ──▶ Ingestion ──▶ SNS/SQS (LocalStack) ──▶ Processing worker ──▶ LLM provider
                   │                                        │
                   ▼                                        ▼
              ┌──────────────────── PostgreSQL ─────────────────────┐
              │ papers · users · votes · comments · annotations ·   │
              │ reading progress · reading days · LLM usage ledger  │
              └─────────────────────────┬───────────────────────────┘
                                        │            Redis (sessions, rate limits)
                                        ▼
                             API (FastAPI) ──▶ arXiv PDFs, LLM provider
                                        │
                                        ▼
                          Web (Next.js 14, App Router)
```

| Component | Path | What it does |
|---|---|---|
| Ingestion | `services/ingestion` | Polls arXiv, removes duplicates, stores papers, publishes `paper.discovered` events |
| Processing | `services/processing` | Consumes events, writes summaries through the LLM adapter, enforces the daily LLM budget |
| API | `services/api` | REST API: feed, papers, auth, votes, comments, summaries, PDF proxy, notes, streaks, assistant. Owns the Alembic migrations |
| Web | `web` | Next.js frontend: feed, paper pages, reader, stats, assistant |
| Shared | `packages/shared-python` | Event schemas, SNS/SQS helpers, the provider-neutral LLM adapter |

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Key decisions are recorded as
[Architecture Decision Records](docs/adr/README.md).

## Tech stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy (async) + asyncpg, Alembic, Pydantic, httpx, managed with [uv](https://docs.astral.sh/uv/)
- **Data:** PostgreSQL 16 (pgvector image), Redis 7, SNS/SQS on LocalStack
- **Frontend:** Next.js 14, React 18, TypeScript (strict), Tailwind CSS, PDF.js
- **AI:** any OpenAI-compatible chat-completions provider behind one adapter module ([ADR 0002](docs/adr/0002-llm-provider-neutrality.md))
- **Quality:** ruff, mypy `--strict`, ESLint, pytest, GitHub Actions

## Getting started

### Prerequisites
- [uv](https://docs.astral.sh/uv/getting-started/installation/) (Python 3.12 is installed by uv if needed)
- Node.js 20 and npm
- Docker (for Postgres, Redis and LocalStack)

### Setup

```bash
git clone https://github.com/atharvaO4/infall.git
cd infall
uv sync --all-packages          # Python dependencies for every service
(cd web && npm ci)              # Web dependencies
cp .env.example .env            # Local configuration
make up                         # Start Postgres, Redis and LocalStack
make migrate                    # Create the database schema
make ingest                     # Fetch a first batch of papers from arXiv
```

### Run

```bash
make dev        # API on http://localhost:8000 and web on http://localhost:3000
make worker     # In a second terminal: the summary worker (needs LLM settings)
make featured   # Optional: queue summaries for the top unsummarized papers
```

Open **http://localhost:3000**. Without any credentials the site runs read-only. To enable
sign-in and AI features, see *Configuration* below.

## Configuration

All settings live in `.env` (copied from [`.env.example`](.env.example), which documents every
variable). The ones you will most likely set:

| Variable | Purpose |
|---|---|
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google sign-in ([setup steps](docs/RUNBOOK.md#google-sign-in-configuration)) |
| `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` | LLM provider for summaries and the reading assistant |
| `LLM_DAILY_CAP` | Total LLM calls per UTC day, shared by the worker and the assistant (default 200) |
| `ASSISTANT_RATE_LIMIT` | Assistant questions per user per 10 minutes (default 20) |
| `SUMMARIZE_USER_DAILY_LIMIT`, `COMMENT_RATE_LIMIT` | Per-user limits for summary requests and comments |
| `CORS_ORIGINS`, `FRONTEND_URL`, `COOKIE_SECURE` | Deployment settings (set `COOKIE_SECURE=true` behind HTTPS) |

Never commit `.env`; it is git-ignored.

## Development

| Command | What it does |
|---|---|
| `make lint` | ruff + mypy `--strict` on Python; ESLint + `tsc` on the web app |
| `make format` | ruff format on all Python code |
| `make test-unit` | Unit tests (no Docker, no network, no real LLM calls) |
| `make test-integration` | Integration tests against real Postgres and Redis (run `make up` first) |
| `make build-web` | Production build of the web app |
| `make help` | List every target |

CI runs lint, unit tests and the web build on every pull request to `main`, then the
integration tests.

Contributions follow [AGENTS.md](AGENTS.md) and [docs/CONVENTIONS.md](docs/CONVENTIONS.md):
small reviewable changes, Conventional Commits, tests for every endpoint, one Alembic migration
per schema change, and design tokens only through the Tailwind theme.

## Project structure

```
infall/
├── services/
│   ├── ingestion/        # arXiv polling → paper.discovered events
│   ├── processing/       # LLM summary worker and featured job
│   └── api/              # FastAPI app, Alembic migrations, tests
├── packages/
│   └── shared-python/    # Event schemas, event bus, LLM adapter
├── web/                  # Next.js frontend
├── docs/                 # Architecture, runbook, conventions, ADRs, progress log
├── docker-compose.yml    # Postgres, Redis, LocalStack
└── Makefile              # Every dev, test and run command
```

## Documentation

- [Runbook](docs/RUNBOOK.md): running, testing, troubleshooting
- [Architecture (as built)](docs/ARCHITECTURE.md)
- [System design (long-term vision)](docs/InFall_System_Design.md)
- [Decision records](docs/adr/README.md)
- [Progress log](docs/PROGRESS.md) and [roadmap of deferred ideas](docs/TODO.md)

## Security

- Server-side sessions in Redis; `HttpOnly`, `SameSite=Lax` cookies; CSRF token on every change
- Parameterized SQL only; user text is rendered as text, never HTML
- Input length limits and per-user rate limits on comments, summaries, notes and the assistant
- The PDF proxy only fetches arXiv URLs built from validated ids of known papers
- Notes, highlights and screenshots are visible only to their owner

## Acknowledgements

Paper metadata and PDFs come from [arXiv](https://arxiv.org). Thank you to arXiv for use of its
open access interoperability. Plus Jakarta Sans is used under the
[SIL Open Font License](web/app/fonts/OFL.txt).

## License

No license has been chosen yet. Until one is added, all rights are reserved by the author.
