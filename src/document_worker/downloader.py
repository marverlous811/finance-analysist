"""Pinned, bounded HTTPS downloader for approved public PDF sources."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

from .pdf_validation import PDFValidationError, validate_pdf


class DownloadError(ValueError):
    """Safe downloader failure with retry metadata for transient errors."""

    def __init__(
        self, code: str, *, retryable: bool = False, retry_after: str | None = None
    ):
        super().__init__(code)
        self.code = code
        self.retryable = retryable
        self.retry_after = retry_after


@dataclass(frozen=True, slots=True)
class DownloadedPDF:
    """Validated local PDF and its verified metadata."""

    path: Path
    size_bytes: int
    sha256: str
    page_count: int


def normalize_allowed_hosts(hosts: set[str] | tuple[str, ...]) -> frozenset[str]:
    """Normalize configured DNS names and reject IP literals or malformed entries."""
    normalized: set[str] = set()
    for entry in hosts:
        host = entry.strip().removesuffix(".").encode("idna").decode("ascii").lower()
        if not host or ":" in host or "/" in host:
            raise ValueError("allowed hosts must be DNS names")
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise ValueError("IP literals are not permitted in allowed hosts")
        if len(host) > 253 or any(
            not label
            or len(label) > 63
            or label.startswith("-")
            or label.endswith("-")
            or not all(c.isalnum() or c == "-" for c in label)
            for label in host.split(".")
        ):
            raise ValueError("malformed allowed host")
        normalized.add(host)
    return frozenset(normalized)


def validate_source_url(url: str, allowlist: frozenset[str]) -> str:
    """Validate the source or redirect and return its canonical DNS hostname."""
    if (
        any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in url)
        or "\\" in url
    ):
        raise DownloadError("INVALID_SOURCE_URL")
    try:
        parsed = urlsplit(url)
        host = (
            (parsed.hostname or "")
            .encode("idna")
            .decode("ascii")
            .lower()
            .removesuffix(".")
        )
        port = parsed.port
    except (ValueError, UnicodeError) as exc:
        raise DownloadError("INVALID_SOURCE_URL") from exc
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
        or parsed.netloc.endswith(":")
        or "#" in url
    ):
        raise DownloadError("INVALID_SOURCE_URL")
    if host not in allowlist:
        raise DownloadError("SOURCE_NOT_ALLOWED")
    return host


async def _resolve_public(host: str, timeout: float) -> tuple[str, ...]:
    try:
        records = await asyncio.wait_for(
            asyncio.to_thread(socket.getaddrinfo, host, 443, 0, socket.SOCK_STREAM),
            timeout,
        )
    except TimeoutError as exc:
        raise DownloadError("DOWNLOAD_TIMEOUT", retryable=True) from exc
    except OSError as exc:
        raise DownloadError("DOWNLOAD_FAILED", retryable=True) from exc
    addresses = tuple(dict.fromkeys(record[4][0] for record in records))
    if not addresses:
        raise DownloadError("DOWNLOAD_FAILED", retryable=True)
    parsed = [ipaddress.ip_address(address) for address in addresses]
    for ip in parsed:
        if (
            not ip.is_global
            or ip.is_multicast
            or ip.is_unspecified
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or getattr(ip, "is_site_local", False)
            or (
                isinstance(ip, ipaddress.IPv6Address)
                and (
                    ip.ipv4_mapped is not None
                    or ip.sixtofour is not None
                    or ip.teredo is not None
                    or ip in ipaddress.ip_network("64:ff9b::/96")
                )
            )
        ):
            raise DownloadError("INVALID_SOURCE_URL")
    return tuple(str(ip) for ip in sorted(parsed, key=lambda ip: ip.version != 4))


async def download_pdf(
    url: str,
    allowed_hosts: set[str] | tuple[str, ...],
    *,
    max_bytes: int = 100 * 1024 * 1024,
    connect_timeout: float = 10,
    read_timeout: float = 60,
    max_redirects: int = 3,
    total_timeout: float = 120,
    temp_dir: Path | None = None,
) -> DownloadedPDF:
    """Download and validate a PDF with DNS pinning and strict resource bounds."""
    allowlist = normalize_allowed_hosts(allowed_hosts)
    temporary: Path | None = None

    async def perform() -> DownloadedPDF:
        nonlocal temporary
        current = url
        for hop in range(max_redirects + 1):
            host = validate_source_url(current, allowlist)
            addresses = await _resolve_public(host, connect_timeout)
            target_ip = ipaddress.ip_address(addresses[0])
            netloc = (
                f"[{target_ip.compressed}]"
                if target_ip.version == 6
                else target_ip.compressed
            )
            parsed = urlsplit(current)
            pinned = parsed._replace(netloc=netloc).geturl()
            timeout = httpx.Timeout(read_timeout, connect=connect_timeout)
            transport = httpx.AsyncHTTPTransport(retries=0, trust_env=False)
            async with httpx.AsyncClient(
                transport=transport,
                timeout=timeout,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                try:
                    async with client.stream(
                        "GET",
                        pinned,
                        headers={"Host": host, "Accept-Encoding": "identity"},
                        extensions={"sni_hostname": host},
                    ) as response:
                        if response.is_redirect:
                            if hop == max_redirects or not response.headers.get(
                                "location"
                            ):
                                raise DownloadError("DOWNLOAD_FAILED")
                            current = urljoin(current, response.headers["location"])
                            continue
                        if (
                            response.status_code in (408, 425, 429)
                            or response.status_code >= 500
                        ):
                            raise DownloadError(
                                "DOWNLOAD_FAILED",
                                retryable=True,
                                retry_after=response.headers.get("retry-after"),
                            )
                        if response.status_code != 200:
                            raise DownloadError("DOWNLOAD_FAILED")
                        if (
                            response.headers.get("content-encoding", "identity").lower()
                            != "identity"
                        ):
                            raise DownloadError("DOWNLOAD_FAILED")
                        declared = response.headers.get("content-length")
                        if declared is not None:
                            try:
                                declared_bytes = int(declared)
                                if declared_bytes < 0:
                                    raise ValueError
                            except ValueError as exc:
                                raise DownloadError("DOWNLOAD_FAILED") from exc
                            if declared_bytes > max_bytes:
                                raise DownloadError("FILE_TOO_LARGE")
                        with tempfile.NamedTemporaryFile(
                            dir=temp_dir, prefix="worker-", suffix=".pdf", delete=False
                        ) as output:
                            temporary = Path(output.name)
                            count = 0
                            async for chunk in response.aiter_raw():
                                count += len(chunk)
                                if count > max_bytes:
                                    raise DownloadError("FILE_TOO_LARGE")
                                output.write(chunk)
                        if count == 0:
                            raise DownloadError("INVALID_PDF")
                    try:
                        validated = await validate_pdf(temporary, max_bytes=max_bytes)
                    except PDFValidationError as exc:
                        raise DownloadError(
                            exc.code, retryable=exc.code == "PDF_RESOURCE_LIMIT"
                        ) from exc
                    result = DownloadedPDF(
                        temporary,
                        validated.size_bytes,
                        validated.sha256,
                        validated.page_count,
                    )
                    temporary = None
                    return result
                except httpx.TimeoutException as exc:
                    raise DownloadError("DOWNLOAD_TIMEOUT", retryable=True) from exc
                except httpx.TransportError as exc:
                    raise DownloadError("DOWNLOAD_FAILED", retryable=True) from exc
        raise DownloadError("DOWNLOAD_FAILED")

    try:
        return await asyncio.wait_for(perform(), timeout=total_timeout)
    except TimeoutError as exc:
        raise DownloadError("DOWNLOAD_TIMEOUT", retryable=True) from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
