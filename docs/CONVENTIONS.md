# Conventions

Extended rules for all agents and contributors. AGENTS.md contains the concise list; this file has the detail.

## Python

- Python ≥ 3.12. Use `uv` for all dependency and environment management.
- Lint: `ruff check` + `mypy --strict`. Config lives in each service's `pyproject.toml`.
- Formatter: `ruff format`.
- No bare `pip`, `poetry`, or `conda` — ever.
- `load_dotenv()` may only be called inside `if __name__ == "__main__":` blocks or dedicated entry-point functions. Never at module level, never at import time. Use `find_dotenv()` and `override=False` so env vars set by CI or Docker are not clobbered.
- Integration tests use the `@pytest.mark.integration` marker. `make test-unit` runs with `-m "not integration"`.

## Web (Next.js / TypeScript)

- TypeScript strict mode. ESLint for linting.
- All design tokens (colors, font, spacing, radius, max-width) in `web/styles/tokens.css` as CSS custom properties, consumed by Tailwind config.
- System font stack, neutral grays, one accent color, light mode only.
- No dark mode, transitions, icon packs, images, illustrations, or UI component libraries.
- Semantic HTML (`header`, `nav`, `main`, `article`, `button`, `form`), visible focus states, labeled inputs.
- One centered column (~720 px max), fluid width on mobile.
- Server rendering preferred; client JS only where required (vote buttons, polling).
- No state-management library.

## LLM Provider Neutrality (Rule 10)

All vendor-specific code lives in ONE adapter module. The rest of the codebase, including tests, refers only to the neutral interface.

| Neutral name | Purpose |
|---|---|
| `LLM_API_KEY` | API credential |
| `LLM_MODEL` | Model identifier |
| `LLM_DAILY_CAP` | Max LLM calls per day |
| `LLM_BASE_URL` | Override endpoint (optional) |

No vendor or model family names appear outside the adapter module — not in env vars, comments, docs, or test code.

## Git

- Conventional Commits: `feat:`, `fix:`, `chore:`, `refactor:`, `docs:`, `test:`.
- One logical change per commit.
- No force-push, history rewriting, or `--no-verify`.
- One agent per branch at a time. Open PRs against `main`; do not merge.

## Secrets

- Never print, log, echo, commit, or paste a secret.
- `.env` is git-ignored. `.env.example` has empty placeholders and one-line comments.
- Browser bundle (`NEXT_PUBLIC_*`) is for non-secrets only.
- If a credential is needed, ask by variable name, state which file, and wait.
- If a secret is ever exposed in output, report immediately.

## Migrations

- One new Alembic migration per schema change.
- Never edit an already-applied migration.
- Event schemas change additively only; bump `event_version` for breaking changes.

## Security Basics

- Parameterized queries only.
- Render user text as text (no `dangerouslySetInnerHTML`).
- Session cookies: `httpOnly`, `SameSite=Lax`, CSRF protection on state-changing requests.
- Validate input lengths.
- CORS allowlist from env.
- Rate-limit comment posting and summarize requests.

## Documentation Duty

After each unit of work, update:

| Doc | What goes in it |
|---|---|
| `docs/PROGRESS.md` | Date, what changed, files, why, how verified (command + result) |
| `docs/RUNBOOK.md` | How to run, test, and debug |
| `docs/ARCHITECTURE.md` | The system as built |
| `docs/CONVENTIONS.md` | This file |
| `docs/TODO.md` | Deferred ideas |
| `docs/adr/NNNN-title.md` | Real decisions, numbered sequentially |
| `AGENTS.md` | Current-phase checklist |
