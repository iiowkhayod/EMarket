# 数据源与依赖审计（初版，2026-12-07）

此表不是法律意见；未核实的权利或具体账号权限不视为授权。当前仅单次测试公开访问，未测试长期可靠性、完整覆盖或所有限额。

| 来源 | 可用性与时间 | 授权、成本和决定 |
|---|---|---|
| 美联储官方 RSS | `https://www.federalreserve.gov/feeds/press_all.xml` 已有手动请求 HTTP 200 记录，两次各返回 20 条。RSS pubDate 转 UTC，首次抓取时间另记。自动请求的复验见验收记录。 | 官方 RSS 页面说明可用聚合器订阅，版权说明列明一般规则及第三方例外。应用只保存标题、链接和时间并标明来源。公开 feed 无密钥，官方 RSS 页面未列出固定调用频率。应用默认 15 分钟轮询并处理 429 与 `Retry-After`。[官方 RSS](https://www.federalreserve.gov/feeds/feeds.htm) · [版权说明](https://www.federalreserve.gov/disclaimer.htm) |
| GDELT DOC 2.0 | 实测 `query=oil&mode=artlist&maxrecords=5&format=json` HTTP 200 返回文章 URL/title/seendate；未检验完整覆盖和延迟。`seendate` 不是确定的原文发布时间。 | GDELT 项目和原始出版者权利应分开核验；限流和重试策略未验证，尚未集成。参考 [项目条款](https://www.gdeltproject.org/about.html#termsofuse)。不得把正文权利从索引权利推定。 |
| 巨潮资讯 | 尚未实测合规接口、字段、频次、时效和覆盖。 | 尚未核实 API、批量采集和存储授权或费用；不得绕过访问控制，未接入。 |
| Tushare Pro | 未有 token，股票、日历和行情接口尚未实测。 | [积分及权限](https://tushare.pro/document/2?doc_id=290) 显示部分非复权日线可用免费积分，但具体账号需要核验；[个人服务协议](https://tushare.pro/document/1?doc_id=405) 限制非商业及个人查看；其他接口可能有单独权限或费用。未注册、付费或配置密钥。 |
| AKShare | 未安装或调用；数据接口可能随上游变更。 | [代码 MIT](https://github.com/akfamily/akshare/blob/main/LICENSE) 与数据权利分开；[官方声明](https://github.com/akfamily/akshare/blob/main/docs/special.md) 限定接口和数据学术研究，不可商业使用。此实际投资应用不将其当作已授权行情来源。 |
| 家庭服务器 MySQL | 已只读验证三张表。上海与深圳日线分别来自 `gp_main_sh`、`gp_main_sz`，股票代码和名称来自 `gp_dmmc`。用户确认 `amount` 为成交额、`vol` 为成交量。日线 `date` 为 YYYYMMDD。更新时间、完整历史范围、单位、复权口径和交易日历待核实。 | 用户指定三表作为项目来源，应用只使用固定的查询。实际连接沿用本机直连。账号授权范围及上游留存条款待核验。请求按日期、市场和代码筛选，单次行数受限。 |
| SEC、FRED、EIA | P1，尚未做接口 smoke、频率或字段验证。 | 许可、密钥、费用、保留范围待逐项核验。 |
| 财联社及商业数据商 | 未连接。 | 成本、条款和授权未知；须用户批准后才可购买或使用需授权服务。 |

## 软件组件

临时切片仅用 Python 标准库；主机 Python 3.13.9，pytest 可用。FastAPI、Uvicorn、Alembic 和 psycopg 未安装；SQLAlchemy 可导入，Docker 命令不可用。PRD 推荐的 Python 3.12、FastAPI、Pydantic、SQLAlchemy、Alembic、PostgreSQL/pgvector、React、Vite、模型组件的具体版本、许可证、镜像、成本及可用性尚未完成逐项审计，不将其视为已验收。

## 2026-12-08 AKShare 小样本技术验证

AKShare 1.20.75 的上游域名根据本机安装包源码核对。代码采用 MIT 许可，AKShare 的数据使用条件及上游权利单独适用。本轮仅做本机技术验证，原始数据、日历缓存、回放结果和凭据均保存在本机。除分钟线已遇到限流外，以下来源均未核实稳定限额，也未核实生产采集、长期留存或再分发权利。接入生产前逐源核对范围。 [AKShare 数据使用声明](https://github.com/akfamily/akshare/blob/main/docs/special.md)

| 接口与上游 | 小样本结果 | 时点、频控与留存限制 |
|---|---|---|
| `calendar_trade_date_hist_sina`，新浪财经 `finance.sina.com.cn/realstock/company/klc_td_sh.txt` | `trade_date` 单列，8,797 行，1990-12-19 至 2026-12-31，重复、缺失和周末均为 0。 | 返回交易日期。当前按显式命令刷新本地实验缓存。超出缓存范围报错。 |
| `stock_industry_category_cninfo`，巨潮 `p_public0002` | 默认巨潮行业字典，294 个不同类目编码。字段为类目编码、类目名称、终止日期、行业类型、行业类型编码、类目名称英文、父类编码、分级。 | 是分类字典切片，不能据此确定完整历史版次和生效起点。 |
| `stock_industry_change_cninfo`，巨潮 `p_stock2110` | 000001 在请求范围 2020-01-01 至 2026-12-08 返回 4 条，变更日期覆盖 2020-03-16 至 2024-02-08。字段为新证券简称、行业中类、行业大类、行业次类、行业门类、机构名称、行业编码、分类标准、分类标准编码、证券代码、变更日期。 | 有日期粒度的变更字段，确切生效及当时可得时间待核。与默认巨潮字典直接按编码连接命中 0/4，需按分类标准及版次匹配，不能直接混用。 |
| `stock_notice_report`，东方财富 `np-anotice-stock.eastmoney.com` | 2026-09-30 单日样本 2,390 条，字段为代码、名称、公告标题、公告类型、公告日期、网址。2,390 条均有 HTTP(S) 网址。 | 网址是东方财富公告详情入口。发行人原始公告链接须进一步核对。日期无法用于同日盘中回放。单日探测无法确认完整历史覆盖。 |
| `stock_news_em`，东方财富搜索 `search-api-web.eastmoney.com` | 000001 返回 10 条，2026-10-24 09:26:18 至 2026-12-08 17:35:00，7 个日期。字段为关键词、新闻标题、新闻内容、发布时间、文章来源、新闻链接。10 条有 HTTP(S) 链接。 | 秒级发布时间，无时区和首次可得时间字段。代码仅来自查询关键词，无独立的证券代码列。链接是接口返回的文章入口，未逐条核验首发原文。样本范围不等于历史覆盖。 |
| `stock_zh_a_hist_min_em`，东方财富 `push2his.eastmoney.com` 的 `trends2/get` | 000001 单次 1 分钟调用被限流，字段、真实覆盖和 14:30 可得性均未取得。安装版请求的 `ndays=5` 是请求窗口。 | 频控已实际触发，正式限额待核。未重试。 |

长期回放需从现有服务器或授权终端补齐所有拟回放日的全股票池分钟记录，覆盖信号时点前两分钟，并包含可得时间。至少需要证券代码与市场、北京时间时间戳、价格、当日累计成交股数或可累计的逐分钟成交股数、当时可知的流通股数，以及每个信号日前至少 60 个交易日的日线收盘和最近 20 个交易日的成交量。若要评估收益，还需 T 日信号后入场报价、下一交易日指定退出时点报价、停复牌和涨跌停状态、费用及滑点口径。近期五日请求窗口不足以替代长期覆盖。

MySQL 检查可选依赖 [PyMySQL](https://github.com/PyMySQL/PyMySQL)，MIT 许可，客户端软件免费；TLS 参数见[官方文档](https://pymysql.readthedocs.io/en/latest/modules/connections.html)。此许可不授予行情数据使用权。

| 接口 | 上游与样本 | 限制 |
|---|---|---|
| `stock_zh_a_hist_min_sina`（1.20.76） | 新浪 `quotes.sina.cn` 的 `CN_MarketDataService.getKLineData`。源码请求 `datalen=1970`。实测返回 `day,open,high,low,close,volume,amount`，字段为字符串。使用 `adjust=""` 的不复权样本。 | 尚未核实频控和留存许可，仅本机技术验证。无首次可得时间或流通股数，不能直接以 14:30 时间标签替代 14:30 可得快照。 |
