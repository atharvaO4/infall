"use client";

import { useEffect, useState } from "react";
import { fetchMe, getLoginUrl, logout } from "../lib/api";
import type { User } from "../lib/types";

export function UserNav() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    fetchMe()
      .then((data) => {
        if (mounted) {
          setUser(data);
          setLoading(false);
        }
      })
      .catch(() => {
        if (mounted) {
          setUser(null);
          setLoading(false);
        }
      });
    return () => {
      mounted = false;
    };
  }, []);

  async function handleLogout() {
    await logout();
    setUser(null);
    window.location.reload();
  }

  if (loading) {
    return <span className="text-xs text-gray-400">Loading...</span>;
  }

  if (user && user.logged_in) {
    return (
      <div className="flex items-center space-x-3 text-sm">
        <span className="text-gray-700 font-medium">{user.username}</span>
        <button
          type="button"
          onClick={handleLogout}
          className="border border-gray-300 px-2 py-1 rounded hover:bg-gray-100 text-gray-700 text-xs"
        >
          Log out
        </button>
      </div>
    );
  }

  return (
    <a
      href={getLoginUrl()}
      className="text-gray-700 hover:text-gray-900 no-underline border border-gray-300 px-3 py-1 rounded text-sm"
    >
      Log in with GitHub
    </a>
  );
}
