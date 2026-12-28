/** TypeScript types matching InFall API schemas */

export type SummaryStatus = "none" | "pending" | "ready" | "failed";
export type VoteDirection = "up" | "down";
export type FeedSort = "hot" | "new";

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
  summary_status: SummaryStatus;
  is_featured: boolean;
  source_type: string;
  vote_score: number;
  up_count: number;
  down_count: number;
  comment_count: number;
  user_vote_direction: VoteDirection | null;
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
  sort: FeedSort;
  category: string | null;
}

export interface CategoryCount {
  category: string;
  paper_count: number;
}

export interface CategoriesResponse {
  categories: CategoryCount[];
}

export interface User {
  id: number;
  username: string;
  logged_in: boolean;
}

export interface VoteResponse {
  voted: boolean;
  vote_direction: VoteDirection | null;
  vote_score: number;
  up_count: number;
  down_count: number;
}

export interface CommentItem {
  id: number;
  paper_id: number;
  /** null when the comment was deleted but kept for its replies */
  user_id: number | null;
  username: string | null;
  parent_id: number | null;
  body: string;
  created_at: string;
  is_own: boolean;
  is_deleted: boolean;
}

export interface CommentsResponse {
  comments: CommentItem[];
  total: number;
}

export interface SummarizeResponse {
  arxiv_id: string;
  summary_status: SummaryStatus;
  hook: string | null;
  summary: string | null;
  message: string | null;
}
