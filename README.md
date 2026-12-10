# EMarket · 全球新闻驱动的 A 股投资情报

当前里程碑为 P0-A，已实现美联储官方 RSS 的本地新闻采集切片，展示标题、链接和时间。运行时使用 Python 3.10+ 标准库，当前环境为 Windows Python 3.13。接手开发请先读 [交接文档](docs/handoff.md) 和 [AGENTS.md](AGENTS.md)。

## 次日选股（当前优先交付）

系统从家庭服务器的沪深日线生成下一交易日的买入候选。需要卖出信号时，在页面输入六位持仓代码，查看哪些持仓触发退出规则。日线在收盘后入库，页面在行情齐备后生成结果。

```powershell
python -m venv .venv-akshare
$py = '.\.venv-akshare\Scripts\python.exe'
& $py -m pip install -r backend/requirements-akshare.txt -r backend/requirements-mysql.txt
& $py backend/app/trading_calendar.py --refresh
$env:MARKET_RSS_AUTO = '0'
& $py backend/app/main.py
```

复制 `.env.example` 为本机 `.env` 并填写只读 MySQL 配置，然后打开 [次日选股](http://127.0.0.1:8765/picks)。已有连接与日历缓存可以用 `MARKET_MYSQL_CONFIG` 和 `MARKET_CALENDAR_CACHE` 指向本机文件，凭据无需复制。首次读取需等待数据库返回，短时重复访问复用内存结果。筛选依据、参考实现和验证记录见 [次日选股说明](docs/next-session-picks.md)。

## 技术信号

按 [工作台指南](docs/technical-signals.md) 安装可选免费依赖。次日选股与隔夜候选可查看技术形态，也可以在 [独立信号视图](http://127.0.0.1:8765/signals) 按形态扫描。

## 其他功能的本地启动

```powershell
python backend/app/main.py
```

在仓库根目录启动后，用浏览器打开 http://127.0.0.1:8765。服务启动后立即自动拉取美联储官方 RSS，默认每 15 分钟再拉取一次，服务运行期间无需保持浏览器开启。页面显示拉取状态、下次拉取倒计时、最近结果、原文链接和发布时间／首次采集时间（UTC）。可以暂停或恢复自动拉取，也可以手动拉取。暂停期间已发出的请求会正常结束，刷新页面保留当前进程内的状态。

普通失败后，自动拉取从 60 秒起指数退避，退避上限为配置的正常间隔。遇到 HTTP 429，或收到 HTTP 503 附带的有效 `Retry-After`，手动和自动拉取都遵守该进程内的冷却时间。重复链接沿用原有去重逻辑。

按 Ctrl+C 停止。数据库默认写入当前目录的 `market.db`，可用 `MARKET_DB` 指定其他路径。可在启动前用 PowerShell 设置 `$env:MARKET_RSS_INTERVAL_SECONDS = '900'`（最小 60 秒），或用 `$env:MARKET_RSS_AUTO = '0'` 以暂停状态启动。定时任务、暂停状态和冷却时间随进程重启重新初始化。

## 本地事件处理

新闻入库后，在仓库根目录使用同一个 `MARKET_DB` 运行：

```powershell
python backend/app/events.py
```

命令只处理尚未处理的新闻，不访问网络；重复执行不会重复创建事件。刷新首页可查看事件、当前版本、历史版本和各版本对应的来源链接。事件 ID 基于首条来源 URL 和规则版本；原始发布时间缺失时显示未知。规则只在首次观测时间相差不超过 7 天且标题经规范化后完全相同的情况下关联转载。特殊工程约定 `原始标题 | update: 新进展` 会关联同一事件并产生新修订；普通语义改写、自然语言更新、翻译和实际转载关系暂不能可靠识别。任何来源都不由此自动认定为独立确认。类型及状态只是标题规则结果；未能判断的内容保留 `unknown`／`needs_review`，不会认定事实已确认，也不会自动丢弃无关新闻。这只是 B1 本地切片，不是 PRD 第 5 节的完整事件理解。

### 家庭服务器行情

`.env.example` 提供 MySQL 连接项，复制为 `.env` 后填写；`.env` 已被 Git 忽略。使用独立只读数据库账号，不填写券商交易账户或密码。当前配置按直连方式运行。需要 TLS 时，可填写 `MARKET_MYSQL_TLS_CA` 启用证书和主机名校验。配置完成后运行：

```powershell
python -m pip install -r backend/requirements-mysql.txt
python backend/app/mysql_check.py
```

检查只执行固定的只读事务和 `SELECT 1`，不读取行情，不验证账号本身确实没有写权限；数据库管理员仍需限制账号权限。参见 [人工操作清单](docs/manual-setup.md)。


程序通过 `gp_main_sh`、`gp_main_sz` 读取上海和深圳日线，再通过 `gp_dmmc` 补充股票名称。查询结果以 JSON 输出到终端。默认读取北京时间当天的沪深日线。收盘数据尚未入库时，结果可能为空，可指定已入库日期。

```powershell
python backend/app/market_data.py --date 2026-12-07
python backend/app/market_data.py --market sz --code 000001 --start 2026-12-01 --date 2026-12-07
```

不指定股票时查询限单日。按股票代码查询最多 50 个代码、31 个自然日，可重复传入 `--code`。日期范围包含起止两日。成交额 `amount`、成交量 `vol` 使用数据库原值，单位与复权口径待核实。股票名称缺失或重名映射有冲突时返回空值。当前查询只返回实际入库的日线，正式交易日历仍待接入。

## 测试与开发状态

机械选股和新闻重排的本地回放命令、输入格式与中文新闻接入计划见 [实验说明](docs/news-ranking.md)。

```powershell
python -m pip install pytest
python -m pytest backend/tests -q
```

- [产品需求](Market_Intelligence_PRD.md) 定义产品范围和阶段验收。
- [任务清单](tasks/todo.md) 记录依赖和下一步。
- [验收记录](docs/acceptance.md) 汇总实测和阻塞，[来源审计](docs/provider-audit.md) 记录接入权限与证据。
- [架构决策](docs/architecture.md) 和 [已知限制](docs/limitations.md) 说明临时实现和待补能力。
- [人工操作清单](docs/manual-setup.md) 记录后续数据源权限、凭据和工具安装事项。

## 隔夜选股

从仓库根目录运行以下命令。实测环境为 64 位 Windows 和 Python 3.13.9。依赖锁定在 `backend/requirements-akshare.txt`，其中 AKShare 为 1.20.75，pytest 为 9.2.0。安装仅作用于项目的虚拟环境。

```powershell
python -m venv .venv-akshare
$py = '.\.venv-akshare\Scripts\python.exe'
& $py -m pip install -r backend/requirements-akshare.txt
& $py backend/app/trading_calendar.py --refresh --next 2026-09-30
$env:MARKET_RSS_AUTO = '0'
& $py backend/app/main.py
```

打开 [隔夜选股](http://127.0.0.1:8765/overnight?date=2026-09-30)，选择信号日。没有可用行情时，可点击「查看演示」查看合成候选。交易日历缓存默认在 `.market-local/calendar.json`，刷新失败时沿用有效缓存。可用 `MARKET_CALENDAR_CACHE` 指向另一份由已核验来源生成的缓存。页面和回放都直接读缓存。

有经过核对的点时快照后，按 [回放输入格式](docs/news-ranking.md) 准备单日 JSON。上游须确认候选股票池及输入完整后，在输入中设置 `"snapshot_complete": true`。回放同时检查每条提交的分钟快照和历史量价数据是否满足时点与窗口要求。

```powershell
& $py backend/app/news_ranking.py .market-local/snapshot.json --publish-overnight .market-local/overnight
```

页面直接读取回放输出，按所选日期展示同一批候选的机械排名、新闻重排、名次变化和证据。排名变化为机械名次减新闻名次。可用 `MARKET_OVERNIGHT_RESULTS` 指向另一处本机结果目录。缺少合格快照时页面显示缺数据，快照完整且筛选无结果时显示无候选。
