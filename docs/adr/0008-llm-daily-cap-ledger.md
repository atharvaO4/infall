# ADR 0008: Enforcing LLM_DAILY_CAP with a Postgres Counter

## Status
Accepted

## Context
`LLM_DAILY_CAP` (ADR 0001, ADR 0002) was documented as the global budget on LLM calls but was
not enforced anywhere. A cost control that does not run is a liability. It must hold across
several worker processes and survive restarts.

## Decision
- New table `llm_usage(day DATE PRIMARY KEY, calls INT)`, one row per UTC day.
- Before each LLM call the worker runs one statement:
  `INSERT … VALUES (today, 1) ON CONFLICT (day) DO UPDATE SET calls = calls + 1 WHERE calls < :cap RETURNING calls`.
  A returned row means the call is reserved; no row means the cap is reached.
- When the cap is reached the paper is marked `failed` (not left `pending`), so readers see a
  retry button instead of a spinner. No reservation is taken when the adapter is not configured.
- The check lives in the worker, not in `llm_adapter.py`, which stays vendor-only (ADR 0002).

### Alternatives considered
- **Redis `INCR` with expiry** — equally atomic, but would add a Redis client dependency to the
  processing service, which otherwise does not use Redis.
- **In-process counter** — wrong with more than one worker and reset on every restart.

## Consequences
- A reservation is spent even if the call then fails; the cap counts attempts, which is the
  safer reading for a cost limit.
- The schema is owned by the API's Alembic migrations like every other table.
