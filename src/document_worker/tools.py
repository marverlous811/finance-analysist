"""Expose document and task operations through authenticated MCP tools."""

import logging
from collections.abc import Callable
from typing import Annotated, Any

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.fastmcp import FastMCP
from pydantic import Field, ValidationError, WithJsonSchema

from .downloader import DownloadError
from .engine import Worker
from .models import DocumentImportRequest, Principal, WorkerError, public_error
from .repository import RepoError

LOGGER = logging.getLogger(__name__)
REQUEST_JSON = DocumentImportRequest.model_json_schema()
REQUEST_JSON["properties"]["metadata"] = REQUEST_JSON.pop("$defs")["DocumentMetadata"]
ImportInput = Annotated[Any, WithJsonSchema(REQUEST_JSON)]
BatchInput = Annotated[
    Any,
    WithJsonSchema(
        {
            "type": "array",
            "items": REQUEST_JSON,
            "minItems": 1,
            "maxItems": 50,
        }
    ),
]


def _principal() -> Principal:
    token = get_access_token()
    if token is None or not token.client_id or not token.subject:
        raise WorkerError("INVALID_REQUEST")
    return Principal(token.client_id, token.subject)


def _invoke(operation: Callable, *args, **kwargs) -> dict[str, Any]:
    try:
        return operation(_principal(), *args, **kwargs)
    except ValidationError:
        return {"error": public_error("INVALID_REQUEST")}
    except (RepoError, WorkerError, DownloadError) as error:
        return {"error": public_error(error.code, getattr(error, "retryable", False))}
    except Exception:  # noqa: BLE001 - tool boundary must sanitize infrastructure errors
        LOGGER.error(
            '{"level":"ERROR","service":"document-worker","event":"tool_error","message":"[tools.py] Internal tool error"}'
        )
        return {"error": public_error("INTERNAL_ERROR")}


def register_tools(mcp: FastMCP, worker: Worker) -> None:
    """Register each tool against the application service."""

    def submit(principal: Principal, requests, *, batch: bool) -> dict[str, Any]:
        if (
            not isinstance(requests, list)
            or not 1 <= len(requests) <= worker.settings.max_batch_size
        ):
            raise WorkerError("INVALID_REQUEST")
        models = [DocumentImportRequest.model_validate(request) for request in requests]
        return {"task_id": worker.submit(principal, models, batch=batch)}

    @mcp.tool(structured_output=True)
    async def list_destinations() -> dict[str, Any]:
        """List destination aliases available to the authenticated client."""
        return _invoke(
            lambda client: {"destinations": list(worker.list_destinations(client))}
        )

    @mcp.tool(structured_output=True)
    async def import_document(request: ImportInput) -> dict[str, Any]:
        """Queue a single PDF import and return its task identifier."""
        return _invoke(submit, [request], batch=False)

    @mcp.tool(structured_output=True)
    async def import_documents(requests: BatchInput) -> dict[str, Any]:
        """Queue a bounded batch of PDF imports and return its task identifier."""
        return _invoke(submit, requests, batch=True)

    @mcp.tool(structured_output=True)
    async def get_task_status(task_id: str) -> dict[str, Any]:
        """Return status and aggregate progress for a task you submitted."""
        return _invoke(worker.task_status, task_id)

    @mcp.tool(structured_output=True)
    async def get_task_result(task_id: str) -> dict[str, Any]:
        """Return per-document results for a task you submitted."""
        return _invoke(worker.task_result, task_id)

    @mcp.tool(structured_output=True)
    async def retry_task(task_id: str) -> dict[str, Any]:
        """Retry eligible failed items for a task you submitted."""
        return _invoke(worker.retry, task_id)

    @mcp.tool(structured_output=True)
    async def cancel_task(task_id: str) -> dict[str, Any]:
        """Request cooperative cancellation for a task you submitted."""
        return _invoke(worker.cancel, task_id)

    @mcp.tool(structured_output=True)
    async def list_documents(
        ticker: str | None = None,
        year: int | None = None,
        period: str | None = None,
        document_type: str | None = None,
        destination: str | None = None,
        limit: Annotated[int, Field(ge=1, le=100)] = 50,
        offset: Annotated[int, Field(ge=0, le=1_000_000)] = 0,
    ) -> dict[str, Any]:
        """List accessible documents with optional metadata filters and pagination."""
        filters = {
            key: value
            for key, value in {
                "ticker": ticker,
                "year": year,
                "period": period,
                "document_type": document_type,
                "destination": destination,
            }.items()
            if value is not None
        }
        return _invoke(worker.documents, filters, limit, offset)

    @mcp.tool(structured_output=True)
    async def get_document_metadata(document_id: str) -> dict[str, Any]:
        """Return metadata for an accessible document."""
        return _invoke(worker.document, document_id)
