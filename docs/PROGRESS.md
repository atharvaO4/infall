# Progress Log

## 2026-11-07 — Phase 0: Orientation

### What changed
- Discarded uncommitted work from previous agent on `main` (Groq-specific processing service, module-level `load_dotenv()`, untracked migration).
- Created branch `feat/basic-website` from clean `main`.
- Rewrote `AGENTS.md` with updated ground rules (see Part A).
- Created project documentation: `CONVENTIONS.md`, `PROGRESS.md`, `RUNBOOK.md`, `ARCHITECTURE.md`, `TODO.md`.
- Created ADRs: 0001 (hybrid summarization), 0002 (LLM neutrality), 0003 (web stack), 0004 (auth), 0005 (hot ranking).
- Verified existing state: lint passes, unit tests fail (integration tests lack markers).

### Files touched
- `AGENTS.md` — rewritten
- `docs/CONVENTIONS.md` — new
- `docs/PROGRESS.md` — new (this file)
- `docs/RUNBOOK.md` — new
- `docs/ARCHITECTURE.md` — new
- `docs/TODO.md` — new
- `docs/adr/0001-hybrid-summarization.md` — new
- `docs/adr/0002-llm-provider-neutrality.md` — new
- `docs/adr/0003-web-stack.md` — new
- `docs/adr/0004-auth-approach.md` — new
- `docs/adr/0005-hot-ranking.md` — new

### Verification
- `git status`: clean tree on `main` before branch creation — verified
- `make lint`: all 3 services pass — verified
- `make test` (unit): ingestion integration tests fail without Docker (4 FAILED, 7 passed); api 1 passed; processing 4 passed 3 skipped — verified (known issue, will fix in Phase 1)
