"""Verify durable task execution with a controlled downloader and Drive adapter."""

import asyncio
import hashlib
from pathlib import Path

import pytest

from document_worker.config import Settings
from document_worker.downloader import DownloadedPDF, DownloadError
from document_worker.drive import DriveError, DriveFile
from document_worker.engine import Worker
from document_worker.models import (
    DocumentImportRequest,
    Principal,
    WorkerError,
    public_error,
)
from document_worker.repository import RepoError, Repository

PRINCIPAL = Principal("client", "owner")


class FakeDrive:
    """Remember writes across worker instances, including ambiguous responses."""

    def __init__(self):
        self.calls = 0
        self.reservations = 0
        self.files = {}
        self.interrupt = False

    async def validate_folder(self, _folder_id):
        return None

    async def reserve_id(self):
        self.reservations += 1
        return f"file-{self.reservations}"

    async def get_verified(self, file_id, folder_id, import_id, pdf):
        if file_id not in self.files:
            return None
        assert self.files[file_id] == (folder_id, import_id, pdf.sha256)
        return DriveFile(file_id, f"https://drive.example/{file_id}")

    async def find_verified(self, folder_id, import_id, pdf):
        for file_id, stored in self.files.items():
            if stored == (folder_id, import_id, pdf.sha256):
                return await self.get_verified(file_id, folder_id, import_id, pdf)
        return None

    async def upload(self, file_id, folder_id, import_id, _filename, pdf):
        assert file_id not in self.files
        self.calls += 1
        self.files[file_id] = (folder_id, import_id, pdf.sha256)
        if self.interrupt:
            self.interrupt = False
            raise DriveError("DRIVE_UPLOAD_FAILED", retryable=True, retry_after="30")
        return await self.get_verified(file_id, folder_id, import_id, pdf)


def settings(tmp_path: Path) -> Settings:
    return Settings(
        resource_url="https://worker.example/mcp",
        issuer="https://auth.example",
        introspection_url="https://auth.example/token",
        clients={"client": {"reports", "backup"}},
        destinations={"reports": "folder-one", "backup": "folder-two"},
        database_path=tmp_path / "worker.db",
        temporary_directory=tmp_path / "tmp",
        downloader={"allowed_hosts": ("reports.example",)},
    )


def request(name, *, key=None, alias="reports"):
    return DocumentImportRequest(
        source_url=f"https://reports.example/{name}?access=private",
        filename=f"{name}.pdf",
        destination=alias,
        idempotency_key=key,
        metadata={"ticker": "VND", "year": 2025},
    )


async def wait_status(worker, task, desired):
    async with asyncio.timeout(5):
        while (status := worker.task_status(PRINCIPAL, task)["status"]) != desired:
            assert status not in {
                "FAILED",
                "CANCELLED",
                "SUCCEEDED",
                "PARTIALLY_SUCCEEDED",
            }, status
            await asyncio.sleep(0.025)


def test_resume_ambiguous_upload_without_redownloading(tmp_path):
    async def run():
        config = settings(tmp_path)
        drive = FakeDrive()
        drive.interrupt = True
        downloads = 0

        async def download(_url, _hosts, *, temp_dir, **_kwargs):
            nonlocal downloads
            downloads += 1
            path = temp_dir / "current.pdf"
            content = b"test PDF"
            path.write_bytes(content)
            return DownloadedPDF(
                path, len(content), hashlib.sha256(content).hexdigest(), 1
            )

        repo = Repository(config.database_path)
        worker = Worker(config, repo, drive, download)
        task = worker.submit(PRINCIPAL, [request("original", key="once")], batch=False)
        assert (
            worker.submit(PRINCIPAL, [request("original", key="once")], batch=False)
            == task
        )
        with pytest.raises(RepoError, match="IDEMPOTENCY_CONFLICT"):
            worker.submit(PRINCIPAL, [request("changed", key="once")], batch=False)
        with pytest.raises(RepoError, match="TASK_NOT_FOUND"):
            worker.task_status(Principal("client", "someone-else"), task)

        # Simulate a process exiting after having claimed work.
        assert repo.claim() == task
        assert repo.claim_item(task)["attempt_count"] == 1
        await worker.start()
        try:
            await wait_status(worker, task, "RETRY_WAIT")
        finally:
            await worker.stop()

        async def unavailable(*_args, **_kwargs):
            pytest.fail("The checkpoint should reconcile the upload without a download")

        restored = Worker(config, Repository(config.database_path), drive, unavailable)
        await restored.start()
        try:
            restored.retry(PRINCIPAL, task)
            await wait_status(restored, task, "SUCCEEDED")
            assert downloads == drive.reservations == drive.calls == 1
            result = restored.task_result(PRINCIPAL, task)["items"][0]["result"]
            doc = restored.document(PRINCIPAL, result["document_id"])
            assert doc["source_url"] == "https://reports.example/original"
            assert doc["drive_file_id"] == "file-1"
            assert (
                restored.documents(PRINCIPAL, {"destination": "backup"}, 10, 0)[
                    "documents"
                ]
                == []
            )
            assert (
                len(
                    restored.documents(
                        PRINCIPAL, {"year": 2025, "ticker": "VND"}, 10, 0
                    )["documents"]
                )
                == 1
            )
        finally:
            await restored.stop()

    asyncio.run(run())


def test_partial_batch_and_scoped_dedupe(tmp_path):
    async def run():
        config = settings(tmp_path)
        drive = FakeDrive()
        seen = {}
        accept = False

        async def download(url, _hosts, *, temp_dir, **_kwargs):
            seen[url] = seen.get(url, 0) + 1
            if "/later" in url and not accept:
                raise DownloadError("DOWNLOAD_FAILED", retryable=True)
            content = b"same data" if "/later" not in url else b"second document"
            path = temp_dir / f"test-{len(seen)}.pdf"
            path.write_bytes(content)
            return DownloadedPDF(
                path, len(content), hashlib.sha256(content).hexdigest(), 1
            )

        config = config.model_copy(update={"max_attempts": 1, "concurrency": 1})
        worker = Worker(config, Repository(config.database_path), drive, download)
        await worker.start()
        try:
            with pytest.raises(WorkerError, match="DESTINATION_NOT_ALLOWED"):
                worker.submit(
                    PRINCIPAL, [request("first", alias="arbitrary")], batch=False
                )
            task = worker.submit(
                PRINCIPAL, [request("first"), request("later")], batch=True
            )
            await wait_status(worker, task, "PARTIALLY_SUCCEEDED")
            failed = worker.task_result(PRINCIPAL, task)["items"][1]
            assert failed["error"] == public_error("DOWNLOAD_FAILED", True)
            accept = True
            worker.retry(PRINCIPAL, task)
            await wait_status(worker, task, "SUCCEEDED")
            assert next(iter(seen.values())) == 1
            duplicate = worker.submit(PRINCIPAL, [request("duplicate")], batch=False)
            await wait_status(worker, duplicate, "SUCCEEDED")
            assert worker.task_result(PRINCIPAL, duplicate)["items"][0]["result"][
                "duplicate"
            ]
            independent = worker.submit(
                PRINCIPAL, [request("copy", alias="backup")], batch=False
            )
            await wait_status(worker, independent, "SUCCEEDED")
            assert drive.calls == 3
        finally:
            await worker.stop()

    asyncio.run(run())


def test_cancel_queued_task(tmp_path):
    config = settings(tmp_path)
    repo = Repository(config.database_path)
    worker = Worker(config, repo, FakeDrive())
    task = worker.submit(PRINCIPAL, [request("cancelled")], batch=False)
    assert worker.cancel(PRINCIPAL, task)["status"] == "CANCELLED"
    assert (
        worker.task_result(PRINCIPAL, task)["items"][0]["error"]["code"]
        == "TASK_CANCELLED"
    )
    assert repo.claim() is None
