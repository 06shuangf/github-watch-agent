# GitHub Watch Agent

一个**事件驱动/定时型 agent**：没有人类提问环节——调度器定时轮询订阅的 GitHub 仓库，采集 issue/PR/release 动态，去重后交给 GLM 判断"哪些值得报告"，生成中文日报推送到通知渠道。全程自主运行，是人类注意力外置的典型形态。

> 架构轴：主动性（scheduled + autonomous）。与 `github-copilot-assistant`（被动应答，单 agent 工具调用）、`mini-dev-team`（多 agent 编排）、`rag-knowledge-base`（检索增强生成）构成四种不同的 agent 架构模式。

## 工作流

```
        ┌────────────────── 定时调度（serve 模式，间隔可配）──────────────────┐
        │                                                                    │
        ▼                                                                    │
  GitHub API 采集 ──▶ 去重状态库 ──新事件──▶ LLM 过滤+摘要 ──▶ 通知器 ──▶ 控制台/文件/Webhook
  (issue/PR/release)   (seen.json)          (值得报? 一句话理由     (console/file/
                          │                  + 按重要性排序日报)    webhook)
                          ▼
                    首轮基线：只记录不报告（防止首刷洪水）
```

三轮实测（监控 `langchain-ai/langgraph`）：

```
第 1 轮  →  基线：记录 10 个现状事件，安静不报
第 2 轮  →  无新事件：本轮没有新事件。
第 3 轮  →  出现新 PR #9027：
   - [langgraph] PR #9027 fix(checkpoint): bind encrypted data to row identity
     (安全相关修复，将 checkpoint 加密数据与行身份绑定…建议跟进)
   https://github.com/langchain-ai/langgraph/pull/9027
```

## 快速开始

```bash
python -m venv .venv
.venv\Scripts\activate              # Windows
pip install -r requirements.txt

copy .env.example .env              # 填 GLM_API_KEY；GITHUB_TOKEN 可选（匿名也能跑公共仓库）
                                    # WATCH_REPOS=owner/name,other/repo

cd src
..\.venv\Scripts\python -m watcher.main run langchain-ai/langgraph    # 立即跑一轮
..\.venv\Scripts\python -m watcher.main serve                         # 常驻轮询（Ctrl+C 退出）
..\.venv\Scripts\python -m watcher.main status                        # 已记录事件数
```

`.env` 关键项：

| 变量 | 说明 |
|---|---|
| `GLM_API_KEY` | 必填，生成日报用 |
| `WATCH_REPOS` | serve 模式监控的仓库列表（逗号分隔） |
| `CHECK_INTERVAL_MINUTES` | 轮询间隔，默认 60 |
| `NOTIFIER` | `console` / `file`（写入 data/digests/）/ `webhook`（需 `WEBHOOK_URL`，POST JSON） |
| `GITHUB_TOKEN` | 可选；不填匿名访问（限速 60 次/小时，公共仓库够用） |

## 架构细节

[ARCHITECTURE.md](ARCHITECTURE.md) —— 首轮基线策略、去重 key 设计、单次 LLM 调用的过滤+摘要合并、监控循环的容错。

## 测试

```bash
pytest -q        # 9 个离线测试：状态库增删/持久化/上限、JSON 容错解析、
                 # 通知器（file 写盘/webhook 缺 URL 报错）、流水线基线→新事件逻辑（mock 采集）
```

## 项目结构

```
src/watcher/
├── config.py      # .env 加载
├── collectors.py  # PyGithub 采集 issue/PR/release → RawEvent（带稳定去重 key）
├── state.py       # seen.json：去重 + 首见时间 + 5000 条上限滚动
├── summarizer.py  # LLM 过滤+日报：一次调用返回逐条 verdict + 排序摘要
├── notifiers.py   # console / file / webhook 三个通知器
├── pipeline.py    # 一轮完整流水线（采集→去重→基线判定→LLM→通知）
└── main.py        # CLI: run / serve / status
tests/test_unit.py
```

## 设计要点

- **首轮基线，不轰炸**：对某个仓库的第一次轮询只把现状记入状态库，不生成报告——否则订阅当天的第一封"日报"是 10 条历史事件。从第二轮起只报真正新出现的。
- **去重 key 语义化**：`owner/repo#pr:9027` 天然稳定且可读；issue 重新打开、PR 转草稿等状态变化目前按"新事件"处理（同一 key 重新出现才去重），演进方向见 ARCHITECTURE。
- **过滤+摘要合并成一次 LLM 调用**：逐条 verdict（report/ignore+理由）和最终日报在一次调用里完成，比"过滤一遍再摘要一遍"省一半 token，且排序依据一致。
- **监控循环必须活下来**：serve 模式下单轮任何异常（网络、API 限速、LLM 超时）只打日志不退出——一个挂掉就停摆的监控没有意义。
