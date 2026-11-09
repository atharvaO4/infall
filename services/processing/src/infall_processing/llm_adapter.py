"""LLM provider-neutral adapter module.

Per ADR 0002, this is the SINGLE module where vendor-specific imports and calls
are permitted. The rest of the application interacts only with this neutral interface.
"""

import asyncio
import logging
import os
import time
from dataclasses import dataclass
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Neutral environment variable names per ADR 0002
LLM_API_KEY_ENV = "LLM_API_KEY"
LLM_MODEL_ENV = "LLM_MODEL"
LLM_DAILY_CAP_ENV = "LLM_DAILY_CAP"
LLM_BASE_URL_ENV = "LLM_BASE_URL"

# Default configuration
DEFAULT_DAILY_CAP = 200
DEFAULT_MIN_REQUEST_INTERVAL = 2.0  # seconds between calls (rate limit protection)


@dataclass(frozen=True)
class SummaryResult:
    """Result of an LLM summarization request."""

    hook: str | None
    summary: str | None
    success: bool
    model: str | None = None
    prompt_version: int = 1
    error: str | None = None


class LLMAdapter:
    """Provider-neutral LLM adapter for paper summarization.

    Isolates external vendor API interactions behind a consistent interface.
    """

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        min_interval: float = DEFAULT_MIN_REQUEST_INTERVAL,
    ) -> None:
        self.api_key = (
            api_key
            if api_key is not None
            else os.environ.get(LLM_API_KEY_ENV, "") or os.environ.get("GROQ_API_KEY", "")
        )
        self.model = (
            model
            if model is not None
            else os.environ.get(LLM_MODEL_ENV, "") or os.environ.get("GROQ_MODEL", "")
        )
        self.base_url = (
            base_url
            if base_url is not None
            else os.environ.get(LLM_BASE_URL_ENV)
        )
        self.min_interval = min_interval
        self._last_request_time = 0.0

    @property
    def is_configured(self) -> bool:
        """Check if the adapter has the required credentials and model configured."""
        return bool(self.api_key and self.model)

    def parse_response(self, text: str) -> tuple[str | None, str | None]:
        """Parse structured response text into (hook, summary).

        Expected format:
        HOOK: <one-line hook>
        SUMMARY: <multi-sentence summary>
        """
        hook: str | None = None
        summary_lines: list[str] = []
        in_summary = False

        for line in text.strip().splitlines():
            line_stripped = line.strip()
            if line_stripped.startswith("HOOK:"):
                hook = line_stripped[5:].strip()
                in_summary = False
            elif line_stripped.startswith("SUMMARY:"):
                summary_lines.append(line_stripped[8:].strip())
                in_summary = True
            elif in_summary and line_stripped:
                summary_lines.append(line_stripped)

        summary = " ".join(summary_lines) if summary_lines else None
        return hook, summary

    async def summarize(
        self, title: str, abstract: str, max_retries: int = 3
    ) -> SummaryResult:
        """Generate a one-line hook and short summary for a paper.

        Args:
            title: Paper title.
            abstract: Paper abstract.
            max_retries: Maximum retry attempts on failure.

        Returns:
            SummaryResult containing hook, summary, status, and metadata.
        """
        if not self.is_configured:
            return SummaryResult(
                hook=None,
                summary=None,
                success=False,
                error=f"{LLM_API_KEY_ENV} and {LLM_MODEL_ENV} must be configured",
            )

        endpoint = (self.base_url or "https://api.groq.com/openai/v1").rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are an expert research paper summarizer. Summarize the following paper.\n"
                        "You must respond in exactly this format, with no preamble and no other text:\n"
                        "HOOK: <one single punchy sentence explaining why this paper is interesting or important, under 120 chars>\n"
                        "SUMMARY: <a clear 2-3 sentence overview of the problem, the core approach, and key result>"
                    ),
                },
                {
                    "role": "user",
                    "content": f"Title: {title}\n\nAbstract: {abstract}",
                },
            ],
            "temperature": 0.2,
            "max_tokens": 1000,
        }

        # Rate-limiting: ensure minimum interval between requests
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < self.min_interval:
            await asyncio.sleep(self.min_interval - elapsed)
        self._last_request_time = time.monotonic()

        async with httpx.AsyncClient(timeout=30.0) as client:
            for attempt in range(max_retries):
                try:
                    response = await client.post(endpoint, headers=headers, json=payload)
                    if response.status_code == 200:
                        data = response.json()
                        choices = data.get("choices", [])
                        if not choices:
                            return SummaryResult(
                                hook=None,
                                summary=None,
                                success=False,
                                model=self.model,
                                prompt_version=1,
                                error="No choices returned from LLM provider",
                            )
                        content = choices[0].get("message", {}).get("content", "")
                        hook, summary = self.parse_response(content)
                        if hook and summary:
                            return SummaryResult(
                                hook=hook,
                                summary=summary,
                                success=True,
                                model=self.model,
                                prompt_version=1,
                            )
                        else:
                            return SummaryResult(
                                hook=hook,
                                summary=summary,
                                success=False,
                                model=self.model,
                                prompt_version=1,
                                error="Failed to parse hook and summary from model output",
                            )
                    elif response.status_code in (429, 500, 502, 503, 504):
                        logger.warning(
                            f"LLM API returned {response.status_code}, attempt {attempt + 1}/{max_retries}"
                        )
                        if attempt < max_retries - 1:
                            await asyncio.sleep(2**attempt)
                            continue
                        return SummaryResult(
                            hook=None,
                            summary=None,
                            success=False,
                            model=self.model,
                            prompt_version=1,
                            error=f"LLM API error {response.status_code}: {response.text[:200]}",
                        )
                    else:
                        return SummaryResult(
                            hook=None,
                            summary=None,
                            success=False,
                            model=self.model,
                            prompt_version=1,
                            error=f"LLM API client error {response.status_code}: {response.text[:200]}",
                        )
                except (httpx.TimeoutException, httpx.NetworkError) as e:
                    logger.warning(f"LLM request error on attempt {attempt + 1}: {e}")
                    if attempt < max_retries - 1:
                        await asyncio.sleep(2**attempt)
                        continue
                    return SummaryResult(
                        hook=None,
                        summary=None,
                        success=False,
                        model=self.model,
                        prompt_version=1,
                        error=f"Network error communicating with LLM provider: {e}",
                    )
                except Exception as e:  # noqa: BLE001
                    logger.error(f"Unexpected error in LLMAdapter.summarize: {e}")
                    return SummaryResult(
                        hook=None,
                        summary=None,
                        success=False,
                        model=self.model,
                        prompt_version=1,
                        error=f"Unexpected error: {e}",
                    )

        return SummaryResult(
            hook=None,
            summary=None,
            success=False,
            model=self.model,
            prompt_version=1,
            error="Exhausted all retries without response",
        )
