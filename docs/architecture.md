# 架构决策

## ADR-001 本地新闻垂直切片（2026-12-07，临时）

当前空仓库且宿主未发现 Docker；为尽早实测真实来源，使用 Python 标准库 HTTP 服务及 SQLite，实现手动拉取官方 RSS、唯一 URL 去重、持久化和健康状态。仅监听 127.0.0.1，feed 地址固定，不从内容调用网络。此为偏离 PRD 推荐技术栈的临时切片，不替代 PostgreSQL、Alembic、Compose、React、worker、限流和完整 provider 契约；后续在 A4/A5 替换。SQLite 数据不得当作已验收的生产或历史信号库。未自动迁移旧数据。

外部标题只作为文本渲染，链接仅允许 http/https，响应大小及网络超时有限制。没有抓取链接指向的网页或正文。数据库持久化 first_seen_at 为本系统首次抓取时间，published_at 缺失时为 null；不把抓取时间冒充发布时间。

## ADR-002 A3 数据源审计的解析/抓取分层（2026-12-07，临时）

- 解析层 `backend/app/providers.py`：纯函数，无网络、无库副作用，把真实响应字节解析成稳定 dict；用 fixture 断言字段与时间语义。抓取层 `backend/app/providers_client.py`：仅 urllib I/O（15s 超时），负责请求头（巨潮 Referer/X-Requested-With、新浪 Referer）与 wire 解码（巨潮 UTF-8、新浪 GB18030、腾讯 GBK），再调用解析层。两层分离使离线测试与真实 smoke 复用同一代码路径。
- 授权门控：Tushare 需 token，`trade_cal` 无 token 返回 40101；客户端在 token 为空或业务码 40101 时抛 `ProviderAuthError`，不返回半成品数据，也不静默切换 mock。行情/日历源（新浪/腾讯为未公开接口、许可未核验）在 A6/A7 授权确定前仅交付 fixture/mock 测试并记录阻塞。
- 时间语义：巨潮 `announcementTime` 为 epoch 毫秒且等于「公告日期当天的北京(+08)午夜」，仅日期精度、非精确披露时刻，解析为 `date` 而非错误地当作精确 UTC 时刻；新浪/腾讯时间戳为北京墙上时间。切片保留原始 provider 时间与 `retrieved_at`，暂不做 PRD 的 UTC 归一化，避免把「未知时区/仅日期」误标为 UTC。
- fixture 策略：真实响应以 UTF-8 文本快照存 `backend/tests/fixtures/`，测试按来源 re-encode 回 wire 编码后喂给解码路径，保证离线确定性与真实字节一致；另有真实 smoke 直连复核。

## ADR-003 本地切片配置化（2026-12-07）

- 将 `RSS_FEED`、`HOST`、`PORT` 从硬编码改为环境变量（默认值与旧行为一致），`MARKET_DB` 沿用；Origin 校验按 `PORT` 派生。新增 `.env.example` 作为「配置说明」交付物，`TUSHARE_TOKEN` 仅占位且 `.env` 已忽略。数据库仍为 SQLite，A4 迁移到 PostgreSQL/Alembic 前不改 schema。
