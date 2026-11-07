"""Unit tests for provider-neutral LLM adapter."""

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

    adapter = LLMAdapter()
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
