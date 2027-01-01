"""Unit tests for the shared LLM adapter's chat call. No real LLM requests."""

from unittest.mock import AsyncMock, patch

import pytest

from shared_python.llm import (
    DEFAULT_DAILY_CAP,
    LLM_DAILY_CAP_ENV,
    ChatMessage,
    LLMAdapter,
    get_llm_daily_cap,
)


@pytest.mark.asyncio
async def test_chat_unconfigured_makes_no_request() -> None:
    adapter = LLMAdapter(api_key="", model="")
    with patch.object(LLMAdapter, "_complete", new=AsyncMock()) as complete:
        res = await adapter.chat([ChatMessage(role="user", content="hi")])
    assert res.success is False
    assert res.reply is None
    complete.assert_not_called()


@pytest.mark.asyncio
async def test_chat_returns_trimmed_reply() -> None:
    adapter = LLMAdapter(api_key="k", model="m", min_interval=0)
    with patch.object(LLMAdapter, "_complete", new=AsyncMock(return_value=("  Hello.  ", None))) as complete:
        res = await adapter.chat(
            [ChatMessage(role="system", content="s"), ChatMessage(role="user", content="hi")]
        )
    assert res.success is True
    assert res.reply == "Hello."
    assert res.model == "m"
    sent = complete.await_args.args[0]
    assert sent == [{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}]


@pytest.mark.asyncio
async def test_chat_reports_provider_error() -> None:
    adapter = LLMAdapter(api_key="k", model="m", min_interval=0)
    with patch.object(LLMAdapter, "_complete", new=AsyncMock(return_value=(None, "LLM API error 500"))):
        res = await adapter.chat([ChatMessage(role="user", content="hi")])
    assert res.success is False
    assert res.error == "LLM API error 500"


@pytest.mark.asyncio
async def test_chat_empty_reply_is_failure() -> None:
    adapter = LLMAdapter(api_key="k", model="m", min_interval=0)
    with patch.object(LLMAdapter, "_complete", new=AsyncMock(return_value=("   ", None))):
        res = await adapter.chat([ChatMessage(role="user", content="hi")])
    assert res.success is False


@pytest.mark.parametrize(("value", "expected"), [("50", 50), ("oops", DEFAULT_DAILY_CAP), (None, DEFAULT_DAILY_CAP)])
def test_daily_cap_from_env(monkeypatch: pytest.MonkeyPatch, value: str | None, expected: int) -> None:
    if value is None:
        monkeypatch.delenv(LLM_DAILY_CAP_ENV, raising=False)
    else:
        monkeypatch.setenv(LLM_DAILY_CAP_ENV, value)
    assert get_llm_daily_cap() == expected
