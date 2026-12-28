"""Unit tests for comment endpoints (requires no Docker or network)."""

from collections.abc import AsyncGenerator
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from infall_api.auth import create_session
from infall_api.database import get_db
from infall_api.main import app
from infall_api.models import Comment
from infall_api.redis_client import get_redis


class FakeRedis:
    """In-memory Redis fake for testing."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.store[key] = value

    async def delete(self, key: str) -> None:
        self.store.pop(key, None)


@pytest.fixture
def fake_redis() -> FakeRedis:
    return FakeRedis()


def make_comment(
    id: int = 1,
    paper_id: int = 10,
    user_id: int = 1,
    body: str = "Great paper!",
    parent_id: int | None = None,
) -> Comment:
    return Comment(
        id=id,
        paper_id=paper_id,
        user_id=user_id,
        parent_id=parent_id,
        body=body,
        created_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
        updated_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
    )


@pytest.mark.asyncio
async def test_list_comments_paper_not_found() -> None:
    """Listing comments for nonexistent paper returns 404."""
    mock_db = AsyncMock()
    mock_res = MagicMock()
    mock_res.scalar.return_value = None
    mock_db.execute.return_value = mock_res

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_db] = override_db
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            res = await client.get("/papers/nonexistent/comments")
            assert res.status_code == 404
            assert "not found" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_list_comments_success(fake_redis: FakeRedis) -> None:
    """Listing comments returns comments with is_own flag appropriately set."""
    session_id, _ = await create_session(fake_redis, user_id=1, username="alice")

    mock_db = AsyncMock()
    # 1. Paper exists (id=10)
    mock_paper = MagicMock()
    mock_paper.scalar.return_value = 10

    # 2. Total count -> 2
    mock_count = MagicMock()
    mock_count.scalar.return_value = 2

    # 3. Comments rows: (comment, username)
    c1 = make_comment(id=1, user_id=1, body="Alice's comment")
    c2 = make_comment(id=2, user_id=2, body="Bob's comment")
    mock_rows = MagicMock()
    mock_rows.all.return_value = [(c1, "alice"), (c2, "bob")]

    mock_db.execute.side_effect = [mock_paper, mock_count, mock_rows]

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            cookies={"infall_session": session_id},
        ) as client:
            res = await client.get("/papers/2401.0001/comments")
            assert res.status_code == 200
            data = res.json()
            assert data["total"] == 2
            assert len(data["comments"]) == 2
            # Alice's comment has is_own=True
            assert data["comments"][0]["username"] == "alice"
            assert data["comments"][0]["is_own"] is True
            # Bob's comment has is_own=False
            assert data["comments"][1]["username"] == "bob"
            assert data["comments"][1]["is_own"] is False
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_comment_unauthenticated() -> None:
    """Creating comment without login returns 401."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/papers/2401.0001/comments", json={"body": "Hello"})
        assert res.status_code == 401


@pytest.mark.asyncio
async def test_create_comment_validation_empty(fake_redis: FakeRedis) -> None:
    """Creating comment with empty or whitespace-only body returns 422."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_redis] = override_redis
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            cookies={"infall_session": session_id},
            headers={"X-CSRF-Token": csrf_token},
        ) as client:
            res = await client.post("/papers/2401.0001/comments", json={"body": "   "})
            assert res.status_code == 422
            assert "empty" in res.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_comment_validation_too_long(fake_redis: FakeRedis) -> None:
    """Creating comment longer than 5000 characters returns 422."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_redis] = override_redis
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            cookies={"infall_session": session_id},
            headers={"X-CSRF-Token": csrf_token},
        ) as client:
            res = await client.post(
                "/papers/2401.0001/comments",
                json={"body": "a" * 5001},
            )
            assert res.status_code == 422
            assert "exceeds" in res.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_comment_success(fake_redis: FakeRedis) -> None:
    """Creating comment succeeds with valid session, CSRF, and body."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()

    async def refresh_comment(c: Comment) -> None:
        c.id = 42
        c.created_at = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)

    mock_db.refresh = AsyncMock(side_effect=refresh_comment)

    # Paper lookup -> found paper id=10
    mock_paper = MagicMock()
    mock_paper.scalar.return_value = 10
    recent_count = MagicMock()
    recent_count.scalar.return_value = 0  # under the rate limit
    mock_db.execute.side_effect = [recent_count, mock_paper]

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            cookies={"infall_session": session_id},
            headers={"X-CSRF-Token": csrf_token},
        ) as client:
            res = await client.post(
                "/papers/2401.0001/comments",
                json={"body": "This is insightful."},
            )
            assert res.status_code == 201
            data = res.json()
            assert data["id"] == 42
            assert data["username"] == "alice"
            assert data["body"] == "This is insightful."
            assert data["is_own"] is True
            mock_db.add.assert_called_once()
            mock_db.commit.assert_called_once()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_delete_comment_unauthorized(fake_redis: FakeRedis) -> None:
    """Deleting comment by someone who does not own it returns 403."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    mock_db = AsyncMock()
    # Comment exists but owned by user_id=2 (Bob)
    comment = make_comment(id=5, user_id=2)
    mock_res = MagicMock()
    mock_res.scalar_one_or_none.return_value = comment
    mock_db.execute.return_value = mock_res

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            cookies={"infall_session": session_id},
            headers={"X-CSRF-Token": csrf_token},
        ) as client:
            res = await client.delete("/comments/5")
            assert res.status_code == 403
            assert "only delete your own" in res.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_delete_comment_success(fake_redis: FakeRedis) -> None:
    """Deleting own comment returns 204."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    mock_db = AsyncMock()
    mock_db.delete = AsyncMock()
    mock_db.commit = AsyncMock()

    # Comment exists, owned by user_id=1 (Alice), and has no replies
    comment = make_comment(id=5, user_id=1)
    mock_res = MagicMock()
    mock_res.scalar_one_or_none.return_value = comment
    no_replies = MagicMock()
    no_replies.first.return_value = None
    mock_db.execute.side_effect = [mock_res, no_replies]

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            cookies={"infall_session": session_id},
            headers={"X-CSRF-Token": csrf_token},
        ) as client:
            res = await client.delete("/comments/5")
            assert res.status_code == 204
            mock_db.delete.assert_called_once_with(comment)
            mock_db.commit.assert_called_once()
    finally:
        app.dependency_overrides.clear()


async def _delete_as_alice(fake_redis: FakeRedis, mock_db: AsyncMock, comment_id: int) -> int:
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            cookies={"infall_session": session_id},
            headers={"X-CSRF-Token": csrf_token},
        ) as client:
            res = await client.delete(f"/comments/{comment_id}")
            return res.status_code
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_delete_comment_with_replies_is_soft_deleted(fake_redis: FakeRedis) -> None:
    """A comment with replies keeps its row (so replies survive) but loses its body."""
    comment = make_comment(id=5, user_id=1, body="original text")
    found = MagicMock()
    found.scalar_one_or_none.return_value = comment
    has_reply = MagicMock()
    has_reply.first.return_value = (6,)

    mock_db = AsyncMock()
    mock_db.delete = AsyncMock()
    mock_db.execute.side_effect = [found, has_reply]

    assert await _delete_as_alice(fake_redis, mock_db, 5) == 204
    mock_db.delete.assert_not_called()
    assert comment.body == ""
    assert comment.deleted_at is not None
    mock_db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_already_deleted_comment_is_404(fake_redis: FakeRedis) -> None:
    """Deleting a tombstone again is a 404, not a second write."""
    comment = make_comment(id=5, user_id=1)
    comment.deleted_at = datetime(2026, 1, 2, tzinfo=timezone.utc)
    found = MagicMock()
    found.scalar_one_or_none.return_value = comment
    mock_db = AsyncMock()
    mock_db.execute.return_value = found

    assert await _delete_as_alice(fake_redis, mock_db, 5) == 404
    mock_db.commit.assert_not_called()


@pytest.mark.asyncio
async def test_list_comments_hides_deleted_body_and_author() -> None:
    """Soft-deleted comments are listed as tombstones without body or author."""
    alive = make_comment(id=1, user_id=1, body="hello")
    dead = make_comment(id=2, user_id=2, body="should never be shown", parent_id=None)
    dead.deleted_at = datetime(2026, 1, 2, tzinfo=timezone.utc)
    reply = make_comment(id=3, user_id=1, body="reply", parent_id=2)

    paper = MagicMock()
    paper.scalar.return_value = 10
    count = MagicMock()
    count.scalar.return_value = 2
    rows = MagicMock()
    rows.all.return_value = [(alive, "alice"), (dead, "bob"), (reply, "alice")]
    mock_db = AsyncMock()
    mock_db.execute.side_effect = [paper, count, rows]

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_db] = override_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.get("/papers/2401.0001/comments")
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 2
    tombstone = data["comments"][1]
    assert tombstone["is_deleted"] is True
    assert tombstone["body"] == ""
    assert tombstone["username"] is None
    assert tombstone["user_id"] is None
    assert data["comments"][2]["parent_id"] == 2
    assert "should never be shown" not in res.text


@pytest.mark.asyncio
async def test_create_comment_rejects_oversized_payload_early(fake_redis: FakeRedis) -> None:
    """Bodies far beyond the limit are rejected by schema validation (422)."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    app.dependency_overrides[get_redis] = override_redis
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            cookies={"infall_session": session_id},
            headers={"X-CSRF-Token": csrf_token},
        ) as client:
            res = await client.post(
                "/papers/2401.0001/comments", json={"body": "x" * 20_001}
            )
            assert res.status_code == 422
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_comment_rate_limited(fake_redis: FakeRedis) -> None:
    """Too many comments in 10 minutes returns 429 before anything is written."""
    session_id, csrf_token = await create_session(fake_redis, user_id=1, username="alice")
    recent_count = MagicMock()
    recent_count.scalar.return_value = 20
    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.execute.return_value = recent_count

    async def override_redis() -> AsyncGenerator[FakeRedis, None]:
        yield fake_redis

    async def override_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[get_redis] = override_redis
    app.dependency_overrides[get_db] = override_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
            cookies={"infall_session": session_id},
            headers={"X-CSRF-Token": csrf_token},
        ) as client:
            res = await client.post("/papers/2401.0001/comments", json={"body": "hi"})
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 429
    mock_db.add.assert_not_called()
    mock_db.commit.assert_not_called()
