"""Persistent queue execution and document import orchestration."""

import asyncio
import errno
import fcntl
import hashlib
import json
import logging
import os
import random
import sqlite3
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit
from uuid import uuid4

from .config import Settings
from .downloader import (
    DownloadedPDF,
    DownloadError,
    download_pdf,
    normalize_allowed_hosts,
    validate_source_url,
)
from .drive import DriveError, DriveFile, DriveFileDisplaced
from .models import DocumentImportRequest, Principal, WorkerError, public_error
from .repository import RepoError, Repository

LOGGER = logging.getLogger(__name__)
TRANSIENT_STORAGE_ERRORS = {
    errno.EAGAIN,
    errno.EBUSY,
    errno.EDQUOT,
    errno.EINTR,
    errno.EIO,
    errno.EMFILE,
    errno.ENFILE,
    errno.ENOSPC,
    errno.ESTALE,
    errno.ETIMEDOUT,
}


class Drive(Protocol):
    async def validate_folder(self, folder_id: str) -> None: ...
    async def reserve_id(self) -> str: ...
    async def get_verified(
        self,
        file_id: str,
        folder_id: str,
        import_id: str,
        pdf: DownloadedPDF,
    ) -> DriveFile | None: ...
    async def find_verified(
        self,
        folder_id: str,
        import_id: str,
        pdf: DownloadedPDF,
    ) -> DriveFile | None: ...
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
    ) -> DriveFile: ...


@dataclass(frozen=True, slots=True)
class ImportOutcome:
    document_id: str
    result: dict


class Worker:
    """Run a bounded pool of tasks while holding exclusive process ownership."""

    def __init__(
        self,
        settings: Settings,
        repository: Repository,
        drive: Drive,
        downloader: Callable[..., Awaitable[DownloadedPDF]] = download_pdf,
    ):
        self.settings = settings
        self.repo = repository
        self.drive = drive
        self.downloader = downloader
        self.allowed_hosts = normalize_allowed_hosts(settings.downloader.allowed_hosts)
        self.upload_locks = tuple(asyncio.Lock() for _ in range(32))
        self.stopping = asyncio.Event()
        self.wake = asyncio.Event()
        self.process_lock = None
        self.workers: list[asyncio.Task] = []
        self.ready = False

    async def start(self) -> None:
        """Recover abandoned claims, then start background work and readiness checks."""
        path = self.settings.database_path.with_suffix(
            self.settings.database_path.suffix + ".lock"
        )
        self.process_lock = path.open("a")
        try:
            fcntl.flock(self.process_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.settings.temporary_directory.mkdir(
                mode=0o700, parents=True, exist_ok=True
            )
            self._remove_expired_downloads()
            self.repo.recover()
        except BaseException:
            self.process_lock.close()
            self.process_lock = None
            raise
        self.stopping.clear()
        self.workers = [
            asyncio.create_task(self._consume())
            for _ in range(self.settings.concurrency)
        ]
        self.workers.append(asyncio.create_task(self._check_dependencies()))

    async def stop(self) -> None:
        """Finish current work up to the grace period and leave claims recoverable."""
        self.ready = False
        self.stopping.set()
        self.wake.set()
        _, pending = await asyncio.wait(
            self.workers, timeout=self.settings.shutdown_timeout_seconds
        )
        for task in pending:
            task.cancel()
        await asyncio.gather(*self.workers, return_exceptions=True)
        if self.process_lock is not None:
            self.process_lock.close()
            self.process_lock = None

    def list_destinations(self, principal: Principal) -> dict[str, str]:
        return {
            alias: self.settings.destinations[alias]
            for alias in sorted(self.settings.clients.get(principal.client_id, ()))
        }

    def submit(
        self,
        principal: Principal,
        requests: list[DocumentImportRequest],
        *,
        batch: bool,
    ) -> str:
        if not 1 <= len(requests) <= self.settings.max_batch_size:
            raise WorkerError("INVALID_REQUEST")
        destinations = self.list_destinations(principal)
        payload = []
        for request in requests:
            folder_id = destinations.get(request.destination)
            if not folder_id:
                raise WorkerError("DESTINATION_NOT_ALLOWED")
            validate_source_url(request.source_url, self.allowed_hosts)
            payload.append(
                {
                    **request.model_dump(exclude_none=True),
                    "_folder_id": folder_id,
                    "_client_id": principal.client_id,
                }
            )
        task_id = self.repo.enqueue(
            principal.owner, payload, self.settings.max_attempts, batch=batch
        )
        self.wake.set()
        return task_id

    def task_status(self, principal: Principal, task_id: str) -> dict:
        return _status(self.repo.status(principal.owner, task_id))

    def task_result(self, principal: Principal, task_id: str) -> dict:
        outcome = self.repo.result(principal.owner, task_id)
        destinations = self.list_destinations(principal)
        for item in outcome["items"]:
            result = item.get("result")
            if (
                result
                and self.repo.document(destinations, result["document_id"]) is None
            ):
                item["result"] = None
                item["error"] = public_error("DESTINATION_NOT_ALLOWED")
            elif item.get("error_code"):
                item["error"] = public_error(
                    item["error_code"], item.get("retryable", False)
                )
        return outcome

    def retry(self, principal: Principal, task_id: str) -> dict:
        outcome = self.repo.retry(principal.owner, task_id)
        self.wake.set()
        return _status(outcome)

    def cancel(self, principal: Principal, task_id: str) -> dict:
        return _status(self.repo.cancel(principal.owner, task_id))

    def documents(
        self, principal: Principal, filters: dict, limit: int, offset: int
    ) -> dict:
        allowed = self.list_destinations(principal)
        if filters.get("destination") and filters["destination"] not in allowed:
            raise WorkerError("DESTINATION_NOT_ALLOWED")
        rows = self.repo.documents(allowed, filters, limit + 1, offset)
        return {
            "documents": [_public_document(row) for row in rows[:limit]],
            "next_offset": offset + limit if len(rows) > limit else None,
        }

    def document(self, principal: Principal, document_id: str) -> dict:
        row = self.repo.document(self.list_destinations(principal), document_id)
        if row is None:
            raise WorkerError("DOCUMENT_NOT_FOUND")
        return _public_document(row)

    def _remove_expired_downloads(self) -> None:
        cutoff = time.time() - self.settings.temporary_retention_hours * 3600
        for path in self.settings.temporary_directory.glob("worker-*.pdf"):
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)

    async def _check_dependencies(self) -> None:
        last_log = 0.0
        while not self.stopping.is_set():
            if time.monotonic() - last_log > 600:
                try:
                    self._remove_expired_downloads()
                    _log("queue_depth", **self.repo.queue_depth())
                except (OSError, sqlite3.Error):
                    _log("queue_error", error_code="INTERNAL_ERROR")
                last_log = time.monotonic()
            try:
                async with asyncio.timeout(35), asyncio.TaskGroup() as tasks:
                    for folder in self.settings.destinations.values():
                        tasks.create_task(self.drive.validate_folder(folder))
                self.ready = bool(self.allowed_hosts and self.settings.destinations)
            except (ExceptionGroup, TimeoutError):
                self.ready = False
            try:
                await asyncio.wait_for(self.stopping.wait(), 30)
            except TimeoutError:
                continue

    async def _consume(self) -> None:
        abandoned = None
        while not self.stopping.is_set():
            task_id = None
            try:
                if abandoned is not None:
                    self.repo.recover(abandoned)
                    abandoned = None
                task_id = self.repo.claim()
                if not task_id:
                    self.wake.clear()
                    try:
                        await asyncio.wait_for(self.wake.wait(), 0.5)
                    except TimeoutError:
                        pass
                    continue
                await self._process_task(task_id)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - upstream exceptions may contain credentials
                abandoned = abandoned or task_id
                self.ready = False
                _log("queue_error", error_code="INTERNAL_ERROR")
                await asyncio.sleep(0.5)

    async def _process_task(self, task_id: str) -> None:
        while not self.stopping.is_set() and (item := self.repo.claim_item(task_id)):
            await self._process_item(task_id, item)
        status = self.repo.finish_task(task_id)
        _log("task_progress", task_id=task_id, status=status)

    async def _process_item(self, task_id: str, item: dict) -> None:
        item_id = item["id"]
        start = time.monotonic()
        try:
            outcome = await self._import(task_id, item)
        except (DownloadError, DriveError, RepoError, WorkerError) as error:
            self._fail_item(
                task_id,
                item,
                error.code,
                getattr(error, "retryable", False),
                getattr(error, "retry_after", None),
            )
        except sqlite3.Error:
            raise
        except OSError as error:
            retryable = error.errno in TRANSIENT_STORAGE_ERRORS
            code = "LOCAL_STORAGE_UNAVAILABLE" if retryable else "INTERNAL_ERROR"
            self._fail_item(task_id, item, code, retryable)
        except Exception:  # noqa: BLE001 - persist a sanitized failure
            self._fail_item(task_id, item, "INTERNAL_ERROR", False)
        else:
            self.repo.finish_item(
                item_id, document_id=outcome.document_id, result=outcome.result
            )
            self._discard_download(item_id)
            _log(
                "item_completed",
                task_id=task_id,
                document_id=outcome.document_id,
                duration_ms=round((time.monotonic() - start) * 1000),
                bytes=outcome.result["size_bytes"],
                duplicate=outcome.result["duplicate"],
            )

    def _fail_item(
        self,
        task_id: str,
        item: dict,
        code: str,
        retryable: bool,
        retry_after: str | None = None,
    ) -> None:
        item_id = item["id"]
        delay = _retry_delay(item["attempt_count"], retry_after) if retryable else None
        status = self.repo.finish_item(
            item_id,
            error_code=code,
            retryable=retryable,
            next_retry_at=time.time() + delay if delay is not None else None,
        )
        if status != "RETRY_WAIT":
            self._discard_download(item_id)
        _log(
            "item_error",
            task_id=task_id,
            item_id=item_id,
            error_code=code,
            status=status,
        )

    def _download_path(self, item_id: str) -> Path:
        return self.settings.temporary_directory / f"worker-{item_id}.pdf"

    def _discard_download(self, item_id: str) -> None:
        try:
            self._download_path(item_id).unlink(missing_ok=True)
        except OSError:
            _log(
                "download_cleanup_failed",
                item_id=item_id,
                error_code="LOCAL_STORAGE_UNAVAILABLE",
            )

    async def _import(self, task_id: str, item: dict) -> ImportOutcome:
        request = item["request"]
        folder = request["_folder_id"]
        alias = request["destination"]
        if (
            alias not in self.settings.clients.get(request["_client_id"], ())
            or self.settings.destinations.get(alias) != folder
        ):
            raise WorkerError("DESTINATION_NOT_ALLOWED")

        checkpoint = item.get("checkpoint")
        if checkpoint:
            previous = DownloadedPDF(path=Path(), **checkpoint)
            async with self._lock(folder, previous.sha256):
                outcome = await self._reconcile(item["id"], request, previous)
                if outcome is not None:
                    return outcome
        self._check_cancel(task_id)
        pdf = await self._download_for_item(task_id, item)
        async with self._lock(folder, pdf.sha256):
            existing = await self._reconcile(item["id"], request, pdf)
            if existing is not None:
                return existing
            self._check_cancel(task_id)
            return await self._upload(task_id, item["id"], request, pdf)

    async def _download_for_item(self, task_id: str, item: dict) -> DownloadedPDF:
        item_id = item["id"]
        checkpoint = item.get("checkpoint")
        cached = self._download_path(item_id)
        if checkpoint:
            try:
                await asyncio.to_thread(_verify_cached_file, cached, checkpoint)
            except FileNotFoundError:
                pass
            else:
                return DownloadedPDF(path=cached, **checkpoint)

        files = self.settings.downloader
        self.repo.stage(item_id, "DOWNLOADING")
        started = time.monotonic()
        pdf = await self.downloader(
            item["request"]["source_url"],
            tuple(self.allowed_hosts),
            max_bytes=files.max_bytes,
            connect_timeout=files.connect_timeout_seconds,
            read_timeout=files.read_timeout_seconds,
            total_timeout=files.total_timeout_seconds,
            max_redirects=files.max_redirects,
            temp_dir=self.settings.temporary_directory,
        )
        try:
            _log(
                "download_completed",
                task_id=task_id,
                bytes_downloaded=pdf.size_bytes,
                duration_ms=round((time.monotonic() - started) * 1000),
            )
            self.repo.checkpoint(
                item_id,
                {
                    "sha256": pdf.sha256,
                    "size_bytes": pdf.size_bytes,
                    "page_count": pdf.page_count,
                },
            )
            pdf.path.replace(cached)
        finally:
            if pdf.path != cached:
                pdf.path.unlink(missing_ok=True)
        return replace(pdf, path=cached)

    def _check_cancel(self, task_id: str) -> None:
        if self.repo.cancelled(task_id):
            raise WorkerError("TASK_CANCELLED")

    def _lock(self, folder: str, checksum: str) -> asyncio.Lock:
        return self.upload_locks[hash((folder, checksum)) % len(self.upload_locks)]

    async def _reconcile(
        self, item_id: str, request: dict, pdf: DownloadedPDF
    ) -> ImportOutcome | None:
        folder = request["_folder_id"]
        document = self.repo.find_document(folder, pdf.sha256)
        reserved = self.repo.get_reservation(folder, pdf.sha256)
        self.repo.stage(item_id, "VERIFYING")
        import_id = _import_id(folder, pdf.sha256)
        file_id = document["drive_file_id"] if document else reserved
        if file_id is None:
            file = await self.drive.find_verified(folder, import_id, pdf)
            return self._register(request, pdf, file) if file is not None else None
        try:
            file = await self.drive.get_verified(file_id, folder, import_id, pdf)
        except DriveFileDisplaced:
            return await self._replace_stale_file(request, pdf, file_id, document)
        if file is None:
            if document is None:
                return None
            return await self._replace_stale_file(request, pdf, file_id, document)
        if document is not None:
            return _outcome(document, duplicate=True)
        return self._register(request, pdf, file)

    async def _replace_stale_file(
        self,
        request: dict,
        pdf: DownloadedPDF,
        file_id: str,
        document: dict | None,
    ) -> ImportOutcome | None:
        folder = request["_folder_id"]
        # Drive may use 404 for lost permissions, so recheck the authorized destination.
        await self.drive.validate_folder(folder)
        visible = await self.drive.find_verified(
            folder, _import_id(folder, pdf.sha256), pdf
        )
        if visible is not None and visible.file_id == file_id:
            if document is not None:
                return _outcome(document, duplicate=True)
            return self._register(request, pdf, visible)
        self.repo.invalidate_file(folder, pdf.sha256, file_id)
        return self._register(request, pdf, visible) if visible is not None else None

    async def _upload(
        self, task_id: str, item_id: str, request: dict, pdf: DownloadedPDF
    ) -> ImportOutcome:
        folder = request["_folder_id"]
        self.repo.stage(item_id, "UPLOADING")
        await self.drive.validate_folder(folder)
        file_id = self.repo.get_reservation(folder, pdf.sha256)
        if file_id is None:
            file_id = await self.drive.reserve_id()
            self.repo.save_reservation(folder, pdf.sha256, file_id)
        self._check_cancel(task_id)
        started = time.monotonic()
        try:
            async with asyncio.timeout(1200):
                file = await self.drive.upload(
                    file_id,
                    folder,
                    _import_id(folder, pdf.sha256),
                    request["filename"],
                    pdf,
                    session_url=self.repo.upload_session(file_id),
                    save_session=lambda url: self.repo.save_upload_session(
                        file_id, url
                    ),
                )
        except TimeoutError:
            raise DriveError("DRIVE_UPLOAD_FAILED", retryable=True) from None
        _log(
            "upload_verified",
            task_id=task_id,
            bytes_uploaded=pdf.size_bytes,
            duration_ms=round((time.monotonic() - started) * 1000),
        )
        return self._register(request, pdf, file)

    def _register(
        self, request: dict, pdf: DownloadedPDF, file: DriveFile
    ) -> ImportOutcome:
        document = {
            "id": str(uuid4()),
            "source_url": urlsplit(request["source_url"])._replace(query="").geturl(),
            "filename": file.filename or request["filename"],
            "mime_type": "application/pdf",
            "size_bytes": pdf.size_bytes,
            "sha256": pdf.sha256,
            "destination": request["destination"],
            "folder_id": request["_folder_id"],
            "drive_file_id": file.file_id,
            "drive_file_url": file.web_view_link,
            "metadata": request["metadata"],
            "page_count": pdf.page_count,
        }
        self.repo.save_document(document)
        return _outcome(document, duplicate=False)


def _verify_cached_file(path: Path, checkpoint: dict) -> None:
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != checkpoint["sha256"]:
        path.unlink(missing_ok=True)
        raise FileNotFoundError(path)
    # Protect an in-use cache entry from expiring while the upload resumes.
    os.utime(path, None)


def _import_id(folder: str, checksum: str) -> str:
    return hashlib.sha256(f"{folder}:{checksum}".encode()).hexdigest()


def _outcome(document: dict, *, duplicate: bool) -> ImportOutcome:
    return ImportOutcome(
        document["id"],
        {
            "document_id": document["id"],
            "drive_file_id": document["drive_file_id"],
            "drive_file_url": document["drive_file_url"],
            "sha256": document["sha256"],
            "size_bytes": document["size_bytes"],
            "page_count": document["page_count"],
            "duplicate": duplicate,
        },
    )


def _status(status: dict) -> dict:
    for key in ("created_at", "started_at", "completed_at", "next_retry_at"):
        if status[key] is not None:
            status[key] = datetime.fromtimestamp(status[key], UTC).isoformat()
    return status


def _public_document(document: dict) -> dict:
    result = {key: value for key, value in document.items() if key != "folder_id"}
    for key in ("created_at", "updated_at"):
        result[key] = datetime.fromtimestamp(result[key], UTC).isoformat()
    return result


def _retry_delay(attempt: int, retry_after: str | None) -> float:
    base = min(300, 2 ** min(attempt, 8))
    wait = base * random.uniform(0.75, 1.25)
    if retry_after:
        try:
            wait = max(wait, int(retry_after))
        except ValueError:
            try:
                date = parsedate_to_datetime(retry_after)
                if date.tzinfo:
                    wait = max(wait, date.timestamp() - time.time())
            except (ValueError, TypeError, OverflowError):
                pass
    return min(wait, 7 * 24 * 3600)


def _log(event: str, **fields) -> None:
    LOGGER.info(
        json.dumps(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "level": "INFO",
                "service": "document-worker",
                "event": event,
                "message": f"[Worker] {event}",
                **fields,
            }
        )
    )
