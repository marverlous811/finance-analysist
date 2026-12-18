"""Check actual TLS certificate verification and the SNI of a pinned connection."""

import asyncio
import ssl
import subprocess

import httpx
import pymupdf
import pytest

from document_worker import downloader
from document_worker.downloader import DownloadError


def test_download_checks_certificate_for_original_hostname(monkeypatch, tmp_path):
    cert = tmp_path / "certificate.pem"
    key = tmp_path / "key.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=reports.example",
            "-addext",
            "subjectAltName=DNS:reports.example",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        capture_output=True,
        timeout=15,
    )

    with pymupdf.open() as document:
        document.new_page()
        pdf = document.tobytes()
    server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_tls.load_cert_chain(cert, key)
    client_tls = ssl.create_default_context(cafile=str(cert))
    sni = []
    server_tls.set_servername_callback(
        lambda _socket, hostname, _context: sni.append(hostname)
    )
    requests = []

    async def respond(reader, writer):
        try:
            request = await reader.readuntil(b"\r\n\r\n")
            requests.append(request.lower())
            writer.write(
                f"HTTP/1.1 200 OK\r\nContent-Type: application/pdf\r\n"
                f"Content-Length: {len(pdf)}\r\nConnection: close\r\n\r\n".encode()
                + pdf
            )
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    async def resolve(_host, _timeout):
        return ("127.0.0.1",)

    class LocalTransport(httpx.AsyncHTTPTransport):
        def __init__(self, **kwargs):
            super().__init__(verify=client_tls, **kwargs)

        async def handle_async_request(self, request):
            assert request.url.host == "127.0.0.1"
            request.url = request.url.copy_with(port=port)
            return await super().handle_async_request(request)

    async def check():
        nonlocal port
        server = await asyncio.start_server(respond, "127.0.0.1", 0, ssl=server_tls)
        port = server.sockets[0].getsockname()[1]
        async with server:
            result = await downloader.download_pdf(
                "https://reports.example/report.pdf",
                {"reports.example"},
                temp_dir=tmp_path,
            )
            assert result.path.read_bytes() == pdf
            with pytest.raises(DownloadError, match="DOWNLOAD_FAILED"):
                await downloader.download_pdf(
                    "https://wrong.example/report.pdf",
                    {"wrong.example"},
                    temp_dir=tmp_path,
                )

    port = None
    monkeypatch.setattr(downloader, "_resolve_public", resolve)
    monkeypatch.setattr(httpx, "AsyncHTTPTransport", LocalTransport)
    asyncio.run(check())
    assert sni == ["reports.example", "wrong.example"]
    assert len(requests) == 1
    assert b"host: reports.example" in requests[0]
