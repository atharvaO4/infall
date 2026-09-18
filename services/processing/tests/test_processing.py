"""Tests for processing service."""

import pytest
from shared_python.events.paper import PaperDiscoveredEvent
from researchfeed_processing.main import ProcessingService


def test_processing_service_import():
    """Test that the processing service can be imported and instantiated."""
    service = ProcessingService()
    assert service is not None
    assert service.poll_interval == 5.0


def test_processing_service_custom_interval():
    """Test that the processing service can be instantiated with custom interval."""
    service = ProcessingService(poll_interval=2.0)
    assert service.poll_interval == 2.0


@pytest.mark.asyncio
async def test_process_event_logs_correctly(caplog):
    """Test that process_event logs the expected information."""
    caplog.set_level("INFO")
    
    service = ProcessingService()
    
    event = PaperDiscoveredEvent(
        arxiv_id="2609.99999v1",
        title="Test Paper for Processing",
        authors=["Test Author", "Another Author"],
        abstract="This is a test abstract.",
        categories=["cs.AI", "cs.LG"],
        submitted_date="2026-09-19T00:00:00+00:00",
        pdf_url="https://arxiv.org/pdf/2609.99999v1.pdf",
    )
    
    await service.process_event(event)
    
    # Check that key information was logged
    assert "Processing paper: 2609.99999v1 - Test Paper for Processing" in caplog.text
    assert "Test Author" in caplog.text
    assert "Another Author" in caplog.text
    assert "cs.AI" in caplog.text
    assert "cs.LG" in caplog.text
    assert "Completed processing for 2609.99999v1" in caplog.text


@pytest.mark.asyncio
async def test_service_stop():
    """Test that the service can be stopped."""
    service = ProcessingService()
    assert service.running is False
    
    service.running = True
    service.stop()
    assert service.running is False