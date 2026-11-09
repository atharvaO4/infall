"""Featured papers summarization job.

Selects the newest unsummarized papers, marks them as featured and pending,
and publishes summarize.requested events to the event bus.
"""

import argparse
import asyncio
import logging
import sys

from shared_python.event_bus import publish_summarize_requested, setup_event_bus
from shared_python.events.summarize import SummarizeRequestedEvent

from infall_processing.database import (
    async_session_maker,
    claim_paper_for_featured,
    get_unsummarized_papers_for_featured,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def run_featured_job(limit: int = 5) -> int:
    """Select and queue newest unsummarized papers as featured."""
    # Ensure event bus topics and queues exist
    setup_event_bus()

    queued_count = 0
    async with async_session_maker() as session:
        papers = await get_unsummarized_papers_for_featured(session, limit=limit)
        if not papers:
            logger.info("No unsummarized papers found for featured job.")
            return 0

        logger.info(f"Found {len(papers)} unsummarized papers to feature.")
        for paper in papers:
            claimed = await claim_paper_for_featured(session, paper.arxiv_id)
            if claimed:
                event = SummarizeRequestedEvent(
                    arxiv_id=paper.arxiv_id,
                    user_id=None,
                    is_featured=True,
                )
                publish_summarize_requested(event)
                logger.info(f"Featured paper queued: {paper.arxiv_id} - {paper.title[:60]}")
                queued_count += 1
            else:
                logger.debug(f"Paper {paper.arxiv_id} already claimed or status changed.")

    logger.info(f"Featured job completed. Successfully queued {queued_count} papers.")
    return queued_count


def main() -> None:
    """CLI entry point for featured papers job."""
    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(), override=False)

    parser = argparse.ArgumentParser(description="Queue featured papers for summarization.")
    parser.add_argument(
        "--count",
        "-n",
        type=int,
        default=5,
        help="Number of papers to feature and summarize (default: 5)",
    )
    args = parser.parse_args()

    count = asyncio.run(run_featured_job(limit=args.count))
    sys.exit(0 if count >= 0 else 1)


if __name__ == "__main__":
    main()
