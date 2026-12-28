"""Reusable SQL building blocks shared by several routes."""

from typing import Literal

from sqlalchemy import Subquery, func, select

from infall_api.models import Comment, Vote

VoteDirection = Literal["up", "down"]

VOTE_VALUES: dict[VoteDirection, int] = {"up": 1, "down": -1}


def direction_from_value(value: int | None) -> VoteDirection | None:
    """Map a stored vote value (1 / -1) to its API direction."""
    if value == 1:
        return "up"
    if value == -1:
        return "down"
    return None


def vote_totals_subquery() -> Subquery:
    """Per-paper vote score (sum of values) and up/down counts."""
    return (
        select(
            Vote.paper_id,
            func.sum(Vote.value).label("vote_score"),
            func.count(Vote.id).filter(Vote.value == 1).label("up_count"),
            func.count(Vote.id).filter(Vote.value == -1).label("down_count"),
        )
        .group_by(Vote.paper_id)
        .subquery()
    )


def comment_counts_subquery() -> Subquery:
    """Per-paper count of visible (not soft-deleted) comments."""
    return (
        select(Comment.paper_id, func.count(Comment.id).label("comment_count"))
        .where(Comment.deleted_at.is_(None))
        .group_by(Comment.paper_id)
        .subquery()
    )
