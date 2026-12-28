/**
 * Server-side API client for server components.
 *
 * Forwards the visitor's session cookie so server-rendered pages know who is
 * signed in (their vote state, the header). Never import this from a client
 * component: `next/headers` only works on the server.
 */
import { cookies } from "next/headers";
import type {
  CategoriesResponse,
  FeedSort,
  PaperDetail,
  PaperListResponse,
  User,
} from "./types";

const SESSION_COOKIE = "infall_session";

// Inside a container network the API may have a different address than the one
// the browser uses, hence the optional server-only override.
const SERVER_API_URL =
  process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiUnavailableError extends Error {
  constructor(message = "The InFall API is not reachable right now.") {
    super(message);
    this.name = "ApiUnavailableError";
  }
}

async function serverFetch(path: string): Promise<Response> {
  const session = cookies().get(SESSION_COOKIE);
  try {
    return await fetch(`${SERVER_API_URL}${path}`, {
      cache: "no-store",
      headers: session ? { Cookie: `${SESSION_COOKIE}=${session.value}` } : undefined,
    });
  } catch {
    throw new ApiUnavailableError();
  }
}

export async function getPapers(params: {
  sort: FeedSort;
  category: string | null;
  limit: number;
  offset: number;
}): Promise<PaperListResponse> {
  const query = new URLSearchParams({
    sort: params.sort,
    limit: String(params.limit),
    offset: String(params.offset),
  });
  if (params.category) query.set("category", params.category);
  const res = await serverFetch(`/papers?${query}`);
  if (!res.ok) throw new ApiUnavailableError(`Could not load papers (HTTP ${res.status}).`);
  return res.json();
}

export async function getPaper(arxivId: string): Promise<PaperDetail | null> {
  const res = await serverFetch(`/papers/${encodeURIComponent(arxivId)}`);
  if (res.status === 404) return null;
  if (!res.ok) throw new ApiUnavailableError(`Could not load this paper (HTTP ${res.status}).`);
  return res.json();
}

export async function getCategories(): Promise<CategoriesResponse> {
  const res = await serverFetch("/categories");
  if (!res.ok) return { categories: [] }; // filters are optional; never break the feed
  return res.json();
}

/** The signed-in user, or null when signed out or when the API is unreachable. */
export async function getCurrentUser(): Promise<User | null> {
  if (!cookies().get(SESSION_COOKIE)) return null;
  try {
    const res = await serverFetch("/me");
    return res.ok ? await res.json() : null;
  } catch {
    return null;
  }
}
