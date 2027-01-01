# AGENTS.md — InFall Agent Instructions

## Project Summary

InFall is a social feed platform for research papers: ingestion → LLM summarization → voting/comments. The **source of truth** for long-term architecture is [docs/InFall_System_Design.md](docs/InFall_System_Design.md). Extended rules live in [docs/CONVENTIONS.md](docs/CONVENTIONS.md).

## Repository Structure

```
infall/
├── AGENTS.md                    # This file — read first in every session
├── pyproject.toml               # Root uv workspace config
├── .github/workflows/           # GitHub Actions CI/CD pipelines
├── services/
│   ├── ingestion/               # arXiv polling → "paper.discovered" events
│   ├── processing/              # LLM summarization worker (provider-neutral adapter)
│   └── api/                     # FastAPI: feed, papers, votes, comments, auth, summarize
├── web/                         # Next.js (React + TypeScript + Tailwind) frontend
├── packages/
│   ├── shared-types/            # TypeScript types shared across services & frontend
│   └── shared-python/           # Cross-service event schemas (Pydantic models)
├── docs/
│   ├── InFall_System_Design.md  # Long-term design (DO NOT MODIFY)
│   ├── ARCHITECTURE.md          # System as built
│   ├── CONVENTIONS.md           # Extended rules
│   ├── RUNBOOK.md               # How to run, test, debug
│   ├── PROGRESS.md              # Work log with evidence
│   ├── TODO.md                  # Deferred ideas
│   └── adr/                     # Architecture Decision Records
└── infra/                       # IaC (DO NOT MODIFY)
```

## Ground Rules

1. **Small, reviewable steps.** Ask before: adding infrastructure, datastores, or third-party services; adding heavy dependencies or upgrading major versions; deleting files; editing an applied migration; changing CI beyond adding web build/test steps.
2. **Write only the code the current scope needs.** No speculative abstractions, unused deps, dead code, or placeholder features. Deferred ideas → `docs/TODO.md`.
3. **Tooling:** `uv` for Python (never pip/poetry/conda), `npm` for web. Run lint, tests, and services through Makefile targets; if one is missing, add it.
4. **Quality gates before every commit:** `make lint` and `make test-unit`. Run `make test-integration` (needs Docker) before any push that touches DB or event code.
5. **Every endpoint and worker gets tests.** Unit tests need no Docker/network. Integration tests carry `@pytest.mark.integration`. No real LLM calls in tests.
6. **Evidence over claims.** Show raw output. Never write "expected" or "works" without proof. In docs, keep "verified (how)" separate from "written but not verified".
7. **Git:** Conventional Commits, one logical change per commit, no force-push or `--no-verify`. One agent per branch. Open PRs against `main`; do not merge.
8. **Migrations:** one new Alembic migration per schema change; never edit an applied one. Event schemas change additively; bump `event_version` for breaking changes.
9. **Secrets:** never print, log, commit, or put in the browser bundle. `.env` is git-ignored; keep `.env.example` current. Ask for credentials by variable name and wait.
10. **LLM provider neutrality.** Vendor-specific code in ONE adapter module (`packages/shared-python/src/shared_python/llm.py`). Neutral names everywhere else: `LLM_API_KEY`, `LLM_MODEL`, `LLM_DAILY_CAP`, `LLM_BASE_URL`. See [ADR 0002](docs/adr/0002-llm-provider-neutrality.md).
11. **Docs duty.** After each unit of work update: `PROGRESS.md`, `RUNBOOK.md`, `ARCHITECTURE.md`, `TODO.md`, ADRs, and this checklist.
12. **Security:** parameterized queries; render user text as text; httpOnly + SameSite=Lax cookies with CSRF; validate input lengths; CORS allowlist from env; rate-limit comments and summarize.
13. **Do not modify:** `docs/InFall_System_Design.*`, applied migrations, or `infra/`.
14. **Web UI:** all design tokens in `web/styles/tokens.css`, used only through the Tailwind theme; dark theme of deep teal, cream for focus and orange only for the reader's own things (votes, progress, saved); Plus Jakarta Sans via `next/font`; subtle motion that stops under `prefers-reduced-motion`; no UI libraries or icon packs (small inline SVG icons only); semantic HTML; reading content in one centered column (~760 px), page chrome up to 1120 px; plain labels; small components; server rendering preferred. See [ADR 0009](docs/adr/0009-visual-design-dark-teal.md) (supersedes the UI principles of [ADR 0003](docs/adr/0003-web-stack.md)); the reader, notes, streaks and assistant follow [ADR 0010](docs/adr/0010-reader-notes-streaks-assistant.md).

## Current Phase: feat/basic-website

- [x] Phase 0 — Orientation and plan
- [x] Phase 1 — Read-only site (fix issues, GET /papers, web skeleton)
- [x] Phase 2 — Auth (GitHub OAuth, sessions, login/logout)
- [x] Phase 3 — Votes and comments
- [x] Phase 4 — Summaries (hybrid flow, worker, featured job, UI)
- [x] Phase 5 — Hardening and handoff
- [x] Phase 6 — Product completion (Google sign-in, up/down votes, threaded comments, categories, LLM cap, web polish)
- [x] Phase 7.1 — New look: dark teal theme, brand font, subtle motion (ADR 0009)
- [x] Phase 7.2 — In-site PDF reader
- [x] Phase 7.3 — Highlights, notes and screenshot crops
- [x] Phase 7.4 — Reading streaks and stats
- [x] Phase 7.5 — AI helper (floating chat)
