"""Integration tests for ingestion service that require Postgres and LocalStack."""

import pytest
from shared_python.events.paper import PaperDiscoveredEvent
from infall_ingestion.main import (
    fetch_arxiv_papers,
    publish_paper_events,
    parse_arxiv_atom_response,
)
from sqlalchemy import text

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_database_connection(db_session):
    """Test that we can connect to the database."""
    from sqlalchemy import text
    result = await db_session.execute(text("SELECT 1"))
    assert result.scalar() == 1


@pytest.mark.asyncio
async def test_papers_table_exists(db_session):
    """Test that the papers table exists and has correct schema."""
    from sqlalchemy import text
    result = await db_session.execute(text("""
        SELECT column_name, data_type 
        FROM information_schema.columns 
        WHERE table_name = 'papers'
        ORDER BY ordinal_position
    """))
    columns = {row[0]: row[1] for row in result.fetchall()}
    
    # Check required columns
    assert "id" in columns
    assert "arxiv_id" in columns
    assert "title" in columns
    assert "authors" in columns
    assert "abstract" in columns
    assert "categories" in columns
    assert "submitted_date" in columns
    assert "pdf_url" in columns
    assert "doi" in columns
    assert "event_version" in columns
    assert "created_at" in columns
    assert "updated_at" in columns


@pytest.mark.asyncio
async def test_insert_and_deduplicate_paper(db_session):
    """Test inserting a paper and deduplication."""
    from infall_ingestion.main import publish_paper_events
    from shared_python.events.paper import PaperDiscoveredEvent
    from sqlalchemy import text
    
    event = PaperDiscoveredEvent(
        arxiv_id="2609.88888v1",
        title="Integration Test Paper",
        authors=["Test Author"],
        abstract="Integration test abstract.",
        categories=["cs.AI"],
        submitted_date="2026-09-19T00:00:00+00:00",
        pdf_url="https://arxiv.org/pdf/2609.88888v1.pdf",
    )
    
    # First insert
    await publish_paper_events([event])
    
    # Verify it was inserted
    result = await db_session.execute(
        text("SELECT COUNT(*) FROM papers WHERE arxiv_id = :id"),
        {"id": "2609.88888v1"}
    )
    count = result.scalar()
    assert count == 1
    
    # Second insert (should be deduplicated)
    await publish_paper_events([event])
    
    # Verify still only one
    result = await db_session.execute(
        text("SELECT COUNT(*) FROM papers WHERE arxiv_id = :id"),
        {"id": "2609.88888v1"}
    )
    count = result.scalar()
    assert count == 1


@pytest.mark.asyncio
async def test_parse_arxiv_response_structure(db_session):
    """Test parsing real arXiv API response structure."""
    import httpx
    from infall_ingestion.main import parse_arxiv_atom_response
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(
            "https://export.arxiv.org/api/query",
            params={
                "search_query": "cat:cs.AI",
                "start": 0,
                "max_results": 1,
                "sortBy": "submittedDate",
                "sortOrder": "descending",
            }
        )
        response.raise_for_status()
    
    entries = parse_arxiv_atom_response(response.text)
    assert len(entries) == 1
    
    entry = entries[0]
    assert "id" in entry
    assert "title" in entry
    assert "authors" in entry
    assert "summary" in entry
    assert "categories" in entry
    assert "published" in entry
    assert "links" in entry
    assert "doi" in entry


@pytest.mark.asyncio
async def test_full_ingestion_flow(db_session):
    """Test the full ingestion flow with a new category."""
    from infall_ingestion.main import fetch_arxiv_papers
    from infall_ingestion.database import get_existing_arxiv_ids, insert_papers
    from shared_python.event_bus import setup_event_bus, publish_paper_discovered
    from sqlalchemy import text
    
    # Use cs.CL which we haven't used much
    events = await fetch_arxiv_papers(["cs.CL"], max_results=1)
    assert len(events) >= 1
    
    # Check existing papers using test session
    arxiv_ids = [event.arxiv_id for event in events]
    existing_ids = await get_existing_arxiv_ids(db_session, arxiv_ids)
    
    # Filter to only new papers
    new_events = [event for event in events if event.arxiv_id not in existing_ids]
    
    if new_events:
        # Insert new papers using test session
        inserted_count = await insert_papers(db_session, new_events)
        assert inserted_count >= 1
        
        # Publish to event bus
        setup_event_bus()
        for event in new_events:
            publish_paper_discovered(event)
    
    # Verify at least one was processed
    result = await db_session.execute(text("SELECT COUNT(*) FROM papers"))
    total = result.scalar()
    assert total >= 1