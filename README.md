# EMarket · 全球新闻驱动的 A 股投资情报

当前里程碑为 P0-A，已实现美联储官方 RSS 的本地新闻采集切片，展示标题、链接和时间。运行时使用 Python 3.10+ 标准库，当前环境为 Windows Python 3.13。接手开发请先读 [交接文档](docs/handoff.md) 和 [AGENTS.md](AGENTS.md)。

## 本地启动

```powershell
python backend/app/main.py
```

在仓库根目录启动后，用浏览器打开 http://127.0.0.1:8765。服务启动后立即自动拉取美联储官方 RSS，默认每 15 分钟再拉取一次，服务运行期间无需保持浏览器开启。页面显示拉取状态、下次拉取倒计时、最近结果、原文链接和发布时间／首次采集时间（UTC）。可以暂停或恢复自动拉取，也可以手动拉取。暂停期间已发出的请求会正常结束，刷新页面保留当前进程内的状态。

普通失败后，自动拉取从 60 秒起指数退避，退避上限为配置的正常间隔。遇到 HTTP 429，或收到 HTTP 503 附带的有效 `Retry-After`，手动和自动拉取都遵守该进程内的冷却时间。重复链接沿用原有去重逻辑。

按 Ctrl+C 停止。数据库默认写入当前目录的 `market.db`，可用 `MARKET_DB` 指定其他路径。可在启动前用 PowerShell 设置 `$env:MARKET_RSS_INTERVAL_SECONDS = '900'`（最小 60 秒），或用 `$env:MARKET_RSS_AUTO = '0'` 以暂停状态启动。定时任务、暂停状态和冷却时间随进程重启重新初始化。

## 测试与开发状态

```powershell
python -m pip install pytest
python -m pytest backend/tests -q
```

- [产品需求](Market_Intelligence_PRD.md) 定义产品范围和阶段验收。
- [任务清单](tasks/todo.md) 记录依赖和下一步。
- [验收记录](docs/acceptance.md) 汇总实测和阻塞，[来源审计](docs/provider-audit.md) 记录接入权限与证据。
- [架构决策](docs/architecture.md) 和 [已知限制](docs/limitations.md) 说明临时实现和待补能力。
- [人工操作清单](docs/manual-setup.md) 记录后续数据源权限、凭据和工具安装事项。
