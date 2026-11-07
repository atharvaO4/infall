"""Integration tests for InFall API endpoints against real database."""

from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from infall_api.database import get_database_url, get_db
from infall_api.main import app

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
async def override_db_dependency() -> AsyncGenerator[None, None]:
    """Provide a fresh NullPool database session per test to avoid event loop conflicts with asyncpg."""
    engine = create_async_engine(get_database_url(), poolclass=NullPool)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    async def _get_test_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_db] = _get_test_db
    yield
    app.dependency_overrides.pop(get_db, None)
    await engine.dispose()


@pytest.mark.asyncio
async def test_api_list_papers_real_db() -> None:
    """Test GET /papers against the real running database."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Test hot sort
        response_hot = await client.get("/papers?sort=hot&limit=10")
        assert response_hot.status_code == 200
        data_hot = response_hot.json()
        assert "items" in data_hot
        assert "total" in data_hot
        assert data_hot["sort"] == "hot"

        # Test new sort
        response_new = await client.get("/papers?sort=new&limit=10")
        assert response_new.status_code == 200
        data_new = response_new.json()
        assert "items" in data_new
        assert data_new["sort"] == "new"

        # If papers are present, test detail endpoint
        if data_hot["items"]:
            paper_sample = data_hot["items"][0]
            arxiv_id = paper_sample["arxiv_id"]

            detail_resp = await client.get(f"/papers/{arxiv_id}")
            assert detail_resp.status_code == 200
            detail_data = detail_resp.json()
            assert detail_data["arxiv_id"] == arxiv_id
            assert "abstract" in detail_data
            assert "authors" in detail_data
            assert "categories" in detail_data
            assert "submitted_date" in detail_data
            assert "vote_count" in detail_data
            assert "comment_count" in detail_data


@pytest.mark.asyncio
async def test_api_get_paper_not_found_real_db() -> None:
    """Test GET /papers/{arxiv_id} with nonexistent ID against real database."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/papers/definitely_not_a_valid_arxiv_id_12345")
        assert response.status_code == 404
