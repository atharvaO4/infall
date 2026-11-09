/** TypeScript types matching InFall API schemas */

export interface PaperListItem {
  id: number;
  arxiv_id: string;
  title: string;
  authors: string[];
  abstract: string;
  categories: string[];
  submitted_date: string;
  pdf_url: string;
  doi: string | null;
  hook: string | null;
  summary: string | null;
  summary_status: "none" | "pending" | "ready" | "failed";
  is_featured: boolean;
  source_type: string;
  vote_count: number;
  comment_count: number;
  user_has_voted: boolean;
}

export interface PaperDetail extends PaperListItem {
  summary_model: string | null;
  summary_prompt_version: number | null;
  summarized_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface PaperListResponse {
  items: PaperListItem[];
  total: number;
  limit: number;
  offset: number;
  sort: "new" | "hot";
}

export interface User {
  id: number;
  username: string;
  logged_in: boolean;
}

export interface VoteResponse {
  voted: boolean;
  vote_count: number;
}

export interface CommentItem {
  id: number;
  paper_id: number;
  user_id: number;
  username: string;
  parent_id: number | null;
  body: string;
  created_at: string;
  is_own: boolean;
}

export interface CommentsResponse {
  comments: CommentItem[];
  total: number;
}

export interface SummarizeResponse {
  arxiv_id: string;
  summary_status: "none" | "pending" | "ready" | "failed";
  hook: string | null;
  summary: string | null;
  message: string | null;
}
