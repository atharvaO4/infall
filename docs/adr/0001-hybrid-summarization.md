# ADR 0001: Hybrid Summarization and Featured Selection

## Status
Accepted

## Context
The system needs paper summaries (one-line hook + plain-language summary). Summarizing every ingested paper automatically is expensive and wasteful — most papers won't be viewed. But having zero summaries on first visit makes the site feel empty.

## Decision

### Hybrid model
1. **Featured papers**: A manually-triggered job (`make featured`) selects up to N papers per category (default 5, newest first, unsummarized) and marks them `is_featured = true`. These are summarized proactively. The job reserves at most ~10% of the daily LLM cap.
2. **On-demand summaries**: Any logged-in user can click "Summarize" on a paper. The API claims the paper atomically (conditional UPDATE: set `summary_status = 'pending'` WHERE status is `'none'` or `'failed'`). Only the winning request publishes a `summarize.requested` event. Results are cached — subsequent visitors see the summary with no LLM call.

### Summary status lifecycle
`none` → `pending` → `ready` | `failed`

### Columns added to `papers`
- `summary_status` (VARCHAR, default `'none'`): none | pending | ready | failed
- `summary_model` (TEXT, nullable): which model produced the summary
- `summary_prompt_version` (INTEGER, nullable): prompt version for reproducibility
- `is_featured` (BOOLEAN, default false)
- `source_type` (VARCHAR, default `'arxiv'`): future-proofing for non-arXiv sources

### Limits
- Per-user daily limit (default 10, configurable via `SUMMARIZE_USER_DAILY_LIMIT`)
- Global daily LLM cap (existing, via `LLM_DAILY_CAP`)
- Worker enforces both; API returns clear errors

### What stops
The existing `paper.discovered` consumer no longer auto-summarizes. It only logs events. Summarization is triggered exclusively by `summarize.requested` events.

## Consequences
- Users see summaries for featured papers immediately
- Popular papers get summarized on demand — cost scales with interest
- Cold papers never waste LLM budget
- `is_featured` can later drive a "Featured" section in the feed
