"""GitHub collectors: fetch recent issues, PRs and releases for watched repos."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from github import Auth, Github, GithubException


@dataclass(frozen=True)
class RawEvent:
    """One activity item worth potentially reporting."""

    kind: str          # "issue" | "pr" | "release"
    repo: str          # owner/name
    key: str           # stable dedup key, e.g. "owner/name#issue:1234"
    title: str
    author: str | None
    created_at: str | None
    url: str
    extra: dict[str, Any]

    def to_row(self) -> str:
        """Compact one-line rendering fed to the LLM filter."""
        return (
            f"[{self.kind}] {self.repo} | {self.title} | by {self.author} "
            f"| at {self.created_at} | {self.url}"
        )


def _client(token: str | None) -> Github:
    if token:
        return Github(auth=Auth.Token(token))
    return Github()


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _take(paginated, limit: int) -> list:
    """Slice a PyGithub PaginatedList safely (empty repos yield no pages)."""
    out = []
    for i, item in enumerate(paginated):
        if i >= limit:
            break
        out.append(item)
    return out


def collect_repo_events(full_name: str, token: str | None, limit_per_kind: int = 5) -> list[RawEvent]:
    """Latest issues, PRs and releases for one repo (newest first per kind)."""
    gh = _client(token)
    try:
        repo = gh.get_repo(full_name)
    except GithubException as exc:
        raise RuntimeError(f"cannot access {full_name}: {exc.status}") from exc

    events: list[RawEvent] = []

    for issue in _take(repo.get_issues(state="all", sort="created", direction="desc"), limit_per_kind):
        if issue.pull_request is not None:
            continue  # GitHub API returns PRs inside issues; skip them here
        events.append(
            RawEvent(
                kind="issue",
                repo=full_name,
                key=f"{full_name}#issue:{issue.number}",
                title=issue.title,
                author=issue.user.login if issue.user else None,
                created_at=_iso(issue.created_at),
                url=issue.html_url,
                extra={"state": issue.state, "labels": [l.name for l in issue.labels], "comments": issue.comments},
            )
        )

    for pr in _take(repo.get_pulls(state="all", sort="created", direction="desc"), limit_per_kind):
        events.append(
            RawEvent(
                kind="pr",
                repo=full_name,
                key=f"{full_name}#pr:{pr.number}",
                title=pr.title,
                author=pr.user.login if pr.user else None,
                created_at=_iso(pr.created_at),
                url=pr.html_url,
                extra={"state": pr.state, "draft": pr.draft},
            )
        )

    for rel in _take(repo.get_releases(), limit_per_kind):
        events.append(
            RawEvent(
                kind="release",
                repo=full_name,
                key=f"{full_name}#release:{rel.tag_name}",
                title=rel.title or rel.tag_name,
                author=rel.author.login if rel.author else None,
                created_at=_iso(rel.created_at),
                url=rel.html_url,
                extra={"tag": rel.tag_name, "prerelease": rel.prerelease},
            )
        )

    return events
