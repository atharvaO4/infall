"use client";

import { useState } from "react";
import { ApiError, castVote, redirectToLogin } from "@/lib/api";
import { signed } from "@/lib/format";
import type { VoteDirection } from "@/lib/types";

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

  const base =
    "inline-flex items-center justify-center px-2 py-1 rounded border text-xs font-medium disabled:text-gray-400";
  const idle = "border-gray-300 bg-white text-gray-700 hover:bg-gray-100";

  return (
    <div className="inline-flex items-center gap-2" aria-busy={busy}>
      <button
        type="button"
        onClick={() => vote("up")}
        disabled={busy}
        aria-pressed={direction === "up"}
        aria-label={direction === "up" ? "Remove upvote" : "Upvote"}
        title={`${upCount} upvotes`}
        className={`${base} ${direction === "up" ? "border-accent bg-accent text-white" : idle}`}
      >
        ▲ {upCount}
      </button>
      <span
        className="text-sm font-semibold text-gray-900 tabular-nums"
        aria-label={`Score ${signed(upCount - downCount)}`}
      >
        {signed(upCount - downCount)}
      </span>
      <button
        type="button"
        onClick={() => vote("down")}
        disabled={busy}
        aria-pressed={direction === "down"}
        aria-label={direction === "down" ? "Remove downvote" : "Downvote"}
        title={`${downCount} downvotes`}
        className={`${base} ${direction === "down" ? "border-gray-700 bg-gray-700 text-white" : idle}`}
      >
        ▼ {downCount}
      </button>
      {error && (
        <span role="alert" className="text-xs text-error">
          {error}
        </span>
      )}
    </div>
  );
}
