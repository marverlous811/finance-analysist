"""Run the configured Document Worker HTTP service."""

import logging
import os
from pathlib import Path

import uvicorn

from .auth import IntrospectionVerifier
from .config import Settings
from .drive import GoogleDriveAdapter
from .engine import Worker
from .repository import Repository
from .server import create_app


def main() -> None:
    """Read deployment configuration and start HTTP behind the TLS proxy."""
    os.umask(0o077)
    settings = Settings.load(Path(os.environ["WORKER_CONFIG"]))
    secret = Path(os.environ["WORKER_INTROSPECTION_SECRET_FILE"]).read_text().strip()
    if not secret:
        raise ValueError("The OAuth introspection secret file is empty")
    verifier = IntrospectionVerifier(
        settings, os.environ["WORKER_INTROSPECTION_CLIENT_ID"], secret
    )
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logging.getLogger("document_worker.engine").setLevel(logging.INFO)
    worker = Worker(
        settings,
        Repository(settings.database_path),
        GoogleDriveAdapter(settings.token_path, drive_scope=settings.drive_scope),
    )
    uvicorn.run(
        create_app(settings, verifier, worker),
        host=settings.host,
        port=settings.port,
        access_log=False,
        proxy_headers=False,
        timeout_graceful_shutdown=5,
    )


if __name__ == "__main__":
    main()
