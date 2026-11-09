"""Vote routes for InFall API."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from infall_api.auth import AuthenticatedUser, get_current_user, require_csrf
from infall_api.database import get_db
from infall_api.models import Paper, Vote
from infall_api.schemas import VoteResponse

router = APIRouter(prefix="/papers", tags=["votes"])


@router.post("/{arxiv_id}/vote", response_model=VoteResponse)
async def toggle_vote(
    arxiv_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
) -> VoteResponse:
    """Toggle upvote on a paper. Adds vote if not voted, removes if already voted."""
    # Look up paper by arxiv_id
    paper_result = await db.execute(select(Paper.id).where(Paper.arxiv_id == arxiv_id))
    paper_row = paper_result.first()
    if not paper_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Paper with arxiv_id '{arxiv_id}' not found",
        )
    paper_id: int = paper_row[0]

    # Check if user already voted
    existing_vote = await db.execute(
        select(Vote.id).where(Vote.user_id == user.id, Vote.paper_id == paper_id)
    )
    vote_row = existing_vote.first()

    if vote_row:
        # Remove existing vote (toggle off)
        await db.execute(
            delete(Vote).where(Vote.user_id == user.id, Vote.paper_id == paper_id)
        )
        await db.commit()
        voted = False
    else:
        # Add new vote (toggle on)
        new_vote = Vote(user_id=user.id, paper_id=paper_id)
        db.add(new_vote)
        await db.commit()
        voted = True

    # Get updated vote count
    count_result = await db.execute(
        select(func.count(Vote.id)).where(Vote.paper_id == paper_id)
    )
    vote_count = count_result.scalar() or 0

    return VoteResponse(voted=voted, vote_count=vote_count)
