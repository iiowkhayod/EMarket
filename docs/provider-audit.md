# 数据源与依赖审计

此表不是法律意见；未核实的权利或具体账号权限不视为授权。当前仅单次测试公开访问，未测试长期可靠性、完整覆盖或所有限额。fixture 与真实接入分开验收：真实响应快照存于 `backend/tests/fixtures/`，离线可复现的解析契约测试见 `backend/tests/test_provider_fixtures.py`（本机 `python -m pytest backend/tests -q` → 8 passed，含既有 2 项）。

## 总表

| 来源 | 可用性 | 授权 / 费用 | 时间语义 | 可保存范围 | 状态 |
|---|---|---|---|---|---|
| 巨潮资讯 · A股披露 | 真实请求 200，公开无 token | 免费公开，无 SLA；批量/爬取条款与频控未核验 | `announcementTime` = 公告日期当天北京午夜（epoch 毫秒，仅日期精度） | 元数据（代码/名称/标题/日期/相对链接/类型）可保存；PDF 全文版权需另核验 | 已实测 + fixture |
| 巨潮资讯 · 证券主表 | `szse_stock.json` 200（UTF-8，593 KB，6271 条） | 免费公开 | 静态快照，无时间戳/版本，需自记抓取时间 | 代码/名称/拼音/分类/orgId 可本地保存 | 已实测 + fixture |
| 行情 · 新浪 | `hq.sinajs.cn` 200（需 Referer，GB18030） | 未公开 API，无官方许可；行情数据许可未核验 | 日期 + 北京时间 `HH:MM:SS`，状态码 `00` 正常 | 快照可临时保存，分发/商用条款未核验 | 已实测 + fixture |
| 行情 · 腾讯 | `qt.gtimg.cn` 200（GBK，`~` 分隔） | 未公开 API，无官方许可 | 北京时间 `YYYYMMDDHHMMSS`，货币 `CNY` | 同上 | 已实测 + fixture |
| 行情 · 东财 | push2/push2delay 连接被重置 | 未知 | 未知 | 未知 | BLOCKED（本主机被拒） |
| 交易日历 | Tushare 需 token；新浪日历混淆编码 | Tushare 需注册/积分；新浪日历需解码 | 交易所休市安排，需与官方公告核对 | 日期列表可保存 | BLOCKED（授权 + 解码） |
| GDELT DOC 2.0 | 复验返回 429 限流 | 项目条款与出版者权利分开核验 | `seendate` 非原文发布时间 | 标题/链接可保存 | 限流复现 |
| 美联储官方 RSS | 真实抓取 20 条成功 | 公开 feed，全文保存条款未核验 | `pubDate` 转 UTC | 当前仅标题和链接 | 已实测（见验收） |

## A 股披露 · 巨潮资讯 cninfo

- 接口：`POST http://www.cninfo.com.cn/new/hisAnnouncement/query`，`Content-Type: application/x-www-form-urlencoded`。
- 必带头：`User-Agent`、`Referer: http://www.cninfo.com.cn/new/commonUrl/pageOfSearch?url=disclosure/list/search`、`X-Requested-With: XMLHttpRequest`（缺 Referer 会被拒）。
- 参数：`pageNum`、`pageSize`、`column`（`szse`/`sse`）、`tabName=fulltext`、`stock`（如 `000797,gssz0000797`）、`seDate=YYYY-MM-DD~YYYY-MM-DD`、`sortName`/`sortType`、`isHLtitle=true`。
- 真实响应（2026-12-07，单日）：`totalAnnouncement=1604`、`totalRecordNum=1604`、`hasMore=true`、`totalpages=534`。样例字段：`secCode`、`secName`、`orgId`、`announcementId`、`announcementTitle`、`announcementTime`、`adjunctUrl`（相对路径）、`adjunctSize`（KB）、`adjunctType`（PDF）、`columnId`、`pageColumn`（`SZZB`/`SHZB`）、`announcementType`（层级编码）、`shortTitle`、`tileSecName`。
- 时间语义：`announcementTime=1796400000000`（毫秒）= `2026-12-04T16:00:00Z` = `2026-12-05 00:00:00+08:00`，即“披露日期当天的北京午夜”，只有日期有意义，非精确披露时刻。fixture 断言见 `test_cninfo_announcement_time_is_beijing_midnight`。
- PDF 全文：`adjunctUrl` 相对 `http://static.cninfo.com.cn/`，实测 HEAD 200 `application/pdf`（约 162 KB）可公开下载。
- 已知问题：`column=szse` 与 `column=sse` 返回相同混合结果，`column` 疑似不区分市场；需按 `pageColumn`/`orgId` 自行区分。
- 授权/费用：免费公开，无 token；批量采集频控与 robots/服务条款未核验，接入前需测试。可保存范围：披露元数据可本地保存；PDF 全文版权待核验，当前仅保存链接和元数据。

## 证券主表 · 巨潮资讯 cninfo

- 接口：`GET http://www.cninfo.com.cn/new/data/szse_stock.json`（UTF-8，593632 字节）。
- 字段：`code`、`pinyin`、`category`（`A股`/`B股`/`CDR`）、`orgId`、`zwjc`（中文简称）。
- 真实数据：`stockList` 6271 条，其中 `A股` 6193、`B股` 77、`CDR` 1。名称有误导性：该文件实为全 A 证券主表（含 600xxx 沪市、000/002/300 深市、退市/ST 标记、CDR、B 股），并非仅深市。
- 其他端点：`bj_stock.json`（北交所）200（58126 字节）；`sse_stock.json` 404。
- 时间语义：静态快照，响应无版本/时间戳字段，接入时必须自行记录抓取时间。
- 授权/费用：免费公开。可保存范围：代码/名称/拼音/分类/orgId 可本地保存；不含财务或行情数据。

## 行情 · 新浪 hq.sinajs.cn

- 接口：`GET https://hq.sinajs.cn/list=sh600000,sz000001`，必带 `Referer: https://finance.sina.com.cn/`（否则 403），编码 GB18030。
- 字段（逗号分隔）：0 名称、1 今开、2 昨收、3 现价、4 最高、5 最低、8 成交量(股)、9 成交额(元)、30 日期 `YYYY-MM-DD`、31 时间 `HH:MM:SS`、32 状态（`00` 正常）。
- 真实响应（2026-12-07 收盘后）：`sh600000` 浦发银行 现价 10.42、昨收 10.41、时间 `15:34:58`、状态 `00`；`sz000001` 平安银行 现价 12.18。收盘后仍返回当日最后快照。
- 时间语义：日期 + 北京时间，为交易所收盘后的最后快照；非历史日线。
- 授权/费用：免费但为未公开接口，无官方许可或 SLA；行情数据版权与分发条款未核验，商用/再分发前必须核验。

## 行情 · 腾讯 qt.gtimg.cn

- 接口：`GET https://qt.gtimg.cn/q=sh600000,sz000001`，编码 GBK，`~` 分隔。
- 字段：0 市场标志（`1` 沪 / `51` 深）、1 名称、2 代码、3 现价、4 昨收、5 今开、6 成交量(手)、30 北京时间戳 `YYYYMMDDHHMMSS`、82 货币 `CNY`。
- 真实响应（2026-12-07）：`sh600000` 现价 10.42、昨收 10.41、今开 10.39、时间戳 `20261207161453`、货币 `CNY`。
- 时间语义：北京本地时间戳（`YYYYMMDDHHMMSS`），收盘后仍返回最后快照。
- 授权/费用：同新浪，未公开接口，许可未核验。

## 行情 · 东财 push2.eastmoney.com

- `http/https` 及 `push2delay` 端点在本主机均连接被重置（无法建立 TLS/连接），判定为当前网络环境被拒。未获得字段与许可信息，状态 BLOCKED。需换网络或改用有授权的源。

## 交易日历

- Tushare Pro：`POST http://api.tushare.pro`，`api_name=trade_cal`。无 token 返回 HTTP 200 业务错误 `{"code":40101,"msg":"您上传Token！"}`（`request_id` 空、`data` null）。需注册账号并配置 token/积分，[积分权限](https://tushare.pro/document/2?doc_id=290) 显示部分免费，[个人服务协议](https://tushare.pro/document/1?doc_id=405) 限非商业个人查看。状态：BLOCKED（授权）。
- 新浪日历：`https://finance.sina.com.cn/realstock/company/klc_td_sh.txt` 与 `klc_td_sz.txt` 均 200，但 body 为 `var datelist="LC/AAApND..."` 混淆编码，不可直接解析，需 AKShare 的解码逻辑。状态：BLOCKED（编码），可继续的工程方向是复现解码或改用交易所官方日历。
- 结论：交易日历当前无已授权的直接可用源。备选 AKShare `tool_trade_date_hist_sina`（数据限学术研究，见下），仍需与交易所官方休市公告交叉核对。

## GDELT DOC 2.0（复验）

- 复验 `https://api.gdeltproject.org/api/v2/doc/doc?query=oil&mode=artlist&maxrecords=3&format=json` 返回 HTTP 429 `Too Many Requests`，证实存在限流，需退避与重试策略。`seendate` 不是确定的原文发布时间。项目条款与原始出版者权利应分开核验，[项目条款](https://www.gdeltproject.org/about.html#termsofuse)。

## 其他来源

- 美联储官方 RSS：真实抓取成功（见 `docs/acceptance.md`）。
- Tushare Pro：除日历外，股票、行情接口同样需 token，本次未实测（未注册/付费/配置密钥）。
- AKShare：未安装或调用；[代码 MIT](https://github.com/akfamily/akshare/blob/main/LICENSE) 与数据权利分开；[官方声明](https://github.com/akfamily/akshare/blob/main/docs/special.md) 限定接口和数据学术研究、不可商用，本实际投资应用不将其当作已授权行情来源。
- SEC、FRED、EIA：P1，尚未做接口 smoke、频率或字段验证；许可、密钥、费用、保留范围待逐项核验。
- 财联社及商业数据商：未连接；成本、条款和授权未知，须用户批准后才可购买或使用需授权服务。

## 软件组件

临时切片仅用 Python 标准库。本机复验环境为 Python 3.10.4 + pytest 9.2.0（`python -m pytest backend/tests -q` → 14 passed）；README 所述 Python 3.13 未在本机 PATH 中发现，以实际测试环境为准。抓取层为 `backend/app/providers_client.py`（urllib，15s 超时，Tushare 空 token/40101 抛 `ProviderAuthError`），解析层为 `backend/app/providers.py`（纯函数，无网络副作用），分别由 `backend/tests/test_provider_clients.py` 与 `backend/tests/test_provider_fixtures.py` 断言。FastAPI、Uvicorn、Alembic 和 psycopg 未安装；SQLAlchemy 可导入，Docker 命令不可用。PRD 推荐的 Python 3.12、FastAPI、Pydantic、SQLAlchemy、Alembic、PostgreSQL/pgvector、React、Vite、模型组件的具体版本、许可证、镜像、成本及可用性尚未完成逐项审计，不将其视为已验收。
