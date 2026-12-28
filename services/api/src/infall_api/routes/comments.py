"""Comment routes for InFall API."""

import os
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from infall_api.auth import (
    AuthenticatedUser,
    get_current_user,
    get_current_user_optional,
    require_csrf,
)
from infall_api.database import get_db
from infall_api.models import Comment, Paper, User
from infall_api.schemas import (
    COMMENT_BODY_MAX_LENGTH,
    CommentCreateRequest,
    CommentOut,
    CommentsResponse,
)

router = APIRouter(tags=["comments"])

COMMENT_BODY_MIN_LENGTH = 1
# Threads are rendered client-side from the whole list, so the page is large and
# ordered oldest-first: a reply always arrives after its parent.
COMMENTS_DEFAULT_LIMIT = 500
COMMENTS_MAX_LIMIT = 1000
DEFAULT_COMMENT_RATE_LIMIT = 20  # comments per user per 10 minutes


def get_comment_rate_limit() -> int:
    try:
        return int(os.environ.get("COMMENT_RATE_LIMIT", str(DEFAULT_COMMENT_RATE_LIMIT)))
    except ValueError:
        return DEFAULT_COMMENT_RATE_LIMIT


async def get_paper_id(db: AsyncSession, arxiv_id: str) -> int:
    paper_id = (await db.execute(select(Paper.id).where(Paper.arxiv_id == arxiv_id))).scalar()
    if paper_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Paper with arxiv_id '{arxiv_id}' not found",
        )
    return paper_id


def to_comment_out(comment: Comment, username: str, current_user_id: int | None) -> CommentOut:
    """Serialize a comment; a soft-deleted one keeps its place but loses body and author."""
    if comment.deleted_at is not None:
        return CommentOut(
            id=comment.id,
            paper_id=comment.paper_id,
            user_id=None,
            username=None,
            parent_id=comment.parent_id,
            body="",
            created_at=comment.created_at,
            is_own=False,
            is_deleted=True,
        )
    return CommentOut(
        id=comment.id,
        paper_id=comment.paper_id,
        user_id=comment.user_id,
        username=username,
        parent_id=comment.parent_id,
        body=comment.body,
        created_at=comment.created_at,
        is_own=comment.user_id == current_user_id,
    )


@router.get("/papers/{arxiv_id}/comments", response_model=CommentsResponse)
async def list_comments(
    arxiv_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[AuthenticatedUser | None, Depends(get_current_user_optional)],
    limit: int = Query(default=COMMENTS_DEFAULT_LIMIT, ge=1, le=COMMENTS_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
) -> CommentsResponse:
    """List comments on a paper, oldest first. `total` counts visible comments only."""
    paper_id = await get_paper_id(db, arxiv_id)

    total = (
        await db.execute(
            select(func.count(Comment.id)).where(
                Comment.paper_id == paper_id, Comment.deleted_at.is_(None)
            )
        )
    ).scalar() or 0

    rows = (
        await db.execute(
            select(Comment, User.username)
            .join(User, Comment.user_id == User.id)
            .where(Comment.paper_id == paper_id)
            .order_by(Comment.created_at.asc(), Comment.id.asc())
            .offset(offset)
            .limit(limit)
        )
    ).all()

    current_user_id = current_user.id if current_user else None
    return CommentsResponse(
        comments=[to_comment_out(c, username, current_user_id) for c, username in rows],
        total=total,
    )


@router.post(
    "/papers/{arxiv_id}/comments",
    response_model=CommentOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_comment(
    arxiv_id: str,
    body: CommentCreateRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
) -> CommentOut:
    """Create a comment or a reply on a paper. Login and CSRF required."""
    stripped_body = body.body.strip()
    if len(stripped_body) < COMMENT_BODY_MIN_LENGTH:
        raise HTTPException(status_code=422, detail="Comment body cannot be empty")
    if len(stripped_body) > COMMENT_BODY_MAX_LENGTH:
        raise HTTPException(
            status_code=422,
            detail=f"Comment body exceeds maximum length of {COMMENT_BODY_MAX_LENGTH} characters",
        )

    recent = (
        await db.execute(
            select(func.count(Comment.id)).where(
                Comment.user_id == user.id,
                Comment.created_at >= func.now() - text("INTERVAL '10 minutes'"),
            )
        )
    ).scalar() or 0
    if recent >= get_comment_rate_limit():
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You are commenting too quickly. Please wait a few minutes.",
        )

    paper_id = await get_paper_id(db, arxiv_id)

    if body.parent_id is not None:
        parent = await db.execute(
            select(Comment.id).where(
                Comment.id == body.parent_id,
                Comment.paper_id == paper_id,
                Comment.deleted_at.is_(None),
            )
        )
        if not parent.first():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Parent comment not found on this paper",
            )

    comment = Comment(
        paper_id=paper_id,
        user_id=user.id,
        parent_id=body.parent_id,
        body=stripped_body,
    )
    db.add(comment)
    await db.commit()
    await db.refresh(comment)
    return to_comment_out(comment, user.username, user.id)


@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    comment_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
) -> None:
    """Delete own comment. Login, CSRF, and ownership required.

    A comment without replies is removed. A comment with replies is soft-deleted:
    the row stays so other people's replies are not cascaded away, and its body is
    cleared so the text is really gone.
    """
    comment = (
        await db.execute(select(Comment).where(Comment.id == comment_id))
    ).scalar_one_or_none()
    if comment is None or comment.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comment not found")
    if comment.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own comments",
        )

    has_replies = (
        await db.execute(select(Comment.id).where(Comment.parent_id == comment.id).limit(1))
    ).first() is not None
    if has_replies:
        comment.body = ""
        comment.deleted_at = func.now()
    else:
        await db.delete(comment)
    await db.commit()
