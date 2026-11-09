"""Database utilities for processing service."""

import os
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Identity,
    Integer,
    String,
    Text,
    func,
    select,
    update,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

DEFAULT_DATABASE_URL = "postgresql+asyncpg://infall:infall@localhost:5432/infall"


def get_database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


engine = create_async_engine(get_database_url(), pool_pre_ping=False)
async_session_maker = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    """Base class for declarative models."""


class Paper(Base):
    """Minimal Paper model for summarization worker and featured job."""

    __tablename__ = "papers"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    arxiv_id: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    abstract: Mapped[str] = mapped_column(Text, nullable=False)
    hook: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    summarized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    summary_status: Mapped[str] = mapped_column(String(20), nullable=False, default="none")
    summary_model: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_prompt_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_featured: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    submitted_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=func.now(),
        onupdate=func.now(),
    )


async def get_paper_by_arxiv_id(session: AsyncSession, arxiv_id: str) -> Paper | None:
    """Fetch paper by arxiv_id."""
    stmt = select(Paper).where(Paper.arxiv_id == arxiv_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def update_paper_summary_success(
    session: AsyncSession,
    arxiv_id: str,
    hook: str,
    summary: str,
    model: str | None,
    prompt_version: int,
) -> bool:
    """Update paper with generated summary and set status to ready."""
    stmt = (
        update(Paper)
        .where(Paper.arxiv_id == arxiv_id)
        .values(
            hook=hook,
            summary=summary,
            summary_model=model,
            summary_prompt_version=prompt_version,
            summary_status="ready",
            summarized_at=func.now(),
            updated_at=func.now(),
        )
    )
    result = await session.execute(stmt)
    await session.commit()
    rowcount = getattr(result, "rowcount", None)
    return bool(rowcount is not None and rowcount > 0)


async def update_paper_summary_failure(
    session: AsyncSession,
    arxiv_id: str,
) -> bool:
    """Set paper summary status to failed on error."""
    stmt = (
        update(Paper)
        .where(Paper.arxiv_id == arxiv_id)
        .values(
            summary_status="failed",
            updated_at=func.now(),
        )
    )
    result = await session.execute(stmt)
    await session.commit()
    rowcount = getattr(result, "rowcount", None)
    return bool(rowcount is not None and rowcount > 0)


async def get_unsummarized_papers_for_featured(
    session: AsyncSession, limit: int = 5
) -> list[Paper]:
    """Query newest unsummarized papers for the featured job."""
    stmt = (
        select(Paper)
        .where(Paper.summary_status.in_(["none", "failed"]))
        .order_by(Paper.submitted_date.desc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def claim_paper_for_featured(
    session: AsyncSession, arxiv_id: str
) -> bool:
    """Atomically set is_featured = True and summary_status = 'pending'."""
    stmt = (
        update(Paper)
        .where(
            Paper.arxiv_id == arxiv_id,
            Paper.summary_status.in_(["none", "failed"]),
        )
        .values(
            is_featured=True,
            summary_status="pending",
            updated_at=func.now(),
        )
    )
    result = await session.execute(stmt)
    await session.commit()
    rowcount = getattr(result, "rowcount", None)
    return bool(rowcount is not None and rowcount > 0)
