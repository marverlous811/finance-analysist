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


def test_pdf_validation_timeout_is_retryable_resource_error(monkeypatch, tmp_path):
    from document_worker import pdf_validation

    async def slow_process(*_args, **_kwargs):
        class Process:
            pid = 12345

            async def communicate(self):
                await asyncio.sleep(10)

            async def wait(self):
                return -9

        return Process()

    monkeypatch.setattr(pdf_validation.asyncio, "create_subprocess_exec", slow_process)
    killed = []
    monkeypatch.setattr(
        pdf_validation.os, "killpg", lambda pid, sig: killed.append((pid, sig))
    )
    path = tmp_path / "valid-looking.pdf"
    path.write_bytes(b"%PDF-1.7")
    with pytest.raises(PDFValidationError, match="PDF_RESOURCE_LIMIT"):
        asyncio.run(validate_pdf(path, timeout_seconds=0.001))
    assert killed


def test_prefers_public_ipv4_when_ipv6_is_also_available(
    monkeypatch, pdf_bytes, tmp_path
):
    requests = []

    def upstream(request):
        requests.append(request)
        return httpx.Response(200, stream=Body(pdf_bytes))

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *_: [
            (
                socket.AF_INET6,
                socket.SOCK_STREAM,
                0,
                "",
                ("2606:4700:4700::1111", 443, 0, 0),
            ),
            (socket.AF_INET, socket.SOCK_STREAM, 0, "", ("8.8.8.8", 443)),
        ],
    )
    monkeypatch.setattr(
        httpx, "AsyncHTTPTransport", lambda **_: httpx.MockTransport(upstream)
    )
    result = asyncio.run(download_pdf(URL, {"reports.example"}, temp_dir=tmp_path))
    assert requests[0].url.host == "8.8.8.8"
    result.path.unlink()


def test_download_marks_pdf_resource_limit_retryable(monkeypatch, pdf_bytes, tmp_path):
    async def resolve(_host, _timeout):
        return ("8.8.8.8",)

    async def timed_out(*_args, **_kwargs):
        raise PDFValidationError("PDF_RESOURCE_LIMIT")

    monkeypatch.setattr(downloader, "_resolve_public", resolve)
    monkeypatch.setattr(downloader, "validate_pdf", timed_out)
    monkeypatch.setattr(
        httpx,
        "AsyncHTTPTransport",
        lambda **_: httpx.MockTransport(
            lambda _: httpx.Response(200, stream=Body(pdf_bytes))
        ),
    )
    with pytest.raises(DownloadError, match="PDF_RESOURCE_LIMIT") as exc:
        asyncio.run(download_pdf(URL, {"reports.example"}, temp_dir=tmp_path))
    assert exc.value.retryable
    assert not list(tmp_path.iterdir())
