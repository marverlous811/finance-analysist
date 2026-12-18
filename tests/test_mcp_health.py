"""Exercise OAuth discovery and health over the SDK's public HTTP endpoint."""

import asyncio
import time

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.server.auth.provider import AccessToken

from document_worker.config import Settings
from document_worker.server import create_app

URL = "https://worker.example/mcp"


class FakeVerifier:
    """Simulate an OAuth provider's successful verification."""

    async def verify_token(self, token):
        if token == "valid":
            return AccessToken(
                token=token,
                client_id="test",
                subject="user",
                scopes=["worker"],
                expires_at=int(time.time()) + 60,
                resource=URL,
            )
        return None


def test_mcp_health():
    asyncio.run(check_mcp_health())


async def check_mcp_health():
    settings = Settings(
        resource_url=URL,
        issuer="https://login.example",
        introspection_url="https://login.example/introspect",
        clients={"test": set()},
    )
    app = create_app(settings, FakeVerifier())
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=transport, headers={"Authorization": "Bearer valid"}
        ) as client,
    ):
        unauthenticated = await client.get(URL, headers={"Authorization": ""})
        assert unauthenticated.status_code == 401
        assert "resource_metadata=" in unauthenticated.headers["WWW-Authenticate"]
        metadata = await client.get(
            "https://worker.example/.well-known/oauth-protected-resource/mcp"
        )
        assert metadata.json()["resource"] == URL
        invalid_origin = await client.get(
            URL, headers={"Origin": "https://other.example"}
        )
        assert invalid_origin.status_code == 403

        async with (
            streamable_http_client(URL, http_client=client) as streams,
            ClientSession(*streams[:2]) as session,
        ):
            await session.initialize()
            assert [tool.name for tool in (await session.list_tools()).tools] == [
                "worker_health",
            ]
            result = await session.call_tool("worker_health")
            assert result.structuredContent["ready"] is True
