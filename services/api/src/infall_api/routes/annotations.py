"""A reader's private bookmarks, highlights and notes on a paper (ADR 0010).

Annotations are visible only to their owner. A note may carry a cropped
screenshot of the PDF, stored in the row and capped at 2 MB.
"""

import base64
import binascii
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from infall_api.auth import AuthenticatedUser, get_current_user, require_csrf
from infall_api.database import get_db
from infall_api.models import Annotation
from infall_api.queries import get_paper_id
from infall_api.schemas import (
    ANNOTATION_IMAGE_MAX_BYTES,
    AnnotationCreateRequest,
    AnnotationOut,
    AnnotationRect,
    AnnotationsResponse,
)

router = APIRouter(tags=["annotations"])

MAX_ANNOTATIONS_PER_PAPER = 500
CREATE_RATE_LIMIT = 120  # per user per 10 minutes
IMAGE_SIGNATURES = {
    "image/png": b"\x89PNG\r\n\x1a\n",
    "image/jpeg": b"\xff\xd8\xff",
}


def decode_image(image_base64: str) -> tuple[bytes, str]:
    """Decode a base64 PNG or JPEG and check its size and signature."""
    try:
        data = base64.b64decode(image_base64, validate=True)
    except (binascii.Error, ValueError) as err:
        raise HTTPException(status_code=422, detail="Screenshot is not valid base64") from err
    if len(data) > ANNOTATION_IMAGE_MAX_BYTES:
        raise HTTPException(status_code=422, detail="Screenshot is larger than 2 MB")
    for media_type, signature in IMAGE_SIGNATURES.items():
        if data.startswith(signature):
            return data, media_type
    raise HTTPException(status_code=422, detail="Screenshot must be a PNG or JPEG image")


def to_annotation_out(annotation: Annotation, has_image: bool) -> AnnotationOut:
    return AnnotationOut(
        id=annotation.id,
        kind=annotation.kind,  # type: ignore[arg-type]
        page=annotation.page,
        color=annotation.color,  # type: ignore[arg-type]
        quote=annotation.quote,
        body=annotation.body,
        rects=[AnnotationRect(**r) for r in annotation.rects] if annotation.rects else None,
        has_image=has_image,
        created_at=annotation.created_at,
    )


def clean_text(value: str | None) -> str | None:
    """Trim text fields; an empty string means no value."""
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


@router.get("/papers/{arxiv_id}/annotations", response_model=AnnotationsResponse)
async def list_annotations(
    arxiv_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> AnnotationsResponse:
    """The signed-in reader's own annotations on a paper, in page order."""
    paper_id = await get_paper_id(db, arxiv_id)
    rows = (
        await db.execute(
            select(Annotation, Annotation.image_type.is_not(None).label("has_image"))
            .where(Annotation.user_id == user.id, Annotation.paper_id == paper_id)
            .order_by(Annotation.page.asc(), Annotation.created_at.asc(), Annotation.id.asc())
        )
    ).all()
    return AnnotationsResponse(
        annotations=[to_annotation_out(a, bool(has_image)) for a, has_image in rows]
    )


@router.post(
    "/papers/{arxiv_id}/annotations",
    response_model=AnnotationOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_annotation(
    arxiv_id: str,
    body: AnnotationCreateRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
) -> AnnotationOut:
    """Add a bookmark, highlight or note. Login and CSRF required."""
    quote = clean_text(body.quote)
    note_body = clean_text(body.body)

    if body.kind == "highlight" and (not quote or not body.rects):
        raise HTTPException(status_code=422, detail="A highlight needs the selected text")
    if body.kind == "note" and not note_body and not body.image_base64:
        raise HTTPException(status_code=422, detail="A note needs text or a screenshot")
    if body.image_base64 and body.kind != "note":
        raise HTTPException(status_code=422, detail="Only notes can carry a screenshot")

    image: bytes | None = None
    image_type: str | None = None
    if body.image_base64:
        image, image_type = decode_image(body.image_base64)

    recent = (
        await db.execute(
            select(func.count(Annotation.id)).where(
                Annotation.user_id == user.id,
                Annotation.created_at >= func.now() - text("INTERVAL '10 minutes'"),
            )
        )
    ).scalar() or 0
    if recent >= CREATE_RATE_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You are adding notes too quickly. Please wait a few minutes.",
        )

    paper_id = await get_paper_id(db, arxiv_id)
    existing = (
        await db.execute(
            select(func.count(Annotation.id)).where(
                Annotation.user_id == user.id, Annotation.paper_id == paper_id
            )
        )
    ).scalar() or 0
    if existing >= MAX_ANNOTATIONS_PER_PAPER:
        raise HTTPException(
            status_code=422,
            detail=f"A paper can hold at most {MAX_ANNOTATIONS_PER_PAPER} of your notes",
        )

    annotation = Annotation(
        user_id=user.id,
        paper_id=paper_id,
        kind=body.kind,
        page=body.page,
        color=body.color if body.kind == "highlight" else None,
        quote=quote if body.kind == "highlight" else None,
        body=note_body,
        rects=(
            [r.model_dump() for r in body.rects]
            if body.kind == "highlight" and body.rects
            else None
        ),
        image=image,
        image_type=image_type,
    )
    db.add(annotation)
    await db.commit()
    await db.refresh(annotation)
    return to_annotation_out(annotation, image is not None)


@router.delete("/annotations/{annotation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_annotation(
    annotation_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
) -> None:
    """Delete one of your own annotations."""
    annotation = (
        await db.execute(select(Annotation).where(Annotation.id == annotation_id))
    ).scalar_one_or_none()
    # Someone else's annotation is reported as missing, so ids reveal nothing.
    if annotation is None or annotation.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Annotation not found")
    await db.delete(annotation)
    await db.commit()


@router.get(
    "/annotations/{annotation_id}/image",
    response_class=Response,
    responses={200: {"content": {"image/png": {}, "image/jpeg": {}}}},
)
async def get_annotation_image(
    annotation_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> Response:
    """The screenshot attached to one of your notes."""
    annotation = (
        await db.execute(
            select(Annotation)
            .options(undefer(Annotation.image))
            .where(Annotation.id == annotation_id)
        )
    ).scalar_one_or_none()
    if (
        annotation is None
        or annotation.user_id != user.id
        or annotation.image is None
        or annotation.image_type is None
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screenshot not found")
    return Response(
        content=annotation.image,
        media_type=annotation.image_type,
        headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"},
    )
