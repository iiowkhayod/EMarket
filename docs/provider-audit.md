# 数据源与依赖审计（初版，2026-12-07）

此表不是法律意见；未核实的权利或具体账号权限不视为授权。当前仅单次测试公开访问，未测试长期可靠性、完整覆盖或所有限额。

| 来源 | 可用性与时间 | 授权、成本和决定 |
|---|---|---|
| 美联储官方 RSS | `https://www.federalreserve.gov/feeds/press_all.xml` 已有手动请求 HTTP 200 记录，两次各返回 20 条。RSS pubDate 转 UTC，首次抓取时间另记。自动请求的复验见验收记录。 | 官方 RSS 页面说明可用聚合器订阅，版权说明列明一般规则及第三方例外。应用只保存标题、链接和时间并标明来源。公开 feed 无密钥，官方 RSS 页面未列出固定调用频率。应用默认 15 分钟轮询并处理 429 与 `Retry-After`。[官方 RSS](https://www.federalreserve.gov/feeds/feeds.htm) · [版权说明](https://www.federalreserve.gov/disclaimer.htm) |
| GDELT DOC 2.0 | 实测 `query=oil&mode=artlist&maxrecords=5&format=json` HTTP 200 返回文章 URL/title/seendate；未检验完整覆盖和延迟。`seendate` 不是确定的原文发布时间。 | GDELT 项目和原始出版者权利应分开核验；限流和重试策略未验证，尚未集成。参考 [项目条款](https://www.gdeltproject.org/about.html#termsofuse)。不得把正文权利从索引权利推定。 |
| 巨潮资讯 | 尚未实测合规接口、字段、频次、时效和覆盖。 | 尚未核实 API、批量采集和存储授权或费用；不得绕过访问控制，未接入。 |
| Tushare Pro | 未有 token，股票、日历和行情接口尚未实测。 | [积分及权限](https://tushare.pro/document/2?doc_id=290) 显示部分非复权日线可用免费积分，但具体账号需要核验；[个人服务协议](https://tushare.pro/document/1?doc_id=405) 限制非商业及个人查看；其他接口可能有单独权限或费用。未注册、付费或配置密钥。 |
| AKShare | 未安装或调用；数据接口可能随上游变更。 | [代码 MIT](https://github.com/akfamily/akshare/blob/main/LICENSE) 与数据权利分开；[官方声明](https://github.com/akfamily/akshare/blob/main/docs/special.md) 限定接口和数据学术研究，不可商业使用。此实际投资应用不将其当作已授权行情来源。 |
| 家庭服务器 MySQL | 用户称每日更新小方数据；表、字段、更新时间、历史范围、价格口径及交易日历均未验证。 | 用户授权准备只读连接；小方数据用于此应用的使用范围、服务器权限和传输方式待确认。尚未读取任何行情。 |
| SEC、FRED、EIA | P1，尚未做接口 smoke、频率或字段验证。 | 许可、密钥、费用、保留范围待逐项核验。 |
| 财联社及商业数据商 | 未连接。 | 成本、条款和授权未知；须用户批准后才可购买或使用需授权服务。 |

## 软件组件

临时切片仅用 Python 标准库；主机 Python 3.13.9，pytest 可用。FastAPI、Uvicorn、Alembic 和 psycopg 未安装；SQLAlchemy 可导入，Docker 命令不可用。PRD 推荐的 Python 3.12、FastAPI、Pydantic、SQLAlchemy、Alembic、PostgreSQL/pgvector、React、Vite、模型组件的具体版本、许可证、镜像、成本及可用性尚未完成逐项审计，不将其视为已验收。

MySQL 检查可选依赖 [PyMySQL](https://github.com/PyMySQL/PyMySQL)，MIT 许可，客户端软件免费；TLS 参数见[官方文档](https://pymysql.readthedocs.io/en/latest/modules/connections.html)。此许可不授予行情数据使用权。
