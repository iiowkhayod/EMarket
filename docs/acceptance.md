# 阶段验收（2026-12-07）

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

P0-B、P0-C、P0-D：未开始。无收益或盈利能力证据。

## P0-A 自动 RSS 拉取（2026-12-07）

| 验收项 | 状态 | 复现与结果 |
|---|---|---|
| 启动采集、暂停、手动拉取与幂等 | PASS（合成 RSS） | `python -m pytest backend/tests -q`。后台恢复后自动写入 1 条，暂停后仍可手动拉取；再次拉取新增 0 条，首次采集时间保持不变。 |
| 超时、限流及并发 | PASS（离线） | 同一测试命令。两次超时后分别等待 60 和 120 秒。HTTP 429 带 `Retry-After: 300` 时，手动入口和恢复调度都不能提前执行。后台执行时手动入口报告忙。 |
| 本地 HTTP 与页面脚本 | PASS（HTTP 和语法） | 用临时 `MARKET_DB` 运行 `python backend/app/main.py`；`GET /` 返回 200，带本机 Origin 的暂停及恢复请求返回 200 且 `enabled` 按预期切换。内联脚本通过 `node --check`。 |
| 真实 RSS 自动请求 | BLOCKED（当前网络） | 启动后未触发手动请求，`GET /api/health/providers` 记录美联储 RSS 请求超时（`URLError: <urlopen error timed out>`），新闻仍为 0 条。此前真实手动拉取记录保留。 |
| 其余 P0-A | 待完成 | A4 延后。A3 权利审计、A5 GDELT／多源、A6/A7/A8 仍待交付。需要人工操作的事项见 [清单](manual-setup.md)。 |
