"""Tests for ingestion service using arXiv API fixture."""

import pytest
from pathlib import Path
from shared_python.events.paper import PaperDiscoveredEvent
from researchfeed_ingestion.main import parse_arxiv_atom_response, build_arxiv_query


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "arxiv_response.xml"


def test_import_works():
    """Verify shared-python event model can be imported and instantiated."""
    event = PaperDiscoveredEvent(
        arxiv_id="2401.12345v1",
        title="Test Paper",
        authors=["Alice Smith"],
        abstract="Abstract...",
        categories=["cs.AI"],
        submitted_date="2024-01-15T12:30:00+00:00",
        pdf_url="https://arxiv.org/pdf/2401.12345v1.pdf",
    )
    assert event.arxiv_id == "2401.12345v1"
    assert event.categories == ["cs.AI"]


def test_parse_arxiv_atom_response():
    """Test parsing of arXiv Atom XML response from fixture."""
    xml_content = FIXTURE_PATH.read_text()
    entries = parse_arxiv_atom_response(xml_content)
    
    assert len(entries) == 2
    
    # Check first entry
    entry1 = entries[0]
    assert entry1["id"] == "2401.12345v1"
    assert entry1["title"] == "Attention Is All You Need: A Revisit"
    assert entry1["authors"] == ["Alice Smith", "Bob Jones"]
    assert "Transformer architecture" in entry1["summary"]
    assert entry1["categories"] == ["cs.AI", "cs.LG"]
    assert entry1["doi"] == "10.1234/example.2024.12345"
    assert entry1["links"][0]["href"] == "https://arxiv.org/pdf/2401.12345v1.pdf"
    assert entry1["published"] is not None
    
    # Check second entry
    entry2 = entries[1]
    assert entry2["id"] == "2401.12346v1"
    assert entry2["title"] == "Efficient Training of Large Language Models"
    assert entry2["authors"] == ["Carol White"]
    assert entry2["categories"] == ["cs.LG", "cs.CL"]
    assert entry2["doi"] == "10.1234/example.2024.12346"
    assert entry2["links"][0]["href"] == "https://arxiv.org/pdf/2401.12346v1.pdf"


def test_build_arxiv_query():
    """Test arXiv query URL building."""
    url = build_arxiv_query(["cs.AI", "cs.LG"], start=0, max_results=50)
    assert "search_query=cat%3Acs.AI+OR+cat%3Acs.LG" in url
    assert "start=0" in url
    assert "max_results=50" in url
    assert "sortBy=submittedDate" in url
    assert "sortOrder=descending" in url


def test_from_arxiv_entry_with_fixture():
    """Test PaperDiscoveredEvent.from_arxiv_entry with fixture data."""
    xml_content = FIXTURE_PATH.read_text()
    entries = parse_arxiv_atom_response(xml_content)
    
    event = PaperDiscoveredEvent.from_arxiv_entry(entries[0])
    
    assert event.arxiv_id == "2401.12345v1"
    assert event.title == "Attention Is All You Need: A Revisit"
    assert event.authors == ["Alice Smith", "Bob Jones"]
    assert "Transformer architecture" in event.abstract
    assert event.categories == ["cs.AI", "cs.LG"]
    assert event.doi == "10.1234/example.2024.12345"
    assert event.pdf_url == "https://arxiv.org/pdf/2401.12345v1.pdf"
    assert event.event_version == 1


@pytest.mark.asyncio
async def test_publish_paper_events_with_mock(monkeypatch):
    """Test publish_paper_events with mocked database and event bus."""
    from researchfeed_ingestion.main import publish_paper_events
    from researchfeed_ingestion.database import async_session_maker
    from unittest.mock import AsyncMock, MagicMock
    
    event = PaperDiscoveredEvent(
        arxiv_id="2401.99999v1",
        title="Mock Paper",
        authors=["Test Author"],
        abstract="Mock abstract",
        categories=["cs.AI"],
        submitted_date="2024-01-15T12:30:00+00:00",
        pdf_url="https://arxiv.org/pdf/2401.99999v1.pdf",
    )
    
    # Mock the database session
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=MagicMock(rowcount=1))
    mock_session.commit = AsyncMock()
    
    # Mock the context manager
    mock_session_maker = AsyncMock()
    mock_session_maker.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_maker.__aexit__ = AsyncMock(return_value=None)
    
    # Mock the event bus functions
    monkeypatch.setattr("researchfeed_ingestion.main.setup_event_bus", lambda: None)
    monkeypatch.setattr("researchfeed_ingestion.main.publish_paper_discovered", lambda event: None)
    
    monkeypatch.setattr("researchfeed_ingestion.main.async_session_maker", lambda: mock_session_maker)
    monkeypatch.setattr("researchfeed_ingestion.main.get_existing_arxiv_ids", AsyncMock(return_value=set()))
    monkeypatch.setattr("researchfeed_ingestion.main.insert_papers", AsyncMock(return_value=1))
    
    await publish_paper_events([event])


@pytest.mark.asyncio
async def test_fetch_arxiv_papers_requires_network():
    """Test that fetch_arxiv_papers requires network (placeholder for integration test)."""
    from researchfeed_ingestion.main import fetch_arxiv_papers
    
    # This test just verifies the function exists and is callable
    # Actual network test would be an integration test
    assert callable(fetch_arxiv_papers)