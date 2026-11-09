import type {
  CommentItem,
  CommentsResponse,
  PaperDetail,
  PaperListResponse,
  SummarizeResponse,
  User,
  VoteResponse,
} from "./types";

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

export async function toggleVote(arxivId: string): Promise<VoteResponse> {
  const csrfToken = getCsrfToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (csrfToken) {
    headers["X-CSRF-Token"] = csrfToken;
  }

  const res = await fetch(`${API_BASE_URL}/papers/${encodeURIComponent(arxivId)}/vote`, {
    method: "POST",
    credentials: "include",
    headers,
  });

  if (!res.ok) {
    if (res.status === 401) {
      throw new Error("unauthorized");
    }
    const errData = await res.json().catch(() => ({}));
    throw new Error(errData.detail || "Failed to update vote");
  }

  return res.json();
}

export async function fetchComments(
  arxivId: string,
  limit = 50,
  offset = 0
): Promise<CommentsResponse> {
  const url = `${API_BASE_URL}/papers/${encodeURIComponent(arxivId)}/comments?limit=${limit}&offset=${offset}`;
  const res = await fetch(url, {
    credentials: "include",
    cache: "no-store",
  });

  if (!res.ok) {
    throw new Error(`Failed to load comments: ${res.statusText}`);
  }

  return res.json();
}

export async function createComment(
  arxivId: string,
  body: string,
  parentId?: number | null
): Promise<CommentItem> {
  const csrfToken = getCsrfToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (csrfToken) {
    headers["X-CSRF-Token"] = csrfToken;
  }

  const res = await fetch(`${API_BASE_URL}/papers/${encodeURIComponent(arxivId)}/comments`, {
    method: "POST",
    credentials: "include",
    headers,
    body: JSON.stringify({ body, parent_id: parentId ?? null }),
  });

  if (!res.ok) {
    if (res.status === 401) {
      throw new Error("unauthorized");
    }
    const errData = await res.json().catch(() => ({}));
    throw new Error(errData.detail || "Failed to post comment");
  }

  return res.json();
}

export async function deleteComment(commentId: number): Promise<boolean> {
  const csrfToken = getCsrfToken();
  const headers: Record<string, string> = {};
  if (csrfToken) {
    headers["X-CSRF-Token"] = csrfToken;
  }

  const res = await fetch(`${API_BASE_URL}/comments/${commentId}`, {
    method: "DELETE",
    credentials: "include",
    headers,
  });

  if (!res.ok) {
    if (res.status === 401) {
      throw new Error("unauthorized");
    }
    if (res.status === 403) {
      throw new Error("forbidden");
    }
    throw new Error("Failed to delete comment");
  }

  return true;
}

export async function requestSummarize(arxivId: string): Promise<SummarizeResponse> {
  const csrfToken = getCsrfToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (csrfToken) {
    headers["X-CSRF-Token"] = csrfToken;
  }

  const res = await fetch(`${API_BASE_URL}/papers/${encodeURIComponent(arxivId)}/summarize`, {
    method: "POST",
    credentials: "include",
    headers,
  });

  if (!res.ok) {
    if (res.status === 401) {
      throw new Error("unauthorized");
    }
    if (res.status === 429) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || "Daily summarization limit reached");
    }
    const errData = await res.json().catch(() => ({}));
    throw new Error(errData.detail || "Failed to request summarization");
  }

  return res.json();
}


