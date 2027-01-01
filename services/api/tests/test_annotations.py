"""Unit tests for bookmarks, highlights and notes (no Docker or network)."""

import base64
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fakes import FakeRedis, overrides, result
from httpx import ASGITransport, AsyncClient

from infall_api.auth import create_session
from infall_api.main import app
from infall_api.models import Annotation
from infall_api.routes.annotations import CREATE_RATE_LIMIT, MAX_ANNOTATIONS_PER_PAPER
from infall_api.schemas import ANNOTATION_IMAGE_MAX_BYTES

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
NOW = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)
HIGHLIGHT = {
    "kind": "highlight",
    "page": 2,
    "color": "teal",
    "quote": "  a selected passage ",
    "rects": [{"x": 0.1, "y": 0.2, "w": 0.5, "h": 0.02}],
}


def make_annotation(**fields: Any) -> Annotation:
    values: dict[str, Any] = {
        "id": 7,
        "user_id": 1,
        "paper_id": 10,
        "kind": "note",
        "page": 1,
        "color": None,
        "quote": None,
        "body": "A thought",
        "rects": None,
        "image": None,
        "image_type": None,
        "created_at": NOW,
    }
    values.update(fields)
    return Annotation(**values)


def db_for_create(recent: int = 0, existing: int = 0) -> AsyncMock:
    """DB mock for POST: recent-count, paper id, per-paper count; refresh fills the row."""
    db = AsyncMock()
    db.add = lambda obj: None
    db.execute.side_effect = [result(scalar=recent), result(scalar=10), result(scalar=existing)]

    async def refresh(obj: Annotation) -> None:
        obj.id = 99
        obj.created_at = NOW

    db.refresh.side_effect = refresh
    return db


async def signed_in(redis: FakeRedis, user_id: int = 1) -> tuple[dict[str, str], dict[str, str]]:
    session_id, csrf = await create_session(redis, user_id=user_id, username="alice")
    return {"infall_session": session_id}, {"X-CSRF-Token": csrf}


def client(cookies: dict[str, str], headers: dict[str, str] | None = None) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        cookies=cookies,
        headers=headers or {},
    )


@pytest.mark.asyncio
async def test_list_requires_login() -> None:
    with overrides(db=AsyncMock(), redis=FakeRedis()):
        async with client({}) as c:
            res = await c.get("/papers/2401.01234/annotations")
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_list_returns_own_annotations_without_image_bytes() -> None:
    redis = FakeRedis()
    cookies, _ = await signed_in(redis)
    db = AsyncMock()
    rows = [
        (make_annotation(id=1, kind="bookmark", body=None), False),
        (make_annotation(id=2, image_type="image/png"), True),
    ]
    db.execute.side_effect = [result(scalar=10), result(all=rows)]
    with overrides(db=db, redis=redis):
        async with client(cookies) as c:
            res = await c.get("/papers/2401.01234/annotations")
    assert res.status_code == 200
    items = res.json()["annotations"]
    assert [i["id"] for i in items] == [1, 2]
    assert items[1]["has_image"] is True
    assert "image" not in items[1]


@pytest.mark.asyncio
async def test_create_needs_csrf() -> None:
    redis = FakeRedis()
    cookies, _ = await signed_in(redis)
    with overrides(db=db_for_create(), redis=redis):
        async with client(cookies) as c:
            res = await c.post("/papers/2401.01234/annotations", json=HIGHLIGHT)
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_create_highlight() -> None:
    redis = FakeRedis()
    cookies, headers = await signed_in(redis)
    with overrides(db=db_for_create(), redis=redis):
        async with client(cookies, headers) as c:
            res = await c.post("/papers/2401.01234/annotations", json=HIGHLIGHT)
    assert res.status_code == 201
    body = res.json()
    assert body["id"] == 99
    assert body["quote"] == "a selected passage"
    assert body["color"] == "teal"
    assert body["rects"] == HIGHLIGHT["rects"]
    assert body["has_image"] is False


@pytest.mark.asyncio
async def test_create_note_with_screenshot() -> None:
    redis = FakeRedis()
    cookies, headers = await signed_in(redis)
    payload = {"kind": "note", "page": 3, "image_base64": base64.b64encode(PNG).decode()}
    with overrides(db=db_for_create(), redis=redis):
        async with client(cookies, headers) as c:
            res = await c.post("/papers/2401.01234/annotations", json=payload)
    assert res.status_code == 201
    assert res.json()["has_image"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        {"kind": "highlight", "page": 1, "quote": "text"},  # no rects
        {"kind": "highlight", "page": 1, "rects": HIGHLIGHT["rects"], "quote": "   "},
        {"kind": "note", "page": 1, "body": "  "},  # empty note
        {"kind": "bookmark", "page": 1, "image_base64": base64.b64encode(PNG).decode()},
        {"kind": "note", "page": 1, "image_base64": "not base64!"},
        {"kind": "note", "page": 1, "image_base64": base64.b64encode(b"GIF89a....").decode()},
        {"kind": "note", "page": 0, "body": "page zero"},
        {"kind": "comment", "page": 1, "body": "unknown kind"},
        {"kind": "highlight", "page": 1, "quote": "q", "rects": [{"x": 2, "y": 0, "w": 1, "h": 1}]},
    ],
)
async def test_create_rejects_invalid(payload: dict[str, Any]) -> None:
    redis = FakeRedis()
    cookies, headers = await signed_in(redis)
    with overrides(db=db_for_create(), redis=redis):
        async with client(cookies, headers) as c:
            res = await c.post("/papers/2401.01234/annotations", json=payload)
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_create_rejects_oversized_screenshot() -> None:
    redis = FakeRedis()
    cookies, headers = await signed_in(redis)
    big = PNG + b"\x00" * ANNOTATION_IMAGE_MAX_BYTES
    payload = {"kind": "note", "page": 1, "image_base64": base64.b64encode(big).decode()}
    with overrides(db=db_for_create(), redis=redis):
        async with client(cookies, headers) as c:
            res = await c.post("/papers/2401.01234/annotations", json=payload)
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_create_rate_limited() -> None:
    redis = FakeRedis()
    cookies, headers = await signed_in(redis)
    with overrides(db=db_for_create(recent=CREATE_RATE_LIMIT), redis=redis):
        async with client(cookies, headers) as c:
            res = await c.post("/papers/2401.01234/annotations", json=HIGHLIGHT)
    assert res.status_code == 429


@pytest.mark.asyncio
async def test_create_caps_annotations_per_paper() -> None:
    redis = FakeRedis()
    cookies, headers = await signed_in(redis)
    with overrides(db=db_for_create(existing=MAX_ANNOTATIONS_PER_PAPER), redis=redis):
        async with client(cookies, headers) as c:
            res = await c.post("/papers/2401.01234/annotations", json=HIGHLIGHT)
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_delete_own_annotation() -> None:
    redis = FakeRedis()
    cookies, headers = await signed_in(redis)
    db = AsyncMock()
    db.execute.return_value = result(scalar_one_or_none=make_annotation(user_id=1))
    with overrides(db=db, redis=redis):
        async with client(cookies, headers) as c:
            res = await c.delete("/annotations/7")
    assert res.status_code == 204
    db.delete.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_someone_elses_annotation_is_404() -> None:
    redis = FakeRedis()
    cookies, headers = await signed_in(redis)
    db = AsyncMock()
    db.execute.return_value = result(scalar_one_or_none=make_annotation(user_id=2))
    with overrides(db=db, redis=redis):
        async with client(cookies, headers) as c:
            res = await c.delete("/annotations/7")
    assert res.status_code == 404
    db.delete.assert_not_called()


@pytest.mark.asyncio
async def test_image_served_to_owner_only() -> None:
    redis = FakeRedis()
    cookies, _ = await signed_in(redis)
    own = make_annotation(user_id=1, image=PNG, image_type="image/png")
    other = make_annotation(user_id=2, image=PNG, image_type="image/png")
    db = AsyncMock()
    db.execute.side_effect = [result(scalar_one_or_none=own), result(scalar_one_or_none=other)]
    with overrides(db=db, redis=redis):
        async with client(cookies) as c:
            mine = await c.get("/annotations/7/image")
            theirs = await c.get("/annotations/8/image")
    assert mine.status_code == 200
    assert mine.content == PNG
    assert mine.headers["content-type"] == "image/png"
    assert mine.headers["cache-control"].startswith("private")
    assert theirs.status_code == 404
