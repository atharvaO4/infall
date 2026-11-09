"""Comment routes for InFall API."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from infall_api.auth import (
    AuthenticatedUser,
    get_current_user,
    get_current_user_optional,
    require_csrf,
)
from infall_api.database import get_db
from infall_api.models import Comment, Paper, User
from infall_api.schemas import CommentCreateRequest, CommentOut, CommentsResponse

router = APIRouter(tags=["comments"])

COMMENT_BODY_MAX_LENGTH = 5000
COMMENT_BODY_MIN_LENGTH = 1


@router.get("/papers/{arxiv_id}/comments", response_model=CommentsResponse)
async def list_comments(
    arxiv_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[AuthenticatedUser | None, Depends(get_current_user_optional)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> CommentsResponse:
    """List comments on a paper, newest first."""
    # Look up paper
    paper_result = await db.execute(select(Paper.id).where(Paper.arxiv_id == arxiv_id))
    paper_row = paper_result.first()
    if not paper_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Paper with arxiv_id '{arxiv_id}' not found",
        )
    paper_id: int = paper_row[0]

    # Count total comments
    count_result = await db.execute(
        select(func.count(Comment.id)).where(Comment.paper_id == paper_id)
    )
    total = count_result.scalar() or 0

    # Query comments with usernames
    query = (
        select(Comment, User.username)
        .join(User, Comment.user_id == User.id)
        .where(Comment.paper_id == paper_id)
        .order_by(Comment.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(query)
    rows = result.all()

    current_user_id = current_user.id if current_user else None
    comments = [
        CommentOut(
            id=comment.id,
            paper_id=comment.paper_id,
            user_id=comment.user_id,
            username=username,
            parent_id=comment.parent_id,
            body=comment.body,
            created_at=comment.created_at,
            is_own=comment.user_id == current_user_id,
        )
        for comment, username in rows
    ]

    return CommentsResponse(comments=comments, total=total)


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
    """Create a comment on a paper. Login and CSRF required."""
    # Validate body length
    stripped_body = body.body.strip()
    if len(stripped_body) < COMMENT_BODY_MIN_LENGTH:
        raise HTTPException(
            status_code=422,
            detail="Comment body cannot be empty",
        )
    if len(stripped_body) > COMMENT_BODY_MAX_LENGTH:
        raise HTTPException(
            status_code=422,
            detail=f"Comment body exceeds maximum length of {COMMENT_BODY_MAX_LENGTH} characters",
        )

    # Look up paper
    paper_result = await db.execute(select(Paper.id).where(Paper.arxiv_id == arxiv_id))
    paper_row = paper_result.first()
    if not paper_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Paper with arxiv_id '{arxiv_id}' not found",
        )
    paper_id: int = paper_row[0]

    # If parent_id is provided, verify it exists and belongs to the same paper
    if body.parent_id is not None:
        parent_result = await db.execute(
            select(Comment.id).where(
                Comment.id == body.parent_id,
                Comment.paper_id == paper_id,
            )
        )
        if not parent_result.first():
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

    return CommentOut(
        id=comment.id,
        paper_id=comment.paper_id,
        user_id=comment.user_id,
        username=user.username,
        parent_id=comment.parent_id,
        body=comment.body,
        created_at=comment.created_at,
        is_own=True,
    )


@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    comment_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
) -> None:
    """Delete own comment. Login, CSRF, and ownership required."""
    result = await db.execute(select(Comment).where(Comment.id == comment_id))
    comment = result.scalar_one_or_none()
    if not comment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment not found",
        )
    if comment.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own comments",
        )
    await db.delete(comment)
    await db.commit()
