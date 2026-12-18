"""Validated runtime configuration."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class Settings(BaseModel):
    """Trust boundaries and operational settings for the worker."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    resource_url: HttpUrl
    issuer: HttpUrl
    introspection_url: HttpUrl
    clients: dict[str, frozenset[str]] = Field(min_length=1)
    allowed_origins: tuple[str, ...] = ()
    required_scope: str = "worker"
    host: str = "0.0.0.0"
    port: int = Field(8000, ge=1, le=65535)

    @property
    def mcp_path(self) -> str:
        return self.resource_url.path or "/mcp"

    @model_validator(mode="after")
    def validate_oauth_endpoints(self):
        """Accept explicit HTTPS endpoints without credentials or URL suffixes."""
        for url in (self.resource_url, self.issuer, self.introspection_url):
            if (
                url.scheme != "https"
                or url.username
                or url.password
                or url.fragment
                or url.query
            ):
                raise ValueError("OAuth endpoints must be clean HTTPS URLs")
        if self.mcp_path in ("/", "/healthz", "/readyz") or self.mcp_path.endswith("/"):
            raise ValueError("Set a dedicated MCP endpoint without a trailing slash")
        return self

    @classmethod
    def load(cls, path: Path):
        """Load the administrator's YAML configuration."""
        return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
