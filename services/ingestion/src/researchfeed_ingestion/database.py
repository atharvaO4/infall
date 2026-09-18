"""Database utilities for ingestion service."""

from typing import Any, ClassVar

from shared_python.events.paper import PaperDiscoveredEvent
from sqlalchemy import ARRAY, Column, DateTime, Integer, String, Text, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import declarative_base

# Database configuration matching docker-compose.yml
DATABASE_URL = "postgresql+asyncpg://researchfeed:researchfeed@localhost:5432/researchfeed"

engine = create_async_engine(DATABASE_URL, pool_pre_ping=False)
async_session_maker = async_sessionmaker(engine, expire_on_commit=False)


# Define table model for the papers table
Base = declarative_base()

class Paper(Base):  # type: ignore[misc,valid-type]
    __tablename__ = "papers"
    __table_args__: ClassVar[dict[str, Any]] = {"extend_existing": True}
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    arxiv_id = Column(String(50), unique=True, nullable=False)
    title = Column(Text, nullable=False)
    authors: list[str] = Column(ARRAY(Text), nullable=False)  # type: ignore[assignment]
    abstract = Column(Text, nullable=False)
    categories: list[str] = Column(ARRAY(Text), nullable=False)  # type: ignore[assignment]
    submitted_date = Column(DateTime(timezone=True), nullable=False)
    pdf_url = Column(Text, nullable=False)
    doi = Column(Text, nullable=True)
    event_version = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)


async def get_existing_arxiv_ids(session: AsyncSession, arxiv_ids: list[str]) -> set[str]:
    """Check which arxiv_ids already exist in the database."""
    if not arxiv_ids:
        return set()
    
    # Use ORM query
    stmt = select(Paper.arxiv_id).where(Paper.arxiv_id.in_(arxiv_ids))
    result = await session.execute(stmt)
    return {row[0] for row in result.fetchall()}


async def insert_papers(session: AsyncSession, events: list[PaperDiscoveredEvent]) -> int:
    """Insert new papers into the database. Returns count of inserted papers."""
    if not events:
        return 0
    
    inserted = 0
    for event in events:
        stmt = pg_insert(Paper).values(
            arxiv_id=event.arxiv_id,
            title=event.title,
            authors=event.authors,
            abstract=event.abstract,
            categories=event.categories,
            submitted_date=event.submitted_date,
            pdf_url=event.pdf_url,
            doi=event.doi,
            event_version=event.event_version,
        ).on_conflict_do_nothing(index_elements=['arxiv_id'])
        
        result = await session.execute(stmt)
        if result.rowcount is not None and result.rowcount > 0:  # type: ignore[attr-defined]
            inserted += 1
    
    await session.commit()
    return inserted