/**
 * Browser-side API client. Every call sends cookies; state-changing calls also
 * send the CSRF token from the readable `infall_csrf` cookie.
 *
 * Server components must use `lib/server-api.ts` instead, which forwards the
 * visitor's session cookie.
 */
import type {
  CommentItem,
  CommentsResponse,
  PaperDetail,
  SummarizeResponse,
  VoteDirection,
  VoteResponse,
} from "./types";

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/** An API error with its HTTP status, so callers can branch on 401 / 429 etc. */
export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function getCsrfToken(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(/(?:^|;\s*)infall_csrf=([^;]*)/);
  return match ? decodeURIComponent(match[1]) : null;
}

export function getLoginUrl(redirectPath = "/"): string {
  return `${API_BASE_URL}/auth/login?redirect_url=${encodeURIComponent(redirectPath)}`;
}

/** Send the browser to Google sign-in, returning to the current page afterwards. */
export function redirectToLogin(): void {
  const here = `${window.location.pathname}${window.location.search}${window.location.hash}`;
  window.location.href = getLoginUrl(here);
}

async function request<T>(
  path: string,
  init: { method?: "GET" | "POST" | "DELETE"; body?: unknown } = {},
): Promise<T> {
  const method = init.method ?? "GET";
  const headers: Record<string, string> = {};
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") {
    const csrf = getCsrfToken();
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      credentials: "include",
      cache: "no-store",
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
    });
  } catch {
    throw new ApiError(0, "Could not reach InFall. Check your connection and try again.");
  }

  if (!res.ok) {
    const data: { detail?: unknown } = await res.json().catch(() => ({}));
    const detail = typeof data.detail === "string" ? data.detail : "Something went wrong.";
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const paperPath = (arxivId: string) => `/papers/${encodeURIComponent(arxivId)}`;

export function fetchPaper(arxivId: string): Promise<PaperDetail> {
  return request<PaperDetail>(paperPath(arxivId));
}

export async function logout(): Promise<void> {
  await request<unknown>("/auth/logout", { method: "POST" });
}

export function castVote(arxivId: string, direction: VoteDirection): Promise<VoteResponse> {
  return request<VoteResponse>(`${paperPath(arxivId)}/vote?direction=${direction}`, {
    method: "POST",
  });
}

export function fetchComments(arxivId: string): Promise<CommentsResponse> {
  return request<CommentsResponse>(`${paperPath(arxivId)}/comments`);
}

export function createComment(
  arxivId: string,
  body: string,
  parentId: number | null = null,
): Promise<CommentItem> {
  return request<CommentItem>(`${paperPath(arxivId)}/comments`, {
    method: "POST",
    body: { body, parent_id: parentId },
  });
}

export async function deleteComment(commentId: number): Promise<void> {
  await request<void>(`/comments/${commentId}`, { method: "DELETE" });
}

export function requestSummarize(arxivId: string): Promise<SummarizeResponse> {
  return request<SummarizeResponse>(`${paperPath(arxivId)}/summarize`, { method: "POST" });
}
