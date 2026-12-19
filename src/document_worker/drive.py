"""Bounded Google Drive v3 operations with offline OAuth credentials."""

import asyncio
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .config import DriveScope
from .downloader import DownloadedPDF

TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/drive/v3"
UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files"
ID_PATTERN = r"[A-Za-z0-9_-]{1,200}"
FILE_FIELDS = (
    "id,name,mimeType,size,parents,webViewLink,sha256Checksum,appProperties,trashed"
)


class DriveError(RuntimeError):
    """Sanitized Drive operation error."""

    def __init__(
        self, code: str, *, retryable: bool = False, retry_after: str | None = None
    ):
        super().__init__(code)
        self.code = code
        self.retryable = retryable
        self.retry_after = retry_after


class DriveFileDisplaced(DriveError):
    """Drive confirmed that a registered file is trashed or in another folder."""

    def __init__(self):
        super().__init__("UPLOAD_VERIFICATION_FAILED")


class _UploadSessionExpired(Exception):
    """Drive discarded the resumable session."""


@dataclass(frozen=True, slots=True)
class DriveFile:
    """Verified Drive reference."""

    file_id: str
    web_view_link: str
    filename: str | None = None


class GoogleDriveAdapter:
    """Use a pre-generated Drive ID for replayable, verified file creation."""

    def __init__(
        self,
        credentials_path: Path,
        *,
        drive_scope: DriveScope = "drive.file",
        timeout_seconds: float = 30,
        chunk_size: int = 1024 * 1024,
        chunk_timeout_seconds: float = 120,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        if chunk_size <= 0 or chunk_size % (256 * 1024):
            raise ValueError("Upload chunks must be multiples of 256 KiB")
        try:
            stored = json.loads(credentials_path.read_text(encoding="utf-8"))
            credentials = {
                key: stored[key]
                for key in ("client_id", "client_secret", "refresh_token")
            }
            if not all(
                isinstance(value, str) and value for value in credentials.values()
            ):
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError):
            raise DriveError("DRIVE_AUTH_FAILED") from None
        self._credentials = credentials
        self._scope = f"https://www.googleapis.com/auth/{drive_scope}"
        self._token_lock = asyncio.Lock()
        self._access_token = ""
        self._expires_at = 0.0
        self._timeout = timeout_seconds
        self._chunk_timeout = chunk_timeout_seconds
        self._transport = transport
        self.chunk_size = chunk_size

    async def _exchange(
        self, method: str, url: str, *, timeout_seconds: float | None = None, **kwargs
    ) -> httpx.Response:
        timeout = self._timeout if timeout_seconds is None else timeout_seconds
        try:
            async with (
                asyncio.timeout(timeout),
                httpx.AsyncClient(
                    timeout=timeout,
                    trust_env=False,
                    transport=self._transport,
                ) as client,
            ):
                return await client.request(method, url, **kwargs)
        except (TimeoutError, httpx.HTTPError):
            raise DriveError("DRIVE_UPLOAD_FAILED", retryable=True) from None

    async def _token(self, rejected: str = "") -> str:
        async with self._token_lock:
            if self._access_token != rejected and self._expires_at > time.monotonic():
                return self._access_token
            try:
                response = await self._exchange(
                    "POST",
                    TOKEN_URL,
                    data={
                        **self._credentials,
                        "grant_type": "refresh_token",
                        "scope": self._scope,
                    },
                )
            except DriveError:
                raise DriveError("DRIVE_AUTH_FAILED", retryable=True) from None
            if response.status_code != 200:
                raise DriveError(
                    "DRIVE_AUTH_FAILED",
                    retryable=response.status_code == 429
                    or response.status_code >= 500,
                    retry_after=response.headers.get("retry-after"),
                )
            data = _json(response, "DRIVE_AUTH_FAILED")
            token = data.get("access_token")
            lifetime = data.get("expires_in")
            if (
                not isinstance(token, str)
                or not token
                or type(lifetime) is not int
                or lifetime <= 0
            ):
                raise DriveError("DRIVE_AUTH_FAILED")
            scopes = data.get("scope", self._scope)
            if not isinstance(scopes, str) or scopes.split() != [self._scope]:
                raise DriveError("DRIVE_AUTH_FAILED")
            self._access_token = token
            self._expires_at = time.monotonic() + max(1, lifetime - 30)
            return token

    async def _request(
        self,
        method: str,
        url: str,
        *,
        allowed: tuple[int, ...] = (),
        headers: dict | None = None,
        **kwargs,
    ) -> httpx.Response:
        token = await self._token()
        request_headers = dict(headers or {})
        for attempt in range(2):
            request_headers["Authorization"] = f"Bearer {token}"
            response = await self._exchange(
                method, url, headers=request_headers, **kwargs
            )
            if response.status_code != 401:
                if response.is_success or response.status_code in allowed:
                    return response
                _raise_response(response)
            if attempt == 0:
                token = await self._token(token)
        raise DriveError("DRIVE_AUTH_FAILED")

    async def validate_folder(self, folder_id: str) -> None:
        """Verify the configured folder exists and the OAuth grant can add children."""
        response = await self._request(
            "GET",
            _file_url(folder_id),
            params={
                "fields": "id,mimeType,trashed,capabilities(canAddChildren)",
            },
        )
        data = _json(response, "DRIVE_PERMISSION_DENIED")
        capabilities = data.get("capabilities")
        if (
            data.get("id") != folder_id
            or data.get("mimeType") != "application/vnd.google-apps.folder"
            or data.get("trashed", False) is not False
            or not isinstance(capabilities, dict)
            or capabilities.get("canAddChildren") is not True
        ):
            raise DriveError("DRIVE_PERMISSION_DENIED")

    async def reserve_id(self) -> str:
        """Generate a file ID that the caller must persist before upload."""
        response = await self._request(
            "GET", f"{API}/files/generateIds", params={"count": 1, "space": "drive"}
        )
        ids = _json(response).get("ids")
        if (
            not isinstance(ids, list)
            or len(ids) != 1
            or not isinstance(ids[0], str)
            or not re.fullmatch(ID_PATTERN, ids[0])
        ):
            raise DriveError("DRIVE_UPLOAD_FAILED")
        return ids[0]

    async def get_verified(
        self,
        file_id: str,
        folder_id: str,
        import_id: str,
        pdf: DownloadedPDF,
    ) -> DriveFile | None:
        """Read and verify metadata or report an absent file on 404."""
        response = await self._request(
            "GET", _file_url(file_id), allowed=(404,), params={"fields": FILE_FIELDS}
        )
        if response.status_code == 404:
            return None
        data = _json(response, "UPLOAD_VERIFICATION_FAILED")
        checksum = data.get("sha256Checksum")
        properties = data.get("appProperties")
        if data.get("id") != file_id:
            raise DriveError("UPLOAD_VERIFICATION_FAILED")
        parents = data.get("parents", [])
        trashed = data.get("trashed", False)
        if type(trashed) is not bool or not isinstance(parents, list):
            raise DriveError("UPLOAD_VERIFICATION_FAILED")
        if trashed or folder_id not in parents:
            raise DriveFileDisplaced()
        if (
            data.get("mimeType") != "application/pdf"
            or not isinstance(properties, dict)
            or properties.get("import_id") != import_id
            or str(data.get("size")) != str(pdf.size_bytes)
            or checksum is not None
            and checksum != pdf.sha256
        ):
            raise DriveError("UPLOAD_VERIFICATION_FAILED")
        name = data.get("name")
        return DriveFile(
            file_id,
            f"https://drive.google.com/open?id={file_id}",
            name if isinstance(name, str) else None,
        )

    async def find_verified(
        self,
        folder_id: str,
        import_id: str,
        pdf: DownloadedPDF,
    ) -> DriveFile | None:
        """Recover a known import from Drive when restoring an older database."""
        if not re.fullmatch(ID_PATTERN, folder_id) or not re.fullmatch(
            r"[0-9a-f]{64}", import_id
        ):
            raise DriveError("INVALID_REQUEST")
        params = {
            "q": f"'{folder_id}' in parents and trashed = false and "
            f"appProperties has {{ key='import_id' and value='{import_id}' }}",
            "fields": "files(id),nextPageToken,incompleteSearch",
            "pageSize": 2,
            "spaces": "drive",
        }
        matches = []
        for _ in range(5):
            response = await self._request("GET", f"{API}/files", params=params)
            data = _json(response, "UPLOAD_VERIFICATION_FAILED")
            page = data.get("files", [])
            if not isinstance(page, list) or data.get("incompleteSearch"):
                raise DriveError("UPLOAD_VERIFICATION_FAILED")
            matches.extend(page)
            if len(matches) > 1:
                raise DriveError("UPLOAD_VERIFICATION_FAILED")
            if not (next_page := data.get("nextPageToken")):
                break
            params["pageToken"] = next_page
        else:
            raise DriveError("UPLOAD_VERIFICATION_FAILED")
        if not matches:
            return None
        entry = matches[0]
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            raise DriveError("UPLOAD_VERIFICATION_FAILED")
        file = await self.get_verified(entry["id"], folder_id, import_id, pdf)
        if file is None:
            raise DriveError("UPLOAD_VERIFICATION_FAILED", retryable=True)
        return file

    async def upload(
        self,
        file_id: str,
        folder_id: str,
        import_id: str,
        filename: str,
        pdf: DownloadedPDF,
        *,
        session_url: str | None = None,
        save_session: Callable[[str | None], None] | None = None,
    ) -> DriveFile:
        """Resume acknowledged bytes and verify the reserved file on completion."""
        if session_url is not None:
            try:
                await self._resume_upload(_session_url(session_url), pdf)
            except _UploadSessionExpired:
                if save_session is not None:
                    save_session(None)
                session_url = None

        if session_url is None:
            url = await self._begin_upload(file_id, folder_id, import_id, filename, pdf)
            if url:
                if save_session is not None:
                    save_session(url)
                try:
                    await self._upload_chunks(url, pdf, offset=0)
                except _UploadSessionExpired:
                    if save_session is not None:
                        save_session(None)
                    raise DriveError("DRIVE_UPLOAD_FAILED", retryable=True) from None

        verified = await self.get_verified(file_id, folder_id, import_id, pdf)
        if verified is None:
            raise DriveError("UPLOAD_VERIFICATION_FAILED", retryable=True)
        if save_session is not None:
            save_session(None)
        return verified

    async def _begin_upload(
        self,
        file_id: str,
        folder_id: str,
        import_id: str,
        filename: str,
        pdf: DownloadedPDF,
    ) -> str | None:
        response = await self._request(
            "POST",
            UPLOAD_URL,
            params={"uploadType": "resumable"},
            allowed=(409,),
            json={
                "id": file_id,
                "name": filename,
                "mimeType": "application/pdf",
                "parents": [folder_id],
                "appProperties": {"import_id": import_id},
            },
            headers={
                "X-Upload-Content-Type": "application/pdf",
                "X-Upload-Content-Length": str(pdf.size_bytes),
            },
        )
        if response.status_code == 409:
            # The reserved file may already have been created.
            return None
        return _session_url(response.headers.get("location", ""))

    async def _resume_upload(self, url: str, pdf: DownloadedPDF) -> None:
        response = await self._request(
            "PUT",
            url,
            allowed=(308, 404, 410),
            content=b"",
            headers={"Content-Range": f"bytes */{pdf.size_bytes}"},
        )
        if response.status_code in (404, 410):
            raise _UploadSessionExpired()
        if response.status_code in (200, 201):
            return
        offset = _acknowledged_offset(response, pdf.size_bytes)
        await self._upload_chunks(url, pdf, offset=offset)

    async def _upload_chunks(
        self, url: str, pdf: DownloadedPDF, *, offset: int
    ) -> None:
        with pdf.path.open("rb") as stream:
            while offset < pdf.size_bytes:
                stream.seek(offset)
                chunk = await asyncio.to_thread(
                    stream.read, min(self.chunk_size, pdf.size_bytes - offset)
                )
                if not chunk:
                    raise DriveError("UPLOAD_VERIFICATION_FAILED")
                end = offset + len(chunk) - 1
                response = await self._request(
                    "PUT",
                    url,
                    allowed=(308, 404, 410),
                    timeout_seconds=self._chunk_timeout,
                    content=chunk,
                    headers={
                        "Content-Type": "application/pdf",
                        "Content-Range": f"bytes {offset}-{end}/{pdf.size_bytes}",
                    },
                )
                if response.status_code in (404, 410):
                    raise _UploadSessionExpired()
                if response.status_code in (200, 201) and end + 1 == pdf.size_bytes:
                    return
                confirmed = _acknowledged_offset(response, pdf.size_bytes)
                if not offset < confirmed <= end + 1:
                    raise DriveError("DRIVE_UPLOAD_FAILED", retryable=True)
                offset = confirmed


def _acknowledged_offset(response: httpx.Response, size: int) -> int:
    if response.status_code != 308:
        raise DriveError("DRIVE_UPLOAD_FAILED", retryable=True)
    value = response.headers.get("range")
    if value is None:
        return 0
    match = re.fullmatch(r"bytes=0-([0-9]{1,20})", value)
    if match is not None and (offset := int(match[1]) + 1) < size:
        return offset
    raise DriveError("DRIVE_UPLOAD_FAILED", retryable=True)


def _file_url(file_id: str) -> str:
    if not re.fullmatch(ID_PATTERN, file_id):
        raise DriveError("INVALID_REQUEST")
    return f"{API}/files/{file_id}"


def _json(response: httpx.Response, code: str = "DRIVE_UPLOAD_FAILED") -> dict:
    try:
        data = response.json()
    except ValueError:
        raise DriveError(code) from None
    if not isinstance(data, dict):
        raise DriveError(code)
    return data


def _raise_response(response: httpx.Response) -> None:
    status = response.status_code
    code = "DRIVE_UPLOAD_FAILED"
    if status in (403, 404):
        code = "DRIVE_PERMISSION_DENIED"
    if status == 403:
        try:
            reasons = {
                error.get("reason") for error in response.json()["error"]["errors"]
            }
        except (ValueError, TypeError, KeyError, AttributeError):
            reasons = set()
        if reasons.intersection({"userRateLimitExceeded", "rateLimitExceeded"}):
            code = "DRIVE_RATE_LIMITED"
    if status == 429:
        code = "DRIVE_RATE_LIMITED"
    raise DriveError(
        code,
        retryable=code == "DRIVE_RATE_LIMITED" or status in (408, 409) or status >= 500,
        retry_after=response.headers.get("retry-after"),
    )


def _session_url(url: str) -> str:
    try:
        parsed = urlsplit(url)
        if (
            parsed.scheme == "https"
            and parsed.hostname == "www.googleapis.com"
            and parsed.port in (None, 443)
            and parsed.username is None
            and parsed.password is None
            and parsed.path == "/upload/drive/v3/files"
            and not parsed.fragment
        ):
            return url
    except ValueError:
        pass
    raise DriveError("DRIVE_UPLOAD_FAILED")
