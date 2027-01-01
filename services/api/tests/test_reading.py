"""Unit tests for reading progress, goals and streaks (no Docker or network)."""

from datetime import UTC, date, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fakes import FakeRedis, overrides, result
from httpx import ASGITransport, AsyncClient

from infall_api.auth import create_session
from infall_api.main import app
from infall_api.routes.reading import CALENDAR_DAYS, compute_streaks, is_day_done, server_today

TODAY = server_today()


def d(days_ago: int) -> date:
    return TODAY - timedelta(days=days_ago)


# --- Pure rules -----------------------------------------------------------------


def test_day_done_needs_both_time_and_progress() -> None:
    assert is_day_done(20 * 60, 0.4, 20, 40)
    assert not is_day_done(20 * 60 - 1, 0.9, 20, 40)
    assert not is_day_done(3600, 0.39, 20, 40)


def test_streak_counts_today_when_done() -> None:
    assert compute_streaks({d(0), d(1), d(2)}, TODAY) == (3, 3)


def test_streak_survives_an_unfinished_today() -> None:
    assert compute_streaks({d(1), d(2)}, TODAY) == (2, 2)


def test_streak_breaks_after_a_missed_day() -> None:
    current, best = compute_streaks({d(2), d(3), d(4), d(5)}, TODAY)
    assert current == 0
    assert best == 4


def test_best_streak_is_longest_run() -> None:
    days = {d(0), d(1), d(5), d(6), d(7), d(8), d(20)}
    assert compute_streaks(days, TODAY) == (2, 4)


def test_no_days_no_streak() -> None:
    assert compute_streaks(set(), TODAY) == (0, 0)


# --- Endpoints --------------------------------------------------------------------


async def session(redis: FakeRedis) -> tuple[dict[str, str], dict[str, str]]:
    session_id, csrf = await create_session(redis, user_id=1, username="alice")
    return {"infall_session": session_id}, {"X-CSRF-Token": csrf}


def client(cookies: dict[str, str], headers: dict[str, str] | None = None) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", cookies=cookies, headers=headers or {}
    )


def beat(**fields: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "arxiv_id": "2401.01234",
        "seconds": 30,
        "progress": 0.5,
        "page": 4,
        "page_count": 10,
        "day": TODAY.isoformat(),
    }
    body.update(fields)
    return body


def heartbeat_db(last_seen: datetime | None, day_seconds: int, best: float) -> AsyncMock:
    db = AsyncMock()
    db.execute.side_effect = [
        result(scalar=10),  # paper id
        result(first=(20, 40)),  # goals
        result(scalar=last_seen),  # last heartbeat
        result(scalar_one=best),  # paper progress upsert
        result(one=(day_seconds, best)),  # day upsert
    ]
    return db


def credited_seconds(db: AsyncMock) -> int:
    """Seconds the progress upsert was asked to add."""
    stmt = db.execute.call_args_list[3].args[0]
    return int(stmt.compile().params["seconds"])


@pytest.mark.asyncio
async def test_heartbeat_requires_login_and_csrf() -> None:
    redis = FakeRedis()
    cookies, _ = await session(redis)
    with overrides(db=AsyncMock(), redis=redis):
        async with client({}) as c:
            assert (await c.post("/reading/heartbeat", json=beat())).status_code == 401
        async with client(cookies) as c:
            assert (await c.post("/reading/heartbeat", json=beat())).status_code == 403


@pytest.mark.asyncio
async def test_heartbeat_records_and_reports_today() -> None:
    redis = FakeRedis()
    cookies, headers = await session(redis)
    db = heartbeat_db(None, day_seconds=1500, best=0.5)
    with overrides(db=db, redis=redis):
        async with client(cookies, headers) as c:
            res = await c.post("/reading/heartbeat", json=beat())
    assert res.status_code == 200
    body = res.json()
    assert body["today"] == {
        "day": TODAY.isoformat(),
        "seconds": 1500,
        "best_progress": 0.5,
        "done": True,
    }
    assert credited_seconds(db) == 30
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_heartbeat_cannot_claim_time_that_did_not_pass() -> None:
    redis = FakeRedis()
    cookies, headers = await session(redis)
    db = heartbeat_db(datetime.now(UTC) - timedelta(seconds=10), day_seconds=100, best=0.1)
    with overrides(db=db, redis=redis):
        async with client(cookies, headers) as c:
            res = await c.post("/reading/heartbeat", json=beat(seconds=120))
    assert res.status_code == 200
    assert 10 <= credited_seconds(db) <= 20


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "fields",
    [
        {"day": (TODAY - timedelta(days=3)).isoformat()},
        {"seconds": 121},
        {"progress": 1.5},
        {"arxiv_id": ""},
    ],
)
async def test_heartbeat_rejects_invalid(fields: dict[str, Any]) -> None:
    redis = FakeRedis()
    cookies, headers = await session(redis)
    db = heartbeat_db(None, 0, 0.0)
    with overrides(db=db, redis=redis):
        async with client(cookies, headers) as c:
            res = await c.post("/reading/heartbeat", json=beat(**fields))
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_progress_defaults_to_first_page() -> None:
    redis = FakeRedis()
    cookies, _ = await session(redis)
    db = AsyncMock()
    db.execute.side_effect = [result(scalar=10), result(first=None)]
    with overrides(db=db, redis=redis):
        async with client(cookies) as c:
            res = await c.get("/reading/progress/2401.01234")
    assert res.json() == {"arxiv_id": "2401.01234", "last_page": 1, "max_progress": 0.0, "seconds": 0}


@pytest.mark.asyncio
async def test_stats() -> None:
    redis = FakeRedis()
    cookies, _ = await session(redis)
    db = AsyncMock()
    days = [(d(2), 1800, 0.6), (d(1), 1300, 0.5), (d(0), 600, 0.2)]
    db.execute.side_effect = [
        result(first=(20, 40)),
        result(all=days),
        result(scalar=2),  # finished this month
        result(all=[("highlight", 5), ("note", 3)]),
        result(all=[("2401.01234", "A paper", 0.3, 4, 12)]),
    ]
    with overrides(db=db, redis=redis):
        async with client(cookies) as c:
            res = await c.get(f"/reading/stats?today={TODAY.isoformat()}")
    assert res.status_code == 200
    stats = res.json()
    assert stats["current_streak"] == 2
    assert stats["best_streak"] == 2
    assert stats["today"]["done"] is False
    assert stats["today"]["seconds"] == 600
    assert len(stats["calendar"]) == CALENDAR_DAYS
    assert stats["calendar"][-1]["day"] == TODAY.isoformat()
    assert stats["highlights"] == 5
    assert stats["notes"] == 3
    assert stats["papers_finished_this_month"] == 2
    assert stats["continue_reading"][0]["arxiv_id"] == "2401.01234"


@pytest.mark.asyncio
async def test_streak_badge() -> None:
    redis = FakeRedis()
    cookies, _ = await session(redis)
    db = AsyncMock()
    db.execute.side_effect = [result(first=(20, 40)), result(all=[(d(0), 1200, 0.4)])]
    with overrides(db=db, redis=redis):
        async with client(cookies) as c:
            res = await c.get("/reading/streak")
    assert res.json() == {"current_streak": 1, "today_done": True}


@pytest.mark.asyncio
async def test_goals_rejudge_past_days() -> None:
    redis = FakeRedis()
    cookies, headers = await session(redis)
    db = AsyncMock()
    # 10 minutes and 30% was not enough for the default goal, but is for the new one.
    db.execute.side_effect = [result(), result(all=[(d(0), 600, 0.3), (d(1), 600, 0.3)])]
    with overrides(db=db, redis=redis):
        async with client(cookies, headers) as c:
            res = await c.post("/reading/goals", json={"goal_minutes": 10, "goal_percent": 30})
    assert res.status_code == 200
    assert res.json() == {"current_streak": 2, "today_done": True}


@pytest.mark.asyncio
@pytest.mark.parametrize("goals", [{"goal_minutes": 0, "goal_percent": 40}, {"goal_minutes": 20, "goal_percent": 101}])
async def test_goals_validated(goals: dict[str, int]) -> None:
    redis = FakeRedis()
    cookies, headers = await session(redis)
    with overrides(db=AsyncMock(), redis=redis):
        async with client(cookies, headers) as c:
            res = await c.post("/reading/goals", json=goals)
    assert res.status_code == 422
