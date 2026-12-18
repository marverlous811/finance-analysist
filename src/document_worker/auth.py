"""Validate bearer tokens through the configured OAuth introspection endpoint."""

import asyncio
import time

import httpx
from mcp.server.auth.provider import AccessToken

from .config import Settings


class IntrospectionVerifier:
    """Trust only active, unexpired tokens issued for this resource."""

    def __init__(self, settings: Settings, client_id: str, client_secret: str):
        self.settings = settings
        self.auth = (client_id, client_secret)

    async def verify_token(self, token: str) -> AccessToken | None:
        """Check RFC 7662 claims before allowing the SDK to dispatch a request."""
        try:
            async with asyncio.timeout(5), httpx.AsyncClient(trust_env=False) as client:
                response = await client.post(
                    str(self.settings.introspection_url),
                    data={"token": token},
                    auth=self.auth,
                )
                response.raise_for_status()
                body = response.json()
        except (TimeoutError, httpx.HTTPError, ValueError):
            return None
        if not isinstance(body, dict) or body.get("active") is not True:
            return None

        resource = str(self.settings.resource_url)
        audience = body.get("aud")
        client_id = body.get("client_id")
        subject = body.get("sub")
        expiry = body.get("exp")
        scopes = body.get("scope")
        issuer = body.get("iss", str(self.settings.issuer))
        if (
            not (
                audience == resource
                or isinstance(audience, list)
                and resource in audience
            )
            or type(expiry) is not int
            or expiry <= time.time()
            or not isinstance(client_id, str)
            or client_id not in self.settings.clients
            or not isinstance(subject, str)
            or not subject
            or not isinstance(scopes, str)
            or not isinstance(issuer, str)
            or issuer.rstrip("/") != str(self.settings.issuer).rstrip("/")
        ):
            return None
        return AccessToken(
            token=token,
            client_id=client_id,
            scopes=scopes.split(),
            expires_at=expiry,
            resource=resource,
            subject=subject,
        )
