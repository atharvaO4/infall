"""Tests for processing service."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from infall_processing.llm_adapter import LLMAdapter, SummaryResult
from infall_processing.main import ProcessingService
from shared_python.events.paper import PaperDiscoveredEvent
from shared_python.events.summarize import SummarizeRequestedEvent


def test_processing_service_import() -> None:
    """Test that the processing service can be imported and instantiated."""
    service = ProcessingService()
    assert service is not None
    assert service.poll_interval == 2.0


def test_processing_service_custom_interval() -> None:
    """Test that the processing service can be instantiated with custom interval."""
    service = ProcessingService(poll_interval=5.0)
    assert service.poll_interval == 5.0


@pytest.mark.asyncio
async def test_process_paper_event_logs_correctly(caplog: pytest.LogCaptureFixture) -> None:
    """Test that process_paper_event logs the expected information."""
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

    await service.process_paper_event(event)

    assert "Discovered paper: 2609.99999v1 - Test Paper for Processing" in caplog.text


@pytest.mark.asyncio
async def test_service_stop() -> None:
    """Test that the service can be stopped."""
    service = ProcessingService()
    assert service.running is False

    service.running = True
    service.stop()
    assert service.running is False


@pytest.mark.asyncio
async def test_process_summarize_paper_not_found(caplog: pytest.LogCaptureFixture) -> None:
    """Test handling when paper is not found in the database."""
    caplog.set_level("INFO")
    service = ProcessingService()

    event = SummarizeRequestedEvent(arxiv_id="9999.00000", is_featured=False)

    with patch("infall_processing.main.get_paper_by_arxiv_id", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = None
        await service.process_summarize_event(event)

        assert "not found in database" in caplog.text


@pytest.mark.asyncio
async def test_process_summarize_already_ready(caplog: pytest.LogCaptureFixture) -> None:
    """Test skipping when paper already has ready summary."""
    caplog.set_level("INFO")
    service = ProcessingService()

    event = SummarizeRequestedEvent(arxiv_id="2609.11111", is_featured=False)

    mock_paper = MagicMock()
    mock_paper.arxiv_id = "2609.11111"
    mock_paper.summary_status = "ready"
    mock_paper.hook = "Existing hook"
    mock_paper.summary = "Existing summary"

    with patch("infall_processing.main.get_paper_by_arxiv_id", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_paper
        await service.process_summarize_event(event)

        assert "already has ready summary" in caplog.text


@pytest.mark.asyncio
async def test_process_summarize_success() -> None:
    """Test successful summarization updates paper in database."""
    mock_llm = MagicMock(spec=LLMAdapter)
    mock_llm.summarize = AsyncMock(
        return_value=SummaryResult(
            hook="Smart robots learn to navigate.",
            summary="A novel reinforcement learning method solves maze environments efficiently.",
            success=True,
            model="test-model",
            prompt_version=1,
        )
    )

    service = ProcessingService(llm_adapter=mock_llm)
    event = SummarizeRequestedEvent(arxiv_id="2609.22222", is_featured=False)

    mock_paper = MagicMock()
    mock_paper.arxiv_id = "2609.22222"
    mock_paper.title = "Navigation with RL"
    mock_paper.abstract = "We present RL navigation."
    mock_paper.summary_status = "pending"
    mock_paper.hook = None
    mock_paper.summary = None

    with patch("infall_processing.main.get_paper_by_arxiv_id", new_callable=AsyncMock) as mock_get, \
         patch("infall_processing.main.update_paper_summary_success", new_callable=AsyncMock) as mock_update:
        mock_get.return_value = mock_paper
        mock_update.return_value = True

        await service.process_summarize_event(event)

        mock_update.assert_awaited_once_with(
            session=mock_update.call_args.kwargs["session"],
            arxiv_id="2609.22222",
            hook="Smart robots learn to navigate.",
            summary="A novel reinforcement learning method solves maze environments efficiently.",
            model="test-model",
            prompt_version=1,
        )


@pytest.mark.asyncio
async def test_process_summarize_failure() -> None:
    """Test failed summarization sets status to failed."""
    mock_llm = MagicMock(spec=LLMAdapter)
    mock_llm.summarize = AsyncMock(
        return_value=SummaryResult(
            hook=None,
            summary=None,
            success=False,
            error="API rate limit exceeded",
        )
    )

    service = ProcessingService(llm_adapter=mock_llm)
    event = SummarizeRequestedEvent(arxiv_id="2609.33333", is_featured=False)

    mock_paper = MagicMock()
    mock_paper.arxiv_id = "2609.33333"
    mock_paper.title = "Failed Paper"
    mock_paper.abstract = "Some abstract."
    mock_paper.summary_status = "pending"

    with patch("infall_processing.main.get_paper_by_arxiv_id", new_callable=AsyncMock) as mock_get, \
         patch("infall_processing.main.update_paper_summary_failure", new_callable=AsyncMock) as mock_fail:
        mock_get.return_value = mock_paper
        mock_fail.return_value = True

        await service.process_summarize_event(event)

        mock_fail.assert_awaited_once_with(
            session=mock_fail.call_args.kwargs["session"],
            arxiv_id="2609.33333",
        )
