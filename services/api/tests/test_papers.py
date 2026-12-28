"""Unit tests for paper endpoints (requires no Docker or network)."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from infall_api.database import get_db
from infall_api.main import app
from infall_api.models import Paper


def make_mock_paper(
    id: int = 1,
    arxiv_id: str = "2401.12345v1",
    title: str = "Attention Is All You Need",
    authors: list[str] | None = None,
    abstract: str = "Transformer architecture...",
    categories: list[str] | None = None,
    submitted_date: datetime | None = None,
    pdf_url: str = "https://arxiv.org/pdf/2401.12345v1.pdf",
    hook: str | None = "A breakthrough paper.",
    summary: str | None = "Full summary text here.",
    summary_status: str = "ready",
    is_featured: bool = True,
) -> Paper:
    """Helper to create a Paper model instance for testing."""
    paper = Paper(
        id=id,
        arxiv_id=arxiv_id,
        title=title,
        authors=authors or ["Alice Smith", "Bob Jones"],
        abstract=abstract,
        categories=categories or ["cs.AI", "cs.LG"],
        submitted_date=submitted_date or datetime(2024, 1, 15, 12, 0, tzinfo=timezone.utc),
        pdf_url=pdf_url,
        doi=None,
        hook=hook,
        summary=summary,
        summary_status=summary_status,
        summary_model="test-model",
        summary_prompt_version=1,
        is_featured=is_featured,
        source_type="arxiv",
        event_version=1,
        created_at=datetime(2024, 1, 15, 12, 5, tzinfo=timezone.utc),
        updated_at=datetime(2024, 1, 15, 12, 5, tzinfo=timezone.utc),
    )
    return paper


@pytest.mark.asyncio
async def test_list_papers_empty() -> None:
    """Test listing papers when database has no records."""
    mock_session = AsyncMock()
    # First query is total count
    count_result = MagicMock()
    count_result.scalar.return_value = 0
    # Second query is rows
    rows_result = MagicMock()
    rows_result.all.return_value = []

    mock_session.execute = AsyncMock(side_effect=[count_result, rows_result])

    app.dependency_overrides[get_db] = lambda: mock_session
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/papers?sort=new&limit=10&offset=0")

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data["items"] == []
        assert data["limit"] == 10
        assert data["offset"] == 0
        assert data["sort"] == "new"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_list_papers_returns_items() -> None:
    """Test listing papers with mock records and vote/comment counts."""
    mock_paper = make_mock_paper(id=42, arxiv_id="2401.99999v1")
    mock_session = AsyncMock()

    count_result = MagicMock()
    count_result.scalar.return_value = 1

    rows_result = MagicMock()
    # (paper, vote_score, up_count, down_count, comment_count)
    rows_result.all.return_value = [(mock_paper, 3, 5, 2, 2)]

    mock_session.execute = AsyncMock(side_effect=[count_result, rows_result])

    app.dependency_overrides[get_db] = lambda: mock_session
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/papers?sort=hot")

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert len(data["items"]) == 1
        item = data["items"][0]
        assert item["arxiv_id"] == "2401.99999v1"
        assert item["title"] == "Attention Is All You Need"
        assert item["vote_score"] == 3
        assert item["up_count"] == 5
        assert item["down_count"] == 2
        assert item["comment_count"] == 2
        assert item["user_vote_direction"] is None
        assert item["is_featured"] is True
        assert item["summary_status"] == "ready"
        assert item["hook"] == "A breakthrough paper."
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_list_papers_validation_errors() -> None:
    """Test validation errors for invalid query parameters."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Invalid sort option
        res1 = await client.get("/papers?sort=invalid")
        assert res1.status_code == 422

        # Invalid limit (< 1)
        res2 = await client.get("/papers?limit=0")
        assert res2.status_code == 422

        # Invalid limit (> 100)
        res3 = await client.get("/papers?limit=101")
        assert res3.status_code == 422

        # Invalid offset (< 0)
        res4 = await client.get("/papers?offset=-1")
        assert res4.status_code == 422


@pytest.mark.asyncio
async def test_get_paper_success() -> None:
    """Test retrieving details of an existing paper by arxiv_id."""
    mock_paper = make_mock_paper(id=1, arxiv_id="2401.12345v1")
    mock_session = AsyncMock()

    row_result = MagicMock()
    row_result.first.return_value = (mock_paper, 10, 12, 2, 3)
    mock_session.execute = AsyncMock(return_value=row_result)

    app.dependency_overrides[get_db] = lambda: mock_session
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/papers/2401.12345v1")

        assert response.status_code == 200
        data = response.json()
        assert data["arxiv_id"] == "2401.12345v1"
        assert data["vote_score"] == 10
        assert data["up_count"] == 12
        assert data["down_count"] == 2
        assert data["comment_count"] == 3
        assert data["hook"] == "A breakthrough paper."
        assert data["summary"] == "Full summary text here."
        assert data["summary_model"] == "test-model"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_get_paper_not_found() -> None:
    """Test retrieving a non-existent paper returns 404."""
    mock_session = AsyncMock()
    row_result = MagicMock()
    row_result.first.return_value = None
    mock_session.execute = AsyncMock(return_value=row_result)

    app.dependency_overrides[get_db] = lambda: mock_session
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/papers/nonexistent.id")

        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_get_paper_authenticated_voted() -> None:
    """Test retrieving paper details when authenticated user has voted."""
    from infall_api.auth import create_session
    from infall_api.redis_client import get_redis

    class FakeRedis:
        def __init__(self) -> None:
            self.store: dict[str, str] = {}

        async def get(self, key: str) -> str | None:
            return self.store.get(key)

        async def set(self, key: str, value: str, ex: int | None = None) -> None:
            self.store[key] = value

        async def delete(self, key: str) -> None:
            self.store.pop(key, None)

    fake_redis = FakeRedis()
    session_id, _ = await create_session(fake_redis, user_id=42, username="alice")

    mock_paper = make_mock_paper(id=1, arxiv_id="2401.12345v1")
    mock_session = AsyncMock()

    # 1. Paper query returns (paper, vote_score, up_count, down_count, comment_count)
    row_result = MagicMock()
    row_result.first.return_value = (mock_paper, 5, 7, 2, 2)

    # 2. Vote check query returns vote value (1 for upvote)
    vote_check_result = MagicMock()
    vote_check_result.scalar_one_or_none.return_value = 1

    mock_session.execute.side_effect = [row_result, vote_check_result]

    async def override_redis():
        yield fake_redis

    app.dependency_overrides[get_db] = lambda: mock_session
    app.dependency_overrides[get_redis] = override_redis
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            cookies={"infall_session": session_id},
        ) as client:
            response = await client.get("/papers/2401.12345v1")

        assert response.status_code == 200
        data = response.json()
        assert data["user_vote_direction"] == "up"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_get_paper_authenticated_downvoted() -> None:
    """Test retrieving paper details when authenticated user has downvoted."""
    from infall_api.auth import create_session
    from infall_api.redis_client import get_redis

    class FakeRedis:
        def __init__(self) -> None:
            self.store: dict[str, str] = {}

        async def get(self, key: str) -> str | None:
            return self.store.get(key)

        async def set(self, key: str, value: str, ex: int | None = None) -> None:
            self.store[key] = value

        async def delete(self, key: str) -> None:
            self.store.pop(key, None)

    fake_redis = FakeRedis()
    session_id, _ = await create_session(fake_redis, user_id=42, username="alice")

    mock_paper = make_mock_paper(id=1, arxiv_id="2401.12345v1")
    mock_session = AsyncMock()

    row_result = MagicMock()
    row_result.first.return_value = (mock_paper, -3, 2, 5, 1)

    vote_check_result = MagicMock()
    vote_check_result.scalar_one_or_none.return_value = -1

    mock_session.execute.side_effect = [row_result, vote_check_result]

    async def override_redis():
        yield fake_redis

    app.dependency_overrides[get_db] = lambda: mock_session
    app.dependency_overrides[get_redis] = override_redis
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
            cookies={"infall_session": session_id},
        ) as client:
            response = await client.get("/papers/2401.12345v1")

        assert response.status_code == 200
        data = response.json()
        assert data["user_vote_direction"] == "down"
    finally:
        app.dependency_overrides.clear()

@pytest.mark.asyncio
async def test_list_papers_category_filter() -> None:
    """A category filter is applied to both the count and the page, and echoed back."""
    mock_session = AsyncMock()
    count_result = MagicMock()
    count_result.scalar.return_value = 0
    rows_result = MagicMock()
    rows_result.all.return_value = []
    mock_session.execute = AsyncMock(side_effect=[count_result, rows_result])

    app.dependency_overrides[get_db] = lambda: mock_session
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/papers?sort=new&category=cs.LG")

        assert response.status_code == 200
        assert response.json()["category"] == "cs.LG"
        count_sql = str(mock_session.execute.await_args_list[0].args[0])
        page_sql = str(mock_session.execute.await_args_list[1].args[0])
        assert "papers.categories @>" in count_sql
        assert "papers.categories @>" in page_sql
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_list_papers_rejects_malformed_category() -> None:
    """Category must look like an arXiv code; anything else is a 422 before any query."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for bad in ["x", "cs.AI;drop", "a" * 40, "cs..AI"]:
            res = await client.get("/papers", params={"category": bad})
            assert res.status_code == 422, bad


@pytest.mark.asyncio
async def test_list_categories() -> None:
    """Categories come back in the order the query returns them, with counts."""
    mock_session = AsyncMock()
    rows_result = MagicMock()
    rows_result.all.return_value = [("cs.LG", 12), ("cs.AI", 9)]
    mock_session.execute = AsyncMock(return_value=rows_result)

    app.dependency_overrides[get_db] = lambda: mock_session
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/categories")
        assert response.status_code == 200
        assert response.json() == {
            "categories": [
                {"category": "cs.LG", "paper_count": 12},
                {"category": "cs.AI", "paper_count": 9},
            ]
        }
    finally:
        app.dependency_overrides.clear()
