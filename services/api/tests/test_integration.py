"""Integration tests for InFall API endpoints against real database."""

from collections.abc import AsyncGenerator
from typing import Any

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


@pytest.fixture
async def direct_db() -> AsyncGenerator[AsyncSession, None]:
    """Provide a direct NullPool db session for test setup/teardown."""
    engine = create_async_engine(get_database_url(), poolclass=NullPool)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as session:
        yield session
    await engine.dispose()


@pytest.fixture
async def real_redis() -> AsyncGenerator[any, None]:
    """Provide a fresh Redis client per test loop."""
    import redis.asyncio as aioredis
    from infall_api.redis_client import get_redis, get_redis_url

    client = aioredis.from_url(get_redis_url(), decode_responses=True, socket_timeout=5.0)

    async def _get_test_redis() -> AsyncGenerator[aioredis.Redis, None]:
        yield client

    app.dependency_overrides[get_redis] = _get_test_redis
    try:
        yield client
    finally:
        app.dependency_overrides.pop(get_redis, None)
        await client.aclose()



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
            assert "vote_score" in detail_data
            assert "comment_count" in detail_data


@pytest.mark.asyncio
async def test_api_get_paper_not_found_real_db() -> None:
    """Test GET /papers/{arxiv_id} with nonexistent ID against real database."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/papers/definitely_not_a_valid_arxiv_id_12345")
        assert response.status_code == 404


@pytest.mark.asyncio
async def test_auth_session_lifecycle_real_redis(real_redis: Any) -> None:
    """Test session creation, /me check, and logout against real Redis."""
    from infall_api.auth import create_session

    session_id, _ = await create_session(real_redis, user_id=999, username="integration_tester")

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        cookies={"infall_session": session_id},
    ) as client:
        # Check /me with valid session
        me_resp = await client.get("/me")
        assert me_resp.status_code == 200
        assert me_resp.json()["username"] == "integration_tester"

        # Logout
        logout_resp = await client.post("/auth/logout")
        assert logout_resp.status_code == 200
        assert logout_resp.json() == {"status": "ok"}

        # Verify session is deleted in real Redis
        session_val = await real_redis.get(f"session:{session_id}")
        assert session_val is None

    # Verify subsequent /me returns 401
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        cookies={"infall_session": session_id},
    ) as client:
        unauth_resp = await client.get("/me")
        assert unauth_resp.status_code == 401


@pytest.fixture
async def seeded_paper(direct_db: AsyncSession) -> AsyncGenerator[str, None]:
    """Insert a throwaway paper so tests never depend on previously ingested data."""
    import uuid
    from datetime import UTC, datetime

    from infall_api.models import Paper

    arxiv_id = f"9999.{uuid.uuid4().hex[:8]}v1"
    paper = Paper(
        arxiv_id=arxiv_id,
        title="Integration Test Paper",
        authors=["A. Tester"],
        abstract="An abstract used only by integration tests.",
        categories=["cs.TEST"],
        submitted_date=datetime.now(UTC),
        pdf_url=f"https://arxiv.org/pdf/{arxiv_id}",
    )
    direct_db.add(paper)
    await direct_db.commit()
    try:
        yield arxiv_id
    finally:
        await direct_db.delete(paper)  # cascades to votes and comments
        await direct_db.commit()


TEST_USER_SUBJECT_PREFIX = "it-"


@pytest.fixture(autouse=True)
async def cleanup_test_users() -> AsyncGenerator[None, None]:
    """Delete users created by make_user (their votes and comments cascade)."""
    yield
    from sqlalchemy import delete

    from infall_api.models import User

    engine = create_async_engine(get_database_url(), poolclass=NullPool)
    async with async_sessionmaker(engine)() as session:
        await session.execute(
            delete(User).where(User.oauth_subject.like(f"{TEST_USER_SUBJECT_PREFIX}%"))
        )
        await session.commit()
    await engine.dispose()


async def make_user(db: AsyncSession, redis: Any, username: str) -> tuple[int, str, str]:
    """Create a user row and a Redis session; return (user_id, session_id, csrf)."""
    import uuid

    from infall_api.auth import create_session
    from infall_api.models import User

    user = User(oauth_provider="google", oauth_subject=f"{TEST_USER_SUBJECT_PREFIX}{uuid.uuid4().hex}", username=username)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    session_id, csrf = await create_session(redis, user_id=user.id, username=username)
    return user.id, session_id, csrf


@pytest.mark.asyncio
async def test_auth_oauth_callback_real_db_and_redis(real_redis: Any, direct_db: AsyncSession) -> None:
    """Google callback creates a user in real Postgres and a session in real Redis."""
    import uuid
    from unittest.mock import AsyncMock, MagicMock, patch

    from sqlalchemy import delete

    from infall_api.auth import store_oauth_state
    from infall_api.models import User

    test_state = f"integration_state_{uuid.uuid4().hex}"
    google_sub = f"google-it-{uuid.uuid4().hex}"
    await store_oauth_state(real_redis, test_state, "/feed")

    mock_token_resp = MagicMock(status_code=200)
    mock_token_resp.json.return_value = {"access_token": "ya29.integration_fake_token"}
    mock_user_resp = MagicMock(status_code=200)
    mock_user_resp.json.return_value = {
        "sub": google_sub,
        "name": "Real Db User",
        "email": "private.person@example.com",
    }
    mock_client = AsyncMock()
    mock_client.post.return_value = mock_token_resp
    mock_client.get.return_value = mock_user_resp
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = mock_client

    try:
        with (
            patch.dict(
                "os.environ",
                {
                    "GOOGLE_CLIENT_ID": "mock_client_id",
                    "GOOGLE_CLIENT_SECRET": "mock_client_secret",
                    "FRONTEND_URL": "http://localhost:3000",
                },
            ),
            patch("infall_api.routes.auth.httpx.AsyncClient", return_value=mock_ctx),
        ):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                callback_resp = await client.get(
                    f"/auth/callback?code=mock_code&state={test_state}",
                    follow_redirects=False,
                )
        assert callback_resp.status_code == 302
        assert callback_resp.headers["location"] == "http://localhost:3000/feed"

        set_cookies = callback_resp.headers.get_list("set-cookie")
        session_cookie = [c for c in set_cookies if "infall_session=" in c]
        assert len(session_cookie) == 1
        session_id = session_cookie[0].split(";")[0].split("=")[1]

        redis_data = await real_redis.get(f"session:{session_id}")
        assert redis_data is not None
        assert "real-db-user" in redis_data
        assert "private.person" not in redis_data
        # State was consumed atomically.
        assert await real_redis.get(f"oauth_state:{test_state}") is None
    finally:
        await direct_db.execute(delete(User).where(User.oauth_subject == google_sub))
        await direct_db.commit()


@pytest.mark.asyncio
async def test_votes_up_down_flip_clear_real_db(
    real_redis: Any, direct_db: AsyncSession, seeded_paper: str
) -> None:
    """Up, flip to down, clear, and per-user direction, against real Postgres."""
    _, session_a, csrf_a = await make_user(direct_db, real_redis, "voter-a")
    _, session_b, csrf_b = await make_user(direct_db, real_redis, "voter-b")
    transport = ASGITransport(app=app)

    async with (
        AsyncClient(transport=transport, base_url="http://test", cookies={"infall_session": session_a}) as a,
        AsyncClient(transport=transport, base_url="http://test", cookies={"infall_session": session_b}) as b,
    ):
        url = f"/papers/{seeded_paper}/vote"
        r = await a.post(url, params={"direction": "up"}, headers={"X-CSRF-Token": csrf_a})
        assert r.json() == {"voted": True, "vote_direction": "up", "vote_score": 1, "up_count": 1, "down_count": 0}

        r = await b.post(url, params={"direction": "down"}, headers={"X-CSRF-Token": csrf_b})
        assert r.json()["vote_score"] == 0
        assert (r.json()["up_count"], r.json()["down_count"]) == (1, 1)

        # A flips to down: one row per user, never two.
        r = await a.post(url, params={"direction": "down"}, headers={"X-CSRF-Token": csrf_a})
        assert r.json() == {"voted": True, "vote_direction": "down", "vote_score": -2, "up_count": 0, "down_count": 2}

        detail = (await a.get(f"/papers/{seeded_paper}")).json()
        assert detail["user_vote_direction"] == "down"
        assert detail["vote_score"] == -2

        # A clicks down again: cleared.
        r = await a.post(url, params={"direction": "down"}, headers={"X-CSRF-Token": csrf_a})
        assert r.json()["voted"] is False
        assert r.json()["vote_direction"] is None
        assert r.json()["vote_score"] == -1

        assert (await a.get(f"/papers/{seeded_paper}")).json()["user_vote_direction"] is None
        assert (await b.get(f"/papers/{seeded_paper}")).json()["user_vote_direction"] == "down"

        # Category filter finds the seeded paper.
        listing = (await a.get("/papers", params={"category": "cs.TEST", "sort": "new"})).json()
        assert seeded_paper in [p["arxiv_id"] for p in listing["items"]]
        assert listing["category"] == "cs.TEST"


@pytest.mark.asyncio
async def test_votes_concurrent_clicks_never_error(
    real_redis: Any, direct_db: AsyncSession, seeded_paper: str
) -> None:
    """Parallel up-votes from one user must not hit the unique constraint (no 500s)."""
    import asyncio

    _, session_id, csrf = await make_user(direct_db, real_redis, "voter-race")
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        cookies={"infall_session": session_id},
    ) as client:
        responses = await asyncio.gather(
            *[
                client.post(
                    f"/papers/{seeded_paper}/vote",
                    params={"direction": "up"},
                    headers={"X-CSRF-Token": csrf},
                )
                for _ in range(6)
            ]
        )
    assert all(r.status_code == 200 for r in responses), [r.status_code for r in responses]
    final = responses[-1].json()
    assert final["up_count"] in (0, 1)
    assert final["down_count"] == 0


@pytest.mark.asyncio
async def test_vote_value_check_constraint(direct_db: AsyncSession, real_redis: Any, seeded_paper: str) -> None:
    """The database itself refuses vote values other than 1 and -1."""
    from sqlalchemy import select
    from sqlalchemy.exc import IntegrityError

    from infall_api.models import Paper, Vote

    user_id, _, _ = await make_user(direct_db, real_redis, "voter-check")
    paper_id = (await direct_db.execute(select(Paper.id).where(Paper.arxiv_id == seeded_paper))).scalar_one()
    direct_db.add(Vote(user_id=user_id, paper_id=paper_id, value=5))
    with pytest.raises(IntegrityError):
        await direct_db.commit()
    await direct_db.rollback()


@pytest.mark.asyncio
async def test_comments_threads_and_soft_delete_real_db(
    real_redis: Any, direct_db: AsyncSession, seeded_paper: str
) -> None:
    """Replies survive when their parent is deleted; leaf deletes are hard deletes."""
    _, session_a, csrf_a = await make_user(direct_db, real_redis, "commenter-a")
    _, session_b, csrf_b = await make_user(direct_db, real_redis, "commenter-b")
    transport = ASGITransport(app=app)

    async with (
        AsyncClient(transport=transport, base_url="http://test", cookies={"infall_session": session_a}) as a,
        AsyncClient(transport=transport, base_url="http://test", cookies={"infall_session": session_b}) as b,
    ):
        comments_url = f"/papers/{seeded_paper}/comments"
        parent = (await a.post(comments_url, headers={"X-CSRF-Token": csrf_a}, json={"body": "Parent by A"})).json()
        assert parent["username"] == "commenter-a"
        assert parent["is_own"] is True

        reply = await b.post(
            comments_url,
            headers={"X-CSRF-Token": csrf_b},
            json={"body": "Reply by B", "parent_id": parent["id"]},
        )
        assert reply.status_code == 201
        reply_id = reply.json()["id"]

        # B cannot delete A's comment.
        assert (await b.delete(f"/comments/{parent['id']}", headers={"X-CSRF-Token": csrf_b})).status_code == 403

        # A deletes the parent: it becomes a tombstone, B's reply survives.
        assert (await a.delete(f"/comments/{parent['id']}", headers={"X-CSRF-Token": csrf_a})).status_code == 204
        listing = (await b.get(comments_url)).json()
        by_id = {c["id"]: c for c in listing["comments"]}
        assert by_id[parent["id"]]["is_deleted"] is True
        assert by_id[parent["id"]]["body"] == ""
        assert by_id[parent["id"]]["username"] is None
        assert by_id[reply_id]["body"] == "Reply by B"
        assert listing["total"] == 1  # tombstones are not counted

        detail = (await b.get(f"/papers/{seeded_paper}")).json()
        assert detail["comment_count"] == 1

        # Replying to a tombstone is refused.
        r = await b.post(
            comments_url,
            headers={"X-CSRF-Token": csrf_b},
            json={"body": "late reply", "parent_id": parent["id"]},
        )
        assert r.status_code == 404

        # B deletes the leaf reply: hard delete.
        assert (await b.delete(f"/comments/{reply_id}", headers={"X-CSRF-Token": csrf_b})).status_code == 204
        ids_after = [c["id"] for c in (await b.get(comments_url)).json()["comments"]]
        assert reply_id not in ids_after


@pytest.mark.asyncio
async def test_summarize_lifecycle_real_db(
    direct_db: AsyncSession,
    real_redis: Any,
) -> None:
    """Test on-demand summarization claiming, event publication, and caching against real DB/Redis/LocalStack."""
    import os
    import uuid
    from datetime import datetime, timezone
    from shared_python.event_bus import consume_summarize_requested, setup_event_bus
    from infall_api.auth import create_session
    from infall_api.models import Paper, User

    os.environ.setdefault("AWS_ENDPOINT_URL", "http://localhost:4566")
    setup_event_bus()

    # 1. Setup paper in real DB
    arxiv_id = f"test.summ.{uuid.uuid4().hex[:8]}"
    paper = Paper(
        arxiv_id=arxiv_id,
        title="Integration Test Paper for Summarization",
        authors=["Alice Test"],
        abstract="This paper explores on-demand summarization.",
        categories=["cs.AI"],
        submitted_date=datetime.now(timezone.utc),
        pdf_url=f"https://arxiv.org/pdf/{arxiv_id}.pdf",
        summary_status="none",
    )
    direct_db.add(paper)

    # Setup user
    unique_sub = f"user_{uuid.uuid4().hex[:12]}"
    user = User(
        oauth_provider="google",
        oauth_subject=unique_sub,
        username="summarizer_test",
    )
    direct_db.add(user)
    await direct_db.commit()
    await direct_db.refresh(paper)
    await direct_db.refresh(user)

    # Create session in Redis
    session_id, csrf_token = await create_session(
        real_redis, user_id=user.id, username=user.username
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        cookies={"infall_session": session_id},
    ) as client:
        # 2. First request: wins claim, status becomes pending
        req1 = await client.post(
            f"/papers/{arxiv_id}/summarize",
            headers={"X-CSRF-Token": csrf_token},
        )
        assert req1.status_code == 200
        data1 = req1.json()
        assert data1["summary_status"] == "pending"
        assert data1["message"] == "Summarization requested"

        # Verify event was published to LocalStack queue
        events = consume_summarize_requested(max_messages=10, wait_time=2)
        matching = [e for e in events if e.arxiv_id == arxiv_id]
        assert len(matching) == 1
        assert matching[0].user_id == user.id

        # 3. Second request: losing claim, already in progress
        req2 = await client.post(
            f"/papers/{arxiv_id}/summarize",
            headers={"X-CSRF-Token": csrf_token},
        )
        assert req2.status_code == 200
        data2 = req2.json()
        assert data2["summary_status"] == "pending"
        assert data2["message"] == "Summarization is already in progress"

        # 4. Simulate worker completing summarization
        paper.summary_status = "ready"
        paper.hook = "Novel discovery in AI"
        paper.summary = "This is the generated 2-sentence summary."
        paper.summary_model = "test-model"
        paper.summary_prompt_version = 1
        await direct_db.commit()

        # 5. Third request: returns cached ready summary
        req3 = await client.post(
            f"/papers/{arxiv_id}/summarize",
            headers={"X-CSRF-Token": csrf_token},
        )
        assert req3.status_code == 200
        data3 = req3.json()
        assert data3["summary_status"] == "ready"
        assert data3["hook"] == "Novel discovery in AI"
        assert data3["summary"] == "This is the generated 2-sentence summary."

    # Leave the developer database as we found it.
    await direct_db.delete(paper)
    await direct_db.delete(user)
    await direct_db.commit()


@pytest.mark.asyncio
async def test_annotations_lifecycle_real_db(
    real_redis: Any, direct_db: AsyncSession, seeded_paper: str
) -> None:
    """Highlight, screenshot note and bookmark are private to their owner and deletable."""
    import base64

    _, session_a, csrf_a = await make_user(direct_db, real_redis, "annotator-a")
    _, session_b, csrf_b = await make_user(direct_db, real_redis, "annotator-b")
    png = b"\x89PNG\r\n\x1a\n" + b"\x01" * 64
    transport = ASGITransport(app=app)
    url = f"/papers/{seeded_paper}/annotations"

    async with (
        AsyncClient(transport=transport, base_url="http://test", cookies={"infall_session": session_a}, headers={"X-CSRF-Token": csrf_a}) as a,
        AsyncClient(transport=transport, base_url="http://test", cookies={"infall_session": session_b}, headers={"X-CSRF-Token": csrf_b}) as b,
    ):
        highlight = await a.post(url, json={"kind": "highlight", "page": 2, "color": "orange", "quote": "q", "rects": [{"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.02}]})
        note = await a.post(url, json={"kind": "note", "page": 1, "body": "why", "image_base64": base64.b64encode(png).decode()})
        bookmark = await a.post(url, json={"kind": "bookmark", "page": 3})
        assert [highlight.status_code, note.status_code, bookmark.status_code] == [201, 201, 201]

        listed = (await a.get(url)).json()["annotations"]
        assert [(i["kind"], i["page"]) for i in listed] == [("note", 1), ("highlight", 2), ("bookmark", 3)]
        assert listed[0]["has_image"] is True
        assert listed[1]["rects"] == [{"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.02}]

        image = await a.get(f"/annotations/{note.json()['id']}/image")
        assert image.status_code == 200
        assert image.content == png

        # Another reader sees none of it and cannot fetch or delete it.
        assert (await b.get(url)).json()["annotations"] == []
        assert (await b.get(f"/annotations/{note.json()['id']}/image")).status_code == 404
        assert (await b.delete(f"/annotations/{note.json()['id']}")).status_code == 404

        assert (await a.delete(f"/annotations/{note.json()['id']}")).status_code == 204
        assert len((await a.get(url)).json()["annotations"]) == 2


@pytest.mark.asyncio
async def test_reading_heartbeat_and_streak_real_db(
    real_redis: Any, direct_db: AsyncSession, seeded_paper: str
) -> None:
    """Heartbeats upsert progress and the day; the goal and streak follow."""
    from sqlalchemy import update

    from infall_api.models import ReadingDay
    from infall_api.routes.reading import server_today

    user_id, session_id, csrf = await make_user(direct_db, real_redis, "reader")
    today = server_today().isoformat()
    transport = ASGITransport(app=app)

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        cookies={"infall_session": session_id},
        headers={"X-CSRF-Token": csrf},
    ) as c:
        assert (await c.post("/reading/goals", json={"goal_minutes": 1, "goal_percent": 40})).status_code == 200

        first = await c.post("/reading/heartbeat", json={"arxiv_id": seeded_paper, "seconds": 30, "progress": 0.5, "page": 5, "page_count": 10, "day": today})
        assert first.status_code == 200
        assert first.json()["today"]["seconds"] == 30  # first beat of the day is trusted
        assert first.json()["today"]["done"] is False

        # A second beat right away cannot claim 60 seconds that did not pass.
        second = await c.post("/reading/heartbeat", json={"arxiv_id": seeded_paper, "seconds": 60, "progress": 0.3, "page": 3, "page_count": 10, "day": today})
        assert second.json()["today"]["seconds"] < 60
        assert second.json()["today"]["best_progress"] == 0.5  # progress never goes down

        progress = (await c.get(f"/reading/progress/{seeded_paper}")).json()
        assert progress["last_page"] == 3
        assert progress["max_progress"] == 0.5

        # Pretend the reader already read a full minute today.
        await direct_db.execute(update(ReadingDay).where(ReadingDay.user_id == user_id).values(seconds=90))
        await direct_db.commit()
        streak = (await c.get(f"/reading/streak?today={today}")).json()
        assert streak == {"current_streak": 1, "today_done": True}

        stats = (await c.get(f"/reading/stats?today={today}")).json()
        assert stats["current_streak"] == 1
        assert stats["continue_reading"][0]["arxiv_id"] == seeded_paper


@pytest.mark.asyncio
async def test_reserve_llm_call_respects_cap_real_db(direct_db: AsyncSession) -> None:
    """The API's assistant draws from the same atomic daily budget as the worker."""
    from sqlalchemy import Date, func, select

    from infall_api.models import LlmUsage
    from infall_api.queries import reserve_llm_call

    today = func.timezone("UTC", func.now()).cast(Date)
    used = (await direct_db.execute(select(LlmUsage.calls).where(LlmUsage.day == today))).scalar() or 0
    assert await reserve_llm_call(direct_db, used + 1) is True
    assert await reserve_llm_call(direct_db, used + 1) is False
    assert await reserve_llm_call(direct_db, 0) is False
