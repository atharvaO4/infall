# AGENTS.md — ResearchFeed Agent Instructions

## Project Summary

ResearchFeed is a social feed platform for research papers: ingestion → LLM summarization → industry-impact tagging → Reddit-style voting/comments → Instagram-style follow graph and profiles. The **source of truth** for architecture, MVP scope, and tech stack is [docs/ResearchFeed_System_Design.md](docs/ResearchFeed_System_Design.md) (the Markdown version; the `.docx` is for humans only). Current phase: **Phase 1 / MVP, scaffolding stage**.

## Repository Structure

```
researchfeed/
├── README.md                    # Project overview, links to design doc
├── AGENTS.md                    # This file — read first in every session
├── pyproject.toml               # Root uv workspace config
├── .github/workflows/           # GitHub Actions CI/CD pipelines
├── infra/terraform/             # Infrastructure as Code (Terraform)
├── services/
│   ├── ingestion/               # arXiv polling → "paper.discovered" events
│   ├── processing/              # AI pipeline: text extraction → summarization → embedding
│   └── api/                     # API Gateway/BFF + Feed/Ranking + Community (votes, comments)
│                                # NOTE: Merges design doc's Feed & Ranking Service (§3.4) and
│                                # Community Service (§3.5) into one deployable for MVP.
│                                # This is intentional, not an oversight. See ADR when created.
├── web/                         # Next.js (React) frontend
├── packages/
│   ├── shared-types/            # TypeScript types shared across services & frontend
│   └── shared-python/           # Cross-service event schemas (Pydantic models).
│                                # Currently: PaperDiscoveredEvent. Any new service consuming
│                                # or publishing an event MUST depend on this package rather
│                                # than redefining the schema locally.
└── docs/adr/                    # Architecture Decision Records
```

## Ground Rules

1. **Small, reviewable steps** — Anything touching >5 files or adding new architecture (new service, datastore, external dependency) needs explicit confirmation first.
2. **Use `uv` for all Python dependency/env management** — Never bare `pip`, `poetry`, or `conda`.
3. **Run lint/type-check/tests only via Makefile targets** (`make lint`, `make test`, `make typecheck`) once they exist — Never invent ad hoc commands.
4. **Conventional Commits** — `feat:`, `fix:`, `chore:`, `refactor:`, `docs:`, `test:` — one logical change per commit.
5. **Every new endpoint or worker needs a test before it's done.**
6. **Stop and ask before:**
   - Editing already-applied DB migrations
   - Deleting files
   - Changing CI/CD config
   - Upgrading a major dependency

## Current Phase: Phase 1 / MVP, Scaffolding Stage

MVP Feature Checklist (from design doc §6):

- [ ] Ingestion — arXiv only (cs.\*, plus 2-3 categories), poll every few hours
- [ ] Summarization — one-line hook + short plain-language summary per paper
- [ ] Feed — New and Hot/Trending only; no personalization
- [ ] Voting — upvote/downvote on papers
- [ ] Comments — flat or lightly-nested comments per paper
- [ ] Auth — email + OAuth (Google/GitHub) sign-in
- [ ] Paper detail page — full summary, link to original, vote and comment UI

**Explicitly OUT of MVP scope:** impact classification, buzz enrichment (X/HN/Reddit), follow graph/profiles/My Field/Following tabs, mobile apps, semantic search.

## Do NOT

- Add new infrastructure (databases, queues, external APIs) without flagging it first
- Touch already-applied DB migrations
- Commit secrets, `.env` files, or any credentials
- Invent new workflow commands — use Makefile targets
- Make large multi-file refactors without asking