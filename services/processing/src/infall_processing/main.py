"""Main entry point for paper processing service."""

import asyncio
import logging
import os
import signal
from typing import Any

from shared_python.event_bus import (
    consume_paper_discovered,
    consume_raw_summarize_messages,
    delete_event_message,
    setup_event_bus,
)
from shared_python.events.paper import PaperDiscoveredEvent
from shared_python.events.summarize import SummarizeRequestedEvent

from infall_processing.database import (
    async_session_maker,
    get_paper_by_arxiv_id,
    reserve_llm_call,
    update_paper_summary_failure,
    update_paper_summary_success,
)
from infall_processing.llm_adapter import (
    DEFAULT_DAILY_CAP,
    LLM_DAILY_CAP_ENV,
    LLMAdapter,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def get_llm_daily_cap() -> int:
    """Global LLM calls allowed per UTC day across all workers (LLM_DAILY_CAP)."""
    try:
        return int(os.environ.get(LLM_DAILY_CAP_ENV, str(DEFAULT_DAILY_CAP)))
    except ValueError:
        return DEFAULT_DAILY_CAP


class ProcessingService:
    """Processing service that consumes paper.discovered and summarize.requested events."""

    def __init__(
        self,
        poll_interval: float = 2.0,
        llm_adapter: LLMAdapter | None = None,
    ) -> None:
        self.poll_interval = poll_interval
        self.llm_adapter = llm_adapter or LLMAdapter()
        self.running = False

    async def start(self) -> None:
        """Start the processing service loop."""
        logger.info("Starting processing service...")
        self.running = True

        # Set up event bus (idempotent, safe to call concurrently)
        setup_event_bus()
        logger.info("Event bus setup complete")

        # Main processing loop
        while self.running:
            try:
                # 1. Process summarize.requested events
                raw_summarize_messages = consume_raw_summarize_messages(
                    max_messages=5, wait_time=2
                )
                if raw_summarize_messages:
                    logger.info(
                        f"Received {len(raw_summarize_messages)} summarize.requested events"
                    )
                    for event, receipt_handle, queue_url in raw_summarize_messages:
                        try:
                            await self.process_summarize_event(event)
                        except Exception as e:  # noqa: BLE001
                            logger.error(
                                f"Unhandled error processing summarize event for {event.arxiv_id}: {e}"
                            )
                        finally:
                            delete_event_message(queue_url, receipt_handle)

                # 2. Process paper.discovered events (ingestion discovery events)
                paper_events = consume_paper_discovered(max_messages=5, wait_time=2)
                if paper_events:
                    logger.info(f"Received {len(paper_events)} paper.discovered events")
                    for p_event in paper_events:
                        await self.process_paper_event(p_event)

            except (ConnectionError, TimeoutError, OSError) as e:
                logger.error(f"Error in processing loop: {e}")
                await asyncio.sleep(self.poll_interval)
            except Exception as e:  # noqa: BLE001
                logger.error(f"Unexpected error in processing loop: {e}")
                await asyncio.sleep(self.poll_interval)

    async def process_summarize_event(self, event: SummarizeRequestedEvent) -> None:
        """Process an on-demand or featured paper summarization request."""
        logger.info(f"Processing summarization request for arXiv ID: {event.arxiv_id}")

        async with async_session_maker() as session:
            paper = await get_paper_by_arxiv_id(session, event.arxiv_id)
            if not paper:
                logger.warning(
                    f"Paper with arxiv_id '{event.arxiv_id}' not found in database. Skipping."
                )
                return

            if paper.summary_status == "ready" and paper.hook and paper.summary:
                logger.info(f"Paper '{event.arxiv_id}' already has ready summary. Skipping.")
                return

            if self.llm_adapter.is_configured and not await reserve_llm_call(
                session, get_llm_daily_cap()
            ):
                # Budget spent: fail fast so the reader can retry tomorrow, rather
                # than leaving the paper "pending" with nobody working on it.
                await update_paper_summary_failure(session=session, arxiv_id=paper.arxiv_id)
                logger.warning(
                    "LLM daily cap reached; not summarizing paper '%s'", event.arxiv_id
                )
                return

            result = await self.llm_adapter.summarize(title=paper.title, abstract=paper.abstract)

            if result.success and result.hook and result.summary:
                await update_paper_summary_success(
                    session=session,
                    arxiv_id=paper.arxiv_id,
                    hook=result.hook,
                    summary=result.summary,
                    model=result.model,
                    prompt_version=result.prompt_version,
                )
                logger.info(f"Successfully generated summary for paper '{event.arxiv_id}'")
            else:
                await update_paper_summary_failure(
                    session=session,
                    arxiv_id=paper.arxiv_id,
                )
                logger.warning(
                    f"Failed to generate summary for paper '{event.arxiv_id}': {result.error}"
                )

    async def process_paper_event(self, event: PaperDiscoveredEvent) -> None:
        """Process a PaperDiscoveredEvent (discovery hook)."""
        logger.info(f"Discovered paper: {event.arxiv_id} - {event.title}")

    def stop(self, *args: Any) -> None:
        """Stop the processing service."""
        logger.info("Stopping processing service...")
        self.running = False


async def main() -> None:
    """Main entry point."""
    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(), override=False)

    service = ProcessingService()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, service.stop)

    await service.start()


if __name__ == "__main__":
    asyncio.run(main())
