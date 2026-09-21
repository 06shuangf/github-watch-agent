"""Application configuration loaded from .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_GLM_BASE_URL = "https://open.bigmodel.cn/api/paas/v4"
DEFAULT_GLM_MODEL = "glm-4.6"


@dataclass(frozen=True)
class Settings:
    glm_api_key: str
    glm_base_url: str
    glm_model: str
    github_token: str | None
    check_interval_minutes: int
    notifier: str            # "console" | "file" | "webhook"
    webhook_url: str | None
    repos: tuple[str, ...]   # watched repos, "owner/name"


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or PROJECT_ROOT / ".env", override=False)

    api_key = (os.getenv("GLM_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError(
            "GLM_API_KEY is not set. Copy .env.example to .env and fill in "
            "your key from https://open.bigmodel.cn/."
        )

    try:
        interval = int(os.getenv("CHECK_INTERVAL_MINUTES") or 60)
    except ValueError:
        interval = 60

    repos_raw = (os.getenv("WATCH_REPOS") or "").strip()
    repos = tuple(r.strip() for r in repos_raw.split(",") if r.strip())

    return Settings(
        glm_api_key=api_key,
        glm_base_url=(os.getenv("GLM_BASE_URL") or DEFAULT_GLM_BASE_URL).strip(),
        glm_model=(os.getenv("GLM_MODEL") or DEFAULT_GLM_MODEL).strip(),
        github_token=(os.getenv("GITHUB_TOKEN") or "").strip() or None,
        check_interval_minutes=max(1, interval),
        notifier=(os.getenv("NOTIFIER") or "console").strip().lower(),
        webhook_url=(os.getenv("WEBHOOK_URL") or "").strip() or None,
        repos=repos,
    )
