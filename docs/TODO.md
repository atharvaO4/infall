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
- [ ] Nested comment UI (DB supports it; UI is flat)
- [ ] Downvotes (upvote-only for MVP)
- [ ] Mobile apps
- [ ] Dark mode
- [ ] Internationalization (i18n)
- [ ] Analytics and telemetry
- [ ] Deployment and IaC (Terraform exists as placeholder)

## Technical
- [ ] Celery / Arq task queue for background processing
- [ ] Kafka migration from SQS/SNS
- [ ] Qdrant migration from pgvector
- [ ] S3 for PDF storage
- [ ] OpenTelemetry instrumentation
- [ ] Sentry error tracking
- [ ] CDN and static asset optimization
- [ ] Database connection pooling (PgBouncer)
- [ ] Read replicas for feed queries
