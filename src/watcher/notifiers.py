"""Notifiers: console, file, and webhook (generic JSON POST)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path


class Notifier(ABC):
    @abstractmethod
    def deliver(self, title: str, body: str) -> None: ...


class ConsoleNotifier(Notifier):
    def deliver(self, title: str, body: str) -> None:
        print(f"\n{'=' * 60}\n{title}\n{'=' * 60}\n{body}\n")


class FileNotifier(Notifier):
    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def deliver(self, title: str, body: str) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = self.directory / f"digest_{stamp}.md"
        path.write_text(f"# {title}\n\n{body}\n", encoding="utf-8")
        print(f"digest written: {path}")


class WebhookNotifier(Notifier):
    """POSTs {"title", "body"} as JSON; works with Slack-compatible endpoints."""

    def __init__(self, url: str):
        self.url = url

    def deliver(self, title: str, body: str) -> None:
        import json
        import urllib.request

        payload = json.dumps({"title": title, "body": body}).encode("utf-8")
        req = urllib.request.Request(
            self.url, data=payload, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status >= 300:
                raise RuntimeError(f"webhook returned {resp.status}")


def make_notifier(kind: str, webhook_url: str | None = None) -> Notifier:
    if kind == "console":
        return ConsoleNotifier()
    if kind == "file":
        return FileNotifier(Path(__file__).resolve().parents[2] / "data" / "digests")
    if kind == "webhook":
        if not webhook_url:
            raise ValueError("NOTIFIER=webhook requires WEBHOOK_URL")
        return WebhookNotifier(webhook_url)
    raise ValueError(f"unknown notifier: {kind}")
