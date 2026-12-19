"""Validate bearer tokens through the configured OAuth introspection endpoint."""

import asyncio
import logging
import time

import httpx
from mcp.server.auth.provider import AccessToken

from .config import Settings

LOGGER = logging.getLogger(__name__)


class IntrospectionUnavailable(RuntimeError):
    """The configured identity provider could not validate a token right now."""


class IntrospectionVerifier:
    """Trust only active, unexpired tokens issued for this resource."""

    def __init__(self, settings: Settings, client_id: str, client_secret: str):
        self.settings = settings
        self.auth = (client_id, client_secret)

    async def verify_token(self, token: str) -> AccessToken | None:
        """Raise on IdP outages; return None only when a token is invalid."""
        try:
            async with (
                asyncio.timeout(5),
                httpx.AsyncClient(
                    trust_env=False, timeout=5, follow_redirects=False
                ) as client,
            ):
                response = await client.post(
                    str(self.settings.introspection_url),
                    data={"token": token},
                    auth=self.auth,
                )
        except (TimeoutError, httpx.HTTPError):
            LOGGER.warning(
                "[IntrospectionVerifier] IdP unavailable (network or timeout)"
            )
            raise IntrospectionUnavailable from None
        if response.status_code >= 500 or response.status_code in (408, 429):
            LOGGER.warning(
                "[IntrospectionVerifier] IdP unavailable (HTTP %d)",
                response.status_code,
            )
            raise IntrospectionUnavailable
        if response.status_code != 200:
            LOGGER.warning(
                "[IntrospectionVerifier] IdP rejected introspection (HTTP %d)",
                response.status_code,
            )
            raise IntrospectionUnavailable
        try:
            body = response.json()
        except ValueError:
            LOGGER.warning("[IntrospectionVerifier] IdP returned invalid response JSON")
            raise IntrospectionUnavailable from None
        if not isinstance(body, dict) or type(body.get("active")) is not bool:
            LOGGER.warning(
                "[IntrospectionVerifier] IdP returned an invalid active flag"
            )
            raise IntrospectionUnavailable
        if not body["active"]:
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
