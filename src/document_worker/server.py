"""Authenticated stateless Streamable HTTP MCP service."""

from contextlib import asynccontextmanager

from mcp.server.auth.provider import TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from .auth import IntrospectionUnavailable
from .config import Settings
from .engine import Worker
from .tools import register_tools

VERSION = "0.1.0"


def create_app(
    settings: Settings, verifier: TokenVerifier, worker: Worker | None = None
):
    """Build the resource server using the SDK's discovery and bearer middleware."""
    resource = settings.resource_url
    host = resource.host
    if resource.port and resource.port != 443:
        host = f"{host}:{resource.port}"
    mcp = FastMCP(
        "document-worker",
        stateless_http=True,
        json_response=True,
        max_request_body_size=1024 * 1024,
        streamable_http_path=settings.mcp_path,
        token_verifier=verifier,
        auth=AuthSettings(
            issuer_url=settings.issuer,
            resource_server_url=resource,
            validate_token_resource=True,
            required_scopes=[settings.required_scope],
        ),
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[host],
            allowed_origins=[f"https://{host}", *settings.allowed_origins],
        ),
    )

    @mcp.tool()
    async def worker_health() -> dict[str, object]:
        """Return the service version, readiness and enabled capabilities."""
        capabilities = [tool.name for tool in await mcp.list_tools()]
        return {
            "version": VERSION,
            "ready": worker is None or worker.ready,
            "capabilities": capabilities,
        }

    @mcp.custom_route("/healthz", methods=["GET"])
    async def health(_request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    @mcp.custom_route("/readyz", methods=["GET"])
    async def ready(_request: Request) -> JSONResponse:
        is_ready = worker is None or worker.ready
        return JSONResponse({"ready": is_ready}, status_code=200 if is_ready else 503)

    if worker is not None:
        register_tools(mcp, worker)
    app = mcp.streamable_http_app()

    class IdPUnavailableMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next):
            try:
                return await call_next(request)
            except IntrospectionUnavailable:
                return JSONResponse(
                    {"error": "authentication_service_unavailable"},
                    status_code=503,
                    headers={"Retry-After": "5"},
                )

    app.add_middleware(IdPUnavailableMiddleware)

    if worker is not None:
        sdk_lifespan = app.router.lifespan_context

        @asynccontextmanager
        async def lifespan(application):
            async with sdk_lifespan(application):
                await worker.start()
                try:
                    yield
                finally:
                    await worker.stop()

        app.router.lifespan_context = lifespan
    return app
