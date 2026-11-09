"""Paper routes for InFall API."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from infall_api.auth import AuthenticatedUser, get_current_user_optional
from infall_api.database import get_db
from infall_api.models import Comment, Paper, Vote
from infall_api.schemas import PaperDetail, PaperListItem, PaperListResponse

router = APIRouter(prefix="/papers", tags=["papers"])


@router.get("", response_model=PaperListResponse)
async def list_papers(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[AuthenticatedUser | None, Depends(get_current_user_optional)],
    sort: Literal["new", "hot"] = "hot",
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PaperListResponse:
    """List research papers sorted by 'new' or 'hot' ranking."""
    # Count total papers
    count_stmt = select(func.count(Paper.id))
    total_result = await db.execute(count_stmt)
    total = total_result.scalar() or 0

    # Subqueries for votes and comments aggregation
    votes_subq = (
        select(Vote.paper_id, func.count(Vote.id).label("vote_count"))
        .group_by(Vote.paper_id)
        .subquery()
    )
    comments_subq = (
        select(Comment.paper_id, func.count(Comment.id).label("comment_count"))
        .group_by(Comment.paper_id)
        .subquery()
    )

    vote_count_col = func.coalesce(votes_subq.c.vote_count, 0).label("vote_count")
    comment_count_col = func.coalesce(comments_subq.c.comment_count, 0).label("comment_count")

    query = (
        select(Paper, vote_count_col, comment_count_col)
        .outerjoin(votes_subq, Paper.id == votes_subq.c.paper_id)
        .outerjoin(comments_subq, Paper.id == comments_subq.c.paper_id)
    )

    if sort == "new":
        query = query.order_by(Paper.submitted_date.desc(), Paper.id.desc())
    else:  # hot ranking per ADR 0005: votes / (age_hours + 2)^1.5
        age_seconds = func.extract("epoch", func.now() - Paper.submitted_date)
        age_hours = age_seconds / 3600.0
        # Prevent negative age if submitted_date is slightly in the future due to clock drift
        safe_age_hours = func.greatest(age_hours, 0.0)
        hot_score = func.coalesce(votes_subq.c.vote_count, 0) / func.power(
            safe_age_hours + 2.0, 1.5
        )
        query = query.order_by(hot_score.desc(), Paper.submitted_date.desc(), Paper.id.desc())

    query = query.offset(offset).limit(limit)
    result = await db.execute(query)
    rows = result.all()

    # Look up which papers the current user has voted on (if authenticated)
    voted_paper_ids: set[int] = set()
    if current_user is not None and rows:
        paper_ids = [row[0].id for row in rows]
        voted_result = await db.execute(
            select(Vote.paper_id).where(
                Vote.user_id == current_user.id,
                Vote.paper_id.in_(paper_ids),
            )
        )
        voted_paper_ids = {row[0] for row in voted_result.all()}

    items: list[PaperListItem] = []
    for paper, vote_count, comment_count in rows:
        item = PaperListItem(
            id=paper.id,
            arxiv_id=paper.arxiv_id,
            title=paper.title,
            authors=paper.authors,
            abstract=paper.abstract,
            categories=paper.categories,
            submitted_date=paper.submitted_date,
            pdf_url=paper.pdf_url,
            doi=paper.doi,
            hook=paper.hook,
            summary=paper.summary,
            summary_status=paper.summary_status,
            is_featured=paper.is_featured,
            source_type=paper.source_type,
            vote_count=vote_count,
            comment_count=comment_count,
            user_has_voted=paper.id in voted_paper_ids,
        )
        items.append(item)

    return PaperListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        sort=sort,
    )


@router.get("/{arxiv_id}", response_model=PaperDetail)
async def get_paper(
    arxiv_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[AuthenticatedUser | None, Depends(get_current_user_optional)],
) -> PaperDetail:
    """Retrieve details of a single paper by its arXiv identifier."""
    votes_subq = (
        select(Vote.paper_id, func.count(Vote.id).label("vote_count"))
        .group_by(Vote.paper_id)
        .subquery()
    )
    comments_subq = (
        select(Comment.paper_id, func.count(Comment.id).label("comment_count"))
        .group_by(Comment.paper_id)
        .subquery()
    )

    vote_count_col = func.coalesce(votes_subq.c.vote_count, 0).label("vote_count")
    comment_count_col = func.coalesce(comments_subq.c.comment_count, 0).label("comment_count")

    query = (
        select(Paper, vote_count_col, comment_count_col)
        .outerjoin(votes_subq, Paper.id == votes_subq.c.paper_id)
        .outerjoin(comments_subq, Paper.id == comments_subq.c.paper_id)
        .where(Paper.arxiv_id == arxiv_id)
    )

    result = await db.execute(query)
    row = result.first()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Paper with arxiv_id '{arxiv_id}' not found",
        )

    paper, vote_count, comment_count = row

    # Check if the current user has voted
    user_has_voted = False
    if current_user is not None:
        vote_check = await db.execute(
            select(Vote.id).where(
                Vote.user_id == current_user.id,
                Vote.paper_id == paper.id,
            )
        )
        user_has_voted = vote_check.first() is not None

    return PaperDetail(
        id=paper.id,
        arxiv_id=paper.arxiv_id,
        title=paper.title,
        authors=paper.authors,
        abstract=paper.abstract,
        categories=paper.categories,
        submitted_date=paper.submitted_date,
        pdf_url=paper.pdf_url,
        doi=paper.doi,
        hook=paper.hook,
        summary=paper.summary,
        summary_status=paper.summary_status,
        is_featured=paper.is_featured,
        source_type=paper.source_type,
        vote_count=vote_count,
        comment_count=comment_count,
        user_has_voted=user_has_voted,
        summary_model=paper.summary_model,
        summary_prompt_version=paper.summary_prompt_version,
        summarized_at=paper.summarized_at,
        created_at=paper.created_at,
        updated_at=paper.updated_at,
    )
