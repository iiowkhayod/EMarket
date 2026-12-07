# EMarket 开发交接

交接日期 2026-12-07。以 [GitHub 仓库](https://github.com/iiowkhayod/EMarket) 的 `main` 为开发基线。当前进度为 **P0-A 官方新闻采集切片**。项目面向个人投资辅助，从全球新闻追踪可能受影响的沪深北 A 股，最终以带来源的影响解释和前瞻模拟复盘验证价值。

## 当前代码与证据

| 内容 | 位置和现状 |
|---|---|
| 服务与页面 | [backend/app/main.py](../backend/app/main.py) 启动本地 HTTP 服务。页面可触发美联储官方 RSS 拉取，并读取新闻列表和最近一次采集健康状态。 |
| 存储与时间 | 默认 SQLite 文件 `market.db`，可用 `MARKET_DB` 覆盖。以规范化 URL 去重并保留首次采集时间，页面显示 UTC。SQLite 是临时开发存储。 |
| 已有证据 | [阶段验收](acceptance.md) 记录此前真实 RSS 两次拉取及去重。交接复跑 `python -m pytest backend/tests -q`，两项通过，覆盖 RSS 解析、幂等和危险链接拒绝。 |
| 权限与限制 | [来源审计](provider-audit.md) 和 [已知限制](limitations.md)。美联储 RSS 内容使用范围仍待核验，GDELT 曾做单次访问测试，A 股披露、证券主表、交易日历与行情仍待接入。 |

[README](../README.md) 提供本地启动、测试和手动验证步骤。[PRD](../Market_Intelligence_PRD.md) 第 4 节定义数据接入和时间语义，第 11 节定义阶段门槛。[架构决策](architecture.md) 记录临时标准库服务与 SQLite 的由来。

## 下一轮交付

1. 从 [A3 来源审计](../tasks/todo.md) 开始。优先核验 P0 新闻、A 股公司披露、证券主表、交易日历与日线。记录每个计划端点的字段、时间含义、频控、账号权限、费用、可保存内容和依据，并标出阻塞范围。公开访问与允许持久化分别核验，GDELT 的 `seendate` 按索引观测时间处理。需要账号权限、付费或额外授权时，列出具体缺口和最小权限需求。
2. 根据已确认的数据契约推进 A4。交付 PostgreSQL、Alembic、Compose 和无真实凭据的示例配置，验证空库启动、迁移及回滚。当前宿主此前缺少 Docker，接手时重新检查。外部凭据挂起期间可推进成熟的数据契约和独立基础设施，用明确标识的 fixture 验证适配器。
3. A5 延续已验证的官方 RSS 行为，完善后台采集、幂等、错误与健康状态。A6、A7 分别交付披露和证券资料、行情和交易日历。每项都记录测试证据、真实调用结果或具体阻塞。
4. 按 [验收矩阵](acceptance.md) 完成 A8，再进入 P0-B。P0-A 尚缺的验收包括新环境启动、真实源和原始证据展示、断网／限流／密钥缺失处理、交易日历。Mock 通过只证明本地契约。

## 接手提示词

> 你接手的是 `https://github.com/iiowkhayod/EMarket.git`。从 `main` 开始，在新任务分支（例如 `p0-a/provider-audit`）继续已有代码。先读 `AGENTS.md`、`README.md`、`docs/handoff.md`、`tasks/todo.md`、`docs/acceptance.md`，以及 PRD 第 4、11、12 节。先复跑 `python -m pytest backend/tests -q` 并启动当前 RSS 切片，记录实际可复现范围。
>
> 第一轮交付 A3 数据源审计和独立可执行的下一步。优先解决 A 股披露、证券主表、行情和交易日历的权限与接口证据，同时核验 P0 新闻源。把缺密钥、缺授权、接口失败及其影响逐项写入 `docs/provider-audit.md` 和 `docs/acceptance.md`。按验收证据更新 `tasks/todo.md`。从已有代码迭代，满足 A4 依赖后继续基础设施。确认阻塞范围后，继续可以独立实现和验证的工程工作。P0-A 通过阶段验收后再做 P0-B。
>
> 提交前检查 `git diff --cached` 与测试结果。通过任务分支和 PR 交付，说明基线、改动、复现命令、PASS／FAIL／BLOCKED、需用户批准的事项与下一步。仓库只包含源码、配置样例与工程文档，密钥、账户信息、运行数据库和第三方内容缓存留在本地。付费、额外数据授权、实盘和外网部署由用户批准。
