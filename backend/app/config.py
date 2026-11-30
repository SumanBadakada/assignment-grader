"""Settings, all from environment variables so nothing secret lives in the repo."""

from __future__ import annotations

import os
from pathlib import Path


def _users(raw: str) -> dict[str, str]:
    """APP_USERS="alice@bu.edu:password1,bob@bu.edu:password2"."""
    out = {}
    for pair in filter(None, (p.strip() for p in raw.split(","))):
        if ":" in pair:
            email, pw = pair.split(":", 1)
            out[email.strip().lower()] = pw
    return out


class Settings:
    def __init__(self) -> None:
        self.data_dir = Path(os.environ.get("DATA_DIR", "./data")).resolve()
        self.database_url = os.environ.get("DATABASE_URL", f"sqlite:///{self.data_dir / 'grader.db'}")
        self.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")
        self.users = _users(os.environ.get("APP_USERS", ""))
        self.admins = {e.strip().lower() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()}
        self.anthropic_api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        self.model = os.environ.get("GRADER_MODEL", "claude-sonnet-5-5")
        self.concurrency = int(os.environ.get("GRADER_CONCURRENCY", "4"))
        self.https_only = os.environ.get("HTTPS_ONLY", "0") == "1"
        self.static_dir = Path(os.environ.get("STATIC_DIR", Path(__file__).parent.parent.parent / "frontend" / "dist"))


settings = Settings()
