"use client";

import { useEffect, useState } from "react";
import { ApiError, fetchPaper, redirectToLogin, requestSummarize } from "@/lib/api";
import type { SummaryStatus } from "@/lib/types";

const POLL_INTERVAL_MS = 3000;
// The API treats a claim older than 15 minutes as stale; stop polling well before
// that and tell the reader, instead of spinning forever.
const POLL_TIMEOUT_MS = 2 * 60 * 1000;

interface SummarySectionProps {
  arxivId: string;
  signedIn: boolean;
  initialStatus: SummaryStatus;
  initialHook: string | null;
  initialSummary: string | null;
  initialModel: string | null;
}

export function SummarySection({
  arxivId,
  signedIn,
  initialStatus,
  initialHook,
  initialSummary,
  initialModel,
}: SummarySectionProps) {
  const [status, setStatus] = useState(initialStatus);
  const [hook, setHook] = useState(initialHook);
  const [summary, setSummary] = useState(initialSummary);
  const [model, setModel] = useState(initialModel);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [timedOut, setTimedOut] = useState(false);
  // Bumped on every request so polling restarts even when the status stays "pending".
  const [pollRound, setPollRound] = useState(0);

  useEffect(() => {
    if (status !== "pending") return;
    const startedAt = Date.now();
    let cancelled = false;

    const id = setInterval(async () => {
      if (Date.now() - startedAt > POLL_TIMEOUT_MS) {
        clearInterval(id);
        setTimedOut(true);
        return;
      }
      try {
        const paper = await fetchPaper(arxivId);
        if (!cancelled && paper.summary_status !== "pending") {
          setStatus(paper.summary_status);
          setHook(paper.hook);
          setSummary(paper.summary);
          setModel(paper.summary_model);
        }
      } catch {
        // Transient; the next tick retries.
      }
    }, POLL_INTERVAL_MS);

    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [status, arxivId, pollRound]);

  async function handleSummarize() {
    if (!signedIn) {
      redirectToLogin();
      return;
    }
    if (busy) return;
    setBusy(true);
    setError(null);
    setTimedOut(false);
    try {
      const res = await requestSummarize(arxivId);
      setStatus(res.summary_status);
      setPollRound((n) => n + 1);
      if (res.summary_status === "ready") {
        setHook(res.hook);
        setSummary(res.summary);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        redirectToLogin();
        return;
      }
      setError(err instanceof Error ? err.message : "Could not request a summary.");
    } finally {
      setBusy(false);
    }
  }

  const button = (label: string, primary: boolean) => (
    <button
      type="button"
      onClick={handleSummarize}
      disabled={busy}
      className={`px-3 py-1 rounded text-sm font-medium border disabled:text-gray-400 ${
        primary
          ? "bg-accent border-accent text-white hover:bg-accent-hover disabled:bg-gray-200 disabled:border-gray-200"
          : "bg-white border-gray-300 text-gray-700 hover:bg-gray-100"
      }`}
    >
      {busy ? "Requesting…" : label}
    </button>
  );

  return (
    <section
      aria-labelledby="summary-heading"
      aria-live="polite"
      className="mb-8 bg-gray-50 p-4 rounded border border-gray-200"
    >
      <h2 id="summary-heading" className="text-sm font-bold text-gray-900 mb-3">
        Plain-language summary
      </h2>

      {status === "ready" && summary && (
        <div>
          {hook && <p className="font-medium text-base text-gray-900 mb-2">{hook}</p>}
          <p className="text-sm text-gray-800 leading-relaxed whitespace-pre-line">{summary}</p>
          <p className="mt-3 text-xs text-gray-500">
            Written by an AI model{model ? ` (${model})` : ""} from the abstract. Check the paper
            before relying on it.
          </p>
        </div>
      )}

      {status === "pending" && !timedOut && (
        <p className="text-sm text-gray-700">
          Writing a summary… this usually takes a few seconds. The page updates by itself.
        </p>
      )}

      {status === "pending" && timedOut && (
        <div className="text-sm text-gray-700 space-y-3">
          <p>
            This is taking longer than usual. If nothing changes, ask again; a stuck request can
            be restarted after 15 minutes.
          </p>
          {button("Ask again", false)}
        </div>
      )}

      {status === "failed" && (
        <div className="text-sm text-gray-700 space-y-3">
          <p>The last attempt to summarize this paper did not succeed.</p>
          {button("Try again", false)}
        </div>
      )}

      {status === "none" && (
        <div className="text-sm text-gray-700 space-y-3">
          <p>No summary yet. Ask for one and it will be ready for everyone in a few seconds.</p>
          <div className="flex items-center gap-3">
            {button(signedIn ? "Summarize this paper" : "Log in to summarize", true)}
          </div>
        </div>
      )}

      {error && (
        <p role="alert" className="mt-3 text-xs text-error">
          {error}
        </p>
      )}
    </section>
  );
}
