"""Pydantic schemas for InFall API request and response models."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

COMMENT_BODY_MAX_LENGTH = 5000

VoteDirectionOut = Literal["up", "down"]


class PaperListItem(BaseModel):
    """Paper summary item for feed lists."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    arxiv_id: str
    title: str
    authors: list[str]
    abstract: str
    categories: list[str]
    submitted_date: datetime
    pdf_url: str
    doi: str | None = None
    hook: str | None = None
    summary: str | None = None
    summary_status: str
    is_featured: bool
    source_type: str = "arxiv"
    vote_score: int = 0
    up_count: int = 0
    down_count: int = 0
    comment_count: int = 0
    user_vote_direction: VoteDirectionOut | None = None


class PaperDetail(PaperListItem):
    """Detailed paper item including prompt version and model info."""

    summary_model: str | None = None
    summary_prompt_version: int | None = None
    summarized_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PaperListResponse(BaseModel):
    """Paginated response for paper lists."""

    items: list[PaperListItem]
    total: int
    limit: int
    offset: int
    sort: str
    category: str | None = None


class CategoryCount(BaseModel):
    """A category and how many papers carry it."""

    category: str
    paper_count: int


class CategoriesResponse(BaseModel):
    """Most common categories, most papers first."""

    categories: list[CategoryCount]


class CurrentUserResponse(BaseModel):
    """Authenticated user info."""

    id: int
    username: str
    logged_in: bool = True


class VoteResponse(BaseModel):
    """Response after toggling a vote."""

    voted: bool
    vote_direction: VoteDirectionOut | None = None
    vote_score: int = 0  # upvotes minus downvotes
    up_count: int = 0
    down_count: int = 0


class CommentOut(BaseModel):
    """Comment item for API responses."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    paper_id: int
    user_id: int | None
    username: str | None
    parent_id: int | None = None
    body: str
    created_at: datetime
    is_own: bool = False
    is_deleted: bool = False


class CommentCreateRequest(BaseModel):
    """Request body for creating a comment."""

    # Bound the raw size before trimming; the route enforces the trimmed limits.
    body: str = Field(max_length=COMMENT_BODY_MAX_LENGTH * 2)
    parent_id: int | None = None


class CommentsResponse(BaseModel):
    """Response for listing comments on a paper."""

    comments: list[CommentOut]
    total: int


class SummarizeResponse(BaseModel):
    """Response returned when on-demand summarization is requested or checked."""

    arxiv_id: str
    summary_status: str
    hook: str | None = None
    summary: str | None = None
    message: str


# --- Annotations (Phase 7.3) -------------------------------------------------

AnnotationKind = Literal["bookmark", "highlight", "note"]
AnnotationColor = Literal["orange", "cream", "teal"]
ANNOTATION_QUOTE_MAX_LENGTH = 2000
ANNOTATION_BODY_MAX_LENGTH = 5000
ANNOTATION_MAX_RECTS = 60
ANNOTATION_IMAGE_MAX_BYTES = 2 * 1024 * 1024


class AnnotationRect(BaseModel):
    """A rectangle in page-relative units: 0..1 of the page's width and height."""

    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)


class AnnotationCreateRequest(BaseModel):
    """Create a bookmark, a highlight (quote + rects) or a note (body and/or image)."""

    kind: AnnotationKind
    page: int = Field(ge=1, le=10000)
    color: AnnotationColor | None = None
    quote: str | None = Field(default=None, max_length=ANNOTATION_QUOTE_MAX_LENGTH)
    body: str | None = Field(default=None, max_length=ANNOTATION_BODY_MAX_LENGTH)
    rects: list[AnnotationRect] | None = Field(default=None, max_length=ANNOTATION_MAX_RECTS)
    # A cropped screenshot as base64 (PNG or JPEG, no data: prefix). 4/3 of the byte cap.
    image_base64: str | None = Field(
        default=None, max_length=(ANNOTATION_IMAGE_MAX_BYTES * 4) // 3 + 4
    )


class AnnotationOut(BaseModel):
    """An annotation as returned to its owner. The image is fetched separately."""

    id: int
    kind: AnnotationKind
    page: int
    color: AnnotationColor | None = None
    quote: str | None = None
    body: str | None = None
    rects: list[AnnotationRect] | None = None
    has_image: bool = False
    created_at: datetime


class AnnotationsResponse(BaseModel):
    """A reader's own annotations on one paper, in page order."""

    annotations: list[AnnotationOut]


# --- Reading progress and streaks (Phase 7.4) -----------------------------------


class HeartbeatRequest(BaseModel):
    """Sent by the reader about every 30 seconds of active reading."""

    arxiv_id: str = Field(min_length=1, max_length=50)
    seconds: int = Field(ge=0, le=120)
    progress: float = Field(ge=0, le=1)
    page: int = Field(ge=1, le=10000)
    page_count: int = Field(ge=1, le=10000)
    # The reader's local calendar day; streaks follow the reader's own midnight.
    day: date


class ReadingToday(BaseModel):
    """Today's totals against the reader's goal."""

    day: date
    seconds: int
    best_progress: float
    done: bool


class HeartbeatResponse(BaseModel):
    today: ReadingToday
    goal_minutes: int
    goal_percent: int


class ReadingProgressOut(BaseModel):
    """Where to resume a paper."""

    arxiv_id: str
    last_page: int
    max_progress: float
    seconds: int


class CalendarDay(BaseModel):
    day: date
    seconds: int
    done: bool


class ContinueItem(BaseModel):
    arxiv_id: str
    title: str
    max_progress: float
    last_page: int
    page_count: int


class ReadingStatsResponse(BaseModel):
    """Everything the stats page shows."""

    goal_minutes: int
    goal_percent: int
    today: ReadingToday
    current_streak: int
    best_streak: int
    calendar: list[CalendarDay]
    minutes_this_week: int
    papers_finished_this_month: int
    highlights: int
    notes: int
    continue_reading: list[ContinueItem]


class StreakResponse(BaseModel):
    """Small payload for the header's streak badge."""

    current_streak: int
    today_done: bool


class GoalsRequest(BaseModel):
    goal_minutes: int = Field(ge=1, le=240)
    goal_percent: int = Field(ge=1, le=100)


# --- Reading assistant (Phase 7.5) ----------------------------------------------

ASSISTANT_MESSAGE_MAX_LENGTH = 2000
ASSISTANT_HISTORY_MAX = 10


class AssistantTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class AssistantChatRequest(BaseModel):
    message: str = Field(max_length=ASSISTANT_MESSAGE_MAX_LENGTH * 2)
    arxiv_id: str | None = Field(default=None, max_length=50)
    # Text the reader selected in the PDF, if they asked about it.
    selection: str | None = Field(default=None, max_length=ANNOTATION_QUOTE_MAX_LENGTH)
    history: list[AssistantTurn] = Field(default_factory=list, max_length=ASSISTANT_HISTORY_MAX)


class AssistantChatResponse(BaseModel):
    reply: str
    model: str | None = None
