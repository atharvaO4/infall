# ADR 0005: Hot Ranking Formula

## Status
Accepted — `votes` now means the net score (upvotes minus downvotes), see [ADR 0007](0007-votes-and-threaded-comments.md).

## Context
The feed needs a "Hot" sort that surfaces papers with recent engagement. We need a formula computable in SQL at query time with no background job.

## Decision

### Formula
```
score = votes / (age_hours + 2) ^ 1.5
```

Where:
- `votes` = count of upvotes on the paper (0 if none)
- `age_hours` = hours since `submitted_date` (not `created_at` — we want the paper's actual date, not when we ingested it)
- `+ 2` prevents division-by-zero and gives new papers a brief grace period
- Ties broken by newest `submitted_date`

### Implementation
Computed in SQL at query time via a JOIN + ORDER BY expression:

```sql
SELECT p.*, COALESCE(v.vote_count, 0) AS votes,
       COALESCE(v.vote_count, 0) / POWER(EXTRACT(EPOCH FROM NOW() - p.submitted_date) / 3600 + 2, 1.5) AS hot_score
FROM papers p
LEFT JOIN (SELECT paper_id, COUNT(*) AS vote_count FROM votes GROUP BY paper_id) v
  ON p.id = v.paper_id
ORDER BY hot_score DESC, p.submitted_date DESC
LIMIT :limit OFFSET :offset
```

### Why no background job
- Simplicity: no cron, no stale scores, no cache invalidation
- Performance: acceptable for MVP scale (thousands of papers, not millions)
- The query uses an index on `submitted_date` for tie-breaking

### Denormalized vote count
We will NOT keep a denormalized `vote_count` column on `papers` for MVP. Reasons:
1. The JOIN is fast enough at MVP scale
2. Avoids consistency issues between `votes` table and cached count
3. Can add materialized view or trigger later if needed

## Consequences
- Hot ranking is always fresh — no stale scores
- No background infrastructure needed
- Performance may need attention if the votes table grows very large (add materialized view then)
