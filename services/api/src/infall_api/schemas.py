"""Pydantic schemas for InFall API request and response models."""

from datetime import datetime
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
