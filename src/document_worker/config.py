"""Validated runtime configuration."""

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

DriveScope = Literal["drive.file", "drive"]


class DownloaderSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    allowed_hosts: tuple[str, ...] = ()
    max_file_size_mb: int = Field(100, ge=1, le=100)
    connect_timeout_seconds: float = Field(10, gt=0, le=60)
    read_timeout_seconds: float = Field(60, gt=0, le=300)
    total_timeout_seconds: float = Field(120, gt=0, le=600)
    max_redirects: int = Field(3, ge=0, le=10)

    @property
    def max_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024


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
    destinations: dict[str, str] = Field(default_factory=dict)
    database_path: Path = Path("/data/worker.db")
    temporary_directory: Path = Path("/data/tmp")
    temporary_retention_hours: int = Field(24, ge=1, le=168)
    token_path: Path = Path("/run/secrets/google_token")
    drive_scope: DriveScope = "drive.file"
    concurrency: int = Field(4, ge=1, le=4)
    max_batch_size: int = Field(50, ge=1, le=50)
    max_attempts: int = Field(3, ge=1, le=10)
    shutdown_timeout_seconds: int = Field(30, ge=1, le=120)
    downloader: DownloaderSettings = Field(default_factory=DownloaderSettings)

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
        if len(set(self.destinations.values())) != len(self.destinations):
            raise ValueError("Each destination must have its own Drive folder")
        for alias, folder_id in self.destinations.items():
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", alias) or not re.fullmatch(
                r"[A-Za-z0-9_-]{1,200}", folder_id
            ):
                raise ValueError("Invalid destination alias or Drive folder ID")
        if any(
            aliases.difference(self.destinations) for aliases in self.clients.values()
        ):
            raise ValueError("Client permissions contain an unknown destination")
        return self

    @classmethod
    def load(cls, path: Path):
        """Load the administrator's YAML configuration."""
        return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
