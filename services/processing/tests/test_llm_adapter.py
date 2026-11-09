"""Unit tests for provider-neutral LLM adapter."""

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from infall_processing.llm_adapter import (
    LLM_API_KEY_ENV,
    LLM_MODEL_ENV,
    LLMAdapter,
    SummaryResult,
)


def test_adapter_unconfigured_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that adapter recognizes when env vars are missing."""
    monkeypatch.delenv(LLM_API_KEY_ENV, raising=False)
    monkeypatch.delenv(LLM_MODEL_ENV, raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)

    adapter = LLMAdapter(api_key="", model="")
    assert not adapter.is_configured


def test_adapter_configured_with_values() -> None:
    """Test that adapter recognizes when credentials are provided."""
    adapter = LLMAdapter(api_key="test-key", model="test-model")
    assert adapter.is_configured
    assert adapter.api_key == "test-key"
    assert adapter.model == "test-model"


def test_parse_response_hook_and_summary() -> None:
    """Test parsing standard HOOK and SUMMARY formatted output."""
    adapter = LLMAdapter()
    response_text = (
        "HOOK: Discovering new worlds with machine learning.\n"
        "SUMMARY: We introduce a deep neural network that analyzes transit signals. "
        "The model achieves state of the art accuracy on Kepler data. "
        "Our approach significantly reduces false positives."
    )
    hook, summary = adapter.parse_response(response_text)
    assert hook == "Discovering new worlds with machine learning."
    assert summary is not None
    assert "We introduce a deep neural network" in summary
    assert "reduces false positives." in summary


def test_parse_response_multiline_summary() -> None:
    """Test parsing summary that spans multiple lines."""
    adapter = LLMAdapter()
    response_text = (
        "HOOK: Fast transformer inference on edge devices.\n"
        "SUMMARY: Line 1 of the summary.\n"
        "Line 2 of the summary.\n"
        "Line 3 of the summary."
    )
    hook, summary = adapter.parse_response(response_text)
    assert hook == "Fast transformer inference on edge devices."
    assert summary == "Line 1 of the summary. Line 2 of the summary. Line 3 of the summary."


def test_parse_response_empty() -> None:
    """Test parsing empty or malformed output."""
    adapter = LLMAdapter()
    hook, summary = adapter.parse_response("")
    assert hook is None
    assert summary is None


@pytest.mark.asyncio
async def test_summarize_when_unconfigured() -> None:
    """Test that summarize returns failure when unconfigured."""
    adapter = LLMAdapter(api_key="", model="")
    result: SummaryResult = await adapter.summarize("Title", "Abstract")
    assert not result.success
    assert result.error is not None
    assert "must be configured" in result.error


@pytest.mark.asyncio
async def test_summarize_success_mocked() -> None:
    """Test successful summarization with mocked HTTP response."""
    adapter = LLMAdapter(api_key="test-key", model="test-model", min_interval=0.0)

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": (
                        "HOOK: AI solves protein folding in seconds.\n"
                        "SUMMARY: The authors present an end-to-end differentiable model for structural biology. "
                        "It matches experimental accuracy across benchmark datasets."
                    )
                }
            }
        ]
    }

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response
        result = await adapter.summarize("Protein Folding Paper", "Long abstract here...")

        assert result.success is True
        assert result.hook == "AI solves protein folding in seconds."
        assert result.summary is not None
        assert "structural biology" in result.summary
        assert result.model == "test-model"
        assert result.prompt_version == 1


@pytest.mark.asyncio
async def test_summarize_rate_limit_retry() -> None:
    """Test retry behavior when receiving 429 status code."""
    adapter = LLMAdapter(api_key="test-key", model="test-model", min_interval=0.0)

    mock_fail = MagicMock()
    mock_fail.status_code = 429
    mock_fail.text = "Rate limited"

    mock_success = MagicMock()
    mock_success.status_code = 200
    mock_success.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": "HOOK: Success after retry.\nSUMMARY: Paper summary here."
                }
            }
        ]
    }

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post, \
         patch("asyncio.sleep", new_callable=AsyncMock):
        mock_post.side_effect = [mock_fail, mock_success]
        result = await adapter.summarize("Title", "Abstract", max_retries=2)

        assert result.success is True
        assert result.hook == "Success after retry."
        assert mock_post.call_count == 2
