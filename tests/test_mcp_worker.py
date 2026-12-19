"""Exercise tools, authorization, persistence and a verified import over MCP."""

import asyncio
import hashlib
import time

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.server.auth.provider import AccessToken
from test_worker import FakeDrive, request, settings

from document_worker.downloader import DownloadedPDF
from document_worker.engine import Worker
from document_worker.repository import Repository
from document_worker.server import create_app


class Verifier:
    async def verify_token(self, token):
        if token not in {"test", "different-subject", "wrong-audience"}:
            return None
        resource = (
            "https://wrong.example/mcp"
            if token == "wrong-audience"
            else "https://worker.example/mcp"
        )
        return AccessToken(
            token=token,
            client_id="client",
            subject=token,
            scopes=["worker"],
            expires_at=int(time.time()) + 60,
            resource=resource,
        )


def test_document_import_over_mcp(tmp_path):
    async def run():
        config = settings(tmp_path)

        async def download(_url, _hosts, *, temp_dir, **_kwargs):
            content = b"valid fixture from controlled downloader"
            path = temp_dir / "input.pdf"
            path.write_bytes(content)
            return DownloadedPDF(
                path, len(content), hashlib.sha256(content).hexdigest(), 1
            )

        worker = Worker(config, Repository(config.database_path), FakeDrive(), download)
        app = create_app(config, Verifier(), worker)
        transport = httpx.ASGITransport(app=app)
        url = str(config.resource_url)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=transport, headers={"Authorization": "Bearer test"}
            ) as client,
            streamable_http_client(url, http_client=client) as streams,
            ClientSession(*streams[:2]) as session,
        ):
            assert (
                await client.get(
                    url, headers={"Authorization": "Bearer wrong-audience"}
                )
            ).status_code == 401
            await session.initialize()
            tools = {tool.name: tool for tool in (await session.list_tools()).tools}
            assert len(tools) == 10
            assert (
                tools["import_document"].inputSchema["properties"]["request"]["type"]
                == "object"
            )
            destinations = await session.call_tool("list_destinations")
            assert destinations.structuredContent == {
                "destinations": ["backup", "reports"]
            }
            invalid = await session.call_tool(
                "import_document", {"request": {"source_url": "secret"}}
            )
            assert invalid.structuredContent["error"]["code"] == "INVALID_REQUEST"
            assert "secret" not in str(invalid.structuredContent)
            submitted = await session.call_tool(
                "import_document",
                {"request": request("annual", key="one").model_dump()},
            )
            task_id = submitted.structuredContent["task_id"]
            async with asyncio.timeout(5):
                while True:
                    status = await session.call_tool(
                        "get_task_status", {"task_id": task_id}
                    )
                    if status.structuredContent["status"] == "SUCCEEDED":
                        break
                    await asyncio.sleep(0.025)
            result = await session.call_tool("get_task_result", {"task_id": task_id})
            document = result.structuredContent["items"][0]["result"]
            assert document["drive_file_id"] == "file-1"
            docs = await session.call_tool(
                "list_documents", {"destination": "reports", "limit": 1}
            )
            assert (
                docs.structuredContent["documents"][0]["id"] == document["document_id"]
            )

            client.headers["Authorization"] = "Bearer different-subject"
            forbidden = await session.call_tool("get_task_result", {"task_id": task_id})
            assert forbidden.structuredContent["error"]["code"] == "TASK_NOT_FOUND"

    asyncio.run(run())
