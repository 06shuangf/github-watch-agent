"""One monitoring cycle: collect -> dedup -> LLM filter/summarize -> notify.

First run on a repo is a "baseline" run: everything is new, so events are
marked seen WITHOUT being reported (otherwise the first digest is a flood).
"""

from __future__ import annotations

from datetime import datetime

from .collectors import RawEvent, collect_repo_events
from .config import Settings
from .notifiers import make_notifier
from .state import SeenStore
from .summarizer import filter_and_summarize


def run_once(settings: Settings, repos: list[str] | None = None, store: SeenStore | None = None) -> dict:
    """Execute one full cycle. Returns {"new_events", "reported", "digest", "baseline_repos"}."""
    watch = repos or list(settings.repos)
    if not watch:
        raise RuntimeError("no repos to watch: set WATCH_REPOS=owner/name,other/repo in .env")

    store = store or SeenStore()
    all_events: list[RawEvent] = []
    baseline_repos: list[str] = []
    fresh_events: list[RawEvent] = []

    for repo in watch:
        events = collect_repo_events(repo, settings.github_token)
        all_events.extend(events)
        new_keys = store.filter_new([e.key for e in events])
        if len(new_keys) == len(events) and events:
            # nothing from this repo was ever seen: baseline run, don't report
            baseline_repos.append(repo)
            fresh_events.extend([])  # report nothing
        else:
            fresh_events.extend(e for e in events if e.key in set(new_keys))

    # mark everything seen regardless of reporting
    store.mark_seen([e.key for e in all_events])

    result = filter_and_summarize(settings, fresh_events)

    title = f"GitHub Watch · {datetime.now():%Y-%m-%d %H:%M}"
    if baseline_repos:
        note = f"（首轮基线，已记录 {', '.join(baseline_repos)} 的现状，下轮起只报新事件）"
        result["digest"] = (result["digest"] + "\n" + note).strip()

    notifier = make_notifier(settings.notifier, settings.webhook_url)
    if result["reported"] or not fresh_events:
        notifier.deliver(title, result["digest"])

    return {
        "new_events": len(fresh_events),
        "reported": [e.key for e in result["reported"]],
        "digest": result["digest"],
        "baseline_repos": baseline_repos,
    }
