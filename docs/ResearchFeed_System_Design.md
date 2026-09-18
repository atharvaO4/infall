ResearchFeed

A Social Feed for Research Papers

*System Design Document · MVP Scope · Production Tech Stack*

1\. Product Overview

ResearchFeed is a feed-based platform that ingests newly published
research papers, summarizes them in plain language, tags them with
likely industry/domain impact, and lets a community of researchers,
engineers, and scholars discuss, vote, and follow the work --- combining
the discovery of a news aggregator, the ranking of Reddit, and the
follow-graph and visual identity of Instagram.

1.1 Core Product Pillars

-   Ingestion & Summarization --- continuously pull new papers and
    generate short and long-form plain-language summaries.

-   Impact Classification --- tag each paper with the industries/domains
    it is likely to affect, with an explicit confidence score, framed as
    a prediction rather than a fact.

-   Community --- per-paper discussion threads with nested comments,
    similar to Reddit.

-   Voting & Ranking --- upvote/downvote papers; multiple ranked feeds
    (New, Hot/Trending, Following, My Field).

-   External Signal Enrichment --- pull \"buzz\" signal from X/Twitter,
    Hacker News, and Reddit to indicate real-world attention around a
    paper.

-   Social Graph & Profiles --- follow authors, labs, and topics; user
    profiles show reading history, publications, and saved papers.

2\. High-Level Architecture

The system is split into independent services connected by an event bus,
so ingestion, AI processing, and user-facing traffic can scale
independently. This is the single most important scalability decision:
paper ingestion and LLM summarization are bursty, CPU/GPU-bound, and can
be slow, while the read-facing feed and comments API must stay fast (p99
\< 200ms) regardless of what the pipeline is doing.

┌──────────────────────┐\
│ External Sources │\
│ arXiv / PubMed / S2 │\
│ X / HN / Reddit APIs │\
└──────────┬───────────┘\
│ poll / webhook\
▼\
┌──────────────────────┐\
│ Ingestion Service │ (scheduled workers)\
└──────────┬───────────┘\
│ publish \"paper.discovered\"\
▼\
┌──────────────────────┐\
│ Event Bus │ (Kafka / SQS+SNS)\
└───┬─────────┬────────┘\
┌──────────────┘ └───────────────┐\
▼ ▼\
┌────────────────────┐ ┌────────────────────┐\
│ AI Processing │ │ Buzz/Signal │\
│ Pipeline │ │ Enrichment Worker │\
│ (summarize, embed, │ │ (X, HN, Reddit) │\
│ classify impact) │ └──────────┬─────────┘\
└──────────┬──────────┘ │\
│ writes │ writes\
▼ ▼\
┌─────────────────────────────────────────────────────────────┐\
│ Primary Data Layer │\
│ Postgres (papers, users, votes, comments, follows) │\
│ Vector DB / pgvector (embeddings for similarity + search) │\
│ Object storage (raw PDFs, extracted figures) │\
│ Redis (feed cache, rate limits, session cache) │\
└───────────────────────────┬────────────────────────────────┘\
│\
▼\
┌──────────────────────┐\
│ API Gateway / BFF │ (REST/GraphQL)\
└──────────┬───────────┘\
│\
┌──────────────────────┴───────────────────────┐\
▼ ▼\
┌────────────────────┐ ┌────────────────────┐\
│ Web App (Next.js) │ │ Mobile clients │\
└────────────────────┘ └────────────────────┘

2.1 Why event-driven

-   Ingestion spikes (e.g. arXiv\'s daily bulk release) never block
    user-facing APIs.

-   Each consumer (summarizer, classifier, buzz-enrichment, search
    indexer) can retry, scale, and fail independently.

-   New downstream consumers (e.g. a future recommendation model) can
    subscribe to \"paper.discovered\" or \"paper.summarized\" events
    without touching the ingestion code.

3\. Core Services

3.1 Ingestion Service

Scheduled workers poll arXiv API, Semantic Scholar API, and PubMed/PMC
on a cron schedule (e.g. every 1--4 hours), plus optional webhook/RSS
listeners where available.

-   Deduplicates by DOI / arXiv ID before publishing an event.

-   Stores raw metadata immediately; PDF text extraction happens
    asynchronously in the processing pipeline.

-   Idempotent by design --- replaying the same source twice must not
    create duplicate papers or duplicate events.

3.2 AI Processing Pipeline

Triggered by \"paper.discovered\" events. Split into stages so a failure
in one stage doesn\'t block the others:

-   Text extraction --- pull full text/figures from the PDF where
    accessible.

-   Summarization --- generate a one-line hook and a longer
    plain-language summary via LLM.

-   Embedding --- generate a vector embedding for similarity search and
    clustering.

-   Impact classification --- LLM + embedding-similarity hybrid to tag
    likely affected industries/domains with a confidence score.

-   All AI stages are queued jobs with retries and dead-letter queues
    --- LLM calls fail, rate-limit, and time out, and the system must
    not lose a paper because one call failed.

-   Cost control: not every paper gets the expensive full-text pipeline.
    A cheap first-pass score (venue, author reputation, citation
    velocity, keyword match) decides which papers get deep processing
    immediately vs. lazily on first user view.

3.3 Buzz / Signal Enrichment Worker

Periodically searches X, Hacker News, and Reddit APIs for mentions of a
paper (by title, DOI, or arXiv link) and computes a synthesized \"buzz
score\" plus optional short synthesized notes (never verbatim
reproduction of posts) such as notable accounts discussing it or
recurring themes in the discussion.

3.4 Feed & Ranking Service

-   Maintains multiple ranked views: New, Hot/Trending (votes decayed by
    time, Reddit/HN-style), My Field (domain-filtered), Following
    (follow-graph filtered).

-   One shared ranking function; each tab differs only in its candidate
    set, not its scoring logic.

-   Feed pages are cached (Redis) and invalidated incrementally rather
    than recomputed on every request.

3.5 Community Service

-   Per-paper nested comment threads, upvote/downvote on both papers and
    comments.

-   Rate limiting and basic anomaly detection on voting to deter vote
    manipulation from day one.

-   Moderation primitives from the start: report button, shadow-ban
    capability, spam heuristics --- bolting this on later is far more
    expensive.

3.6 Social Graph & Profile Service

-   Follow authors, labs, or topics; user profile shows saved papers,
    reading history, and (optionally) their own publications.

-   Onboarding flow captures 3--5 field interests and suggested follows
    to solve the cold-start problem for new users.

3.7 Search Service

-   Hybrid search: keyword (Postgres full-text or OpenSearch) + semantic
    (vector similarity) for \"find papers like this.\"

3.8 API Gateway / BFF

-   Single entry point for clients; handles auth, rate limiting, request
    shaping (GraphQL or REST) so the web/mobile clients aren\'t coupled
    to internal service boundaries.

4\. Data Architecture

  -----------------------------------------------------------------------
  **Store**             **Used for**             **Notes**
  --------------------- ------------------------ ------------------------
  PostgreSQL            Papers, users, votes,    Source of truth; read
                        comments, follows, auth  replicas for feed reads

  pgvector or Qdrant    Paper embeddings         Similarity search,
                                                 \"related papers,\"
                                                 clustering for impact
                                                 tagging

  Redis                 Feed cache, rate limits, Sub-millisecond reads
                        sessions, job locks      for hot feed pages

  S3-compatible object  Raw PDFs, extracted      Cheap, durable,
  storage               figures/cards            CDN-fronted for images

  OpenSearch (optional, Full-text keyword search Only if Postgres
  Phase 2)                                       full-text search stops
                                                 scaling

  Kafka or SQS/SNS      Event bus between        SQS/SNS is simpler to
                        services                 run early; Kafka if
                                                 event volume/replay
                                                 needs grow
  -----------------------------------------------------------------------

5\. Scalability & Reliability Principles

-   Stateless services behind load balancers, horizontally scaled
    independently by load profile (API pods scale on request rate;
    worker pods scale on queue depth).

-   Read/write separation --- feed and comment reads hit Postgres read
    replicas or Redis cache; writes go to primary.

-   Backpressure --- ingestion and enrichment workers are decoupled from
    the API by the queue, so a slow LLM provider degrades processing
    latency, not user-facing latency.

-   Idempotency keys on all write paths (ingestion, votes) to make
    retries safe.

-   Graceful degradation --- if the impact-classification or
    buzz-enrichment stage is down, papers still appear in the feed with
    a basic summary; enrichment fills in asynchronously.

-   Multi-AZ database and cache deployment with automated failover;
    backups tested with periodic restore drills, not just taken.

6\. MVP Feature Set (Phase 1)

Goal of the MVP: validate that people will actually read and vote on
AI-summarized papers before investing in the social graph, buzz
enrichment, or industry-impact modeling.

  -----------------------------------------------------------------------
  **Feature**            **Scope**
  ---------------------- ------------------------------------------------
  Ingestion              arXiv only (cs.\*, plus 2-3 other categories);
                         poll every few hours

  Summarization          One-line hook + short plain-language summary per
                         paper

  Feed                   New and Hot/Trending only; no personalization
                         yet

  Voting                 Upvote/downvote on papers

  Comments               Flat or lightly-nested comments per paper

  Auth                   Email + OAuth (Google/GitHub) sign-in

  Paper detail page      Full summary, link to original, vote and comment
                         UI
  -----------------------------------------------------------------------

6.1 Explicitly Out of Scope for MVP

-   Industry/domain impact classification

-   X/HN/Reddit buzz enrichment

-   Follow graph, profiles, \"My Field\"/\"Following\" tabs

-   Mobile apps (responsive web first)

6.2 Phase 2

-   Profiles, follow graph, My Field / Following feed tabs, onboarding
    flow

-   Nested threaded comments, moderation tooling

-   Semantic search and \"related papers\"

6.3 Phase 3

-   Industry-impact classification with confidence scoring

-   X / Hacker News / Reddit buzz signal enrichment

-   Richer visual paper cards (auto-extracted key figure), mobile apps

7\. Production-Grade Tech Stack

  --------------------------------------------------------------------------
  **Layer**            **Choice**                  **Why**
  -------------------- --------------------------- -------------------------
  Backend              Python 3.12 + FastAPI       Async-native, strong
  language/framework                               typing support, best
                                                   ecosystem for the LLM/ML
                                                   pipeline and the web API
                                                   in one language

  Python tooling       uv (dependency + venv       uv replaces
                       management), ruff           pip/poetry/pyenv with one
                       (lint+format), mypy (strict fast tool; ruff+mypy are
                       typing)                     the current standard for
                                                   fast, strict Python CI

  Task queue / workers Celery or Arq with          Async job processing for
                       Redis/SQS broker            ingestion, summarization,
                                                   classification

  Event bus            Amazon SQS + SNS (MVP) →    Start managed/simple;
                       Kafka (scale)               move to Kafka only once
                                                   event volume or replay
                                                   needs justify the ops
                                                   cost

  Primary database     PostgreSQL 16 (managed,     Relational integrity for
                       e.g. RDS/Cloud SQL)         votes/comments/follows;
                                                   pgvector extension covers
                                                   embeddings early

  Cache                Redis (managed, e.g.        Feed caching, rate
                       ElastiCache)                limiting, session store

  Object storage       S3 (or GCS) +               PDFs, extracted images,
                       CloudFront/CDN              paper cards

  Frontend             Next.js (React) +           SSR for fast first paint
                       TypeScript, Tailwind CSS    on feed pages, strong
                                                   ecosystem for
                                                   infinite-scroll feeds

  Mobile (Phase 3)     React Native or Expo        Shares logic/types with
                                                   the Next.js web client

  Auth                 Auth0, Clerk, or            Avoid building auth
                       self-hosted (NextAuth +     in-house early; migrate
                       Postgres)                   later only if needed

  LLM provider         Anthropic API (Claude) via  Wrapper layer lets you
                       a provider-agnostic wrapper swap/mix models without
                                                   rewriting the pipeline

  Search               Postgres full-text (MVP) →  Don\'t stand up a search
                       OpenSearch (scale)          cluster before you need
                                                   one

  Vector store         pgvector (MVP) → Qdrant     Keeps infra minimal
                       (scale)                     early; migrate only if
                                                   latency/scale demands it

  Infra / IaC          Terraform + Docker +        Fargate/ECS is lower-ops
                       Kubernetes (or ECS Fargate  for MVP; move to k8s once
                       for MVP)                    team/scale justify it

  CI/CD                GitHub Actions              Lint, type-check, test,
                                                   build, deploy on every PR
                                                   and merge

  Observability        OpenTelemetry +             Traces across the
                       Grafana/Loki/Tempo or       event-driven pipeline are
                       Datadog                     essential for debugging
                                                   async failures

  Error tracking       Sentry                      Catches both frontend and
                                                   backend exceptions with
                                                   release tracking
  --------------------------------------------------------------------------

8\. Senior-Engineer Practices to Bake In From Day One

8.1 Repository & dependency hygiene

-   uv for all Python dependency management and virtualenvs (uv init, uv
    add, uv run) --- no pip/poetry mixing.

-   Pinned lockfiles (uv.lock, package-lock.json) committed to the repo;
    Renovate or Dependabot for automated update PRs.

-   Pre-commit hooks running ruff, mypy, and basic tests before every
    commit.

8.2 Testing

-   Testing pyramid: unit tests for business logic (pytest), integration
    tests for API+DB (testcontainers or a Dockerized Postgres), a small
    number of end-to-end tests for critical user flows (vote, comment,
    feed load).

-   Contract tests between services that communicate over the event bus,
    so a schema change in the ingestion service is caught before it
    breaks the processing pipeline.

8.3 Code review & branching

-   Trunk-based development with short-lived feature branches and
    required PR review.

-   Conventional Commits (feat:, fix:, chore:, etc.) so changelogs and
    semantic versioning can be automated.

8.4 Observability & operability

-   Structured JSON logging with request/trace IDs propagated across
    service boundaries.

-   Dashboards and alerts on queue depth, LLM error rate, and p99 API
    latency --- not just server CPU/memory.

-   Runbooks for common failure modes (LLM provider outage, ingestion
    source down, queue backlog).

8.5 Working with AI coding agents (Claude Code, opencode, etc.)

-   An AGENTS.md (or CLAUDE.md) file at the repo root that tells any
    coding agent: project structure, how to run tests, coding
    conventions, and what NOT to touch (e.g. migrations without review).

-   Small, reviewable PRs even when generated by an agent --- the agent
    should be instructed to stop and ask before large multi-file
    refactors.

-   Agents should run the same lint/type/test commands humans do (via uv
    run / Makefile targets), not invent their own workflow.

9\. Suggested Milestone Timeline

  -----------------------------------------------------------------------
  **Milestone**       **Deliverable**
  ------------------- ---------------------------------------------------
  Week 1-2            Repo scaffold, CI pipeline, Postgres schema, arXiv
                      ingestion working end-to-end

  Week 3-4            Summarization pipeline, paper detail page, basic
                      feed (New)

  Week 5-6            Voting, Hot/Trending ranking, auth, deploy MVP to
                      staging

  Week 7-8            Closed beta, comments, moderation basics,
                      production deploy

  Phase 2 (Month 3-4) Profiles, follow graph, My Field/Following tabs,
                      semantic search

  Phase 3 (Month 5+)  Impact classification, buzz enrichment, mobile app
  -----------------------------------------------------------------------

10\. Companion Document

A separate prompt (\"agent-scaffold-prompt.md\") is provided alongside
this document. It is written to be pasted directly into a terminal
coding agent (e.g. opencode, Claude Code) inside VS Code to scaffold the
initial repository --- folder structure, tooling config, AGENTS.md, and
starter services --- matching the architecture and stack described
above.
