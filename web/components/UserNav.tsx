"use client";

import { useState } from "react";
import { logout, redirectToLogin } from "@/lib/api";
import type { User } from "@/lib/types";

export function UserNav({ user }: { user: User | null }) {
  const [busy, setBusy] = useState(false);

  async function handleLogout() {
    setBusy(true);
    try {
      await logout();
    } finally {
      // Reload either way: the server re-reads the session cookie.
      window.location.reload();
    }
  }

  if (!user) {
    return (
      <button
        type="button"
        onClick={redirectToLogin}
        className="px-5 py-2 rounded-full text-sm font-semibold bg-cream text-cream-on transition-colors hover:bg-cream-hover"
      >
        Log in with Google
      </button>
    );
  }

  return (
    <div className="flex items-center gap-3">
      <span
        aria-hidden="true"
        className="w-10 h-10 rounded-full border border-line-strong bg-surface-raised text-ink text-sm font-semibold flex items-center justify-center"
      >
        {user.username.charAt(0).toUpperCase()}
      </span>
      <span className="sr-only sm:not-sr-only text-sm text-ink font-medium">{user.username}</span>
      <button
        type="button"
        onClick={handleLogout}
        disabled={busy}
        className="px-4 py-2 rounded-full text-xs font-medium text-ink-muted border border-line transition-colors hover:text-ink hover:border-line-strong disabled:text-ink-faint"
      >
        {busy ? "Logging out…" : "Log out"}
      </button>
    </div>
  );
}
