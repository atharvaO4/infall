"use client";

import { useState } from "react";
import { ApiError, castVote, redirectToLogin } from "@/lib/api";
import { signed } from "@/lib/format";
import type { VoteDirection } from "@/lib/types";
import { ChevronDownIcon, ChevronUpIcon } from "./icons";

interface VoteButtonProps {
  arxivId: string;
  initialUpCount: number;
  initialDownCount: number;
  initialDirection: VoteDirection | null;
}

/** Up/down vote control. Clicking your current direction again clears the vote. */
export function VoteButton({
  arxivId,
  initialUpCount,
  initialDownCount,
  initialDirection,
}: VoteButtonProps) {
  const [direction, setDirection] = useState(initialDirection);
  const [upCount, setUpCount] = useState(initialUpCount);
  const [downCount, setDownCount] = useState(initialDownCount);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function vote(next: VoteDirection) {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const res = await castVote(arxivId, next);
      setDirection(res.vote_direction);
      setUpCount(res.up_count);
      setDownCount(res.down_count);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        redirectToLogin();
        return;
      }
      setError("Vote not saved. Try again.");
    } finally {
      setBusy(false);
    }
  }

  const button =
    "w-10 h-10 inline-flex items-center justify-center rounded-full transition-colors disabled:text-ink-faint";
  const score = upCount - downCount;

  return (
    <div className="inline-flex items-center gap-2" aria-busy={busy}>
      <div
        className={`inline-flex items-center rounded-full border ${
          direction === "up" ? "border-orange-line bg-orange-subtle" : "border-line bg-surface"
        }`}
      >
        <button
          type="button"
          onClick={() => vote("up")}
          disabled={busy}
          aria-pressed={direction === "up"}
          aria-label={direction === "up" ? `Remove upvote (${upCount})` : `Upvote (${upCount})`}
          title={`${upCount} upvotes`}
          className={`${button} ${
            direction === "up" ? "text-orange-text" : "text-ink-muted hover:text-ink hover:bg-surface-hover"
          }`}
        >
          <ChevronUpIcon />
        </button>
        <span
          className={`min-w-6 px-1 text-center text-sm font-bold tabular-nums ${
            direction === "up" ? "text-orange-text" : "text-ink"
          }`}
          aria-label={`Score ${signed(score)}`}
        >
          {signed(score)}
        </span>
        <button
          type="button"
          onClick={() => vote("down")}
          disabled={busy}
          aria-pressed={direction === "down"}
          aria-label={direction === "down" ? `Remove downvote (${downCount})` : `Downvote (${downCount})`}
          title={`${downCount} downvotes`}
          className={`${button} ${
            direction === "down" ? "text-ink bg-surface-strong" : "text-ink-muted hover:text-ink hover:bg-surface-hover"
          }`}
        >
          <ChevronDownIcon />
        </button>
      </div>
      {error && (
        <span role="alert" className="text-xs text-error">
          {error}
        </span>
      )}
    </div>
  );
}
