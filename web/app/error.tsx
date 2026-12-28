"use client";

import Link from "next/link";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <div role="alert" className="py-12 text-center space-y-3">
      <h1 className="text-xl font-bold text-gray-900">Something went wrong</h1>
      <p className="text-sm text-gray-600">
        InFall could not load this page. It is usually temporary.
      </p>
      <div className="flex justify-center gap-4 text-sm">
        <button
          type="button"
          onClick={reset}
          className="px-3 py-1 rounded border border-gray-300 bg-white text-gray-700 hover:bg-gray-100"
        >
          Try again
        </button>
        <Link href="/feed" className="py-1">
          Go to the feed
        </Link>
      </div>
    </div>
  );
}
