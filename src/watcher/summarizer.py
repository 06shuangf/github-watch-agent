"""LLM filter + digest writer: decide what is worth reporting, then format it.

One LLM call: the model receives all new events and returns strict JSON with
a per-event verdict (report/ignore + one-line reason) plus a short digest.
Cheap deterministic pre-filtering happens before the call.
"""

from __future__ import annotations

import json

from .collectors import RawEvent
from .config import Settings

SYSTEM_PROMPT = """\
你是一个 GitHub 仓库监控助手。用户订阅了一批仓库，每轮你会收到"新出现的事件列表"（issue/PR/release）。

任务:
1. 逐条判断值得不值得报告给用户。判断标准：重大变更 > 新版本发布 > 重要 bug/feature 的 issue/PR。
   明显不值得报告的：typo 修复、CI 小波动、无关紧要的琐碎 PR、重复内容。
2. 生成一份简短的中文日报：值得报告的事件按重要性排序，每条一行，附一句话说明为什么值得关注。

输出 STRICT JSON（无围栏、无多余文字）:
{"verdicts": [{"key": "<事件key>", "report": true|false, "reason": "<=20字理由"}],
 "digest": "<日报正文，纯文本，<=300字，按重要性排序列出被报告的事件，格式: - [repo] 标题 (说明)>"}
"""


def _parse_json(text: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned.split("\n", 1)[-1] if "\n" in cleaned else cleaned
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        import re

        m = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise


def filter_and_summarize(settings: Settings, events: list[RawEvent]) -> dict:
    """Return {"reported": [RawEvent...], "digest": str, "verdicts": [...]}."""
    if not events:
        return {"reported": [], "digest": "本轮没有新事件。", "verdicts": []}

    from langchain_openai import ChatOpenAI

    lines = "\n".join(f"{e.key}  {e.to_row()}" for e in events)
    llm = ChatOpenAI(
        model=settings.glm_model,
        api_key=settings.glm_api_key,
        base_url=settings.glm_base_url,
        temperature=0.0,
    )
    raw = llm.invoke([("system", SYSTEM_PROMPT), ("human", f"新事件:\n{lines}")]).content
    data = _parse_json(raw)

    verdicts = {v["key"]: v for v in data.get("verdicts", []) if isinstance(v, dict) and "key" in v}
    reported = [e for e in events if verdicts.get(e.key, {}).get("report") is True]

    digest = data.get("digest") or ""
    if reported and digest:
        digest += "\n\n" + "\n".join(sorted({e.url for e in reported}))
    return {"reported": reported, "digest": digest or "（本轮无可报告事件）", "verdicts": list(verdicts.values())}
