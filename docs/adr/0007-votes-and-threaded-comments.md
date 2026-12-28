# ADR 0007: Up/Down Votes and Threaded Comments

## Status
Accepted — amends the vote definition in [ADR 0005](0005-hot-ranking.md).

## Context
The MVP shipped upvote-only voting and flat comments. Readers asked to signal weak papers and
to reply to each other. Both were listed as deferred in `docs/TODO.md`.

## Decision

### Votes
- `votes.value` is `1` (up) or `-1` (down), enforced by the database check constraint
  `ck_votes_value`, plus the existing unique `(user_id, paper_id)`.
- `POST /papers/{arxiv_id}/vote?direction=up|down`: voting your current direction again clears
  the vote; voting the other direction flips it. Implemented as a conditional
  `DELETE … RETURNING` followed, only if nothing was cleared, by
  `INSERT … ON CONFLICT (user_id, paper_id) DO UPDATE`. Concurrent clicks therefore never raise
  a unique-violation (verified by an integration test firing parallel requests).
- APIs return `vote_score` (sum of values), `up_count`, `down_count`, and the viewer's
  `user_vote_direction`.
- **Hot ranking uses the net score**: `vote_score / (age_hours + 2)^1.5`. A paper with a negative
  score sinks below unvoted papers of the same age.

### Comments
- Replies use the existing `comments.parent_id`. The API returns the whole list oldest-first
  (default 500, max 1000) and the browser builds the tree; parents always precede replies.
- Deleting a comment **with** replies soft-deletes it (`deleted_at` set, `body` cleared); the
  API serializes it as a tombstone (`is_deleted: true`, no author, empty body). Deleting a
  comment **without** replies removes the row. Previously the `ON DELETE CASCADE` on
  `parent_id` would have silently deleted other people's replies.
- Comment counts exclude tombstones. Replies to a tombstone are rejected (404).

## Consequences
- The feed shows score and up/down counts; the hot query cost is unchanged (same aggregate).
- Tombstones stay in the table; they are small and keep threads readable.
