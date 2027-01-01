/**
 * Browser-side API client. Every call sends cookies; state-changing calls also
 * send the CSRF token from the readable `infall_csrf` cookie.
 *
 * Server components must use `lib/server-api.ts` instead, which forwards the
 * visitor's session cookie.
 */
import type {
  AnnotationCreate,
  AnnotationItem,
  AssistantReply,
  AssistantTurn,
  CommentItem,
  CommentsResponse,
  HeartbeatResponse,
  PaperDetail,
  ReadingProgress,
  ReadingStats,
  StreakInfo,
  SummarizeResponse,
  VoteDirection,
  VoteResponse,
} from "./types";
import { localDay } from "./format";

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
  init: { method?: "GET" | "POST" | "DELETE"; body?: unknown; keepalive?: boolean } = {},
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
      keepalive: init.keepalive,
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

/** URL the reader loads the PDF from: the API proxies arXiv (ADR 0010). */
export function paperPdfUrl(arxivId: string): string {
  return `${API_BASE_URL}${paperPath(arxivId)}/pdf`;
}

export function annotationImageUrl(annotationId: number): string {
  return `${API_BASE_URL}/annotations/${annotationId}/image`;
}

export async function fetchAnnotations(arxivId: string): Promise<AnnotationItem[]> {
  const data = await request<{ annotations: AnnotationItem[] }>(`${paperPath(arxivId)}/annotations`);
  return data.annotations;
}

export function createAnnotation(arxivId: string, body: AnnotationCreate): Promise<AnnotationItem> {
  return request<AnnotationItem>(`${paperPath(arxivId)}/annotations`, { method: "POST", body });
}

export async function deleteAnnotation(annotationId: number): Promise<void> {
  await request<void>(`/annotations/${annotationId}`, { method: "DELETE" });
}

export function fetchReadingProgress(arxivId: string): Promise<ReadingProgress> {
  return request<ReadingProgress>(`/reading/progress/${encodeURIComponent(arxivId)}`);
}

export function sendHeartbeat(
  body: { arxiv_id: string; seconds: number; progress: number; page: number; page_count: number },
  keepalive = false,
): Promise<HeartbeatResponse> {
  return request<HeartbeatResponse>("/reading/heartbeat", {
    method: "POST",
    body: { ...body, day: localDay() },
    keepalive,
  });
}

export function fetchReadingStats(): Promise<ReadingStats> {
  return request<ReadingStats>(`/reading/stats?today=${localDay()}`);
}

export function fetchStreak(): Promise<StreakInfo> {
  return request<StreakInfo>(`/reading/streak?today=${localDay()}`);
}

export function saveReadingGoals(goalMinutes: number, goalPercent: number): Promise<StreakInfo> {
  return request<StreakInfo>(`/reading/goals?today=${localDay()}`, {
    method: "POST",
    body: { goal_minutes: goalMinutes, goal_percent: goalPercent },
  });
}

export function askAssistant(body: {
  message: string;
  arxiv_id?: string;
  selection?: string;
  history: AssistantTurn[];
}): Promise<AssistantReply> {
  return request<AssistantReply>("/assistant/chat", { method: "POST", body });
}
