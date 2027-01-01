"""Re-export of the shared LLM adapter.

The adapter itself lives in `shared_python.llm` (ADR 0002) so the API's reading
assistant and this worker share one vendor module. Existing imports keep working.
"""

from shared_python.llm import (
    DEFAULT_DAILY_CAP,
    DEFAULT_MIN_REQUEST_INTERVAL,
    LLM_API_KEY_ENV,
    LLM_BASE_URL_ENV,
    LLM_DAILY_CAP_ENV,
    LLM_MODEL_ENV,
    LLMAdapter,
    SummaryResult,
)

__all__ = [
    "DEFAULT_DAILY_CAP",
    "DEFAULT_MIN_REQUEST_INTERVAL",
    "LLM_API_KEY_ENV",
    "LLM_BASE_URL_ENV",
    "LLM_DAILY_CAP_ENV",
    "LLM_MODEL_ENV",
    "LLMAdapter",
    "SummaryResult",
]
