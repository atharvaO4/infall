"""Unit tests for featured papers job."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from infall_processing.featured import run_featured_job


@pytest.mark.asyncio
async def test_featured_job_no_papers() -> None:
    """Test featured job when there are no unsummarized papers."""
    with patch("infall_processing.featured.setup_event_bus"), \
         patch("infall_processing.featured.get_unsummarized_papers_for_featured", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = []

        count = await run_featured_job(limit=5)
        assert count == 0


@pytest.mark.asyncio
async def test_featured_job_queues_papers() -> None:
    """Test featured job successfully claims and publishes events."""
    paper1 = MagicMock()
    paper1.arxiv_id = "2609.10001"
    paper1.title = "Featured Paper 1"

    paper2 = MagicMock()
    paper2.arxiv_id = "2609.10002"
    paper2.title = "Featured Paper 2"

    with patch("infall_processing.featured.setup_event_bus"), \
         patch("infall_processing.featured.get_unsummarized_papers_for_featured", new_callable=AsyncMock) as mock_get, \
         patch("infall_processing.featured.claim_paper_for_featured", new_callable=AsyncMock) as mock_claim, \
         patch("infall_processing.featured.publish_summarize_requested") as mock_pub:

        mock_get.return_value = [paper1, paper2]
        mock_claim.side_effect = [True, True]

        count = await run_featured_job(limit=2)

        assert count == 2
        assert mock_claim.await_count == 2
        assert mock_pub.call_count == 2
        first_event = mock_pub.call_args_list[0][0][0]
        assert first_event.arxiv_id == "2609.10001"
        assert first_event.is_featured is True
