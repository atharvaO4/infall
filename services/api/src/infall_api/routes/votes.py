"""Vote routes for InFall API."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from infall_api.auth import AuthenticatedUser, get_current_user, require_csrf
from infall_api.database import get_db
from infall_api.models import Paper, Vote
from infall_api.queries import VOTE_VALUES, VoteDirection
from infall_api.schemas import VoteResponse

router = APIRouter(prefix="/papers", tags=["votes"])


@router.post("/{arxiv_id}/vote", response_model=VoteResponse)
async def toggle_vote(
    arxiv_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
    direction: VoteDirection = "up",
) -> VoteResponse:
    """Cast, flip or clear a vote.

    Clicking the direction you already voted clears the vote; clicking the other
    direction flips it. Both steps are single statements, so concurrent clicks
    can never produce a duplicate row or a unique-constraint error.
    """
    paper_id = (await db.execute(select(Paper.id).where(Paper.arxiv_id == arxiv_id))).scalar()
    if paper_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Paper with arxiv_id '{arxiv_id}' not found",
        )

    value = VOTE_VALUES[direction]

    # Same direction again -> clear it.
    cleared = await db.execute(
        delete(Vote)
        .where(Vote.user_id == user.id, Vote.paper_id == paper_id, Vote.value == value)
        .returning(Vote.id)
    )
    current_direction: VoteDirection | None
    if cleared.first() is not None:
        current_direction = None
    else:
        # New vote, or flip of an opposite one.
        await db.execute(
            insert(Vote)
            .values(user_id=user.id, paper_id=paper_id, value=value)
            .on_conflict_do_update(constraint="uq_votes_user_paper", set_={"value": value})
        )
        current_direction = direction
    await db.commit()

    totals = (
        await db.execute(
            select(
                func.coalesce(func.sum(Vote.value), 0),
                func.count(Vote.id).filter(Vote.value == 1),
                func.count(Vote.id).filter(Vote.value == -1),
            ).where(Vote.paper_id == paper_id)
        )
    ).one()
    vote_score, up_count, down_count = (int(x) for x in totals)

    return VoteResponse(
        voted=current_direction is not None,
        vote_direction=current_direction,
        vote_score=vote_score,
        up_count=up_count,
        down_count=down_count,
    )
