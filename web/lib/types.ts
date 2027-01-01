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

// --- Reader annotations -------------------------------------------------------

export type AnnotationKind = "bookmark" | "highlight" | "note";
export type HighlightColor = "orange" | "cream" | "teal";

/** A rectangle in page-relative units (0..1 of the page's width and height). */
export interface PageRect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface AnnotationItem {
  id: number;
  kind: AnnotationKind;
  page: number;
  color: HighlightColor | null;
  quote: string | null;
  body: string | null;
  rects: PageRect[] | null;
  has_image: boolean;
  created_at: string;
}

export interface AnnotationCreate {
  kind: AnnotationKind;
  page: number;
  color?: HighlightColor;
  quote?: string;
  body?: string;
  rects?: PageRect[];
  /** PNG or JPEG as base64, without the data: prefix */
  image_base64?: string;
}

// --- Reading progress and streaks ------------------------------------------------

export interface ReadingToday {
  day: string;
  seconds: number;
  best_progress: number;
  done: boolean;
}

export interface HeartbeatResponse {
  today: ReadingToday;
  goal_minutes: number;
  goal_percent: number;
}

export interface ReadingProgress {
  arxiv_id: string;
  last_page: number;
  max_progress: number;
  seconds: number;
}

export interface CalendarDay {
  day: string;
  seconds: number;
  done: boolean;
}

export interface ContinueItem {
  arxiv_id: string;
  title: string;
  max_progress: number;
  last_page: number;
  page_count: number;
}

export interface ReadingStats {
  goal_minutes: number;
  goal_percent: number;
  today: ReadingToday;
  current_streak: number;
  best_streak: number;
  calendar: CalendarDay[];
  minutes_this_week: number;
  papers_finished_this_month: number;
  highlights: number;
  notes: number;
  continue_reading: ContinueItem[];
}

export interface StreakInfo {
  current_streak: number;
  today_done: boolean;
}

// --- Reading assistant --------------------------------------------------------------

export interface AssistantTurn {
  role: "user" | "assistant";
  content: string;
}

export interface AssistantReply {
  reply: string;
  model: string | null;
}
