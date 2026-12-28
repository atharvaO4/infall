"""Paper routes for InFall API."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from infall_api.auth import AuthenticatedUser, get_current_user_optional
from infall_api.database import get_db
from infall_api.models import Paper, Vote
from infall_api.queries import (
    VoteDirection,
    comment_counts_subquery,
    direction_from_value,
    vote_totals_subquery,
)
from infall_api.schemas import (
    CategoriesResponse,
    CategoryCount,
    PaperDetail,
    PaperListItem,
    PaperListResponse,
)

router = APIRouter(tags=["papers"])

# arXiv category codes look like "cs.AI", "stat.ML", "hep-th", "astro-ph.CO".
CATEGORY_PATTERN = r"^[A-Za-z][A-Za-z\-]*(\.[A-Za-z\-]+)?$"
CATEGORIES_LIMIT = 12


def papers_with_counts() -> Select[Any]:
    """SELECT Paper plus its vote score, up/down counts and visible comment count."""
    votes = vote_totals_subquery()
    comments = comment_counts_subquery()
    return (
        select(
            Paper,
            func.coalesce(votes.c.vote_score, 0).label("vote_score"),
            func.coalesce(votes.c.up_count, 0).label("up_count"),
            func.coalesce(votes.c.down_count, 0).label("down_count"),
            func.coalesce(comments.c.comment_count, 0).label("comment_count"),
        )
        .outerjoin(votes, Paper.id == votes.c.paper_id)
        .outerjoin(comments, Paper.id == comments.c.paper_id)
    )


def to_list_item(
    paper: Paper,
    vote_score: int,
    up_count: int,
    down_count: int,
    comment_count: int,
    user_vote_direction: VoteDirection | None,
) -> dict[str, Any]:
    """Field values shared by PaperListItem and PaperDetail."""
    return {
        "id": paper.id,
        "arxiv_id": paper.arxiv_id,
        "title": paper.title,
        "authors": paper.authors,
        "abstract": paper.abstract,
        "categories": paper.categories,
        "submitted_date": paper.submitted_date,
        "pdf_url": paper.pdf_url,
        "doi": paper.doi,
        "hook": paper.hook,
        "summary": paper.summary,
        "summary_status": paper.summary_status,
        "is_featured": paper.is_featured,
        "source_type": paper.source_type,
        "vote_score": vote_score,
        "up_count": up_count,
        "down_count": down_count,
        "comment_count": comment_count,
        "user_vote_direction": user_vote_direction,
    }


@router.get("/papers", response_model=PaperListResponse)
async def list_papers(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[AuthenticatedUser | None, Depends(get_current_user_optional)],
    sort: Literal["new", "hot"] = "hot",
    category: Annotated[
        str | None, Query(min_length=2, max_length=32, pattern=CATEGORY_PATTERN)
    ] = None,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PaperListResponse:
    """List research papers sorted by 'new' or 'hot', optionally within one category."""
    count_stmt = select(func.count(Paper.id))
    query = papers_with_counts()
    if category is not None:
        count_stmt = count_stmt.where(Paper.categories.contains([category]))
        query = query.where(Paper.categories.contains([category]))

    total = (await db.execute(count_stmt)).scalar() or 0

    if sort == "new":
        query = query.order_by(Paper.submitted_date.desc(), Paper.id.desc())
    else:
        # Hot ranking per ADR 0005, using the net score: score / (age_hours + 2)^1.5.
        # A negative score therefore sinks below unvoted papers, as intended.
        age_hours = func.extract("epoch", func.now() - Paper.submitted_date) / 3600.0
        safe_age_hours = func.greatest(age_hours, 0.0)  # tolerate clock drift
        hot_score = query.selected_columns.vote_score / func.power(safe_age_hours + 2.0, 1.5)
        query = query.order_by(hot_score.desc(), Paper.submitted_date.desc(), Paper.id.desc())

    rows = (await db.execute(query.offset(offset).limit(limit))).all()

    directions: dict[int, VoteDirection] = {}
    if current_user is not None and rows:
        voted = await db.execute(
            select(Vote.paper_id, Vote.value).where(
                Vote.user_id == current_user.id,
                Vote.paper_id.in_([row[0].id for row in rows]),
            )
        )
        for paper_id, value in voted.all():
            direction = direction_from_value(value)
            if direction is not None:
                directions[paper_id] = direction

    items = [
        PaperListItem(
            **to_list_item(paper, score, ups, downs, comment_count, directions.get(paper.id))
        )
        for paper, score, ups, downs, comment_count in rows
    ]
    return PaperListResponse(
        items=items, total=total, limit=limit, offset=offset, sort=sort, category=category
    )


@router.get("/categories", response_model=CategoriesResponse)
async def list_categories(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CategoriesResponse:
    """The most common paper categories, for feed filters."""
    category = func.unnest(Paper.categories).label("category")
    inner = select(category).subquery()
    stmt = (
        select(inner.c.category, func.count().label("paper_count"))
        .group_by(inner.c.category)
        .order_by(func.count().desc(), inner.c.category)
        .limit(CATEGORIES_LIMIT)
    )
    rows = (await db.execute(stmt)).all()
    return CategoriesResponse(
        categories=[CategoryCount(category=c, paper_count=n) for c, n in rows]
    )


@router.get("/papers/{arxiv_id}", response_model=PaperDetail)
async def get_paper(
    arxiv_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[AuthenticatedUser | None, Depends(get_current_user_optional)],
) -> PaperDetail:
    """Retrieve details of a single paper by its arXiv identifier."""
    row = (await db.execute(papers_with_counts().where(Paper.arxiv_id == arxiv_id))).first()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Paper with arxiv_id '{arxiv_id}' not found",
        )
    paper, score, ups, downs, comment_count = row

    direction: VoteDirection | None = None
    if current_user is not None:
        value = (
            await db.execute(
                select(Vote.value).where(Vote.user_id == current_user.id, Vote.paper_id == paper.id)
            )
        ).scalar_one_or_none()
        direction = direction_from_value(value)

    return PaperDetail(
        **to_list_item(paper, score, ups, downs, comment_count, direction),
        summary_model=paper.summary_model,
        summary_prompt_version=paper.summary_prompt_version,
        summarized_at=paper.summarized_at,
        created_at=paper.created_at,
        updated_at=paper.updated_at,
    )
