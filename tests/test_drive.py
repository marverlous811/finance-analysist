"""Verify resumable Drive uploads and reconciliation against scripted responses."""

import asyncio
import json
from urllib.parse import parse_qs

import httpx
import pytest

from document_worker.downloader import DownloadedPDF
from document_worker.drive import DriveError, GoogleDriveAdapter

CHUNK = 256 * 1024


@pytest.mark.parametrize("granted_scope", ["drive", "drive.file"])
def test_drive_full_scope_requires_matching_grant(tmp_path, granted_scope):
    credentials = tmp_path / "credentials.json"
    credentials.write_text(
        json.dumps(
            {
                "client_id": "client",
                "client_secret": "secret",
                "refresh_token": "refresh",
            }
        )
    )

    def upstream(request):
        assert request.url.host == "oauth2.googleapis.com"
        assert parse_qs(request.content.decode())["scope"] == [
            "https://www.googleapis.com/auth/drive"
        ]
        return httpx.Response(
            200,
            json={
                "access_token": "token",
                "expires_in": 300,
                "scope": f"https://www.googleapis.com/auth/{granted_scope}",
            },
        )

    drive = GoogleDriveAdapter(
        credentials, drive_scope="drive", transport=httpx.MockTransport(upstream)
    )
    if granted_scope == "drive":
        assert asyncio.run(drive._token()) == "token"
    else:
        with pytest.raises(DriveError, match="DRIVE_AUTH_FAILED"):
            asyncio.run(drive._token())


@pytest.mark.parametrize(
    "scenario", ["new", "reconcile", "wrong_checksum", "wrong_session"]
)
def test_drive_adapter(tmp_path, scenario):
    credentials = tmp_path / "credentials.json"
    credentials.write_text(
        json.dumps(
            {
                "client_id": "desktop",
                "client_secret": "secret",
                "refresh_token": "refresh",
            }
        )
    )
    path = tmp_path / "report.pdf"
    path.write_bytes(b"x" * (CHUNK + 1))
    pdf = DownloadedPDF(path, CHUNK + 1, "a" * 64, 1)
    puts = []

    def upstream(request):
        if request.url.host == "oauth2.googleapis.com":
            assert b"grant_type=refresh_token" in request.content
            return httpx.Response(
                200, json={"access_token": "token", "expires_in": 300}
            )
        assert request.headers["Authorization"] == "Bearer token"
        if request.url.path.endswith("/generateIds"):
            return httpx.Response(200, json={"ids": ["file-id"]})
        if request.url.path.endswith("/folder-id"):
            return httpx.Response(
                200,
                json={
                    "id": "folder-id",
                    "trashed": False,
                    "mimeType": "application/vnd.google-apps.folder",
                    "capabilities": {"canAddChildren": True},
                },
            )
        if request.method == "POST":
            assert request.url.params["uploadType"] == "resumable"
            assert json.loads(request.content)["id"] == "file-id"
            if scenario == "reconcile":
                return httpx.Response(409)
            host = (
                "other.example" if scenario == "wrong_session" else "www.googleapis.com"
            )
            return httpx.Response(
                200,
                headers={
                    "Location": f"https://{host}/upload/drive/v3/files?upload_id=one"
                },
            )
        if request.method == "PUT":
            puts.append(request.headers["Content-Range"])
            if len(puts) == 1:
                return httpx.Response(308, headers={"Range": f"bytes=0-{CHUNK - 1}"})
            return httpx.Response(201, json={"id": "file-id"})
        return httpx.Response(
            200,
            json={
                "id": "file-id",
                "trashed": False,
                "mimeType": "application/pdf",
                "parents": ["folder-id"],
                "appProperties": {"import_id": "import-id"},
                "size": str(pdf.size_bytes),
                "sha256Checksum": "bad" if scenario == "wrong_checksum" else pdf.sha256,
            },
        )

    async def upload():
        drive = GoogleDriveAdapter(
            credentials, chunk_size=CHUNK, transport=httpx.MockTransport(upstream)
        )
        await drive.validate_folder("folder-id")
        file_id = await drive.reserve_id()
        return await drive.upload(file_id, "folder-id", "import-id", "report.pdf", pdf)

    if scenario == "wrong_checksum":
        with pytest.raises(DriveError, match="UPLOAD_VERIFICATION_FAILED"):
            asyncio.run(upload())
    elif scenario == "wrong_session":
        with pytest.raises(DriveError, match="DRIVE_UPLOAD_FAILED"):
            asyncio.run(upload())
        assert not puts
    else:
        assert asyncio.run(upload()).file_id == "file-id"
        if scenario == "reconcile":
            assert not puts
        else:
            assert puts == [
                f"bytes 0-{CHUNK - 1}/{CHUNK + 1}",
                f"bytes {CHUNK}-{CHUNK}/{CHUNK + 1}",
            ]


def test_drive_recovers_by_app_properties_after_database_restore(tmp_path):
    credentials = tmp_path / "credentials.json"
    credentials.write_text(
        json.dumps(
            {
                "client_id": "desktop",
                "client_secret": "secret",
                "refresh_token": "refresh",
            }
        )
    )
    pdf = DownloadedPDF(tmp_path / "report.pdf", 1234, "a" * 64, 1)
    identifier = "b" * 64

    def upstream(request):
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(
                200, json={"access_token": "token", "expires_in": 300}
            )
        assert request.method == "GET"
        if request.url.path == "/drive/v3/files":
            assert "'folder-id' in parents" in request.url.params["q"]
            assert "appProperties has { key='import_id'" in request.url.params["q"]
            if request.url.params.get("pageToken") is None:
                return httpx.Response(200, json={"nextPageToken": "next"})
            assert request.url.params["pageToken"] == "next"
            return httpx.Response(200, json={"files": [{"id": "existing-file"}]})
        assert request.url.path == "/drive/v3/files/existing-file"
        return httpx.Response(
            200,
            json={
                "id": "existing-file",
                "mimeType": "application/pdf",
                "parents": ["folder-id"],
                "appProperties": {"import_id": identifier},
                "size": str(pdf.size_bytes),
                "sha256Checksum": pdf.sha256,
            },
        )

    drive = GoogleDriveAdapter(credentials, transport=httpx.MockTransport(upstream))
    assert (
        asyncio.run(drive.find_verified("folder-id", identifier, pdf)).file_id
        == "existing-file"
    )


def test_resumable_upload_restarts_at_confirmed_offset(tmp_path):
    credentials = tmp_path / "credentials.json"
    credentials.write_text(
        json.dumps({"client_id": "c", "client_secret": "s", "refresh_token": "r"})
    )
    path = tmp_path / "document.pdf"
    path.write_bytes(b"x" * (CHUNK * 2 + 7))
    pdf = DownloadedPDF(path, path.stat().st_size, "a" * 64, 1)
    session_url = "https://www.googleapis.com/upload/drive/v3/files?upload_id=abc"
    requests = []
    saved = []
    put_count = 0

    def upstream(request):
        nonlocal put_count
        requests.append(request)
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(
                200, json={"access_token": "token", "expires_in": 300}
            )
        if request.method == "PUT" and request.headers.get(
            "Content-Range", ""
        ).startswith("bytes */"):
            confirmed = CHUNK if put_count == 0 else CHUNK * 2
            return httpx.Response(308, headers={"Range": f"bytes=0-{confirmed - 1}"})
        if request.method == "PUT":
            put_count += 1
            if put_count == 1:
                assert (
                    request.headers["Content-Range"]
                    == f"bytes {CHUNK}-{CHUNK * 2 - 1}/{pdf.size_bytes}"
                )
                return httpx.Response(503)
            assert (
                request.headers["Content-Range"]
                == f"bytes {CHUNK * 2}-{pdf.size_bytes - 1}/{pdf.size_bytes}"
            )
            assert len(request.content) == 7
            return httpx.Response(201)
        return httpx.Response(
            200,
            json={
                "id": "file",
                "name": "report.pdf",
                "mimeType": "application/pdf",
                "parents": ["folder"],
                "appProperties": {"import_id": "imp"},
                "size": str(pdf.size_bytes),
                "sha256Checksum": pdf.sha256,
            },
        )

    drive = GoogleDriveAdapter(
        credentials, chunk_size=CHUNK, transport=httpx.MockTransport(upstream)
    )

    async def run():
        with pytest.raises(DriveError) as exc:
            await drive.upload(
                "file",
                "folder",
                "imp",
                "report.pdf",
                pdf,
                session_url=session_url,
                save_session=saved.append,
            )
        assert exc.value.retryable
        assert (
            saved == []
        )  # caller's durable URI remains available after transient failure
        return await drive.upload(
            "file",
            "folder",
            "imp",
            "report.pdf",
            pdf,
            session_url=session_url,
            save_session=saved.append,
        )

    assert asyncio.run(run()).file_id == "file"
    # Drive kept the failed chunk. The second status probe confirms it before retry.
    ranges = [
        request.headers.get("Content-Range")
        for request in requests
        if request.method == "PUT"
    ]
    assert ranges == [
        f"bytes */{pdf.size_bytes}",
        f"bytes {CHUNK}-{CHUNK * 2 - 1}/{pdf.size_bytes}",
        f"bytes */{pdf.size_bytes}",
        f"bytes {CHUNK * 2}-{pdf.size_bytes - 1}/{pdf.size_bytes}",
    ]
    assert saved[-1] is None


@pytest.mark.parametrize("expired_status", [404, 410])
def test_expired_resumable_session_is_recreated(tmp_path, expired_status):
    credentials = tmp_path / "credentials.json"
    credentials.write_text(
        json.dumps({"client_id": "c", "client_secret": "s", "refresh_token": "r"})
    )
    path = tmp_path / "document.pdf"
    path.write_bytes(b"x" * 16)
    pdf = DownloadedPDF(path, 16, "a" * 64, 1)
    old_session = "https://www.googleapis.com/upload/drive/v3/files?upload_id=old"
    new_session = "https://www.googleapis.com/upload/drive/v3/files?upload_id=new"
    posts = []
    saved = []

    def upstream(request):
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(
                200, json={"access_token": "token", "expires_in": 300}
            )
        if request.method == "PUT" and request.url.params.get("upload_id") == "old":
            return httpx.Response(expired_status)
        if request.method == "POST":
            posts.append(request)
            return httpx.Response(200, headers={"Location": new_session})
        if request.method == "PUT":
            return httpx.Response(200)
        return httpx.Response(
            200,
            json={
                "id": "file",
                "name": "report.pdf",
                "mimeType": "application/pdf",
                "parents": ["folder"],
                "appProperties": {"import_id": "imp"},
                "size": str(pdf.size_bytes),
                "sha256Checksum": pdf.sha256,
            },
        )

    drive = GoogleDriveAdapter(
        credentials, chunk_size=CHUNK, transport=httpx.MockTransport(upstream)
    )
    result = asyncio.run(
        drive.upload(
            "file",
            "folder",
            "imp",
            "report.pdf",
            pdf,
            session_url=old_session,
            save_session=saved.append,
        )
    )
    assert result.file_id == "file"
    assert len(posts) == 1
    assert saved[0] is None
    assert saved[1] == new_session
    assert saved[-1] is None
