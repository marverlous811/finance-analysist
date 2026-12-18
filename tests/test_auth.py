"""Reject tokens with invalid OAuth introspection claims."""

import asyncio
import time

import httpx
import pytest

from document_worker.auth import IntrospectionVerifier
from document_worker.config import Settings

URL = "https://worker.example/mcp"


@pytest.mark.parametrize(
    ("claims", "valid"),
    [
        ({}, True),
        ({"aud": [URL, "https://other.example"]}, True),
        ({"aud": "https://other.example"}, False),
        ({"iss": []}, False),
        ({"active": False}, False),
        ({"client_id": "unknown"}, False),
        ({"exp": 0}, False),
        ({"sub": ""}, False),
    ],
)
def test_introspection_claims(monkeypatch, claims, valid):
    settings = Settings(
        resource_url=URL,
        issuer="https://auth.example",
        introspection_url="https://auth.example/check",
        clients={"authorized": set()},
    )

    def introspection(request):
        assert request.method == "POST"
        assert request.url == httpx.URL("https://auth.example/check")
        assert request.content == b"token=opaque"
        return httpx.Response(
            200,
            json={
                "active": True,
                "aud": URL,
                "client_id": "authorized",
                "sub": "user",
                "exp": int(time.time()) + 60,
                "scope": "worker",
                **claims,
            },
        )

    real_client = httpx.AsyncClient

    def client(**kwargs):
        assert kwargs["trust_env"] is False
        return real_client(transport=httpx.MockTransport(introspection), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client)
    verifier = IntrospectionVerifier(settings, "resource-server", "test-secret")
    assert bool(asyncio.run(verifier.verify_token("opaque"))) is valid


def test_idp_unavailable_returns_sanitized_503(monkeypatch, caplog):
    from document_worker.auth import IntrospectionUnavailable
    from document_worker.server import create_app

    settings = Settings(
        resource_url=URL,
        issuer="https://auth.example",
        introspection_url="https://auth.example/check",
        clients={"authorized": set()},
    )

    class Unavailable:
        async def verify_token(self, _token):
            raise IntrospectionUnavailable("secret-bearing upstream detail")

    async def check():
        transport = httpx.ASGITransport(app=create_app(settings, Unavailable()))
        async with httpx.AsyncClient(
            transport=transport, base_url="https://worker.example"
        ) as client:
            response = await client.get(
                "/mcp", headers={"Authorization": "Bearer opaque"}
            )
            assert response.status_code == 503
            assert response.json() == {"error": "authentication_service_unavailable"}
            assert response.headers["retry-after"] == "5"

    asyncio.run(check())


def test_inactive_token_remains_unauthorized(monkeypatch):
    from document_worker.server import create_app

    settings = Settings(
        resource_url=URL,
        issuer="https://auth.example",
        introspection_url="https://auth.example/check",
        clients={"authorized": set()},
    )

    class Inactive:
        async def verify_token(self, _token):
            return None

    async def check():
        transport = httpx.ASGITransport(app=create_app(settings, Inactive()))
        async with httpx.AsyncClient(
            transport=transport, base_url="https://worker.example"
        ) as client:
            response = await client.get(
                "/mcp", headers={"Authorization": "Bearer opaque"}
            )
            assert response.status_code == 401

    asyncio.run(check())
