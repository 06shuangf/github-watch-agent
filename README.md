# GitHub Watch Agent

一个主动轮询 GitHub 仓库动态的中文摘要工具。它抓取近期 Issue、Pull Request 和 Release，首次观察时建立基线；后续轮次去重，再用 GLM 筛选值得关注的变化并生成摘要。适合持续关注指定仓库，而不是接收 GitHub 事件推送。

## 快速开始

以下命令在 Windows 命令提示符中执行，先进入本项目根目录：

```bat
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
```

在 `.env` 中填写必需的 `GLM_API_KEY`；`GITHUB_TOKEN` 可选，未配置时只能访问公开数据且受更低的 GitHub 速率限制。随后进入 `src` 运行：

```bat
cd src
..\.venv\Scripts\python -m watcher.main run langchain-ai/langgraph
..\.venv\Scripts\python -m watcher.main status
```

`run [仓库...]` 执行一轮检查；保留的 `--once` 参数仅用于兼容，省略它也只运行一轮。首次检查仅记录基线，不会报告历史条目。若要定时检查，在 `.env` 中设置 `WATCH_REPOS`，再运行：

```bat
..\.venv\Scripts\python -m watcher.main serve
```

## 工作方式与配置

- 每轮按仓库获取近期 Issue、Pull Request 和 Release，每类默认最多五条；通过本地状态去重后进行模型筛选与中文摘要。
- `CHECK_INTERVAL_MINUTES` 控制 `serve` 的轮询间隔，默认 60 分钟。摘要是否产生取决于后续轮次是否出现符合筛选条件的新变化。
- `NOTIFIER` 可选 `console`、`file` 或 `webhook`；按 `.env.example` 配置相应输出参数。
- `status` 查看已记录的监控统计。工具需要访问 GitHub 和 GLM，不能离线完成实际监控。

实现细节见 [ARCHITECTURE.md](ARCHITECTURE.md)。离线单元测试可从项目根目录运行 `.\.venv\Scripts\python -m pytest -q tests/test_unit.py`。
