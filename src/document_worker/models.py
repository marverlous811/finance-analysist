"""Public requests and sanitized error responses."""

import re
import unicodedata
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DocumentMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str | None = Field(None, max_length=30)
    year: int | None = Field(None, ge=1900, le=3000)
    period: str | None = Field(None, max_length=30)
    document_type: str | None = Field(None, max_length=80)


class DocumentImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_url: str = Field(min_length=1, max_length=8192)
    filename: str = Field(min_length=1, max_length=255)
    destination: str = Field(min_length=1, max_length=100)
    metadata: DocumentMetadata = Field(default_factory=DocumentMetadata)
    idempotency_key: str | None = Field(None, min_length=1, max_length=200)

    @field_validator("filename")
    @classmethod
    def preserve_safe_pdf_name(cls, name: str) -> str:
        """Reject path components and trim ambiguous filename characters."""
        name = unicodedata.normalize("NFC", name).strip()
        if re.search(r"[/\\\x00-\x1f\x7f]", name) or name.startswith("."):
            raise ValueError("Filename must be a safe PDF basename")
        name = re.sub(r'[:*?"<>|]', "_", name)
        if len(name) <= 4 or not name.lower().endswith(".pdf"):
            raise ValueError("Filename must end in .pdf")
        return name


@dataclass(frozen=True, slots=True)
class Principal:
    """OAuth client and subject that own a task."""

    client_id: str
    subject: str

    @property
    def owner(self) -> str:
        return f"{len(self.client_id)}:{self.client_id}{self.subject}"


ERROR_MESSAGES = {
    "INVALID_REQUEST": "The request is invalid.",
    "INVALID_SOURCE_URL": "The document URL is invalid.",
    "SOURCE_NOT_ALLOWED": "The source is outside the approved domain list.",
    "DESTINATION_NOT_ALLOWED": "The destination is unavailable to this client.",
    "DOWNLOAD_TIMEOUT": "Document download exceeded the configured timeout.",
    "DOWNLOAD_FAILED": "The document source did not return a usable response.",
    "FILE_TOO_LARGE": "The document exceeds the configured size limit.",
    "INVALID_PDF": "The document is not a usable PDF.",
    "PDF_RESOURCE_LIMIT": "PDF validation exceeded the available resources.",
    "SOURCE_CHANGED": "The source no longer matches the PDF recorded before upload.",
    "ENCRYPTED_PDF": "Encrypted PDF documents are unsupported.",
    "DUPLICATE_DOCUMENT": "This document already exists in the destination.",
    "IDEMPOTENCY_CONFLICT": "The idempotency key was used for another request.",
    "DRIVE_AUTH_FAILED": "Drive authentication failed.",
    "DRIVE_PERMISSION_DENIED": "Drive denied access to the configured folder.",
    "DRIVE_RATE_LIMITED": "Drive temporarily rate-limited the request.",
    "DRIVE_UPLOAD_FAILED": "The Drive upload could not be completed.",
    "UPLOAD_VERIFICATION_FAILED": "The uploaded file could not be verified.",
    "TASK_NOT_FOUND": "The task could not be found.",
    "DOCUMENT_NOT_FOUND": "The document could not be found.",
    "TASK_CANCELLED": "The task was cancelled.",
    "TASK_INTERRUPTED": "The worker stopped before the attempt finished.",
    "LOCAL_STORAGE_UNAVAILABLE": "Local document storage is temporarily unavailable.",
    "TASK_NOT_RETRYABLE": "The task has no eligible items to retry.",
    "INTERNAL_ERROR": "An internal error interrupted processing.",
}


class WorkerError(ValueError):
    """An application error safe to translate into the public error contract."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def public_error(code: str, retryable: bool = False) -> dict:
    """Construct a machine-readable error without upstream details."""
    if code not in ERROR_MESSAGES:
        code = "INTERNAL_ERROR"
    return {"code": code, "message": ERROR_MESSAGES[code], "retryable": retryable}
