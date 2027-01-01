"""Reusable SQL building blocks shared by several routes."""

from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy import Date, Subquery, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from infall_api.models import Comment, LlmUsage, Paper, Vote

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


async def get_paper_id(db: AsyncSession, arxiv_id: str) -> int:
    """Return a paper's database id, or raise 404 if InFall does not have it."""
    paper_id = (await db.execute(select(Paper.id).where(Paper.arxiv_id == arxiv_id))).scalar()
    if paper_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Paper with arxiv_id '{arxiv_id}' not found",
        )
    return int(paper_id)


async def reserve_llm_call(db: AsyncSession, daily_cap: int) -> bool:
    """Atomically take one LLM call from today's (UTC) shared budget (ADR 0008).

    The same single-statement upsert the processing worker uses, so the API's
    assistant and the summary worker draw from one LLM_DAILY_CAP.
    """
    if daily_cap <= 0:
        return False
    today = func.timezone("UTC", func.now()).cast(Date)
    stmt = (
        insert(LlmUsage)
        .values(day=today, calls=1)
        .on_conflict_do_update(
            index_elements=[LlmUsage.day],
            set_={"calls": LlmUsage.calls + 1},
            where=LlmUsage.calls < daily_cap,
        )
        .returning(LlmUsage.calls)
    )
    reserved = (await db.execute(stmt)).first() is not None
    await db.commit()
    return reserved
