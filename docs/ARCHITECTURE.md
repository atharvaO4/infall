# Architecture (As Built)

> This documents what is actually implemented. For the long-term vision, see `docs/InFall_System_Design.md`.

## Overview

InFall is currently in MVP / scaffolding stage. The system has three Python services and a placeholder web frontend, backed by Postgres (pgvector), Redis, and LocalStack (SNS/SQS).

```
┌─────────────┐     ┌──────────────┐     ┌────────────────┐
│  arXiv API  │────▶│  Ingestion   │────▶│  SNS/SQS       │
│  (external) │     │  Service     │     │  (LocalStack)  │
└─────────────┘     └──────┬───────┘     └───────┬────────┘
                           │                     │
                           ▼                     ▼
                    ┌──────────────┐     ┌────────────────┐
                    │  Postgres    │     │  Processing    │
                    │  (papers)    │◀────│  Service       │
                    └──────┬───────┘     │  (stub)        │
                           │             └────────────────┘
                           ▼
                    ┌──────────────┐
                    │  API Service │
                    │  (FastAPI)   │
                    │  GET /health │
                    └──────────────┘
```

## Services

### Ingestion (`services/ingestion`)
- Polls arXiv API for papers in cs.AI, cs.LG, cs.CL
- Parses Atom XML responses
- Deduplicates by `arxiv_id` against Postgres
- Inserts new papers and publishes `paper.discovered` events to SNS
- Entry point: `python -m infall_ingestion.main`

### Processing (`services/processing`)
- Consumes `paper.discovered` events from SQS
- **Currently a stub**: logs event details, no summarization
- Entry point: `python -m infall_processing.main`

### API (`services/api`)
- FastAPI application
- Single endpoint: `GET /health` → `{"status": "ok"}`
- Owns Alembic migrations for the database schema

## Shared Packages

### `packages/shared-python`
- `PaperDiscoveredEvent` — Pydantic model (versioned, frozen)
- `event_bus` — SNS/SQS setup, publish, consume helpers

### `packages/shared-types`
- Placeholder for TypeScript types (empty)

## Database

PostgreSQL 16 with pgvector extension.

### `papers` table (migration `819cee6461ec`)
| Column | Type | Notes |
|---|---|---|
| id | BIGINT (identity) | PK |
| arxiv_id | VARCHAR(50) | Unique |
| title | TEXT | |
| authors | TEXT[] | |
| abstract | TEXT | |
| categories | TEXT[] | GIN index |
| submitted_date | TIMESTAMPTZ | B-tree index |
| pdf_url | TEXT | |
| doi | TEXT | Nullable |
| event_version | INTEGER | Default 1 |
| created_at | TIMESTAMPTZ | server default now() |
| updated_at | TIMESTAMPTZ | server default now() |

## Event Bus

- SNS topic: `paper-discovered`
- SQS queue: `paper-discovered-queue` (subscribed to topic)
- Raw message delivery enabled
- LocalStack for local development

## Infrastructure

Docker Compose provides Postgres, Redis, and LocalStack. See `docker-compose.yml`.
