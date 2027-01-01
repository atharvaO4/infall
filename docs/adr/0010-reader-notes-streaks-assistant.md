# ADR 0010: In-Site Reader, Private Notes, Reading Streaks and the Reading Assistant

## Status
Accepted

## Context
Phase 7 turns InFall from a feed into a place to read. The owner asked for:
- a PDF preview inside the site with clean scrolling;
- bookmarks, highlights, notes and screenshot crops saved with the notes;
- reading streaks that count both time spent and how far a paper was read;
- a floating "gel" assistant that can be dragged anywhere, for now a single LLM chat.

Constraints: no new infrastructure or datastores without asking (AGENTS.md rule 1), LLM
vendor code in one module (ADR 0002), a shared LLM budget (ADR 0008), no UI libraries or
icon packs (rule 14).

## Decision

### 1. Reader: PDF.js in the browser, PDFs proxied by the API
- Pages are drawn with **`pdfjs-dist`** (the one new web dependency; Apache-2.0, no
  runtime dependencies). It is imported lazily, only on the reader page.
- PDF.js's worker file is copied from `node_modules` into `web/public/pdfjs/` before
  `dev` and `build` (`web/scripts/copy-pdf-worker.mjs`, git-ignored). Bundling it through
  webpack breaks the production minifier.
- Browsers cannot fetch arXiv PDFs into our page (no CORS), so **`GET /papers/{id}/pdf`**
  fetches them. The upstream URL is built only from a validated new-style arXiv id of a
  paper already in the database; redirects are followed manually and only to `https` on
  arXiv hosts; responses must be `application/pdf`, start with `%PDF` and be at most
  40 MB. Responses are cacheable for a day. Old-style ids (with `/`) are not supported yet.
- Pages render only within about two screens of the viewport and release their canvas
  when they scroll away, so long papers stay light. A PDF.js text layer makes text
  selectable. The reader has its own full-width layout (Next.js route group
  `(reader)`); every other page keeps the site shell (`(site)`).

### 2. Notes: one `annotations` table in Postgres
- Kinds: `bookmark` (a page), `highlight` (quote + colour + rectangles in page-relative
  0–1 units, so they survive any zoom), `note` (text and/or a screenshot).
- Screenshot crops are cut from the rendered page canvas in the browser, scaled to at most
  1200 px wide, sent as base64 JPEG/PNG and stored in a deferred `bytea` column (checked
  signature, at most 2 MB). **Why Postgres and not object storage:** no new service, and
  the expected volume (a few crops per paper per reader) is small. Moving images to S3
  stays in TODO for when volume grows.
- Annotations are private: every read, delete and image request checks the owner, and
  someone else's id answers 404. Limits: 120 new annotations per user per 10 minutes,
  500 per user per paper, text length caps, at most 60 rectangles per highlight.

### 3. Streaks: heartbeats into two small tables
- While the reader is open, visible and the person has interacted in the last minute,
  the browser counts seconds and sends **`POST /reading/heartbeat`** about every 30 s
  (and with `keepalive` when the tab hides). It carries the paper, the furthest progress
  (share of the paper scrolled through), the current page and the reader's **local date**.
- The server credits at most the wall-clock time since the user's previous heartbeat
  (+5 s slack), at most 120 s per beat and 24 h per day, so time cannot be inflated by
  replaying requests. The local date must be within one day of the server's UTC date.
- `reading_progress (user, paper)` keeps time, furthest progress and last page (the reader
  resumes there). `reading_days (user, day)` keeps seconds and the best progress that day.
- **A day counts** when the reader read at least their goal minutes **and** reached their
  goal percentage of at least one paper (defaults 20 minutes and 40%, stored on `users`,
  editable on `/stats`). Goals re-judge past days. The current streak includes today once
  today is done and is not broken by an unfinished today.

### 4. Reading assistant: one API endpoint, the shared adapter and budget
- The LLM adapter moved from `services/processing` to **`packages/shared-python/
  shared_python/llm.py`** so the API can use it; processing re-exports it. It is still the
  only module with vendor details (ADR 0002 amended).
- **`POST /assistant/chat`** (login + CSRF) sends a system prompt, the open paper's title,
  authors, abstract and InFall summary, an optional selected passage and up to 10 earlier
  turns. It answers in plain text; the web shows replies as text, never HTML.
- Each question takes one call from the shared `LLM_DAILY_CAP` through the same atomic
  upsert as the worker (ADR 0008), after a per-user Redis limit (`ASSISTANT_RATE_LIMIT`,
  default 20 per 10 minutes). Not configured → 503, limits → 429, provider error → 502.
- The gel is a client component in the root layout: draggable with pointer events,
  snaps to the nearest side, remembers its spot in `localStorage`, steps aside from the
  notes drawer, wobbles (CSS `border-radius` keyframes, faster while text is selected) and
  stops moving under `prefers-reduced-motion`. "Ask InFall" in the reader's selection
  toolbar sends the passage to it.

## Consequences
- One new web dependency (`pdfjs-dist`, ~10 kB on first load of the reader; the rest is
  loaded on demand). No new services or datastores.
- The API now makes outbound requests to arXiv and to the LLM provider; both have
  timeouts, size limits and clear error responses.
- Screenshot bytes live in Postgres; backups grow with use. Image list queries never load
  the bytes.
- The assistant only sees the abstract and summary, not the full text; it says so. Full
  text context (extracting PDF text server-side) is a follow-up in TODO.
