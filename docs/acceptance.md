# 阶段验收（2026-12-07）

## P0-A 条目

| 条目 | 状态 | 证据或阻塞 |
|---|---|---|
| 环境、仓库检查 | PASS | 本机 Python 3.10.4 + pytest 9.2.0；便携 Git 2.56.1；Docker 命令不可用 |
| 官方 RSS 真实采集、链接及时间 | PASS | 2026-12-07 实际 `fetch()` 两次均返回 20 条；样例链接 https://www.federalreserve.gov/newsevents/pressreleases/other20261009a.htm，发布时间 2026-10-09T14:00:00+00:00，首次采集 2026-12-07T12:51:41.417561+00:00；网页端已实现按钮+列表渲染 |
| 重复拉取幂等 | PASS（该 RSS） | 同一临时库连续 `fetch()`：首次新增 20，第二次新增 0，最终 20 |
| 断网/限流/缺密钥 | 部分 | GDELT 429 限流已复现；POST `/api/fetch` 无 Origin 返回 403；东财被拒、Tushare 40101 已记录；统一 provider/限流/密钥管理尚未实现 |
| 交易日历 | BLOCKED（授权） | Tushare `trade_cal` 无 token → `40101 您上传Token！`；新浪 `klc_td_*.txt` 为混淆编码；见 provider-audit |
| 公司披露、行情真实接入 | 部分 PASS（审计） | 披露/证券主表/新浪/腾讯行情真实响应已捕获，字段与时间语义已离线 fixture 断言；A6/A7 provider 实现未做 |
| Compose、数据库迁移、新环境启动 | BLOCKED | 宿主无 Docker |
| provider audit、架构及配置文档 | PASS（优先源） | A3 优先源（披露/主表/行情/日历）逐项完成；ADR-002/003 已补，`.env.example` 配置说明已加；SEC/FRED/EIA 等 P1 源未做 |

## A3 数据源审计（2026-12-07 实测，分三类记录）

### 真实响应（真实接入）
- 巨潮披露：`POST hisAnnouncement/query` 单日 `totalAnnouncement=1604`、`hasMore=true`、`totalpages=534`；样例 `000797 中国武夷` 公告 `announcementId=1225710436`、`adjunctUrl=finalpage/2026-12-05/1225710436.pdf`、`adjunctType=PDF`；PDF 全文 HEAD 200（约 162 KB）。
- 证券主表：`szse_stock.json`（UTF-8，593632 字节）6271 条，`A股` 6193 / `B股` 77 / `CDR` 1；`bj_stock.json` 200；`sse_stock.json` 404。
- 新浪行情：`hq.sinajs.cn/list=sh600000,sz000001`（需 Referer）→ 浦发银行现价 10.42、昨收 10.41、日期 2026-12-07、时间 15:34:58、状态 00；平安银行现价 12.18。
- 腾讯行情：`qt.gtimg.cn/q=sh600000,sz000001` → 浦发银行现价 10.42、昨收 10.41、今开 10.39、时间戳 20261207161453、货币 CNY。
- GDELT：`doc/doc?query=oil` 返回 HTTP 429 `Too Many Requests`（限流复现）。
- 抓取层真实复验：经 `providers_client` 直连（非 mock）披露 total=1604、主表 6271 条、新浪 sh600000 现价 10.42、腾讯 600000 现价 10.42 时间戳 20261207161453、Tushare 空 token 抛 ProviderAuthError——与 fixture 断言一致。

### fixture 测试（离线可复现）
- 真实快照存于 `backend/tests/fixtures/`：`cninfo_announcement.json`、`cninfo_stock_master_slice.json`、`sina_quotes.txt`、`tencent_quotes.txt`、`tushare_trade_cal_no_token.json`。
- 解析契约实现于 `backend/app/providers.py`（纯函数，无网络/无库副作用），断言于 `backend/tests/test_provider_fixtures.py`（6 项：披露时间语义、披露字段+相对链接归一化、证券主表字段+分类、新浪行情字段+北京时间、腾讯行情字段+北京时间戳、Tushare 缺 token 契约）。
- 抓取层实现于 `backend/app/providers_client.py`（urllib，15s 超时；Tushare 空 token/40101 抛 `ProviderAuthError`），断言于 `backend/tests/test_provider_clients.py`（6 项：把 fixture 文本 re-encode 回 wire 编码 GB18030/GBK/UTF-8 后喂给解码路径）。
- 全量 `python -m pytest backend/tests -q` → **14 passed**（既有 2 + fixture 6 + client 6）。

### 授权阻塞
- Tushare Pro：未注册/无 token，`trade_cal` 返回业务错误 `{"code":40101,"msg":"您上传Token！"}`；股票/行情接口同样需 token，未实测。
- 东财 `push2.eastmoney.com`：本主机连接被重置，未获得字段与许可信息。
- 新浪交易日历：`klc_td_sh.txt`/`klc_td_sz.txt` 为混淆编码，不可直接解析。
- 新浪/腾讯行情：为未公开接口，无官方许可；行情数据版权与分发条款未核验，商用/再分发前必须核验。
- 交易日历整体：当前无已授权的直接可用源（需 token 或解码），继续工程可做的是 A4/A5 与 fixture 层，已通过 provider 解析层向前推进。

## 交接复验（2026-12-07）

- 本机用 Python 3.10.4，`python -m pytest backend/tests -q` 复验为 2 passed，新增 fixture 测试后为 8 passed，加入客户端层测试后为 14 passed。
- 用临时 SQLite 和本机 HTTP 服务复验：GET `/`、`/api/news`、`/api/health/providers` 均 200，初始为空。
- 交接记录曾出现 POST `/api/fetch` 网络超时 502；本次复验未复现，两次 fetch 均 200 并各插入 20/0 条，成功拉取与幂等均已确认。

## 交付与推送（2026-12-07）

- 任务分支 `p0-a/provider-audit` 基于交接提交 `cd476c8` 创建，提交依次为：`6e82c80`（A3 审计 + 离线 fixture + 解析层）、`202c1d0`（推送阻塞记录）、`8c8cc21`（抓取层 + 客户端测试 + 文档，全量 14 passed）、`a99436e`（记录推送成功），随后追加「配置化 + ADR」提交（`RSS_FEED`/`HOST`/`PORT` 环境变量化 + `.env.example` + ADR-002/003，回归仍 14 passed）。
- 初次推送被拒：`Permission to iiowkhayod/EMarket.git denied to zlg-git73`。用户授予写权限后，`git push -u origin p0-a/provider-audit` 成功，远端提示 `[new branch]` 并给出 PR 地址 https://github.com/iiowkhayod/EMarket/pull/new/p0-a/provider-audit 。
- 复现命令：`python -m pytest backend/tests -q`（14 passed）；配置验证：`PORT=9999 python ...` 导入 main 后 `PORT=9999`、Origin 校验随端口派生。下一步：在 GitHub 打开 PR 并等待合并；P0-A 剩余项 A4/A5/A6/A7/A8 受 Docker/PostgreSQL 缺失与数据源授权（Tushare token、行情许可）阻塞。

P0-B、P0-C、P0-D：未开始。无收益或盈利能力证据。
