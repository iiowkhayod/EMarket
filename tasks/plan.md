# 实施计划

依赖：数据源/授权核验 → 数据库及采集 → 事件与证券主表 → 候选检索 → 关系和证据验证 → 行情约束及不可变信号 → 前瞻复盘。每阶段测试通过才推进下一阶段。P0-A 当前仅完成本机新闻采集切片，其余阶段尚未开始。PRD 是权威需求；缺失授权或密钥不得虚构完成。

工程选择、限制和阶段验收分别见 docs/architecture.md、docs/limitations.md、docs/acceptance.md；数据源权限见 docs/provider-audit.md。任务见 todo.md。付费、数据授权、自动实盘、外网部署需事先获得用户批准。
