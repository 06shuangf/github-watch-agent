"""Seen-event state store: JSON file mapping event key -> first-seen time."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_STATE = Path(__file__).resolve().parents[2] / "data" / "seen.json"
MAX_KEYS = 5000


class SeenStore:
    def __init__(self, path: Path = DEFAULT_STATE):
        self.path = Path(path)
        self.seen: dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        if self.path.exists():
            try:
                self.seen = json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self.seen = {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.seen, ensure_ascii=False, indent=1), encoding="utf-8")

    def filter_new(self, keys: list[str]) -> list[str]:
        """Return subset of keys not seen before (does NOT mark them)."""
        return [k for k in keys if k not in self.seen]

    def mark_seen(self, keys: list[str]) -> None:
        """Record keys as seen; first sighting only (state changes re-report)."""
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for k in keys:
            self.seen[k] = now
        # bound the store: drop oldest entries
        if len(self.seen) > MAX_KEYS:
            ordered = sorted(self.seen.items(), key=lambda kv: kv[1])
            self.seen = dict(ordered[-MAX_KEYS:])
        self._save()

    def stats(self) -> dict:
        return {"seen_events": len(self.seen), "path": str(self.path)}
