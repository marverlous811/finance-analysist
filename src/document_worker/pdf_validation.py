"""Parse and hash a PDF in a resource-limited child process."""

import asyncio
import hashlib
import json
import os
import signal
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class PDFValidationResult:
    """Validated PDF facts needed by the import workflow."""

    sha256: str
    page_count: int
    size_bytes: int


class PDFValidationError(ValueError):
    """A PDF could not be validated."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


async def validate_pdf(
    source: Path,
    *,
    max_bytes: int = 100 * 1024 * 1024,
    timeout_seconds: float = 8,
    cpu_seconds: int = 5,
    memory_bytes: int = 384 * 1024 * 1024,
) -> PDFValidationResult:
    """Validate a worker-owned temporary file without blocking the event loop."""
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        str(Path(__file__).resolve()),
        str(source.resolve()),
        str(cpu_seconds),
        str(memory_bytes),
        str(max_bytes),
        cwd="/",
        env={},
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout_seconds)
    except (TimeoutError, asyncio.CancelledError) as error:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await process.wait()
        if isinstance(error, asyncio.CancelledError):
            raise
        raise PDFValidationError("PDF_RESOURCE_LIMIT") from None
    if process.returncode != 0:
        raise PDFValidationError("INVALID_PDF")
    try:
        outcome = json.loads(stdout)
        if "error" in outcome:
            raise PDFValidationError(outcome["error"])
        return PDFValidationResult(**outcome)
    except (json.JSONDecodeError, TypeError) as exc:
        raise PDFValidationError("INVALID_PDF") from exc


def inspect_pdf(source: Path, max_bytes: int) -> dict:
    """Run once in the constrained child after its resource limits are set."""
    import pymupdf

    size = source.stat().st_size
    if size > max_bytes:
        return {"error": "FILE_TOO_LARGE"}
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        prefix = stream.read(5)
        if prefix != b"%PDF-":
            return {"error": "INVALID_PDF"}
        digest.update(prefix)
        remaining = max_bytes - len(prefix)
        while chunk := stream.read(min(remaining + 1, 1024 * 1024)):
            remaining -= len(chunk)
            if remaining < 0:
                return {"error": "FILE_TOO_LARGE"}
            digest.update(chunk)
    with pymupdf.open(source) as document:
        if document.is_encrypted or (document.metadata or {}).get("encryption"):
            return {"error": "ENCRYPTED_PDF"}
        if not document.is_pdf or document.is_repaired or document.page_count < 1:
            return {"error": "INVALID_PDF"}
        return {
            "size_bytes": size,
            "page_count": document.page_count,
            "sha256": digest.hexdigest(),
        }


if __name__ == "__main__":
    path, cpu, memory, max_bytes = sys.argv[1:]
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (int(cpu), int(cpu)))
    if sys.platform.startswith("linux"):
        resource.setrlimit(resource.RLIMIT_AS, (int(memory), int(memory)))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    print(json.dumps(inspect_pdf(Path(path), int(max_bytes))))
