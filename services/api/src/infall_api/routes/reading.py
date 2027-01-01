"""Reading progress, daily goals and streaks (ADR 0010).

The reader sends a heartbeat about every 30 seconds while someone is actively
reading. A day counts toward the streak when the reader spent at least their goal
minutes reading AND reached their goal percentage of at least one paper. Days are
the reader's own local days: the browser sends its date, and the server accepts
only dates within a day of its own UTC date.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from infall_api.auth import AuthenticatedUser, get_current_user, require_csrf
from infall_api.database import get_db
from infall_api.models import Annotation, Paper, ReadingDay, ReadingProgress, User
from infall_api.queries import get_paper_id
from infall_api.schemas import (
    CalendarDay,
    ContinueItem,
    GoalsRequest,
    HeartbeatRequest,
    HeartbeatResponse,
    ReadingProgressOut,
    ReadingStatsResponse,
    ReadingToday,
    StreakResponse,
)

router = APIRouter(prefix="/reading", tags=["reading"])

CALENDAR_DAYS = 112  # 16 weeks
FINISHED_PROGRESS = 0.9
MAX_SECONDS_PER_DAY = 24 * 3600
# A heartbeat may claim a little more than the wall-clock time since the last one
# (network jitter), but never a burst of time that did not pass.
HEARTBEAT_SLACK_SECONDS = 5


def server_today() -> date:
    return datetime.now(UTC).date()


def check_local_day(day: date) -> None:
    """Accept the reader's local date only within one day of the server's UTC date."""
    today = server_today()
    if abs((day - today).days) > 1:
        raise HTTPException(status_code=422, detail="The reading day is not today's date")


def is_day_done(seconds: int, best_progress: float, goal_minutes: int, goal_percent: int) -> bool:
    return seconds >= goal_minutes * 60 and best_progress * 100 >= goal_percent


def compute_streaks(done_days: set[date], today: date) -> tuple[int, int]:
    """Return (current streak, best streak) in days.

    Today not being done yet does not break the current streak: it still counts
    the run that ended yesterday, because the reader can still finish today.
    """
    cursor = today if today in done_days else today - timedelta(days=1)
    current = 0
    while cursor in done_days:
        current += 1
        cursor -= timedelta(days=1)

    best = 0
    run = 0
    previous: date | None = None
    for day in sorted(done_days):
        run = run + 1 if previous is not None and day - previous == timedelta(days=1) else 1
        best = max(best, run)
        previous = day
    return current, max(best, current)


async def get_goals(db: AsyncSession, user_id: int) -> tuple[int, int]:
    row = (
        await db.execute(
            select(User.reading_goal_minutes, User.reading_goal_percent).where(User.id == user_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account not found")
    return int(row[0]), int(row[1])


async def load_days(db: AsyncSession, user_id: int) -> list[tuple[date, int, float]]:
    rows = (
        await db.execute(
            select(ReadingDay.day, ReadingDay.seconds, ReadingDay.best_progress)
            .where(ReadingDay.user_id == user_id)
            .order_by(ReadingDay.day.asc())
        )
    ).all()
    return [(r[0], int(r[1]), float(r[2])) for r in rows]


@router.post("/heartbeat", response_model=HeartbeatResponse)
async def heartbeat(
    body: HeartbeatRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
) -> HeartbeatResponse:
    """Record active reading time and progress for a paper."""
    check_local_day(body.day)
    paper_id = await get_paper_id(db, body.arxiv_id)
    goal_minutes, goal_percent = await get_goals(db, user.id)
    now = datetime.now(UTC)

    last_seen = (
        await db.execute(
            select(func.max(ReadingDay.updated_at)).where(ReadingDay.user_id == user.id)
        )
    ).scalar()
    credited = body.seconds
    if last_seen is not None:
        elapsed = int((now - last_seen).total_seconds()) + HEARTBEAT_SLACK_SECONDS
        credited = max(0, min(credited, elapsed))

    progress_stmt = (
        insert(ReadingProgress)
        .values(
            user_id=user.id,
            paper_id=paper_id,
            seconds=credited,
            max_progress=body.progress,
            last_page=body.page,
            page_count=body.page_count,
            updated_at=now,
        )
        .on_conflict_do_update(
            constraint="pk_reading_progress",
            set_={
                "seconds": ReadingProgress.seconds + credited,
                "max_progress": func.greatest(ReadingProgress.max_progress, body.progress),
                "last_page": body.page,
                "page_count": body.page_count,
                "updated_at": now,
            },
        )
        .returning(ReadingProgress.max_progress)
    )
    paper_progress = float((await db.execute(progress_stmt)).scalar_one())

    day_stmt = (
        insert(ReadingDay)
        .values(
            user_id=user.id,
            day=body.day,
            seconds=credited,
            best_progress=paper_progress,
            updated_at=now,
        )
        .on_conflict_do_update(
            constraint="pk_reading_days",
            set_={
                "seconds": func.least(ReadingDay.seconds + credited, MAX_SECONDS_PER_DAY),
                "best_progress": func.greatest(ReadingDay.best_progress, paper_progress),
                "updated_at": now,
            },
        )
        .returning(ReadingDay.seconds, ReadingDay.best_progress)
    )
    day_row = (await db.execute(day_stmt)).one()
    await db.commit()

    seconds, best = int(day_row[0]), float(day_row[1])
    return HeartbeatResponse(
        today=ReadingToday(
            day=body.day,
            seconds=seconds,
            best_progress=best,
            done=is_day_done(seconds, best, goal_minutes, goal_percent),
        ),
        goal_minutes=goal_minutes,
        goal_percent=goal_percent,
    )


@router.get("/progress/{arxiv_id}", response_model=ReadingProgressOut)
async def get_progress(
    arxiv_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> ReadingProgressOut:
    """Where the reader left off in a paper (page 1 if never opened)."""
    paper_id = await get_paper_id(db, arxiv_id)
    row = (
        await db.execute(
            select(
                ReadingProgress.last_page, ReadingProgress.max_progress, ReadingProgress.seconds
            ).where(ReadingProgress.user_id == user.id, ReadingProgress.paper_id == paper_id)
        )
    ).first()
    if row is None:
        return ReadingProgressOut(arxiv_id=arxiv_id, last_page=1, max_progress=0.0, seconds=0)
    return ReadingProgressOut(
        arxiv_id=arxiv_id, last_page=int(row[0]), max_progress=float(row[1]), seconds=int(row[2])
    )


@router.get("/streak", response_model=StreakResponse)
async def get_streak(
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    today: date | None = None,
) -> StreakResponse:
    """Current streak, for the header badge."""
    day = today or server_today()
    check_local_day(day)
    goal_minutes, goal_percent = await get_goals(db, user.id)
    days = await load_days(db, user.id)
    done = {d for d, s, p in days if is_day_done(s, p, goal_minutes, goal_percent)}
    current, _ = compute_streaks(done, day)
    return StreakResponse(current_streak=current, today_done=day in done)


@router.get("/stats", response_model=ReadingStatsResponse)
async def get_stats(
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    today: date | None = None,
) -> ReadingStatsResponse:
    """Streaks, today's goal, a 16-week calendar and totals for the stats page."""
    day = today or server_today()
    check_local_day(day)
    goal_minutes, goal_percent = await get_goals(db, user.id)
    days = await load_days(db, user.id)
    by_day = {d: (s, p) for d, s, p in days}
    done = {d for d, s, p in days if is_day_done(s, p, goal_minutes, goal_percent)}
    current, best = compute_streaks(done, day)

    today_seconds, today_best = by_day.get(day, (0, 0.0))
    calendar = []
    for offset in range(CALENDAR_DAYS - 1, -1, -1):
        d = day - timedelta(days=offset)
        calendar.append(CalendarDay(day=d, seconds=by_day.get(d, (0, 0.0))[0], done=d in done))

    week_start = day - timedelta(days=day.weekday())
    minutes_this_week = sum(s for d, (s, _) in by_day.items() if week_start <= d <= day) // 60

    month_start = datetime(day.year, day.month, 1, tzinfo=UTC)
    finished = (
        await db.execute(
            select(func.count()).where(
                ReadingProgress.user_id == user.id,
                ReadingProgress.max_progress >= FINISHED_PROGRESS,
                ReadingProgress.updated_at >= month_start,
            )
        )
    ).scalar() or 0

    count_rows = (
        await db.execute(
            select(Annotation.kind, func.count(Annotation.id))
            .where(Annotation.user_id == user.id, Annotation.kind.in_(["highlight", "note"]))
            .group_by(Annotation.kind)
        )
    ).all()
    counts: dict[str, int] = {str(kind): int(n) for kind, n in count_rows}

    recent = (
        await db.execute(
            select(
                Paper.arxiv_id,
                Paper.title,
                ReadingProgress.max_progress,
                ReadingProgress.last_page,
                ReadingProgress.page_count,
            )
            .join(Paper, Paper.id == ReadingProgress.paper_id)
            .where(
                ReadingProgress.user_id == user.id,
                ReadingProgress.max_progress < FINISHED_PROGRESS,
            )
            .order_by(ReadingProgress.updated_at.desc())
            .limit(3)
        )
    ).all()

    return ReadingStatsResponse(
        goal_minutes=goal_minutes,
        goal_percent=goal_percent,
        today=ReadingToday(
            day=day,
            seconds=today_seconds,
            best_progress=today_best,
            done=day in done,
        ),
        current_streak=current,
        best_streak=best,
        calendar=calendar,
        minutes_this_week=minutes_this_week,
        papers_finished_this_month=int(finished),
        highlights=int(counts.get("highlight", 0)),
        notes=int(counts.get("note", 0)),
        continue_reading=[
            ContinueItem(
                arxiv_id=r[0],
                title=r[1],
                max_progress=float(r[2]),
                last_page=int(r[3]),
                page_count=int(r[4]),
            )
            for r in recent
        ],
    )


@router.post("/goals", response_model=StreakResponse)
async def set_goals(
    body: GoalsRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    _csrf: Annotated[None, Depends(require_csrf)],
    today: date | None = None,
) -> StreakResponse:
    """Change the daily goal. Past days are re-judged against the new goal."""
    day = today or server_today()
    check_local_day(day)
    await db.execute(
        update(User)
        .where(User.id == user.id)
        .values(reading_goal_minutes=body.goal_minutes, reading_goal_percent=body.goal_percent)
    )
    await db.commit()
    done = {
        d
        for d, s, p in await load_days(db, user.id)
        if is_day_done(s, p, body.goal_minutes, body.goal_percent)
    }
    current, _ = compute_streaks(done, day)
    return StreakResponse(current_streak=current, today_done=day in done)
