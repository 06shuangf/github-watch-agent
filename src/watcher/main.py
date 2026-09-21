"""Scheduler: fixed-interval loop (no cron library needed).

Usage:
    python -m watcher.main run langchain-ai/langgraph [--once]
    python -m watcher.main serve            # loop over WATCH_REPOS every N minutes
    python -m watcher.main status
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime

from .config import load_settings
from .pipeline import run_once
from .state import SeenStore


def cmd_run(args, settings) -> None:
    repos = args.repos or list(settings.repos)
    result = run_once(settings, repos)
    print(f"new events: {result['new_events']}  reported: {len(result['reported'])}")
    if args.once:
        return
    # run 模式默认也是单次；持续运行用 serve
    return


def cmd_serve(args, settings) -> None:
    if not settings.repos:
        print("serve 需要 .env 里的 WATCH_REPOS", file=sys.stderr)
        sys.exit(1)
    interval = settings.check_interval_minutes * 60
    print(f"监控启动: {', '.join(settings.repos)}  间隔 {settings.check_interval_minutes} 分钟 (Ctrl+C 退出)")
    while True:
        try:
            started = time.time()
            result = run_once(settings)
            print(f"[{datetime.now():%H:%M:%S}] 完成: 新事件 {result['new_events']}, 报告 {len(result['reported'])}")
        except KeyboardInterrupt:
            raise
        except Exception as exc:  # noqa: BLE001 - a monitoring loop must survive errors
            print(f"[{datetime.now():%H:%M:%S}] 本轮失败（继续）: {exc}", file=sys.stderr)
        time.sleep(max(1, interval - (time.time() - started)))


def cmd_status(_args, _settings) -> None:
    store = SeenStore()
    print(store.stats())


def main() -> None:
    parser = argparse.ArgumentParser(description="GitHub Watch Agent: 定时监控 + 摘要")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="立即执行一轮（可指定仓库，覆盖 .env）")
    p_run.add_argument("repos", nargs="*", help="owner/name 列表；缺省用 WATCH_REPOS")
    p_run.add_argument("--once", action="store_true", help="兼容参数（run 本身单次）")

    sub.add_parser("serve", help="常驻循环：按间隔轮询 WATCH_REPOS")
    sub.add_parser("status", help="查看已记录事件数")

    args = parser.parse_args()
    settings = load_settings()
    {"run": cmd_run, "serve": cmd_serve, "status": cmd_status}[args.command](args, settings)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n退出")
