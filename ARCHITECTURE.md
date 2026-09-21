# 架构文档 — GitHub Watch Agent

## 1. 系统总览

GitHub Watch Agent 是一个**事件驱动的自主 agent**：与前三个项目最大的区别是**没有人类提问环节**。系统自己按时醒来、自己决定看什么、自己判断什么值得说、自己选择怎么说——人类的角色从"提问者"退化为"订阅者+收件人"。

```
┌────────────────────────── serve 循环（间隔 N 分钟）──────────────────────────┐
│                                                                             │
│  for repo in WATCH_REPOS:                                                   │
│      collect_repo_events(repo)      # PyGithub: 最新 5 条 issue/PR/release   │
│                                                                             │
│  seen = SeenStore.load()            # data/seen.json                        │
│  fresh = events - seen              # 去重                                   │
│  baseline? → 只记录不报告            # 某仓库首轮：全量记 seen，fresh 置空      │
│                                                                             │
│  filter_and_summarize(fresh)        # 一次 GLM 调用：                        │
│      → verdicts: 每条 report/ignore + 理由                                   │
│      → digest: 按重要性排序的中文日报                                         │
│                                                                             │
│  notifier.deliver(digest)           # console / file / webhook               │
│  seen.mark(all events)             # 无论是否报告都记为已见                    │
└─────────────────────────────────────────────────────────────────────────────┘
```

## 2. 关键设计决策

### 2.1 首轮基线策略（防洪水）

订阅一个仓库的瞬间，它已经有 5 个 open issue、5 个 PR、3 个 release——这些是"存量"不是"新闻"。如果首轮照常报告，第一封日报就是 10+ 条历史噪音。

判定规则：**某仓库的事件全部不在状态库里 = 该仓库首轮** → 事件只记 seen、不进 LLM、不通知，日报附一行说明。之后该仓库只有"新出现"的 key 才会进入报告路径。

为什么用"全部未见过"而不是"状态文件不存在"：前者是逐仓库判定的，中途新增订阅的仓库各自有自己的基线轮，不会互相影响。

### 2.2 去重 key 的语义

```
owner/repo#issue:1234     # issue 编号
owner/repo#pr:9027        # PR 编号
owner/repo#release:v1.2.3 # 发布 tag
```

key 由"对象类型 + 永不变的对象标识"构成，天然稳定。已知边界（ARCHITECTURE 明示而非掩盖）：issue 从 closed 重新 open、PR 进入 review 等状态变化不产生新 key，会被去重掉。若要跟踪状态迁移，演进方案是 key 加状态后缀（`#issue:1234:reopened`）或为每个对象维护状态机——当前场景（日报摘要）下增量收益不抵复杂度。

### 2.3 过滤与摘要合并为一次调用

常见的做法是两段式：先一次 LLM 调用判断每条 report/ignore，再一次把留下的写日报。本项目合并成一次，prompt 要求同时返回 `verdicts`（逐条裁决+理由）和 `digest`（排序后的日报）：

- 省 50% 调用成本；
- 日报的排序和取舍直接复用 verdict 阶段刚做过的判断，两个阶段不会打架；
- 单事件场景（最常见的日常情况）下一次调用就完成整轮智能环节。

温度 0.0：监控日报应当是事件的确定性函数。

### 2.4 监控循环的存活优先

`serve` 的循环体把单轮执行整个包在 try/except 里：网络断、API 限速、LLM 网关 524，任何异常只打时间戳日志，下一轮照常。一个部署在后台的监控 agent，最不可接受的失败模式是"悄悄死了"——比"某轮报错"糟糕一个量级。`KeyboardInterrupt` 单独放行，保证人能干净地停掉它。

### 2.5 RawEvent 的结构化携带

采集层不做任何智能，只把 GitHub 对象压平成 `RawEvent(kind, repo, key, title, author, created_at, url, extra)`。`extra` 保留类型特有字段（issue 的 labels、release 的 prerelease），`to_row()` 提供喂给 LLM 的单行紧凑表示。这个中间结构让 summarizer 完全不依赖 PyGithub 类型，单元测试可以纯内存构造事件。

## 3. 通知器抽象

`Notifier` 是单方法接口 `deliver(title, body)`，三个实现：

| 实现 | 用途 | 备注 |
|---|---|---|
| `ConsoleNotifier` | 开发/演示 | 直接打印 |
| `FileNotifier` | 本地留档 | 写 `data/digests/digest_时间戳.md` |
| `WebhookNotifier` | 生产接入 | POST `{"title","body"}` JSON，15s 超时；Slack/飞书/企业微信的传入 webhook 稍作适配即可 |

选 urllib 而不是 requests：标准库零依赖，通知这个场景不需要连接池。

## 4. 数据流示例（真实运行）

监控 `langchain-ai/langgraph`，第三轮出现新 PR：

```
collect → 10 events (5 pr + 0 issue + 5 release)
dedup   → 1 fresh: langchain-ai/langgraph#pr:9027 (上一轮之后新开的)
LLM     → verdicts: [{key: pr:9027, report: true, reason: "安全相关修复…"}]
           digest:  "- [langgraph] PR #9027 fix(checkpoint): bind encrypted data
                     to row identity (安全相关修复，将 checkpoint 加密数据与行
                     身份绑定，防止数据错位或被篡改…建议跟进)"
notify  → console 输出 + 附事件 URL
mark    → 10 keys 全部写回 seen.json
```

## 5. 与 github-copilot-assistant 的关系

两者共用 PyGithub 和"结构化数据优先"的理念，但架构角色完全不同：

| 维度 | github-copilot-assistant | 本项目 |
|---|---|---|
| 触发 | 人类提问 | 定时器 |
| 决策 | 回答需要哪些数据 | 哪些事件值得打扰人类 |
| LLM 角色 | 数据转述者 | 信息守门员+编辑 |
| 状态 | 会话内消息历史 | 跨轮持久化 seen 库 |

一个比喻：前者是"你问它答的助理"，本项目是"每天替你刷 GitHub 的编辑部"。

## 6. 已知限制与演进方向

1. **固定间隔轮询**：没有用 GitHub webhook 推送，因为推送需要公网端点；轮询对个人订阅场景足够（匿名限速 60 req/h，token 5000/h，当前每仓库每轮 3 个请求）。
2. **状态变化不可见**：见 2.2，issue 重开等不产生新事件。
3. **过滤标准是隐式的**："值得报告"的判断藏在 prompt 里，没有用户级配置（如关键词白名单/静音规则）；可在 `.env` 加 `FILTER_HINTS` 注入个人偏好。
4. **无重试/退避**：GitHub 429 限速时本轮直接失败等下一轮；可加指数退避。
5. **单机部署**：常驻靠 `serve` 前台进程；生产化应包成 Windows 服务/系统定时任务（`run --once` 已为此预留：cron 触发单轮即可复用全部逻辑）。
