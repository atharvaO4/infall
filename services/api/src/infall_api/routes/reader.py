"""PDF proxy for the in-site reader (ADR 0010).

Browsers cannot load arXiv PDFs into our pages directly, so the API fetches them.
The upstream URL is always built from a validated arXiv id of a paper InFall
already has; it never comes from the request, so this cannot be used to reach
other hosts.
"""

import re
from collections.abc import AsyncGenerator
from typing import Annotated
from urllib.parse import urljoin, urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from infall_api.database import get_db
from infall_api.queries import get_paper_id

router = APIRouter(tags=["reader"])

ARXIV_PDF_BASE = "https://arxiv.org/pdf/"
ALLOWED_PDF_HOSTS = frozenset({"arxiv.org", "export.arxiv.org", "www.arxiv.org"})
PDF_MAX_BYTES = 40 * 1024 * 1024
PDF_TIMEOUT_SECONDS = 30.0
MAX_REDIRECTS = 3
# New-style ids (2401.01234v2). Old-style ids contain "/" and cannot reach this route.
ARXIV_ID_PATTERN = re.compile(r"^\d{4}\.\d{4,5}(v\d{1,3})?$")
USER_AGENT = "InFall-reader/0.1 (PDF proxy for an arXiv paper reader)"


class PdfFetchError(Exception):
    """The PDF could not be fetched from arXiv."""


async def fetch_arxiv_pdf(arxiv_id: str, client: httpx.AsyncClient) -> bytes:
    """Download an arXiv PDF, following only redirects that stay on arXiv."""
    url = f"{ARXIV_PDF_BASE}{arxiv_id}"
    for _ in range(MAX_REDIRECTS + 1):
        async with client.stream("GET", url, headers={"User-Agent": USER_AGENT}) as response:
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("location", "")
                next_url = urljoin(url, location)
                parts = urlsplit(next_url)
                if parts.scheme != "https" or parts.hostname not in ALLOWED_PDF_HOSTS:
                    raise PdfFetchError("arXiv redirected outside arxiv.org")
                url = next_url
                continue
            if response.status_code != 200:
                raise PdfFetchError(f"arXiv returned {response.status_code}")
            content_type = response.headers.get("content-type", "")
            if "pdf" not in content_type.lower():
                raise PdfFetchError("arXiv did not return a PDF")

            chunks: list[bytes] = []
            size = 0
            async for chunk in response.aiter_bytes():
                size += len(chunk)
                if size > PDF_MAX_BYTES:
                    raise PdfFetchError("PDF is larger than the reader allows")
                chunks.append(chunk)
            data = b"".join(chunks)
            if not data.startswith(b"%PDF"):
                raise PdfFetchError("arXiv did not return a PDF")
            return data
    raise PdfFetchError("Too many redirects from arXiv")


async def get_pdf_client() -> AsyncGenerator[httpx.AsyncClient, None]:
    """HTTP client for arXiv; overridden in tests."""
    async with httpx.AsyncClient(timeout=PDF_TIMEOUT_SECONDS, follow_redirects=False) as client:
        yield client


@router.get(
    "/papers/{arxiv_id}/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def get_paper_pdf(
    arxiv_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    client: Annotated[httpx.AsyncClient, Depends(get_pdf_client)],
) -> Response:
    """Serve a paper's PDF from arXiv so the reader can render it in-site."""
    if not ARXIV_ID_PATTERN.match(arxiv_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The reader supports arXiv ids like 2401.01234",
        )
    await get_paper_id(db, arxiv_id)

    try:
        data = await fetch_arxiv_pdf(arxiv_id, client)
    except (PdfFetchError, httpx.HTTPError) as err:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The PDF could not be loaded from arXiv. Try again in a moment.",
        ) from err

    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            # A paper version never changes, so browsers may keep it for a day.
            "Cache-Control": "public, max-age=86400",
            "X-Content-Type-Options": "nosniff",
        },
    )
