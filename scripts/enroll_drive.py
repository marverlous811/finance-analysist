"""Enroll a Google Desktop OAuth grant through a localhost browser callback."""

import argparse
import json
import os
import re
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow


def main() -> None:
    """Create an exclusive owner-only credentials file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client_config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--scope",
        choices=("drive.file", "drive"),
        default="drive.file",
        help="Google Drive scope to request (default: drive.file)",
    )
    parser.add_argument(
        "--folder-id",
        help="Open Google Picker to grant access to this existing Drive folder",
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output file")
    picker_options = {}
    if args.folder_id is not None:
        if args.scope != "drive.file":
            parser.error("--folder-id requires --scope drive.file")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", args.folder_id):
            parser.error("--folder-id must be a Drive folder ID")
        picker_options = {
            "trigger_onepick": "true",
            "allow_folder_selection": "true",
            "file_ids": args.folder_id,
        }
    scope = f"https://www.googleapis.com/auth/{args.scope}"
    flow = InstalledAppFlow.from_client_secrets_file(
        str(args.client_config),
        scopes=[scope],
        autogenerate_code_verifier=True,
    )
    credentials = flow.run_local_server(
        host="127.0.0.1",
        port=0,
        prompt="consent",
        access_type="offline",
        timeout_seconds=180,
        **picker_options,
    )
    if not credentials.refresh_token:
        raise SystemExit("Google did not return a refresh token")
    if credentials.granted_scopes and set(credentials.granted_scopes) != {scope}:
        raise SystemExit("Google did not grant the requested Drive scope")
    descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        json.dump(
            {
                "client_id": credentials.client_id,
                "client_secret": credentials.client_secret,
                "refresh_token": credentials.refresh_token,
            },
            output,
        )


if __name__ == "__main__":
    main()
