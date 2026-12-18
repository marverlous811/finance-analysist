"""Exercise streaming bounds, pinned redirects, and real PDF validation."""

import asyncio
import hashlib
import socket

import httpx
import pymupdf
import pytest

from document_worker import downloader
from document_worker.downloader import DownloadError, download_pdf
from document_worker.pdf_validation import PDFValidationError, validate_pdf

URL = "https://reports.example/report.pdf"


class Body(httpx.AsyncByteStream):
    def __init__(self, content):
        self.content = content

    async def __aiter__(self):
        for offset in range(0, len(self.content), 100):
            yield self.content[offset : offset + 100]


@pytest.fixture
def pdf_bytes():
    with pymupdf.open() as document:
        document.new_page()
        return document.tobytes()


@pytest.mark.parametrize(
    "code", [None, "FILE_TOO_LARGE", "INVALID_PDF", "SOURCE_NOT_ALLOWED"]
)
def test_download(monkeypatch, tmp_path, pdf_bytes, code):
    responses = []

    async def resolve(host, _timeout):
        return ("8.8.8.8",) if host == "reports.example" else ("1.1.1.1",)

    def upstream(request):
        responses.append(request)
        if len(responses) == 1:
            host = "denied.example" if code == "SOURCE_NOT_ALLOWED" else "cdn.example"
            return httpx.Response(302, headers={"Location": f"https://{host}/file"})
        content = b"invalid" if code == "INVALID_PDF" else pdf_bytes
        return httpx.Response(200, stream=Body(content))

    monkeypatch.setattr(downloader, "_resolve_public", resolve)
    monkeypatch.setattr(
        httpx, "AsyncHTTPTransport", lambda **_: httpx.MockTransport(upstream)
    )
    operation = download_pdf(
        URL,
        {"reports.example", "cdn.example"},
        temp_dir=tmp_path,
        max_bytes=50 if code == "FILE_TOO_LARGE" else 10_000,
    )
    if code:
        with pytest.raises(DownloadError, match=code):
            asyncio.run(operation)
        assert not list(tmp_path.iterdir())
    else:
        pdf = asyncio.run(operation)
        assert pdf.path.read_bytes() == pdf_bytes
        assert pdf.sha256 == hashlib.sha256(pdf_bytes).hexdigest()
        assert pdf.page_count == 1

    assert responses[0].url.host == "8.8.8.8"
    assert responses[0].extensions["sni_hostname"] == "reports.example"
    if len(responses) == 2:
        assert responses[1].url.host == "1.1.1.1"
        assert responses[1].headers["Host"] == "cdn.example"


@pytest.mark.parametrize(
    "address", ["127.0.0.1", "10.0.0.1", "224.1.1.1", "fe80::1", "2002:a00:1::"]
)
def test_non_public_dns(monkeypatch, address):
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *_: [(None, None, None, "", (address, 443))]
    )
    with pytest.raises(DownloadError, match="INVALID_SOURCE_URL"):
        asyncio.run(download_pdf(URL, {"reports.example"}))


def test_encrypted_pdf(tmp_path):
    path = tmp_path / "encrypted.pdf"
    with pymupdf.open() as document:
        document.new_page()
        document.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="test")
    with pytest.raises(PDFValidationError, match="ENCRYPTED_PDF"):
        asyncio.run(validate_pdf(path))
