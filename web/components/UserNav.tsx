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
        className="border border-gray-300 px-3 py-1 rounded text-sm text-gray-700 bg-white hover:bg-gray-100"
      >
        Log in with Google
      </button>
    );
  }

  return (
    <div className="flex items-center gap-3">
      <span className="text-gray-700 font-medium">{user.username}</span>
      <button
        type="button"
        onClick={handleLogout}
        disabled={busy}
        className="border border-gray-300 px-2 py-1 rounded text-xs text-gray-700 bg-white hover:bg-gray-100 disabled:text-gray-400"
      >
        {busy ? "Logging out…" : "Log out"}
      </button>
    </div>
  );
}
