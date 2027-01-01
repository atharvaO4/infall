"""Unit tests for the arXiv PDF proxy (no network: httpx.MockTransport)."""

from collections.abc import AsyncGenerator, Callable
from unittest.mock import AsyncMock

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from infall_api.main import app
from infall_api.routes.reader import (
    PDF_MAX_BYTES,
    PdfFetchError,
    fetch_arxiv_pdf,
    get_pdf_client,
)
from fakes import overrides, result

PDF = b"%PDF-1.7 fake body"


def client_for(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False)


@pytest.mark.asyncio
async def test_fetch_success() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, headers={"content-type": "application/pdf"}, content=PDF)

    async with client_for(handler) as client:
        assert await fetch_arxiv_pdf("2401.01234v2", client) == PDF
    assert seen == ["https://arxiv.org/pdf/2401.01234v2"]


@pytest.mark.asyncio
async def test_fetch_follows_redirect_on_arxiv() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "arxiv.org":
            return httpx.Response(301, headers={"location": "https://export.arxiv.org/pdf/2401.01234"})
        return httpx.Response(200, headers={"content-type": "application/pdf"}, content=PDF)

    async with client_for(handler) as client:
        assert await fetch_arxiv_pdf("2401.01234", client) == PDF


@pytest.mark.asyncio
async def test_fetch_refuses_redirect_off_arxiv() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://evil.example/pdf"})

    async with client_for(handler) as client:
        with pytest.raises(PdfFetchError, match="outside"):
            await fetch_arxiv_pdf("2401.01234", client)


@pytest.mark.asyncio
async def test_fetch_refuses_plain_http_redirect() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://arxiv.org/pdf/2401.01234"})

    async with client_for(handler) as client:
        with pytest.raises(PdfFetchError):
            await fetch_arxiv_pdf("2401.01234", client)


@pytest.mark.asyncio
async def test_fetch_stops_redirect_loops() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://arxiv.org/pdf/2401.01234"})

    async with client_for(handler) as client:
        with pytest.raises(PdfFetchError, match="redirects"):
            await fetch_arxiv_pdf("2401.01234", client)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "content_type", "body", "message"),
    [
        (404, "text/html", b"missing", "returned 404"),
        (200, "text/html", b"<html>", "did not return a PDF"),
        (200, "application/pdf", b"<html>not a pdf", "did not return a PDF"),
        (200, "application/pdf", b"%PDF" + b"0" * PDF_MAX_BYTES, "larger"),
    ],
)
async def test_fetch_rejects_bad_responses(
    status: int, content_type: str, body: bytes, message: str
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, headers={"content-type": content_type}, content=body)

    async with client_for(handler) as client:
        with pytest.raises(PdfFetchError, match=message):
            await fetch_arxiv_pdf("2401.01234", client)


def pdf_client_override(
    handler: Callable[[httpx.Request], httpx.Response],
) -> Callable[[], AsyncGenerator[httpx.AsyncClient, None]]:
    async def override() -> AsyncGenerator[httpx.AsyncClient, None]:
        async with client_for(handler) as client:
            yield client

    return override


@pytest.mark.asyncio
async def test_route_invalid_id_is_404_without_db() -> None:
    db = AsyncMock()
    with overrides(db=db):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            res = await c.get("/papers/not-an-id/pdf")
    assert res.status_code == 404
    db.execute.assert_not_called()


@pytest.mark.asyncio
async def test_route_unknown_paper_is_404() -> None:
    db = AsyncMock()
    db.execute.return_value = result(scalar=None)
    with overrides(db=db):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            res = await c.get("/papers/2401.01234/pdf")
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_route_upstream_failure_is_502() -> None:
    db = AsyncMock()
    db.execute.return_value = result(scalar=10)
    handler = pdf_client_override(lambda r: httpx.Response(503))
    with overrides(db=db, extra={get_pdf_client: handler}):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            res = await c.get("/papers/2401.01234/pdf")
    assert res.status_code == 502


@pytest.mark.asyncio
async def test_route_serves_pdf() -> None:
    db = AsyncMock()
    db.execute.return_value = result(scalar=10)
    handler = pdf_client_override(
        lambda r: httpx.Response(200, headers={"content-type": "application/pdf"}, content=PDF)
    )
    with overrides(db=db, extra={get_pdf_client: handler}):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            res = await c.get("/papers/2401.01234/pdf")
    assert res.status_code == 200
    assert res.content == PDF
    assert res.headers["content-type"] == "application/pdf"
    assert "max-age" in res.headers["cache-control"]
    assert res.headers["x-content-type-options"] == "nosniff"
