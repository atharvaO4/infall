"""Paper-related event schemas."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class PaperDiscoveredEvent(BaseModel):
    """Event published when a new paper is discovered from arXiv."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_version: int = Field(default=1, description="Schema version for forward compatibility")
    arxiv_id: str = Field(..., description="arXiv identifier (e.g., '2401.12345v1')")
    title: str = Field(..., description="Paper title")
    authors: list[str] = Field(..., description="List of author names")
    abstract: str = Field(..., description="Paper abstract")
    categories: list[str] = Field(..., description="arXiv categories (e.g., ['cs.AI', 'cs.LG'])")
    submitted_date: datetime = Field(..., description="Submission timestamp (UTC, timezone-aware)")
    pdf_url: str = Field(..., description="Direct link to PDF")
    doi: Optional[str] = Field(default=None, description="DOI if available at submission time")

    @classmethod
    def from_arxiv_entry(cls, entry: dict, event_version: int = 1) -> "PaperDiscoveredEvent":
        """Create event from arXiv API entry dict (raw or parsed format)."""
        # Handle both raw arXiv API format (authors as list of dicts) and our parsed format (authors as list of strings)
        raw_authors = entry.get("authors", [])
        if raw_authors and isinstance(raw_authors[0], dict):
            authors = [author["name"] for author in raw_authors]
        else:
            authors = raw_authors
        
        # Handle links format
        links = entry.get("links", [])
        if links and isinstance(links[0], dict):
            pdf_url = links[0].get("href", "")
        else:
            pdf_url = links[0] if links else ""
        
        return cls(
            event_version=event_version,
            arxiv_id=entry["id"].split("/")[-1],
            title=entry["title"],
            authors=authors,
            abstract=entry["summary"],
            categories=entry.get("categories", []),
            submitted_date=entry["published"],
            pdf_url=pdf_url,
            doi=entry.get("doi"),
        )