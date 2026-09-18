"""Main entry point for arXiv ingestion service."""

import asyncio
import logging
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any
from urllib.parse import urlencode

import httpx
from shared_python.event_bus import publish_paper_discovered, setup_event_bus
from shared_python.events.paper import PaperDiscoveredEvent

from researchfeed_ingestion.database import (
    async_session_maker,
    get_existing_arxiv_ids,
    insert_papers,
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# arXiv API configuration
ARXIV_API_URL = "https://export.arxiv.org/api/query"
# arXiv asks for a few seconds between requests - we'll use 3 seconds
ARXIV_RATE_LIMIT_SECONDS = 3
# Maximum results per request (arXiv max is 2000, but we'll use smaller batches)
MAX_RESULTS_PER_REQUEST = 100

# Default categories per design doc: "cs.*, plus 2-3 categories"
# Using cs.AI, cs.LG, cs.CL as the 3 categories
DEFAULT_CATEGORIES = ["cs.AI", "cs.LG", "cs.CL"]


def build_arxiv_query(categories: list[str], start: int = 0, max_results: int = MAX_RESULTS_PER_REQUEST) -> str:
    """Build arXiv API query URL for recent submissions in given categories."""
    # Search for recent submissions in the specified categories
    # Using cat: prefix for category search, sorted by submission date descending
    category_query = " OR ".join([f"cat:{cat}" for cat in categories])
    query_params = {
        "search_query": category_query,
        "start": start,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    return f"{ARXIV_API_URL}?{urlencode(query_params)}"


def parse_arxiv_atom_response(xml_content: str) -> list[dict[str, Any]]:
    """Parse arXiv Atom XML response into list of entry dicts."""
    root = ET.fromstring(xml_content)
    
    # Define namespaces
    namespaces = {
        "atom": "http://www.w3.org/2005/Atom",
        "arxiv": "http://arxiv.org/schemas/atom",
    }
    
    entries: list[dict[str, Any]] = []
    for entry in root.findall("atom:entry", namespaces):
        # Extract basic fields
        arxiv_id_elem = entry.find("atom:id", namespaces)
        arxiv_id_text = arxiv_id_elem.text if arxiv_id_elem is not None else ""
        arxiv_id = arxiv_id_text.split("/")[-1] if arxiv_id_text else ""
        
        title_elem = entry.find("atom:title", namespaces)
        title = title_elem.text.strip() if title_elem is not None and title_elem.text else ""
        
        summary_elem = entry.find("atom:summary", namespaces)
        abstract = summary_elem.text.strip() if summary_elem is not None and summary_elem.text else ""
        
        # Extract authors
        authors = []
        for author in entry.findall("atom:author", namespaces):
            name_elem = author.find("atom:name", namespaces)
            if name_elem is not None and name_elem.text:
                authors.append(name_elem.text.strip())
        
        # Extract categories
        categories = []
        for cat in entry.findall("atom:category", namespaces):
            term = cat.get("term")
            if term:
                categories.append(term)
        
        # Extract submitted date
        published_elem = entry.find("atom:published", namespaces)
        submitted_date = None
        if published_elem is not None and published_elem.text:
            # Parse ISO format with timezone (Python 3.11+ handles Z suffix)
            submitted_date = datetime.fromisoformat(published_elem.text)
        
        # Extract PDF URL
        pdf_url = ""
        for link in entry.findall("atom:link", namespaces):
            if link.get("title") == "pdf" or link.get("type") == "application/pdf":
                pdf_url = link.get("href", "")
                break
        
        # Extract DOI if present
        doi = None
        arxiv_doi = entry.find("arxiv:doi", namespaces)
        if arxiv_doi is not None and arxiv_doi.text:
            doi = arxiv_doi.text.strip()
        
        entries.append({
            "id": arxiv_id,
            "title": title,
            "authors": authors,
            "summary": abstract,
            "categories": categories,
            "published": submitted_date,
            "links": [{"href": pdf_url}] if pdf_url else [],
            "doi": doi,
        })
    
    return entries


async def fetch_arxiv_papers(
    categories: list[str], max_results: int = 100
) -> list[PaperDiscoveredEvent]:
    """
    Poll arXiv API for new papers in given categories.

    Args:
        categories: List of arXiv categories (e.g., ["cs.AI", "cs.LG"])
        max_results: Maximum number of papers to fetch per category

    Returns:
        List of PaperDiscoveredEvent objects ready for publishing
    """
    all_events = []
    seen_arxiv_ids = set()
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        for category in categories:
            logger.info(f"Fetching papers for category: {category}")
            start = 0
            category_results = 0
            
            while category_results < max_results:
                # Build query for this category
                query_url = build_arxiv_query([category], start=start, max_results=min(50, max_results - category_results))
                
                try:
                    response = await client.get(query_url)
                    response.raise_for_status()
                except httpx.HTTPError as e:
                    logger.error(f"Failed to fetch from arXiv API: {e}")
                    break
                
                entries = parse_arxiv_atom_response(response.text)
                
                if not entries:
                    logger.info(f"No more entries for category {category}")
                    break
                
                for entry in entries:
                    arxiv_id = entry["id"]
                    if arxiv_id in seen_arxiv_ids:
                        continue
                    seen_arxiv_ids.add(arxiv_id)
                    
                    try:
                        event = PaperDiscoveredEvent.from_arxiv_entry(entry)
                        all_events.append(event)
                        category_results += 1
                    except (ValueError, KeyError, TypeError) as e:
                        logger.warning(f"Failed to parse entry {arxiv_id}: {e}")
                
                start += len(entries)
                
                # Respect arXiv rate limits
                if category_results < max_results:
                    await asyncio.sleep(ARXIV_RATE_LIMIT_SECONDS)
            
            logger.info(f"Fetched {category_results} papers for category {category}")
    
    logger.info(f"Total papers fetched: {len(all_events)}")
    return all_events


async def publish_paper_events(events: list[PaperDiscoveredEvent]) -> None:
    """
    Check for duplicates in database, insert new papers, and publish to event bus.

    Args:
        events: List of PaperDiscoveredEvent to process
    """
    if not events:
        logger.info("No events to process")
        return
    
    arxiv_ids = [event.arxiv_id for event in events]
    
    async with async_session_maker() as session:
        # Check existing papers
        existing_ids = await get_existing_arxiv_ids(session, arxiv_ids)
        logger.info(f"Found {len(existing_ids)} existing papers in database")
        
        # Filter to only new papers
        new_events = [event for event in events if event.arxiv_id not in existing_ids]
        
        if not new_events:
            logger.info("All papers already exist in database")
            return
        
        # Insert new papers
        inserted_count = await insert_papers(session, new_events)
        logger.info(f"Inserted {inserted_count} new papers into database")
        
        # Publish to event bus
        logger.info("Setting up event bus...")
        setup_event_bus()
        
        for event in new_events:
            logger.info(f"Publishing paper.discovered for {event.arxiv_id}")
            publish_paper_discovered(event)


async def main() -> None:
    """Main ingestion loop."""
    categories = DEFAULT_CATEGORIES
    max_results_per_category = 10  # Small batch for testing
    
    logger.info(f"Starting arXiv ingestion for categories: {categories}")
    logger.info(f"Max results per category: {max_results_per_category}")
    
    events = await fetch_arxiv_papers(categories, max_results=max_results_per_category)
    logger.info(f"Fetched {len(events)} papers total")
    
    await publish_paper_events(events)
    logger.info("Ingestion complete")


if __name__ == "__main__":
    asyncio.run(main())