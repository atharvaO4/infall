# ADR 0002: LLM Provider Neutrality

## Status
Accepted. Amended by [ADR 0010](0010-reader-notes-streaks-assistant.md): the adapter module moved to `packages/shared-python/src/shared_python/llm.py` so the API's reading assistant can use it; `services/processing/.../llm_adapter.py` now only re-exports it.

## Context
The project started with Groq as the LLM provider. The vendor may change. Hard-coding vendor names throughout the codebase creates coupling and makes switching costly.

## Decision
1. All vendor-specific code (SDK import, request format, model identifiers) lives in ONE adapter module: `packages/shared-python/src/shared_python/llm.py` (originally `services/processing/src/infall_processing/llm_adapter.py`, see ADR 0010).
2. The adapter exposes a small interface: `summarize(title: str, abstract: str) -> SummaryResult` where `SummaryResult` has `hook`, `summary`, `success`, `error`.
3. Everything else — including tests, config, env vars, comments, and docs — uses neutral names only:
   - `LLM_API_KEY` (not `GROQ_API_KEY`)
   - `LLM_MODEL` (not `GROQ_MODEL`)
   - `LLM_DAILY_CAP`
   - `LLM_BASE_URL` (optional, for custom endpoints)
4. Tests mock the adapter interface, never the vendor SDK.
5. No vendor or model family name appears outside the adapter module.

## Consequences
- Switching providers requires changing only the adapter module and the env var values
- Tests are provider-independent
- `.env.example` uses neutral variable names
