"use client";

import Link from "next/link";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <div role="alert" className="py-12 text-center space-y-3">
      <h1 className="text-2xl font-bold tracking-tight text-ink">Something went wrong</h1>
      <p className="text-base text-ink-muted">
        InFall could not load this page. It is usually temporary.
      </p>
      <div className="flex justify-center gap-4 text-sm">
        <button
          type="button"
          onClick={reset}
          className="px-5 py-2 rounded-full font-semibold bg-cream text-cream-on transition-colors hover:bg-cream-hover"
        >
          Try again
        </button>
        <Link href="/feed" className="py-2">
          Go to the feed
        </Link>
      </div>
    </div>
  );
}
