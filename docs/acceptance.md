# 阶段验收（2026-12-07）

## 机械选股与新闻排序实验（2026-12-08）

| 验收项 | 状态 | 证据 |
|---|---|---|
| 机械基线与时间可见性 | PASS（合成） | `python -m pytest backend/tests -q`，12 项通过。覆盖均线交叉、前序高点突破、RSI 回升、尾盘快照、当日完整日线隔离和未来报价过滤。 |
| 新闻重排与收益比较 | PASS（合成） | 同一候选集对比验证，包含转载去重、修订排除、时点过滤及缺失结果。用临时合成 JSON 执行 `python backend/app/news_ranking.py <snapshot> --top-k 1`，突破组 2 只候选，原排序首位 000001，新闻重排首位 000002。 |
| 真实收益与新增中文新闻源 | BLOCKED | 需授权新闻数据及真实时点快照、可成交结果。中文来源与接入顺序见 [实验说明](news-ranking.md)。 |

| P0-A 条目 | 状态 | 证据或阻塞 |
|---|---|---|
| 环境、仓库检查 | PASS | 空目录含 PRD；Git 已初始化；Python 3.13；Docker 命令不可用 |
| 官方 RSS 真实采集、链接及时间 | 部分 PASS | 2026-12-07 实际调用 `fetch()` 两次，均返回 20 条；样例链接为 https://www.federalreserve.gov/newsevents/pressreleases/orders20261204a.htm，发布时间 2026-12-04T21:30:00+00:00；网页端尚待验证 |
| 重复拉取幂等 | PASS（该 RSS） | 同一临时数据库连续调用 `fetch()`：首次新增 20，第二次新增 0，最终 20；`python -m pytest backend/tests -q` 2 passed |
| 断网/限流/缺密钥 | BLOCKED | 暂无统一 provider、限流与密钥管理，不能声称验收 |
| 交易日历 | BLOCKED | 未接入日历 |
| 公司披露、行情真实接入 | BLOCKED | 未完成来源授权、权限及实现 |
| Compose、数据库迁移、新环境启动 | BLOCKED | 宿主无 Docker；尚未实现 |
| provider audit、架构及配置文档 | 部分 | 审计尚未覆盖全部来源和权利；参见对应文档 |

## 交接复验（2026-12-07）

- Windows Python 3.13.9，`python -m pytest backend/tests -q` 为 2 passed。
- 用临时 SQLite 和本机 HTTP 服务复验。GET `/`、`/api/news` 和 `/api/health/providers` 均返回 200，初始新闻与健康记录为空。
- POST `/api/fetch` 访问 RSS 时网络超时，返回 502。随后健康接口返回 200，来源状态为 `error`。当前环境复验了错误反馈，成功拉取及浏览器渲染仍待复验。上表保留此前的真实数据和去重记录。

P0-B 本地切片见下；P0-B 正式验收、P0-C、P0-D 尚未完成。无收益或盈利能力证据。

## P0-A 自动 RSS 拉取（2026-12-07）

| 验收项 | 状态 | 复现与结果 |
|---|---|---|
| 启动采集、暂停、手动拉取与幂等 | PASS（合成 RSS） | `python -m pytest backend/tests -q`。后台恢复后自动写入 1 条，暂停后仍可手动拉取；再次拉取新增 0 条，首次采集时间保持不变。 |
| 超时、限流及并发 | PASS（离线） | 同一测试命令。两次超时后分别等待 60 和 120 秒。HTTP 429 带 `Retry-After: 300` 时，手动入口和恢复调度都不能提前执行。后台执行时手动入口报告忙。 |
| 本地 HTTP 与页面脚本 | PASS（HTTP 和语法） | 用临时 `MARKET_DB` 运行 `python backend/app/main.py`；`GET /` 返回 200，带本机 Origin 的暂停及恢复请求返回 200 且 `enabled` 按预期切换。内联脚本通过 `node --check`。 |
| 真实 RSS 自动请求 | BLOCKED（当前网络） | 启动后未触发手动请求，`GET /api/health/providers` 记录美联储 RSS 请求超时（`URLError: <urlopen error timed out>`），新闻仍为 0 条。此前真实手动拉取记录保留。 |
| 其余 P0-A | 待完成 | A4 延后。A3 权利审计、A5 GDELT／多源、A6/A7/A8 仍待交付。需要人工操作的事项见 [清单](manual-setup.md)。 |

## PR #2 与 B1 本轮复验（2026-12-07）

| 验收项 | 状态 | 命令及证据 |
|---|---|---|
| PR #2 自动真实 RSS | PASS（真实服务端） | 使用临时 `MARKET_DB` 启动 `python backend/app/main.py`，不调用手动拉取接口。两次启动分别等待健康记录时间变化；首次 `received 20 entries; inserted 20`，第二次 `received 20 entries; inserted 0`；20 条 URL 到 first_seen_at 的映射完全一致。示例来源 `https://www.federalreserve.gov/newsevents/pressreleases/other20261009a.htm`，发布时间 `2026-10-09T14:00:00+00:00`。 |
| 页面显示 | 部分 PASS | 临时 SQLite 写入合成新闻并运行命令，以 Chrome headless `--dump-dom --virtual-time-budget=3000` 打开首页：DOM 中出现版本 1、原始来源 href、发布时间；实际点击跳转未测试。真实 RSS 的页面渲染未单独验证。 |
| 本地 B1 工程样例 | PASS（合成，非联网） | `python -m pytest backend/tests -q`；重复标题转载、显式 update 修订、同主体不同标题、无关标题、传闻、重跑、七天外同标题分别验证。 |
| 命令与真实新闻链路 | PASS（真实服务端） | 临时 `MARKET_DB` 后台采集 20 条，`python backend/app/events.py` 输出 `processed_news: 20`，再次执行输出 0；`/api/events` 返回 20 条及来源 URL、发布时间和首次观测时间。 |
| P0-A / P0-B 正式验收 | BLOCKED | A8、自然语言事件理解、跨语言／近似聚类、转载独立性和 B2 等未完成；显式 update 语法为本地工程约定，并非普遍识别自然新闻进展。 |

## 2026-12-08 AKShare 与隔夜选股

基线为已经合入 PR #5 的远端 `main` 提交 `9a1ce26`。

| 类别 | 项目 | 状态与证据 |
|---|---|---|
| 本机 | 独立安装 | PASS。Python 3.13.9、AKShare 1.20.75、pytest 9.2.0。虚拟环境 `.venv-akshare` 被 Git 忽略，`pip check` 无依赖问题。见 README。 |
| 真实请求 | 日历原接口 | FAIL。实测 `AttributeError: tool_trade_date_hist_sina 已在 1.20.45 更名为 calendar_trade_date_hist_sina`。 |
| 真实请求 | 日历新接口 | PASS。执行 `python backend/scripts/probe_akshare.py calendar_trade_date_hist_sina` 和 `python backend/app/trading_calendar.py --refresh --next 2026-09-30`。8,797 个日期，重复、缺失、周末均为 0。9 月 25 日至 27 日、10 月 1 日至 7 日和 10 月 10 日均无交易，9 月 30 日下一交易日为 10 月 8 日。 [上交所公告](https://www.sse.com.cn/disclosure/announcement/general/c/c_20260915_10832273.shtml) · [深交所通知](https://www.szse.cn/www/disclosure/notice/general/t20260917_622911.html) |
| 真实请求 | 行业、公告、新闻 | PASS（出数）。`python backend/scripts/probe_akshare.py stock_industry_category_cninfo stock_industry_change_cninfo stock_notice_report stock_news_em`。分别为 294、4、2390、10 行。默认行业字典和个股历史直接连接为 0/4，同日盘中回放所需的公告发布时间仍缺失。字段见来源审计。 |
| 真实请求 | 1 分钟行情 | FAIL（限流）。`python backend/scripts/probe_akshare.py stock_zh_a_hist_min_em`。原始异常 `Push2RateLimitError: 东方财富 push2 行情服务器断开了连接，通常是短时间内请求过多，当前 IP 被临时限流。首次限流一般约 5 分钟后恢复，反复触发后可能需要 40 分钟以上；等待期间不要重复调用东方财富的行情接口，否则会延长限流。` 实际交易日覆盖及 14:30 报价 BLOCKED。 |
| 离线 | 日历、回放和页面状态 | PASS。`.\.venv-akshare\Scripts\python.exe -m pytest backend/tests -q`，15 项。验证缓存回退、节假日和覆盖边界、拒绝收盘时点、完整快照排序输出，以及页面对四种数据状态的区分。 |
| 浏览器 | 日期、结果表和提示 | PASS。按 README 在本机启动服务，通过 Chrome 无头模式从首页点击「隔夜选股」，切换 2026-09-30 与 2026-10-09，对应显示下一交易日 2026-10-08 与 2026-10-12。看到缺少 14:30 快照提示后点击「查看演示」，验证 2 行合成候选与缺失字段标记。 [演示截图](images/overnight-demo.png) |
| 真实结果 | 历史 14:30 排名和实盘可得性 | BLOCKED。没有具备所需字段和可得时间证据的真实历史快照，本轮未产出真实排名。 |

## 家庭服务器只读连接预留（2026-12-07）

| 验收项 | 状态 | 证据或阻塞 |
|---|---|---|
| 只读连接配置输入 | 已预留 | `.env.example` 提供空白连接项；本机 `.env` 被 Git 忽略。没有真实凭据或服务器地址进入仓库。 |
| 只读连接检查 | 部分／真实连接 BLOCKED | `python -m pytest backend/tests -q` 的合成测试验证固定 SQL；本机运行 `python backend/app/mysql_check.py` 返回 `OperationalError` 错误码 2026，未成功建立可验证的 TLS 连接。原因未确定；未验证账号权限或读取行情。 |
| 行情自动读取与数据质量 | BLOCKED | 尚未实现行情查询；等待只读账号及目标库表、权限和数据口径确认。 |

### 2026-12-08 真实连接复验

- 本机运行 `.\.venv\Scripts\python.exe backend/app/mysql_check.py` 返回 0；该次实际运行的是本地未提交的修改版，移除了 TLS 参数，成功提示中的“加密”不正确。另以相同非 TLS 方式只读查询 `SHOW SESSION STATUS LIKE 'Ssl_cipher'`，结果显示 TLS 未启用。真实连接和 `SELECT 1` 成功，不代表服务器账号本身仅有只读权限，也不代表行情数据已读取或授权已核验。仓库中的 TLS 版本此前失败（2026），加密连接尚未验收。

### 2026-12-08 沪深日线查询

- 真实 MySQL 查询通过。执行 `python backend/app/market_data.py --date 2026-12-07`，读取沪市 2317 条、深市 3329 条，匹配股票名称 5578 条。
- 执行 `python backend/app/market_data.py --market sz --code 000001 --start 2026-12-01 --date 2026-12-07`，返回该代码的 5 条日线。
- 查询使用本机直连方式。账号授权、历史覆盖、单位、复权口径及正式交易日历仍待验收。

## 2026-12-08 次日选股

- 真实数据 PASS。使用本机只读 MySQL 配置和缓存日历，确认信号日为 2026-12-08、目标日为 2026-12-09。市场覆盖检查读取到有效沪市日线 2,316 条、深市 2,904 条。共 5,193 只可计算，96 只通过买入筛选，界面显示前 15 只。真实行情和名单留在本机。
- 离线 PASS。全量 20 项测试通过，包含前置数据检查、交易日边界、买入和退出规则、持仓代码前导零。
- 浏览器 PASS。Chrome 从首页打开次日选股，验证两个日期、15 条真实买入候选和输入持仓代码后的真实卖出触发提示。首次读取有进度提示。
- 策略效果尚待验证。当前真实测试验证数据与界面能工作，收益、复权和下一交易日能否成交尚未验收。

## 2026-12-10 KHunter 技术信号

- 离线 PASS。运行 `python -m pytest backend/tests -q`，47 项通过。涵盖所有目录项的缺失与盘中状态、OHLCV 异常和未来日期隔离。阻力位突破与 2560 战法分别有明确合成正例与边界负例。尚未对其余每一项制作正例和临界阈值样本。
- 源码等价性 PASS（离线局部验证）。固定提交以相同输入和窗口比较 18 个移植策略的 3 个合成用例，54 次命中判断一致。真实数据对照重试遇 MySQL 连接超时，真实行情全规则对照待完成。
- 真实候选链路 PASS。2026-12-09 日线筛选得到 15 条展示候选，技术信号共 360 项，264 项得到命中或未命中判定，96 项不可用，金三角命中 1 项。本机 2026-12-10 盘后检查时当日尚未入库，通过明确的历史日期入口复验。
- 真实独立扫描 PASS。使用 2026-12-09 日线扫描 2560 战法，实际 5,221 只，13 命中、5,126 未命中、82 数据不足，耗时约 56 秒。数据留在本机。
- 浏览器 PASS。打开历史候选验证原排名条数、技术标签、展开详情和规则、搜索与空结果、AND/OR、清除、实验项、窄屏面板，以及受阻信号的独立视图刷新。截图保存在本机忽略目录 `.market-local`。
- 真实盘中隔夜结果 BLOCKED。未新增可信 14:30 盘口。现有隔夜回放测试通过，真实候选时技术模块只取前一已收盘日。

### 2026-12-10 新浪 1 分钟行情补验

- PASS（真实请求）。AKShare 1.20.76 下用 `stock_zh_a_hist_min_sina(symbol=..., period="1", adjust="")` 分别试取 `sh600519` 和 `sz000001`，两者各 1,970 根，无重复时间。范围均为 2026-11-30 13:53 至 2026-12-10 15:00，跨 9 个日期，首日 66 根、其余 8 日各 238 根。
- PASS（报价标签）。两只股票 12 月 8、9、10 日都有时间标签为 14:30 的记录。12 月 10 日相对连续分钟检查缺 14:58、14:59；不据此判定行情缺失或填零。
- BLOCKED（正式回放）。实际历史可得时间、分钟标签含义、成交量口径及当时流通股数未验证。接口实测为短窗逐股查询，本轮未接入正式回放或替换 MySQL。
- 复现。在装有 AKShare 1.20.76 的环境运行 `python backend/scripts/probe_sina_minute.py sh600519 sz000001 --date 2026-12-10`。接口为滚动窗口，复跑时覆盖可能变化。
