"""Main entry point for paper processing service."""

import asyncio
import logging
import signal

from shared_python.event_bus import consume_paper_discovered, setup_event_bus
from shared_python.events.paper import PaperDiscoveredEvent

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class ProcessingService:
    """Processing service that consumes paper.discovered events."""
    
    def __init__(self, poll_interval: float = 5.0):
        self.poll_interval = poll_interval
        self.running = False
    
    async def start(self) -> None:
        """Start the processing service."""
        logger.info("Starting processing service...")
        self.running = True
        
        # Set up event bus (idempotent, safe to call concurrently)
        setup_event_bus()
        logger.info("Event bus setup complete")
        
        # Main processing loop
        while self.running:
            try:
                events = consume_paper_discovered(max_messages=10, wait_time=20)
                
                if events:
                    logger.info(f"Received {len(events)} paper.discovered events")
                    for event in events:
                        await self.process_event(event)
                else:
                    logger.debug("No messages received, continuing to poll...")
                    
            except (ConnectionError, TimeoutError, OSError) as e:
                logger.error(f"Error in processing loop: {e}")
                await asyncio.sleep(self.poll_interval)
    
    async def process_event(self, event: PaperDiscoveredEvent) -> None:
        """
        Process a single PaperDiscoveredEvent.
        
        This is a stub - real processing logic will be added later:
        - Text extraction from PDF
        - Summarization via LLM
        - Embedding generation
        - Impact classification
        
        For now, just log the event details.
        """
        logger.info(f"Processing paper: {event.arxiv_id} - {event.title}")
        logger.info(f"  Authors: {', '.join(event.authors)}")
        logger.info(f"  Categories: {', '.join(event.categories)}")
        logger.info(f"  Submitted: {event.submitted_date}")
        logger.info(f"  PDF URL: {event.pdf_url}")
        if event.doi:
            logger.info(f"  DOI: {event.doi}")
        
        # TODO: Add actual processing logic here
        # - Download PDF
        # - Extract text
        # - Generate summary
        # - Create embeddings
        # - Classify impact
        
        logger.info(f"Completed processing for {event.arxiv_id}")
    
    def stop(self) -> None:
        """Stop the processing service."""
        logger.info("Stopping processing service...")
        self.running = False


async def main() -> None:
    """Main entry point."""
    service = ProcessingService()
    
    # Handle shutdown signals
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, service.stop)
    
    await service.start()


if __name__ == "__main__":
    asyncio.run(main())