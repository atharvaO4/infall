"""Paper summarization on-demand routes."""

import asyncio
import logging
import os
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from shared_python.event_bus import publish_summarize_requested
from shared_python.events.summarize import SummarizeRequestedEvent
from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from infall_api.auth import AuthenticatedUser, get_current_user, require_csrf
from infall_api.database import get_db
from infall_api.models import Paper, SummarizeRequest
from infall_api.schemas import SummarizeResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/papers", tags=["summarize"])

DEFAULT_USER_DAILY_LIMIT = 10


def get_user_daily_limit() -> int:
    try:
        return int(os.environ.get("SUMMARIZE_USER_DAILY_LIMIT", str(DEFAULT_USER_DAILY_LIMIT)))
    except ValueError:
        return DEFAULT_USER_DAILY_LIMIT


@router.post("/{arxiv_id}/summarize", response_model=SummarizeResponse)
async def request_summarization(
    arxiv_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
) -> SummarizeResponse:
    """Request on-demand summarization for an arXiv paper.

    Atomically claims the paper if status is 'none', 'failed', or expired 'pending' (>15 min).
    Enforces per-user daily rate limits.
    """
    user_daily_limit = get_user_daily_limit()

    # 1. Check user 24-hour rate limit
    count_stmt = select(func.count(SummarizeRequest.id)).where(
        SummarizeRequest.user_id == user.id,
        SummarizeRequest.requested_at >= func.now() - text("INTERVAL '24 hours'"),
    )
    count_result = await db.execute(count_stmt)
    recent_requests_count = count_result.scalar() or 0
    if recent_requests_count >= user_daily_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily summarization limit reached ({user_daily_limit} requests per 24 hours)",
        )

    # 2. Check if paper exists
    paper_stmt = select(Paper).where(Paper.arxiv_id == arxiv_id)
    paper_result = await db.execute(paper_stmt)
    paper = paper_result.scalar_one_or_none()
    if not paper:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Paper with arxiv_id '{arxiv_id}' not found",
        )

    # 3. If already ready, return cached summary without calling LLM
    if paper.summary_status == "ready":
        return SummarizeResponse(
            arxiv_id=paper.arxiv_id,
            summary_status="ready",
            hook=paper.hook,
            summary=paper.summary,
            message="Summary is ready",
        )

    # 4. Atomic conditional claim: claim only if status is none/failed or expired pending (>15m)
    claim_stmt = (
        update(Paper)
        .where(
            Paper.id == paper.id,
            or_(
                Paper.summary_status.in_(["none", "failed"]),
                and_(
                    Paper.summary_status == "pending",
                    Paper.updated_at < func.now() - text("INTERVAL '15 minutes'"),
                ),
            ),
        )
        .values(summary_status="pending")
        .returning(Paper.id, Paper.arxiv_id, Paper.summary_status)
    )
    claim_result = await db.execute(claim_stmt)
    claimed_row = claim_result.first()

    if claimed_row:
        # Won the claim: record in summarize_requests
        req = SummarizeRequest(user_id=user.id, paper_id=paper.id)
        db.add(req)
        await db.commit()

        # Publish summarize.requested event to event bus
        event = SummarizeRequestedEvent(
            arxiv_id=paper.arxiv_id,
            user_id=user.id,
            is_featured=False,
        )
        try:
            # boto3 is blocking; keep it off the event loop.
            await asyncio.to_thread(publish_summarize_requested, event)
        except Exception:
            # Without the event no worker will ever pick the paper up. Release the
            # claim and refund the request instead of leaving it "pending" until the
            # 15-minute stale window passes.
            logger.exception("Failed to publish summarize event for %s", paper.arxiv_id)
            await db.execute(
                update(Paper)
                .where(Paper.id == paper.id, Paper.summary_status == "pending")
                .values(summary_status="failed")
            )
            await db.delete(req)
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Summarization is temporarily unavailable. Please try again shortly.",
            ) from None

        return SummarizeResponse(
            arxiv_id=paper.arxiv_id,
            summary_status="pending",
            hook=None,
            summary=None,
            message="Summarization requested",
        )
    else:
        # Did not win claim: paper is already pending (within 15 minutes)
        return SummarizeResponse(
            arxiv_id=paper.arxiv_id,
            summary_status=paper.summary_status,
            hook=paper.hook,
            summary=paper.summary,
            message="Summarization is already in progress",
        )
