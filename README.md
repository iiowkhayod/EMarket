# EMarket · 全球新闻驱动的 A 股投资情报

当前里程碑为 P0-A，已实现美联储官方 RSS 的本地新闻采集切片，展示标题、链接和时间。运行时使用 Python 3.10+ 标准库，当前环境为 Windows Python 3.13。接手开发请先读 [交接文档](docs/handoff.md) 和 [AGENTS.md](AGENTS.md)。

## 本地启动

```powershell
python backend/app/main.py
```

在仓库根目录启动后，用浏览器打开 http://127.0.0.1:8765，点击“立即拉取官方 RSS”。健康区显示请求结果，列表显示新闻来源链接、发布时间和首次采集时间（UTC）。再次拉取时可检查重复条目是否被过滤。按 Ctrl+C 停止。数据库默认为当前目录的 `market.db`，可通过 `MARKET_DB` 环境变量指定其他路径。

## 测试与开发状态

```powershell
python -m pip install pytest
python -m pytest backend/tests -q
```

- [产品需求](Market_Intelligence_PRD.md) 定义产品范围和阶段验收。
- [任务清单](tasks/todo.md) 记录依赖和下一步。
- [验收记录](docs/acceptance.md) 汇总实测和阻塞，[来源审计](docs/provider-audit.md) 记录接入权限与证据。
- [架构决策](docs/architecture.md) 和 [已知限制](docs/limitations.md) 说明临时实现和待补能力。
