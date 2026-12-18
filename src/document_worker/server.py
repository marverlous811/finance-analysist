"""Authenticated stateless Streamable HTTP MCP service."""

from mcp.server.auth.provider import TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse

from .config import Settings

VERSION = "0.1.0"


def create_app(settings: Settings, verifier: TokenVerifier):
    """Build the resource server using the SDK's discovery and bearer middleware."""
    resource = settings.resource_url
    host = resource.host
    if resource.port and resource.port != 443:
        host = f"{host}:{resource.port}"
    mcp = FastMCP(
        "document-worker",
        stateless_http=True,
        json_response=True,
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
        return {"version": VERSION, "ready": True, "capabilities": ["worker_health"]}

    @mcp.custom_route("/healthz", methods=["GET"])
    @mcp.custom_route("/readyz", methods=["GET"])
    async def health(_request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    return mcp.streamable_http_app()
