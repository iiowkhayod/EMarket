# 架构决策

## ADR-001 本地新闻垂直切片（2026-12-07，临时）

当前空仓库且宿主未发现 Docker；为尽早实测真实来源，使用 Python 标准库 HTTP 服务及 SQLite，实现手动拉取官方 RSS、唯一 URL 去重、持久化和健康状态。仅监听 127.0.0.1，feed 地址固定，不从内容调用网络。此为偏离 PRD 推荐技术栈的临时切片，不替代 PostgreSQL、Alembic、Compose、React、worker、限流和完整 provider 契约；后续在 A4/A5 替换。SQLite 数据不得当作已验收的生产或历史信号库。未自动迁移旧数据。

外部标题只作为文本渲染，链接仅允许 http/https，响应大小及网络超时有限制。没有抓取链接指向的网页或正文。数据库持久化 first_seen_at 为本系统首次抓取时间，published_at 缺失时为 null；不把抓取时间冒充发布时间。
