"use client";

import { useState } from "react";
import { getLoginUrl, toggleVote } from "@/lib/api";

interface VoteButtonProps {
  arxivId: string;
  initialVoted: boolean;
  initialCount: number;
}

export function VoteButton({ arxivId, initialVoted, initialCount }: VoteButtonProps) {
  const [voted, setVoted] = useState(initialVoted);
  const [count, setCount] = useState(initialCount);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function handleVoteClick() {
    if (loading) return;
    setLoading(true);
    setErrorMsg(null);

    try {
      const res = await toggleVote(arxivId);
      setVoted(res.voted);
      setCount(res.vote_count);
    } catch (err: unknown) {
      if (err instanceof Error && err.message === "unauthorized") {
        window.location.href = getLoginUrl(`/papers/${encodeURIComponent(arxivId)}`);
        return;
      }
      setErrorMsg("Failed to vote. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="inline-flex flex-col items-start">
      <button
        type="button"
        onClick={handleVoteClick}
        disabled={loading}
        aria-pressed={voted}
        className={`inline-flex items-center space-x-1.5 px-3 py-1 rounded text-xs font-medium border ${
          voted
            ? "border-accent bg-accent text-white"
            : "border-gray-300 text-gray-700 bg-white hover:bg-gray-50"
        } focus:outline-none focus:ring-2 focus:ring-accent`}
      >
        <span>▲</span>
        <span>{voted ? "Upvoted" : "Upvote"}</span>
        <span className="font-semibold">({count})</span>
      </button>
      {errorMsg && (
        <span className="mt-1 text-xs text-error">{errorMsg}</span>
      )}
    </div>
  );
}
