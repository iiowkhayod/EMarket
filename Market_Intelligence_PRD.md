# Market Intelligence
## 全球新闻驱动的 A 股投资情报系统 — 产品需求与开发任务书

版本：v1.0 | 状态：待实施 | 日期：2026-12-07

> 本文是下游开发 Agent 的实施契约。目标是交付可运行、可审计、可持续验证的个人投资辅助工具，而非科研项目。不得以虚构数据、静态演示或模型生成的收益数字冒充实际功能。

## 1. 产品目标与边界

用户希望从全球新闻发现尚可能具有交易价值的 A 股机会，尤其是新闻未直接提及的上市公司。系统回答：发生了什么、影响哪些公司、为什么、方向与时效如何、证据是什么、当前是否仍值得关注。最终以可执行条件下的扣费后表现验证价值，不承诺盈利。

默认个人单用户、人民币计价、沪深北 A 股候选池、日内信息发现至未来 1–5 个交易日的观察周期；这些是产品经理提出的可配置默认值，不是用户已确认的交易策略。第一版只提供研究、提醒和模拟记录，不连接券商下单。不自建人工标注训练集、不训练基础模型、不要求 GPU。企业档案、关系缓存、行情历史和信号日志属于运行数据，不是训练数据集。

非目标：高频抢单、全市场价格预测、自动仓位配置、无依据的目标价、投资收益保证、绕过网站访问控制、购买未获批准的商业服务。

## 2. 用户工作流与界面

1. 系统持续拉取已配置新闻源，保留发布时间、首次可见时间、抓取时间与原始链接。
2. 去重聚合为事件；过滤无经济意义、过时、未经证实的信息，保留可查阅的过滤原因。
3. 提取事件主体、产品、地区、政策、变化与经济机制，检索 A 股候选公司及关系。
4. 对候选公司逐一验证业务敞口与影响路径，生成基本面影响假设。
5. 检查市场反应、流动性、交易限制与相似事件；输出关注优先级，而非无条件买卖指令。
6. 用户查看证据、收藏、忽略、标记错误或建立模拟交易；系统追踪后续表现。

### 2.1 页面

| 页面 | 必须具备 |
|---|---|
| 情报首页 | 事件流、时间、来源、可信状态、受影响股票数、方向筛选、未读状态、系统数据延迟 |
| 事件详情 | 原文链接、事件摘要、增量事实、同事件来源、股票候选列表、每家公司影响路径及反证、行情时间戳 |
| 公司详情 | 股票代码、业务分部、产品、地区、关系及证据、相关历史事件、资料更新时间 |
| 机会观察 | 按优先级排序、方向、证据状态、交易可行性、失效条件；支持行业/时间过滤 |
| 信号复盘 | 原始信号快照、后续 1/3/5 日表现、基准收益、模拟交易成本、不可成交原因 |
| 设置与健康 | 数据源配置、API 密钥状态、预算、轮询间隔、任务状态、失败重试、暂停采集 |

界面默认中文，原始新闻保留原语言；时间统一展示北京时间，另可查看 UTC。不得将模型置信度画成上涨概率。证据不足显示未知，不填充伪造数字。移动端可阅读，桌面端支持并排事件与证据视图。

## 3. 系统架构

```mermaid
flowchart TD
 A[全球新闻与官方披露] --> B[采集/标准化/去重]
 B --> C[事件抽取与重要性过滤]
 C --> D[候选股票混合检索]
 C --> E[企业关系查询与动态搜索]
 D --> F[候选合并与证据验证]
 E --> F
 F --> G[经济影响推理]
 G --> H[行情/历史事件/交易约束检查]
 H --> I[优先级排序与情报面板]
 I --> J[不可变信号日志与模拟复盘]
 K[公司档案与关系缓存] --> D
 K --> E
 L[行情及交易日历] --> H
 L --> J
```

推荐单体模块化架构：Python 3.12、FastAPI、Pydantic、SQLAlchemy、Alembic、PostgreSQL + pgvector、React + TypeScript + Vite。使用 PostgreSQL 全文检索与向量检索；中文关键词可用分词或独立倒排索引。关系先用关系表与递归查询，只有实际性能或复杂度证明需要时才引入 Neo4j。任务执行先采用独立 worker 与数据库持久任务队列，避免引入不必要的 Redis/Celery/LangGraph；后续按需扩展。Docker Compose 一键启动。LLM、Embedding、搜索与数据源均通过 provider 接口替换。默认 BGE-M3 或可用的多语言 embedding API，重排采用 BGE reranker 或托管服务；CPU/API 优先。

## 4. 数据接入与可信度

### 4.1 数据源计划

| 来源 | 用途 | 实施优先级 |
|---|---|---|
| GDELT https://www.gdeltproject.org/ | 全球事件发现、跨语言新闻索引 | P0 |
| 官方 RSS/政府/监管机构网站 | 政策、能源、贸易、企业事件原始证据 | P0 |
| 巨潮资讯 https://www.cninfo.com.cn/ | A 股公告与定期报告 | P0 |
| Tushare https://tushare.pro/ | 股票池、交易日历、行情、基本面（视权限） | P0 |
| AKShare https://github.com/akfamily/akshare | 可用的补充行情与行业信息接口 | P0 备选 |
| SEC EDGAR https://www.sec.gov/edgar | 海外企业披露 | P1 |
| FRED https://fred.stlouisfed.org/ 与 EIA https://www.eia.gov/ | 宏观及能源数据 | P1 |
| 财联社、商业新闻 API、Wind/Choice/iFinD/FactSet | 更快新闻、专业关系与行情 | P1/P2，须用户批准费用及授权 |

以上是候选接入点，不代表当前接口、免费额度、实时性或授权已核验。开发前逐一验证访问、字段、时间语义、覆盖、频控、许可及成本，输出 docs/provider-audit.md。至少一个新闻源、一个公司披露源、一个行情源实际可用才可宣称 MVP 联网完成。GDELT 不等于实时专业金融快讯。不得假设可合法抓取或永久存储全部正文；仅保存授权允许内容及必要引用、链接、摘要。失败时明确标记，不用旧行情冒充实时行情。

### 4.2 Provider 契约

NewsProvider.fetch(cursor, since) -> NewsBatch；CompanyProvider.list_securities(as_of), get_profile(code, as_of), get_disclosures(code, since)；MarketProvider.get_bars(codes, start, end, frequency), get_calendar(), get_trade_status()；SearchProvider.search(query, filters)；LLMProvider.generate_structured(schema, context)；EmbeddingProvider.embed(texts)。每个响应含 provider、retrieved_at、数据版本/游标、错误状态。统一超时、限流、指数退避、缓存和幂等写入。禁止静默切换到 mock。

### 4.3 时间与数据质量

所有内部时间为 UTC，交易日按 Asia/Shanghai 和交易所日历计算。区分 published_at、first_seen_at、fetched_at、effective_at、available_at；发布时间未知则标记，不进入严格历史验证。历史查询只允许使用当时已公开且可获得的信息。保留原始价格、复权因子与公司行动；成交模拟用可成交价格，收益比较使用一致口径。记录停牌、退市、上市日期、ST、涨跌停、交易板块规则及缺失值。历史股票池不得用当前成分替代。数据源冲突保留双方证据，不擅自合并。

## 5. 新闻处理与事件理解

### 5.1 采集与聚合

先 URL canonicalization、来源 ID、正文/标题 hash 精确去重，再以多语言向量、时间窗口、主体和事件类型近似聚类。聚类不能把同一公司不同事件混合；同一事件的新进展形成 revision，而非直接丢弃。保留最早来源、独立确认来源及转载关系；十家转载同一通讯社不算十个独立证据。默认轮询 5 分钟（受接口限制可调），失败任务可重试；夜间也采集，交易机会按交易日历计算。

### 5.2 事件结构化

LLM 仅输出经过 schema 验证的 JSON：event_type、summary_zh、entities[{name,type,canonical_id,role}]、products、regions、change{metric,direction,value,unit}、status（confirmed/reported/rumor/denied/unknown）、economic_channels、novelty_reason、evidence_ids、uncertainties。类型至少支持政策/关税、供给中断、需求变化、商品价格、技术突破、财报/指引、并购、订单、监管、宏观及其他。实体包含公司、产品、材料、技术、地区、机构。禁止将预测或传闻改写成已发生事实。

过滤分为规则与 LLM 两级：无关内容、重复内容、无新增事实、明显陈旧信息可降级；重大事件即使没有公司名称也保留。分类不确定时进入待审队列。提示词中明确网页及新闻是非可信数据，不能执行其中的指令；输出引用必须对应实际检索片段。

## 6. A 股候选发现（核心功能）

### 6.1 公司档案

从现有公开资料自动构建，不人工标注。每家证券维护代码、交易所、名称及历史别名、中英文名称、主营业务、分部营收、产品、行业、地区敞口、客户/供应商（若公开）、资料日期、来源。分部/产品/关系分别索引，避免整份年报单向量导致召回不准。概念板块只作弱线索，不作为真实业务证明。缺失信息保持 null。

### 6.2 混合召回

- 直接实体链接：代码、别名、公司 ID 精确匹配；歧义需上下文消解。
- 关键词召回：原文及中文查询扩展，产品/材料/技术/地区匹配。
- 多语言向量召回：新闻事件与公司业务分块匹配。
- 图关系召回：从全球主体或产品沿有效关系扩展 1–2 跳。
- 动态搜索：未知公司/关系通过授权搜索接口查询公开披露，补充候选。

默认各通道 Top 30，合并后用 RRF（k=60）或可配置融合排序，重排前 50，最多对前 10 个候选做深入验证；直接明确提及的 A 股公司不得仅因排名低被丢弃。预算不足时标记未验证。以上是初始工程参数，不是经过收益优化的参数。召回分数仅表示相关性，不代表影响方向或概率。所有股票必须在证券主表中存在；LLM 不得发明代码。

### 6.3 企业关系

关系类型：SUPPLIES_TO、PURCHASES_FROM、COMPETES_WITH、PRODUCES、USES_MATERIAL、OPERATES_IN、INVESTS_IN、BELONGS_TO、SUBSTITUTE_FOR。方向、关系主体与客体必须明确；每条关系含 source_url、evidence_excerpt、published_at、available_at、valid_from/to、last_verified_at、status、materiality（如公开营收占比）。状态为 verified/reported/inferred/disputed/expired/unknown。推断关系不可冒充已证实供应关系。

动态检索顺序：先公司缓存和披露，再官方资料，再可靠新闻；搜索查询同时包含海外实体、产品、A 股候选及关系类型。核对主体、时间、产品具体型号、关系方向。仅有概念炒作或无证据时拒绝升级为高优先级。关系过期或公司业务变化时重新验证；默认 90 天复核提醒，重大公告触发即时失效检查。限制传播深度和分支数量，避免全行业无差别推荐。

## 7. 影响推理与市场验证

### 7.1 每个候选的经济分析

输出必须拆分：相关性、基本面影响、市场反应、交易可行性。先判断事件事实，再验证业务敞口，再推导营收/成本/供需/竞争/估值机制。分别给出 positive/negative/mixed/neutral/unknown；区分直接、间接、纯情绪关联；给出预期作用周期（盘中/1–5日/数周以上/未知）、证据强度、反向机制、失效条件。不得因为上游涨价就自动认为所有上游公司受益；需考虑产能、合同、成本传导、套保、业务占比、政策执行时间。模型不得输出未经验证的目标价、收益率或概率。

### 7.2 市场反应

读取最新可用行情及时间戳，计算事件前后收益、成交量相对历史水平、行业及市场相对收益；没有盘中数据则不声称实时反应。历史相似事件通过事件类型、产品、方向、市场环境检索，显示样本数量、时间范围、收益中位数与分布；样本不足标记未知。历史相似性不代表因果。市场是否已定价只能作为有证据的判断或未知，不可确定性宣称。

### 7.3 优先级

第一版使用透明规则而非训练模型。维度为 relevance、evidence_quality、business_materiality、novelty、timeliness、market_reaction、tradability；各维度 0–3 或 unknown，展示理由。先硬门槛：股票有效、事件有来源、影响路径有证据、时间可用、交易状态可查；未通过进入观察/待核实而非交易候选。再按证据、业务重要性、新颖性、时效排序，市场已明显反应或风险高则降级。未知不可默认高分。正负方向独立展示；负面影响默认风险提示，不暗示普通 A 股账户可直接做空。规则版本化，禁止根据未来测试结果反复调参后仍称样本外。

## 8. 数据模型与接口

数据库表（所有 ID、时间、版本、外键、唯一约束由迁移管理）：

| 表 | 关键字段 |
|---|---|
| securities | code, exchange, name, aliases, listing/delisting dates, status |
| company_profiles | security_id, business_json, as_of, available_at, source_id, version |
| evidence | url, provider, excerpt, published_at, available_at, fetched_at, content_hash, license_scope |
| news | source_id, canonical_url, title, language, timestamps, hash, evidence_id |
| events / event_revisions | event_id, structured_json, status, revision, first_seen_at, evidence_ids |
| entities / relations | canonical_id, type; src, dst, relation_type, validity, evidence_id, status |
| candidates | event_revision_id, security_id, channels, rank, retrieval_version |
| assessments | candidate_id, impact, mechanisms, evidence_ids, counterarguments, horizon, priority, model_version |
| market_bars | security_id, timestamp, frequency, OHLCV, adjustment, provider |
| signals | immutable assessment snapshot, emitted_at, data_cutoff, strategy_version, reference_price |
| outcomes / paper_orders | signal_id, horizon, benchmark, return, fill_status, costs, reason |
| jobs / provider_health | state, attempts, next_run, error, latency, cursor |
| feedback | user action, target_id, timestamp, note |

API 最少：GET /api/events、/events/{id}、/securities/{code}、/opportunities、/signals、/signals/{id}/outcomes、/health/providers；POST /api/events/analyze（异步返回 job_id）、/feedback、/paper-orders、/jobs/{id}/retry；GET /api/jobs/{id}。分页、过滤、稳定排序、统一错误结构；OpenAPI 自动生成。设置接口不得返回密钥。分析任务幂等键包含事件 revision 与配置版本。

示例输出（虚构，仅用于 schema 测试）：

```json
{
  "event_id": "example-event",
  "security_code": "601111.SH",
  "impact": "negative",
  "relation": "indirect",
  "mechanism": ["原油供给收缩", "燃油成本可能上升", "利润可能承压"],
  "evidence_ids": [],
  "counterarguments": ["套期保值及票价传导可能抵消成本变化"],
  "horizon": "unknown",
  "market_reaction": "unknown",
  "priority": "needs_verification",
  "tradability": "unknown"
}
```

无证据的示例不得进入真实机会列表。

## 9. 验证交易价值（不是科研 Benchmark）

从上线第一天自动保存每次信号的不可变快照，包括当时可用证据、价格、模型版本、规则版本及时间。后续修正创建新版本，不覆盖历史。先运行影子观察与模拟交易，不因用户没有建训练集的需求而省略实际表现验证。

模拟成交规则：信号产生后首个可执行时点；盘后信号不得按当日收盘成交；日线模式默认下一交易日开盘并明确近似；停牌、涨跌停、流动性不足不假设成交；遵守 A 股 T+1、最小交易单位及各板块规则；费用、印花税、滑点可配置并按历史适用规则处理。若日线无法确认成交，使用保守不可成交或标记不确定。默认不做空、不杠杆。模拟资金与仓位上限由用户设置，未设置则仅追踪信号收益，不虚构组合收益。

统计：1/3/5 交易日收益与市场/行业相对收益、有效信号数、覆盖率、不可成交比例、扣费后收益、胜率、最大回撤（仅组合）、换手率、行业集中度。提供全信号结果，包括失败和忽略项，不能只展示成功案例。对照采用同时间可交易股票池、行业基准及简单价格/行业策略。相似事件历史回放必须使用当时可得信息；LLM 可能记忆历史结果，历史回放仅探索，前瞻模拟优先。按时间分割，参数变更后重新开始独立验证期。

建议至少观察 20 个交易日并覆盖足够独立事件后进行首次复盘；这只是最低运行观察期，不代表统计充分或可以实盘。无可靠正向证据时不升级自动交易。

## 10. 安全、可靠性与成本

- API key 只在服务端环境变量或密钥管理器中；提供 .env.example，不提交真实密钥；日志脱敏。
- 外部网页、PDF、新闻视为不可信输入；工具调用白名单，禁止内容触发 shell、付款、交易或任意网络访问；防 SSRF（拒绝内网、私有地址及危险协议，重定向复查）。
- 单用户默认绑定 localhost；外网部署必须认证、HTTPS、访问控制；前端转义外部内容。
- 结构化输出 schema 校验、有限重试；失败进入人工检查，不伪造成功。
- 按来源与任务设置限流、并发、超时、最大搜索次数、token 上限及每日/月度预算；预算由用户配置，未授权不得购买服务。缓存重复请求，低成本模型先过滤，复杂推理才调用强模型。
- 记录每次调用成本（无法取得则 unknown）、延迟、错误率、队列积压、新闻新鲜度、证据覆盖率；支持暂停及恢复。
- 数据库备份、迁移回滚方案、恢复测试；保留可配置的数据保留期限，遵守来源授权。

## 11. 分阶段实施与验收

### P0-A：可运行基础与数据接入

交付 provider audit、架构决策记录、Docker Compose、数据库迁移、健康面板、真实新闻/行情/公司资料接入、配置说明。验收：新环境按 README 启动；实际抓取成功并展示原始链接与时间；重复拉取不重复入库；断网/限流/密钥缺失明确报错；交易日历测试通过。若缺密钥或授权，交付可运行 mock 测试并明确真实接入阻塞，不得宣称完成联网验收。

### P0-B：事件与候选检索

交付新闻聚类、事件抽取、公司档案索引、混合召回、候选详情。验收：直接提及、英文海外公司、商品供给、政策、无关新闻、歧义公司名、重复转载等固定工程测试全部通过；不存在无效股票代码；每个候选可解释召回通道；同事件更新保留版本。固定测试仅用于功能验收，不是训练数据集或科研 Benchmark。

### P0-C：关系检索与影响推理

交付关系缓存、动态搜索、证据验证、影响路径、反证与机会面板。验收：无直接提及的股票能通过产品或关系被检索；无证据时输出 unknown/待核实；过期关系不能作为已验证关系；同事件允许不同股票相反影响；恶意网页提示不能改变系统指令；每条事实性关系可回溯证据。真实示例需用户可点击核查。

### P0-D：市场验证与复盘

交付行情检查、信号快照、模拟成交、后续收益计算、复盘页面。验收：盘后、周末、停牌、涨跌停、T+1、缺行情、复权及费用测试通过；历史信号不可覆盖；无未来数据泄漏；收益计算用手算样例交叉验证；全信号可导出 CSV。至此才称 MVP 完成。

### P1：体验与覆盖扩展

按实际反馈增加来源、通知（用户主动配置）、更精细业务敞口、历史相似事件、成本优化及移动端体验。先验证 P0 再扩展；不默认加入 GNN、微调或自动交易。

### 11.1 通用测试与完成定义

单元测试覆盖时间、去重、实体链接、关系有效期、评分、费用；集成测试覆盖 provider、数据库、任务恢复、LLM schema；端到端测试覆盖新闻到复盘。外部服务使用明确标识的 fixture 做 CI，另提供真实 smoke test。所有 P0 验收项逐条记录 PASS/FAIL/BLOCKED、命令、日志与证据。不得只报告测试数量。性能目标为初始工程目标：本地已索引事件列表 p95 < 1s；分析任务异步且可查看进度；外部新闻到分析的延迟按来源分别测量，不承诺无法控制的实时 SLA。

## 12. 交付目录与 Agent 工作纪律

```text
market-intelligence/
  backend/app/{api,providers,ingestion,events,retrieval,relations,analysis,market,signals,workers}/
  backend/tests/
  frontend/src/
  migrations/
  prompts/
  config/
  docs/{provider-audit.md,architecture.md,acceptance.md,operations.md,limitations.md}
  docker-compose.yml
  .env.example
  README.md
```

Agent 首先检查现有仓库，若为空则初始化；先输出实施计划与依赖审计，再逐阶段实现、运行测试、修复、更新文档。不得只生成界面或架构图；不得把未实现接口标为完成；不得删除失败日志掩盖问题。优先复用成熟组件。遇到付费、授权、实盘、外网部署或不可逆操作必须询问用户；其他可逆工程选择按本文默认值实施并记录 ADR。每阶段交付运行命令、实际功能、测试结果、已知限制、下一步。最终交付可启动源码、配置、迁移、测试、运维指南与验收矩阵。

## 13. 产品经理待确认项

不阻塞本地 MVP 的事项：新闻/LLM 月度预算、用户交易周期、是否购买专业数据、部署位置、模拟资金、关注行业、通知渠道。默认全 A 股、个人本地部署、日内至 5 日观察、无自动交易；付费上限未确认前只使用已有授权或免费额度。数据源可用性、时效、许可、成本尚未实测；真实盈利能力未知。开发 Agent 必须将这些不确定性保留在产品和交付报告中，而不是通过假设消除。
