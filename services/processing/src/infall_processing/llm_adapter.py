"""LLM provider-neutral adapter module.

Per ADR 0002, this is the SINGLE module where vendor-specific imports and calls
are permitted. The rest of the application interacts only with this neutral interface.
"""

import logging
import os
import time
from dataclasses import dataclass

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
        self.api_key = api_key or os.environ.get(LLM_API_KEY_ENV, "")
        self.model = model or os.environ.get(LLM_MODEL_ENV, "")
        self.base_url = base_url or os.environ.get(LLM_BASE_URL_ENV)
        self.min_interval = min_interval
        self._last_request_time = 0.0

    @property
    def is_configured(self) -> bool:
        """Check if the adapter has the required credentials and model configured."""
        return bool(self.api_key and self.model)

    def _rate_limit_sync(self) -> None:
        """Enforce rate limiting interval synchronously if needed."""
        elapsed = time.monotonic() - self._last_request_time
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last_request_time = time.monotonic()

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

        # In Phase 4, the active provider's client will be invoked here.
        # For now, return unconfigured/placeholder result until credentials provided.
        return SummaryResult(
            hook=None,
            summary=None,
            success=False,
            error="LLM provider implementation active in Phase 4",
        )
