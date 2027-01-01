"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { fetchStreak } from "@/lib/api";
import type { StreakInfo } from "@/lib/types";
import { FlameIcon } from "./icons";

/**
 * The reader's current streak, in the header. Fetched in the browser because a
 * reading day follows the reader's own midnight, which only the browser knows.
 */
export function StreakBadge() {
  const [streak, setStreak] = useState<StreakInfo | null>(null);

  useEffect(() => {
    fetchStreak()
      .then(setStreak)
      .catch(() => setStreak(null));
  }, []);

  if (!streak) return null;
  const days = streak.current_streak;
  const label = `${days}-day reading streak${streak.today_done ? ", today's goal done" : ""}`;

  return (
    <Link
      href="/stats"
      aria-label={label}
      title={label}
      className={`inline-flex items-center gap-1 px-3 py-1 rounded-full text-sm font-semibold no-underline transition-colors ${
        streak.today_done
          ? "bg-orange-subtle text-orange-text border border-orange-line hover:text-orange-text"
          : "border border-line text-ink-muted hover:text-ink"
      }`}
    >
      <FlameIcon />
      {days}
    </Link>
  );
}
