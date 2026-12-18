"""Run the configured Document Worker HTTP service."""

import os
from pathlib import Path

import uvicorn

from .auth import IntrospectionVerifier
from .config import Settings
from .server import create_app


def main() -> None:
    """Read deployment configuration and start HTTP behind the TLS proxy."""
    settings = Settings.load(Path(os.environ["WORKER_CONFIG"]))
    secret = Path(os.environ["WORKER_INTROSPECTION_SECRET_FILE"]).read_text().strip()
    if not secret:
        raise ValueError("The OAuth introspection secret file is empty")
    verifier = IntrospectionVerifier(
        settings, os.environ["WORKER_INTROSPECTION_CLIENT_ID"], secret
    )
    uvicorn.run(
        create_app(settings, verifier),
        host=settings.host,
        port=settings.port,
        access_log=False,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
