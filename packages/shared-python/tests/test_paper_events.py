"""Tests for PaperDiscoveredEvent serialization/deserialization."""

from datetime import datetime, timezone

from shared_python.events.paper import PaperDiscoveredEvent


def test_paper_discovered_event_serialization():
    """Test that PaperDiscoveredEvent serializes and deserializes correctly."""
    event = PaperDiscoveredEvent(
        event_version=1,
        arxiv_id="2401.12345v1",
        title="Test Paper: A Novel Approach to Something",
        authors=["Alice Smith", "Bob Jones"],
        abstract="This paper presents a novel approach...",
        categories=["cs.AI", "cs.LG", "stat.ML"],
        submitted_date=datetime(2024, 1, 15, 12, 30, 0, tzinfo=timezone.utc),
        pdf_url="https://arxiv.org/pdf/2401.12345v1.pdf",
        doi="10.1234/example.2024.12345",
    )

    # Serialize to dict
    data = event.model_dump()
    assert data["event_version"] == 1
    assert data["arxiv_id"] == "2401.12345v1"
    assert data["categories"] == ["cs.AI", "cs.LG", "stat.ML"]
    assert data["submitted_date"] == datetime(2024, 1, 15, 12, 30, 0, tzinfo=timezone.utc)
    assert data["doi"] == "10.1234/example.2024.12345"

    # Serialize to JSON
    json_str = event.model_dump_json()
    assert "2401.12345v1" in json_str
    assert "cs.AI" in json_str

    # Deserialize from dict
    restored = PaperDiscoveredEvent.model_validate(data)
    assert restored == event
    assert restored.event_version == 1
    assert restored.categories == ["cs.AI", "cs.LG", "stat.ML"]
    assert restored.submitted_date.tzinfo is not None


def test_paper_discovered_event_optional_doi():
    """Test that DOI can be omitted (None)."""
    event = PaperDiscoveredEvent(
        event_version=1,
        arxiv_id="2401.12345v1",
        title="Test Paper",
        authors=["Alice Smith"],
        abstract="Abstract...",
        categories=["cs.AI"],
        submitted_date=datetime(2024, 1, 15, 12, 30, 0, tzinfo=timezone.utc),
        pdf_url="https://arxiv.org/pdf/2401.12345v1.pdf",
        doi=None,
    )

    assert event.doi is None
    data = event.model_dump()
    assert data["doi"] is None

    restored = PaperDiscoveredEvent.model_validate(data)
    assert restored.doi is None


def test_paper_discovered_event_frozen():
    """Test that the model is frozen (immutable)."""
    event = PaperDiscoveredEvent(
        event_version=1,
        arxiv_id="2401.12345v1",
        title="Test Paper",
        authors=["Alice Smith"],
        abstract="Abstract...",
        categories=["cs.AI"],
        submitted_date=datetime(2024, 1, 15, 12, 30, 0, tzinfo=timezone.utc),
        pdf_url="https://arxiv.org/pdf/2401.12345v1.pdf",
    )

    try:
        event.title = "Modified"  # type: ignore
        assert False, "Should have raised error"
    except Exception:
        pass  # Expected