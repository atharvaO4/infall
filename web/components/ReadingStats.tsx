"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, fetchReadingStats, redirectToLogin, saveReadingGoals } from "@/lib/api";
import { minutesLabel, percent, plural } from "@/lib/format";
import type { CalendarDay, ReadingStats } from "@/lib/types";
import { FlameIcon } from "./icons";

const WEEKDAYS = ["Mon", "", "Wed", "", "Fri", "", "Sun"];

/** The reader's streaks, today's goal, a 16-week calendar and totals. */
export function ReadingStatsView() {
  const [stats, setStats] = useState<ReadingStats | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchReadingStats()
      .then(setStats)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) redirectToLogin();
        else setError("Your reading stats could not be loaded. Please try again.");
      });
  }, []);

  if (error) {
    return (
      <p role="alert" className="py-12 text-center text-ink-muted">
        {error}
      </p>
    );
  }
  if (!stats) {
    return (
      <p aria-busy="true" className="py-12 text-center text-ink-muted">
        Loading your reading…
      </p>
    );
  }

  const goalSeconds = stats.goal_minutes * 60;
  const timeShare = Math.min(1, stats.today.seconds / goalSeconds);
  const progressShare = Math.min(1, (stats.today.best_progress * 100) / stats.goal_percent);

  return (
    <div className="space-y-8">
      <header>
        <h1 className="text-3xl font-bold tracking-tight">Your reading</h1>
        <p className="mt-2 text-sm text-ink-muted">
          A day counts when you read for {stats.goal_minutes} minutes and get {stats.goal_percent}% through a
          paper.
        </p>
      </header>

      <section aria-labelledby="streak-heading" className="grid gap-4 sm:grid-cols-2">
        <div className="p-6 rounded-xl bg-surface border border-line">
          <h2 id="streak-heading" className="text-xs font-semibold text-ink-muted">
            Current streak
          </h2>
          <p className="mt-2 flex items-baseline gap-2">
            <span className={stats.today.done ? "text-orange-text" : "text-ink-muted"}>
              <FlameIcon />
            </span>
            <span className="text-3xl font-bold">{stats.current_streak}</span>
            <span className="text-sm text-ink-muted">{stats.current_streak === 1 ? "day" : "days"}</span>
          </p>
          <p className="mt-2 text-xs text-ink-muted">Best: {plural(stats.best_streak, "day")}</p>
        </div>

        <div className="p-6 rounded-xl bg-surface border border-line">
          <h2 className="text-xs font-semibold text-ink-muted">Today</h2>
          <p className="mt-2 text-base font-semibold">
            {stats.today.done ? "Goal done. Nice reading." : "Keep going to count today."}
          </p>
          <Meter label="Time" value={timeShare} text={`${minutesLabel(stats.today.seconds)} of ${stats.goal_minutes} min`} />
          <Meter
            label="Furthest paper"
            value={progressShare}
            text={`${percent(stats.today.best_progress)} of ${stats.goal_percent}%`}
          />
        </div>
      </section>

      <section aria-labelledby="calendar-heading" className="p-6 rounded-xl bg-surface border border-line">
        <h2 id="calendar-heading" className="text-base font-bold">
          Last 16 weeks
        </h2>
        <Calendar days={stats.calendar} goalSeconds={goalSeconds} />
      </section>

      <section aria-label="Totals" className="grid gap-4 grid-cols-2 sm:grid-cols-4">
        <Stat label="This week" value={minutesLabel(stats.minutes_this_week * 60)} />
        <Stat label="Finished this month" value={String(stats.papers_finished_this_month)} />
        <Stat label="Highlights" value={String(stats.highlights)} />
        <Stat label="Notes" value={String(stats.notes)} />
      </section>

      {stats.continue_reading.length > 0 && (
        <section aria-labelledby="continue-heading">
          <h2 id="continue-heading" className="text-base font-bold mb-3">
            Continue reading
          </h2>
          <ul className="list-none m-0 p-0 space-y-3">
            {stats.continue_reading.map((item) => (
              <li key={item.arxiv_id}>
                <Link
                  href={`/papers/${encodeURIComponent(item.arxiv_id)}/read`}
                  className="block p-4 rounded-xl bg-surface border border-line no-underline text-ink transition-colors hover:bg-surface-hover hover:text-ink"
                >
                  <span className="block text-sm font-semibold line-clamp-2">{item.title}</span>
                  <span className="mt-3 block h-1 rounded-full bg-surface-strong">
                    <span className="block h-1 rounded-full bg-orange" style={{ width: percent(item.max_progress) }} />
                  </span>
                  <span className="mt-2 block text-xs text-ink-muted">
                    {percent(item.max_progress)} read · page {item.last_page} of {item.page_count}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <GoalsForm
        minutes={stats.goal_minutes}
        percentGoal={stats.goal_percent}
        onSaved={() => fetchReadingStats().then(setStats).catch(() => undefined)}
      />
    </div>
  );
}

function Meter({ label, value, text }: { label: string; value: number; text: string }) {
  return (
    <div className="mt-4">
      <div className="flex justify-between text-xs text-ink-muted">
        <span>{label}</span>
        <span>{text}</span>
      </div>
      <div
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(value * 100)}
        className="mt-2 h-2 rounded-full bg-surface-strong"
      >
        <div className="h-2 rounded-full bg-orange transition-all" style={{ width: percent(value) }} />
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="p-4 rounded-xl bg-surface border border-line">
      <p className="text-xs text-ink-muted">{label}</p>
      <p className="mt-1 text-xl font-bold">{value}</p>
    </div>
  );
}

function dayClass(day: CalendarDay, goalSeconds: number) {
  if (day.done) return "bg-orange";
  if (day.seconds >= goalSeconds / 2) return "bg-orange-line";
  if (day.seconds > 0) return "bg-orange-subtle";
  return "bg-surface-strong";
}

/** Weeks as columns, Monday at the top, like a contribution graph. */
function Calendar({ days, goalSeconds }: { days: CalendarDay[]; goalSeconds: number }) {
  // Pad the start so the first column begins on a Monday.
  const first = new Date(`${days[0].day}T00:00:00`);
  const pad = (first.getDay() + 6) % 7;
  const cells: (CalendarDay | null)[] = [...Array<null>(pad).fill(null), ...days];

  return (
    <div className="mt-4 flex gap-2 overflow-x-auto overflow-y-hidden pb-1">
      <div aria-hidden="true" className="grid grid-rows-7 gap-1 text-xs text-ink-faint">
        {WEEKDAYS.map((d, i) => (
          <span key={i} className="h-4 leading-4">
            {d}
          </span>
        ))}
      </div>
      <ol className="grid grid-rows-7 grid-flow-col gap-1 list-none m-0 p-0">
        {cells.map((day, i) =>
          day ? (
            <li
              key={day.day}
              title={`${day.day}: ${minutesLabel(day.seconds)}${day.done ? ", goal done" : ""}`}
              aria-label={`${day.day}: ${minutesLabel(day.seconds)}${day.done ? ", goal done" : ""}`}
              className={`w-4 h-4 rounded-sm ${dayClass(day, goalSeconds)}`}
            />
          ) : (
            <li key={`pad-${i}`} aria-hidden="true" className="w-4 h-4" />
          ),
        )}
      </ol>
    </div>
  );
}

function GoalsForm({
  minutes,
  percentGoal,
  onSaved,
}: {
  minutes: number;
  percentGoal: number;
  onSaved: () => void;
}) {
  const [goalMinutes, setGoalMinutes] = useState(minutes);
  const [goalPercent, setGoalPercent] = useState(percentGoal);
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setStatus(null);
    try {
      await saveReadingGoals(goalMinutes, goalPercent);
      setStatus("Saved.");
      onSaved();
    } catch (err) {
      setStatus(err instanceof Error ? err.message : "Your goal was not saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="p-6 rounded-xl bg-surface border border-line space-y-4">
      <h2 className="text-base font-bold">Daily goal</h2>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block text-sm">
          <span className="text-ink-muted">Minutes of reading</span>
          <input
            type="number"
            min={1}
            max={240}
            required
            value={goalMinutes}
            onChange={(e) => setGoalMinutes(Number(e.target.value))}
            className="mt-2 w-full px-3 py-2 rounded-lg border border-line bg-surface-raised text-ink"
          />
        </label>
        <label className="block text-sm">
          <span className="text-ink-muted">Percent of one paper</span>
          <input
            type="number"
            min={1}
            max={100}
            required
            value={goalPercent}
            onChange={(e) => setGoalPercent(Number(e.target.value))}
            className="mt-2 w-full px-3 py-2 rounded-lg border border-line bg-surface-raised text-ink"
          />
        </label>
      </div>
      <div className="flex items-center gap-3">
        <button
          type="submit"
          disabled={busy}
          className="px-5 py-2 rounded-full text-sm font-semibold bg-cream text-cream-on transition-colors hover:bg-cream-hover disabled:opacity-60"
        >
          {busy ? "Saving…" : "Save goal"}
        </button>
        {status && (
          <p role="status" className="text-sm text-ink-muted">
            {status}
          </p>
        )}
      </div>
    </form>
  );
}
