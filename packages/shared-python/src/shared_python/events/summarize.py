"""Summarize-related event schemas."""

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field


class SummarizeRequestedEvent(BaseModel):
    """Event published when a paper summarization is requested (on-demand or featured)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_version: int = Field(default=1, description="Schema version for forward compatibility")
    arxiv_id: str = Field(..., description="arXiv identifier (e.g., '2401.12345v1')")
    user_id: int | None = Field(
        default=None, description="User ID who requested summary, or None for system/featured"
    )
    is_featured: bool = Field(
        default=False, description="Whether this request is for a featured paper"
    )
    requested_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="Timestamp when summarization was requested",
    )

