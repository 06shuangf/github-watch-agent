"""Offline unit tests: state store, summarizer parsing, notifiers, pipeline wiring."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from watcher.collectors import RawEvent  # noqa: E402
from watcher.config import Settings  # noqa: E402
from watcher.notifiers import ConsoleNotifier, FileNotifier, make_notifier  # noqa: E402
from watcher.state import SeenStore  # noqa: E402
from watcher.summarizer import _parse_json  # noqa: E402


def make_event(key: str, title: str = "t") -> RawEvent:
    return RawEvent(
        kind="issue",
        repo="o/r",
        key=key,
        title=title,
        author="alice",
        created_at="2026-09-21T00:00:00+00:00",
        url=f"https://github.com/o/r/issues/{key[-1]}",
        extra={},
    )


# ---------- state store ----------

def test_seen_store_filter_and_mark(tmp_path):
    store = SeenStore(tmp_path / "seen.json")
    fresh = store.filter_new(["a", "b"])
    assert fresh == ["a", "b"]
    store.mark_seen(["a"])
    assert store.filter_new(["a", "b"]) == ["b"]

    # persistence
    store2 = SeenStore(tmp_path / "seen.json")
    assert store2.filter_new(["a"]) == []
    assert store2.filter_new(["b"]) == ["b"]


def test_seen_store_bounded(tmp_path):
    store = SeenStore(tmp_path / "seen.json")
    store.seen = {f"k{i}": f"2026-01-01T00:00:{i % 60:02d}" for i in range(4999)}
    store.mark_seen(["newkey"])
    assert len(store.seen) <= 5000
    assert "newkey" in store.seen


# ---------- summarizer parsing ----------

def test_parse_json_plain():
    d = _parse_json('{"verdicts": [], "digest": "ok"}')
    assert d["digest"] == "ok"


def test_parse_json_fenced():
    d = _parse_json('```json\n{"digest": "x"}\n```')
    assert d["digest"] == "x"


def test_parse_json_with_prose():
    d = _parse_json('好的：{"digest": "y"} 完毕')
    assert d["digest"] == "y"


# ---------- notifiers ----------

def test_file_notifier_writes_digest(tmp_path):
    n = FileNotifier(tmp_path / "digests")
    n.deliver("标题", "正文内容")
    files = list((tmp_path / "digests").glob("digest_*.md"))
    assert len(files) == 1
    content = files[0].read_text(encoding="utf-8")
    assert "标题" in content and "正文内容" in content


def test_make_notifier_unknown_raises():
    with pytest.raises(ValueError, match="unknown notifier"):
        make_notifier("sms")


def test_webhook_requires_url():
    with pytest.raises(ValueError, match="WEBHOOK_URL"):
        make_notifier("webhook", None)


# ---------- pipeline dedup logic (fake collector, no network) ----------

def test_baseline_then_new_event(tmp_path, monkeypatch):
    import watcher.pipeline as pipeline

    events = [make_event("o/r#issue:1", "first"), make_event("o/r#issue:2", "second")]
    monkeypatch.setattr(pipeline, "collect_repo_events", lambda repo, token: events)
    monkeypatch.setattr(
        pipeline,
        "filter_and_summarize",
        lambda settings, evts: {"reported": evts, "digest": "d", "verdicts": []},
    )

    settings = Settings(
        glm_api_key="x", glm_base_url="u", glm_model="m", github_token=None,
        check_interval_minutes=60, notifier="console", webhook_url=None, repos=("o/r",),
    )
    store = SeenStore(tmp_path / "seen.json")

    r1 = pipeline.run_once(settings, ["o/r"], store)
    assert r1["new_events"] == 0                    # baseline: nothing counted as new
    assert r1["baseline_repos"] == ["o/r"]
    assert r1["reported"] == []                     # and nothing reported

    events.append(make_event("o/r#issue:3", "third"))
    r2 = pipeline.run_once(settings, ["o/r"], store)
    assert r2["new_events"] == 1
    assert r2["reported"] == ["o/r#issue:3"]
    assert r2["baseline_repos"] == []
