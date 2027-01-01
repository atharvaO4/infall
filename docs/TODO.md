# TODO — Deferred Ideas

Items explicitly out of current scope. Do not build these without updating the scope.

## Features
- [ ] Impact / industry classification of papers
- [ ] Follow graph (follow authors, labs, topics)
- [ ] User profiles
- [ ] "My Field" and "Following" feed tabs
- [ ] X / HN / Reddit buzz enrichment and scoring
- [ ] Semantic search
- [ ] Blogs, articles, and non-arXiv sources (beyond `source_type` column)
- [ ] Video content
- [ ] Notifications
- [ ] Moderation tools and admin UI
- [ ] Email/password login (currently OAuth only)
- [x] Nested comment UI — done (ADR 0007)
- [x] Downvotes — done (ADR 0007)
- [ ] Comment editing
- [ ] Keyword search over titles and abstracts (before semantic search)
- [ ] Mobile apps
- [ ] Light theme (the site is dark-only since ADR 0009)
- [x] Reader, notes, streaks and AI helper — done (Phase 7.2–7.5, ADR 0010)
- [ ] Reader: old-style arXiv ids (`hep-th/9901001`) in the PDF proxy
- [ ] Reader: zoom control and keyboard page navigation; search inside the PDF
- [ ] Notes: edit a note; export notes as Markdown; notes across all papers on one page
- [ ] Assistant: give it the paper's full text (extract PDF text server-side) and show the sources it used
- [ ] Assistant: keep conversations between visits (they live in the page today)
- [ ] Streaks: reminders and a weekly summary (needs notifications)
- [ ] Internationalization (i18n)
- [ ] Analytics and telemetry
- [ ] Deployment and IaC (Terraform exists as placeholder)

## Technical
- [ ] Scheduled ingestion (cron or worker loop); `make ingest` is manual and fetches 10 papers per category
- [ ] Store the version-less arXiv ID (e.g. `2611.08478`) so a new version (`v2`) updates the paper instead of creating a second one; needs a data migration
- [ ] Unique index on `users.username` (uniqueness is enforced in the sign-in code today; existing rows must be checked for duplicates first)
- [ ] Lint `tests/` with ruff in `make lint` (only `src/` is linted; tests have older style issues)
- [ ] Web unit tests (comment tree building, formatting helpers) — needs a test runner dependency
- [ ] Celery / Arq task queue for background processing
- [ ] Kafka migration from SQS/SNS
- [ ] Qdrant migration from pgvector
- [ ] S3 for PDF storage and for note screenshots (in Postgres `bytea` today, ADR 0010)
- [ ] Cache proxied PDFs server-side (each reader's browser caches them for a day today)
- [ ] OpenTelemetry instrumentation
- [ ] Sentry error tracking
- [ ] CDN and static asset optimization
- [ ] Database connection pooling (PgBouncer)
- [ ] Read replicas for feed queries
