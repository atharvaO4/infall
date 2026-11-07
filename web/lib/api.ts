import type { PaperDetail, PaperListResponse, User } from "./types";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export async function fetchPapers(
  sort: "new" | "hot" = "hot",
  limit = 25,
  offset = 0
): Promise<PaperListResponse> {
  const url = `${API_BASE_URL}/papers?sort=${sort}&limit=${limit}&offset=${offset}`;
  const res = await fetch(url, {
    cache: "no-store",
  });

  if (!res.ok) {
    throw new Error(`Failed to fetch papers: ${res.statusText}`);
  }

  return res.json();
}

export async function fetchPaper(arxivId: string): Promise<PaperDetail | null> {
  const url = `${API_BASE_URL}/papers/${encodeURIComponent(arxivId)}`;
  const res = await fetch(url, {
    cache: "no-store",
  });

  if (res.status === 404) {
    return null;
  }

  if (!res.ok) {
    throw new Error(`Failed to fetch paper: ${res.statusText}`);
  }

  return res.json();
}

export async function fetchMe(): Promise<User | null> {
  try {
    const res = await fetch(`${API_BASE_URL}/me`, {
      credentials: "include",
      cache: "no-store",
    });
    if (!res.ok) return null;
    return res.json();
  } catch {
    return null;
  }
}

export function getCsrfToken(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(new RegExp("(^|;\\s*)infall_csrf=([^;]*)"));
  return match ? decodeURIComponent(match[2]) : null;
}

export function getLoginUrl(redirectUrl = "/"): string {
  return `${API_BASE_URL}/auth/login?redirect_url=${encodeURIComponent(redirectUrl)}`;
}

export async function logout(): Promise<boolean> {
  try {
    const csrfToken = getCsrfToken();
    const headers: Record<string, string> = {};
    if (csrfToken) {
      headers["X-CSRF-Token"] = csrfToken;
    }
    const res = await fetch(`${API_BASE_URL}/auth/logout`, {
      method: "POST",
      credentials: "include",
      headers,
    });
    return res.ok;
  } catch {
    return false;
  }
}

