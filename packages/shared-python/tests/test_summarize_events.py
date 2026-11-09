"""Tests for SummarizeRequestedEvent serialization/deserialization."""

from datetime import datetime, timezone

from shared_python.events.summarize import SummarizeRequestedEvent


def test_summarize_requested_event_serialization() -> None:
    """Test that SummarizeRequestedEvent serializes and deserializes correctly."""
    now = datetime(2026, 2, 1, 10, 0, 0, tzinfo=timezone.utc)
    event = SummarizeRequestedEvent(
        event_version=1,
        arxiv_id="2401.55555v1",
        user_id=42,
        is_featured=False,
        requested_at=now,
    )

    # Serialize to JSON
    json_str = event.model_dump_json()
    assert "2401.55555v1" in json_str
    assert "42" in json_str

    # Deserialize
    restored = SummarizeRequestedEvent.model_validate_json(json_str)
    assert restored.arxiv_id == "2401.55555v1"
    assert restored.user_id == 42
    assert restored.is_featured is False
    assert restored.requested_at == now
    assert restored.event_version == 1


def test_summarize_requested_event_defaults() -> None:
    """Test defaults for featured requests where user_id is None."""
    event = SummarizeRequestedEvent(
        arxiv_id="2401.99999v1",
        is_featured=True,
    )
    assert event.user_id is None
    assert event.is_featured is True
    assert event.event_version == 1
    assert event.requested_at is not None
