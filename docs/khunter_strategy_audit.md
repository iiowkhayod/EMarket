# KHunter 策略审计

上游提交 [`0dae22b01f039eb83f58e2f340d9f7880b005e92`](https://github.com/ling-0729/KHunter/tree/0dae22b01f039eb83f58e2f340d9f7880b005e92)。

核对范围为 README、LICENSE、`strategy/strategy_registry.py`、正式与归档策略、`config/strategy_params.yaml`、`config/strategy_order.yaml`、`utils/technical.py`、`utils/td_sequential.py` 与 `trading/technical_indicators.py`。配置里的历史条目不等于策略已启用。仓库中的 `trading/ptrade/test_strategy.py` 主要验证 PTrade 接线，未发现覆盖这些选股谓词的上游单元测试。

上游 MIT 允许复用，随移植代码保留完整许可证和衍生来源声明。运行时只导入经过检查的 OHLCV 策略或指标模块。阈值以固定提交的 YAML 生效值和源码默认值为准。下表概述组合条件，每项还附源码和配置参数。源码判定优先于上游文案。

全部启用项均只用已完结的日 K。隔夜盘中页面展示前一已收盘交易日的技术信号，当前日盘中版本不可用。数据适配将历史限制在最近 90 至 135 个市场交易日，具体取 `max(90, 最少根数 + 5)`；递推指标的起始值可能与原项目完整历史不同。最少根数为 EMarket 防止短窗口误判的完整连续日线门槛，部分严于上游。异常、缺失和不连续日线不以零补齐。历史复权和当时可得性尚未核实。

启明星、多金叉共振、趋势起点和趋势加速等策略中的上游估算市值展示已剔除，多方炮不走未启用的向量辅助输出。未加入任何上游交易权重、持仓、交易闸门或执行逻辑。涨停相关两项仍遵从源码固定涨幅启发式，但范围限有名称的普通沪深主板；不足以验证实际涨停价。

## 金三角 · `GoldenTriangleStrategy`

- 源码 [strategy/golden_triangle_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/golden_triangle_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 正式。分类 趋势。
- 参数 `ac_interval=6`, `c_cross_min_gain=0.01`, `c_cross_min_volume_ratio=1.1`, `long_period=20`, `lookback_days=30`, `ma60_rise_required=True`, `mid_period=10`, `short_period=5`, `super_long_period=60`。
- 已迁移。依赖沪深日 OHLCV 和最近 61 根完整行情。
- 核心规则 三组均线交叉形成 A/B/C，交叉间隔与 C 点涨幅、量比、均线排列和 MA60 上行一起判定。
  - 1. A点形成：5日均线上穿10日均线
  - 2. B点形成：5日均线上穿20日均线
  - 3. C点形成：10日均线上穿20日均线
  - 4. C点涨幅 >= 1.0%
  - 5. C点量能比 >= 1.1
  - 6. A-C间隔 <= 6天
  - 7. 均线多头排列：MA5 >= MA10 >= MA20 >= MA60
  - 6. 60日均线向上：选股日MA60 > 前一交易日MA60

## 多金叉共振 · `MultiGoldenCrossStrategy`

- 源码 [strategy/multi_golden_cross.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/multi_golden_cross.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 正式。分类 趋势。
- 参数 `kdj_m1=3`, `kdj_m2=3`, `kdj_n=9`, `lookback_days=3`, `ma_long_period=20`, `ma_short_period=5`, `macd_long=26`, `macd_short=12`, `macd_signal=9`, `resonance_days=1`。
- 已迁移。依赖沪深日 OHLCV 和最近 27 根完整行情。
- 核心规则 从最近窗口取均线、KDJ、MACD 金叉日期，要求三者时间差符合配置。
  - 1. 均线金叉：5日均线上穿20日均线
  - 2. KDJ金叉：K线上穿D线（KDJ参数N=9）
  - 3. MACD金叉：DIF线上穿DEA线（MACD参数：12,26,9）
  - 4. 共振确认：三个金叉信号在最近3天内发生，且相隔不超过1天

## 主升低吸 · `MainUptrendDipBuyStrategy`

- 源码 [strategy/main_uptrend_dip_buy_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/main_uptrend_dip_buy_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 正式。分类 趋势。
- 参数 `breakout_max_pct=2.0`, `ma_period=5`, `min_body_pct=5.0`, `min_data_len=106`, `pullback_gap_pct=8.0`, `pullback_min_pct=18.0`, `rally_low_lookback=45`, `rally_max_pct=100.0`, `rally_min_pct=30.0`, `recent_days=60`, `require_close_above_ma=True`, `require_p_above_l=True`, `swing_window=2`, `volume_ma_period=5`, `volume_ratio=1.8`。
- 已迁移。依赖沪深日 OHLCV 和最近 106 根完整行情。
- 核心规则 先找上涨波段和回调，再检查回调中最近反弹高点与当日长阳、突破幅度及成交量。
  - 1. 一拉：H = 近 60 日内的 swing high 按高度由高到低扫描，取第一个涨幅 ∈ [30.0%, 100.0%] 者（L = H 前 45 日最低价；不达标的高点跳过）
  - 2. 二调：H 之后最低点回撤 ∈ [18.0%, 一拉涨幅 − 8.0%)，且回调低点 > 起始低点 L
  - 3. R = H 之后、今日之前的最后一个 swing high（R < H，允许 R 早于 P）
  - 4. 突破：阳线实体 ≥ 5.0%、收盘 > R 且突破幅度 ≤ 2.0%、量比 ≥ 1.8
  - 5. 均线：选股日收盘价 > MA5
  - 6. 选股日 = 突破日（当日判定，不含回踩环节）

## 龙头策略 · `LeaderStrategy`

- 源码 [strategy/leader_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/leader_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 正式。分类 强势。
- 参数 `exclude_open_limit_up=True`, `float_mv_max=30000000000`, `limit_type=U`, `max_limit_times=2`, `max_open_times=None`, `min_limit_times=2`, `recent_limit_up_window=10`, `seal_time_field=last_time`, `seal_time_limit=110000`, `turnover_max=25.0`, `turnover_min=5.0`, `volume_ratio_max=2.0`。
- 迁移受阻。缺历史涨停池、封板时间、开板次数、换手率及流通市值。
- 规则依据 当日涨停池且恰为二连板，最后封板早于 11:00，换手 5% 至 25%，流通市值低于 300 亿元；今日量大于昨量且至多两倍；排除开盘即涨停和窗口内除昨日外的涨停。

## 涨停回马枪 · `LimitUpPullbackStrategy`

- 源码 [strategy/limit_up_pullback_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/limit_up_pullback_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 正式。分类 强势。
- 参数 `kdj_gold_cross_threshold=20`, `limit_up_lookback_days=6`, `limit_up_threshold=0.095`, `macd_gold_cross_days=3`, `pullback_days_max=9`, `pullback_days_min=1`, `pullback_range_max=0.15`, `pullback_range_min=0.0`, `selection_day_rise_threshold=0.02`, `selection_day_volume_ratio=1.5`, `support_ratio=0.95`, `volume_ratio_threshold=2.2`, `volume_shrinkage_ratio=0.5`。
- 已迁移。依赖沪深日 OHLCV 和最近 26 根完整行情。
- 核心规则 筛选历史涨幅及量能符合阈值的锚点，并检查其后回调时长、深度、支撑、缩量和选股日反弹。
  - 1. 涨停确认：最近6个交易日内出现涨停板（涨幅>=9.5%），且成交量是前5日均量的2.2倍以上
  - 2. 回调企稳：涨停后1-9个交易日内出现回调，回调幅度0%-15%，回调期间收盘价不破涨停收盘价的95%且不超过105%
  - 3. 成交量萎缩：回调期间至少一日成交量 <= 涨停日成交量的50%
  - 4. 选股日条件：当日涨幅>2%，量能比前一天放大50%，收盘价>5日线

## 阻力位突破 · `ResistanceBreakoutStrategy`

- 源码 [strategy/resistance_breakout.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/resistance_breakout.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 正式。分类 突破。
- 参数 `breakout_ratio=0.0`, `enable_ma_bullish=False`, `lookback_days=70`, `max_market_cap=1000`, `max_range_pct=25.0`, `min_change_pct=0.05`, `min_market_cap=20`, `min_peak_days=10`, `volume_ma_period=5`, `volume_ratio=1.8`。
- 已迁移。依赖沪深日 OHLCV 和最近 71 根完整行情。
- 核心规则 今日前 70 日平台、前高年龄、振幅、突破、当日涨幅及前五日量比同时成立。源码允许收盘恰等于前高。
  - 1. 平台高点陈旧：平台（阻力位）最高点距今 ≥ 10 个交易日（排除近 10 日内已冲高/已突破的股票）
  - 2. 平台窄幅震荡：前 70 日（最高价-最低价）/最低价 ≤ 25.0%
  - 3. 突破平台高点：今日收盘价 > 前 70 日最高价（100%）
  - 4. 当日长阳：今日涨幅 > 5%
  - 5. 放量确认：今日成交量 ≥ 前 5 日均量 × 1.8
  - 6. 选股日 = 突破日（当日判定，不含回踩环节）

## 仙人指路 · `ImmortalGuidanceStrategy`

- 源码 [strategy/immortal_guidance_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/immortal_guidance_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 正式。分类 形态。
- 参数 `anti_body_ratio=0.5`, `anti_body_window=3`, `lookback_days=3`, `ma_periods=[5, 10, 20]`, `surge_threshold=0.06`, `trend_lookback_days=20`, `trend_r_squared_threshold=0.5`, `upper_shadow_ratio=0.03`, `volume_ratio_max=None`, `volume_ratio_min=1.5`。
- 已迁移。依赖沪深日 OHLCV 和最近 30 根完整行情。
- 核心规则 回看上影和放量候选，检测趋势统计、支撑、反包与确认窗口；形态日可以早于展示日。

## 2560 战法 · `Strategy2560Selection`

- 源码 [strategy/strategy_2560_selection.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/strategy_2560_selection.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 正式。分类 突破。
- 参数 `ma10_period=10`, `ma_period=25`, `min_price_change=0.05`, `min_volume_ratio=1.5`, `vol_ma_long=60`, `vol_ma_short=5`。
- 已迁移。依赖沪深日 OHLCV 和最近 61 根完整行情。
- 核心规则 收盘上穿 MA25、5 日均量上穿 60 日均量、收盘高于 MA10、涨幅及含当日的短均量比同时成立。

## 启明星 · `MorningStarStrategy`

- 源码 [strategy/morning_star.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/morning_star.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 正式。分类 形态。
- 参数 `first_body_threshold=0.03`, `long_candle_ratio=0.5`, `lookback_days=3`, `small_body_ratio=0.3`, `volume_ratio=1.5`。
- 已迁移。依赖沪深日 OHLCV 和最近 5 根完整行情。
- 核心规则 前三根日 K 中旧阴线、居中小实体、最新长阳站上 MA5，按源码的长阳与实体条件判定。
  - 1. 第一根K线（长阴线）：收盘价 < 开盘价，实体长度 > 0.03，表示下跌趋势
  - 2. 第二根K线（小实体）：实体长度 <= 第一根K线实体的30%，可以是阳线或阴线，表示市场犹豫
  - 3. 第三根K线（长阳线）：收盘价 > 开盘价，涨幅 > 5%，收盘价突破5日均线，成交量 >= 第二根K线成交量的1.5倍，表示反转上升

## 多方炮 · `MultiPartyCannonStrategy`

- 源码 [strategy/multi_party_cannon.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/multi_party_cannon.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 正式。分类 形态。
- 参数 `enable_kdj_filter=False`, `enable_ma_filter=True`, `enable_macd_filter=False`, `first_candle_rise=0.03`, `kdj_j_max=80`, `lookback_days=8`, `ma_period=20`, `macd_above_zero=True`, `max_market_cap=1000`, `min_market_cap=20`, `second_candle_body_ratio=0.5`, `second_candle_fallback_ratio=0.5`, `second_volume_shrink_ratio=0.8`, `third_candle_breakthrough=True`, `third_candle_rise=0.03`, `third_volume_expand_ratio=1.2`, `third_volume_ma_ratio=1.5`, `volume_ma_period=5`。
- 已迁移。依赖沪深日 OHLCV 和最近 20 根完整行情。
- 核心规则 仅最新两阳夹一阴，检查涨幅、回吐、收缩和扩量、第三日突破和已启用的均线过滤。
  - 1. 第一根阳线：中阳线或大阳线，涨幅>=3%
  - 2. 第二根阴线：小阴线或十字星，实体<=第一根阳线的50%，回调幅度<=第一根阳线涨幅的50%
  - 3. 第三根阳线：阳线，涨幅>=3%且收盘价突破第一根阳线收盘价
  - 4. 成交量条件：第二根阴线缩量（<=第一根的80%），第三根阳线放量（>第一根）
  - 5. 趋势过滤：收盘价 > 20日均线

## 次新腰斩 · `NewStockDrawdownStrategy`

- 源码 [strategy/new_stock_drawdown_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/new_stock_drawdown_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 正式。分类 反转。
- 参数 `drawdown_min=0.5`, `lookback_days=220`, `max_kline_bars=120`, `max_price=500.0`, `min_bars=20`, `min_price=1.0`。
- 迁移受阻。缺上市日期和上市以来完整日线，不能以近窗长度估算上市年龄。
- 规则依据 截至选股日全历史 20 至 120 根，收盘价 1 至 500 元，距上市以来最高点回撤至少 50%。

## 超跌反弹 · `OversoldReboundStrategy`

- 源码 [strategy/oversold_rebound_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/oversold_rebound_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 正式。分类 反转。
- 参数 `exclude_new_stock_bars=120`, `high_drawdown_days=120`, `high_drawdown_min=0.5`, `min_data_len=130`, `enable_bottom_fractal=True`, `enable_low_td9=True`, `enable_morning_star=True`, `fractal_require_yang=True`, `lookback_days=100`, `macd_divergence_days=20`, `macd_fast=12`, `macd_signal=9`, `macd_slow=26`, `morning_star_body_threshold=0.03`, `morning_star_small_ratio=0.5`, `rebound_cap=0.3`, `require_selection_day_yang=True`, `selection_day_min_gain=0.01`, `volume_avg_days=5`, `volume_surge_ratio=1.3`。
- 已迁移。依赖沪深日 OHLCV 和最近 130 根完整行情。
- 核心规则 排除窗口内次新，历史峰值回撤和当日反弹约束成立，且必须底背离，再满足底分型、低位 TD9 或启明星之一。
  - 选股范围：上市以来 K 线数 > 120 根（排除次新，与次新腰斩策略互斥）
  - 必要条件：选股日收盘价 < 近120日最高价的 50%（相对最高价跌幅 ≥ 50%）
  - 必要条件：选股日收盘较区间最低价反弹幅度 <= 30%
  - 必要条件：选股日为阳线且相对前一日收盘涨幅 > 0
  - 必要条件：选股日相对前一日收盘涨幅 > 1%
  - 必要条件：选股日成交量达前5日均量的 1.3 倍及以上
  - 必须特征：
  -   ① MACD底背离：价格创新低而MACD柱未同步新低（必须）
  - 附加特征（满足之一）：
  -   ② 底分型：近三根K线最低价居中
  -   ③ 低位九转：最新交易日完成买入Countdown第9根
  -   ④ 启明星形态：近三根K线呈阴-小实体-阳（宽松形态）

## 低位企稳 · `LowStabilizeStrategy`

- 源码 [strategy/low_stabilize_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/low_stabilize_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 正式。分类 反转。
- 参数 `momentum_window=20`, `momentum_rank_limit=200`, `td9_recent_bars=3`, `fractal_lookback_days=30`, `fractal_recent_bars=0`, `fractal_swing_window=1`, `require_yang=True`, `volume_growth_min=0.2`, `min_data_len=40`。
- 迁移受阻。缺经验证的全 A 股历史横截面，无法复现动量倒数排名。
- 规则依据 近 20 日动量倒数 200 名。当日阳线且相对昨量增长至少 20%，再满足最近 3 根 TD9 或当日第二个底分型。

## 底部趋势拐点 · `BottomTrendInflectionStrategy`

- 源码 [strategy/disabled/bottom_trend_inflection.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/disabled/bottom_trend_inflection.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 归档 / 实验性。分类 反转。
- 参数 `decline_threshold=0.45`, `lookback_days=120`, `macd_divergence_days=20`, `price_increase_threshold=0.08`, `volume_ma_period=10`, `volume_ratio_threshold=2.5`。
- 已迁移。依赖沪深日 OHLCV 和最近 120 根完整行情。
- 核心规则 深跌与启动锚点加量价条件，再检查 MACD 底背离和确认日。
  - 1. 深度下跌：从最近120个交易日内的最高点下跌幅度超过45%
  - 2. MACD底背离：放量长阳日之前20个交易日内，价格两次探底创新低但MACD未创新低（底背离结构已形成）
  - 3. 放量反弹：最近3-5个交易日内出现，涨幅超过8%，且成交量是前10日均量的2.5倍以上

## 趋势加速拐点 · `TrendAccelerationInflectionStrategy`

- 源码 [strategy/disabled/trend_acceleration_inflection.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/disabled/trend_acceleration_inflection.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 归档 / 实验性。分类 趋势。
- 参数 `distance_threshold=0.15`, `lowest_point_lookback_days=40`, `min_data_length=50`, `price_increase_threshold=0.08`, `surge_lookback_days=5`, `uptrend_lookback_days=20`, `uptrend_pvalue_threshold=0.01`, `uptrend_rsquared_threshold=0.5`, `uptrend_slope_threshold=0.001`, `volume_ma_period=5`, `volume_ratio_threshold=2.0`。
- 已迁移。依赖沪深日 OHLCV 和最近 50 根完整行情。
- 核心规则 回归趋势显著性和斜率、放量长阳、局部低点及其距离、趋势确认组合。
  - 快速过滤：最近5个交易日内出现涨幅≥8%
  - 1. 放量过滤：成交量≥前5日均量的2.0倍
  - 2. 趋势判断：最近20个交易日处于上升趋势（线性回归斜率>0，p值<0.01，R²>0.5）
  - 3. 涨幅判断：长阳线起涨点距离最近40个交易日内的最低点涨幅≤15%
  - 4. 支撑判断：放量长阳后，所有回调日的最低价≥长阳线开盘价

## 涨停横盘 · `LimitUpSidewaysStrategy`

- 源码 [strategy/disabled/limit_up_sideways_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/disabled/limit_up_sideways_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 归档 / 实验性。分类 强势。
- 参数 `kdj_gold_cross_threshold=20`, `kdj_m1=3`, `kdj_m2=3`, `kdj_n=9`, `limit_up_lookback_days=10`, `limit_up_threshold=0.095`, `macd_long=26`, `macd_short=12`, `macd_signal=9`, `sideways_days_max=8`, `sideways_days_min=1`, `sideways_high_limit=0.05`, `sideways_low_limit=-0.02`, `volume_increase_ratio=1.3`, `volume_ratio_threshold=1.8`, `volume_shrinkage_ratio=0.6`。
- 已迁移。依赖沪深日 OHLCV 和最近 60 根完整行情。
- 核心规则 历史锚点涨幅及量能达标，随后的横盘日数、高低范围和缩量达标。
  - 1. 涨停确认：最近10个交易日内出现涨停板（涨幅>=9.5%），且成交量是前5日均量的1.8倍以上
  - 2. 横盘整理：涨停后1-8个交易日内横盘整理，最高价不超过涨停价的5%，最低价不低于涨停价的-2%
  - 3. 成交量萎缩：横盘期间至少有一日成交量 <= 涨停日成交量的60%
  - 4. 支撑确认：横盘期间收盘价不低于涨停日收盘价

## 强势洗盘弱转强 · `StrongWashWeakToStrongStrategy`

- 源码 [strategy/disabled/strong_wash_weak_to_strong.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/disabled/strong_wash_weak_to_strong.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 归档 / 实验性。分类 形态。
- 参数 `big_candle_lookback_days=6`, `big_candle_threshold=0.08`, `reversal_days=3`, `reversal_price_threshold=0.01`, `volume_ratio_threshold=1.5`, `wash_volume_ratio=1.2`。
- 已迁移。依赖沪深日 OHLCV 和最近 20 根完整行情。
- 核心规则 先有放量大阳，再找洗盘阴线及指定窗口内的反包与持续强势。
  - 1. 放量大阳线：最近6个交易日内出现涨幅≥8.0%的大阳线，成交量≥5日均量的1.5倍
  - 2. 放量阴线洗盘：大阳线次日出现阴线，成交量≥大阳线的1.2倍
  - 3. 反包阳线：洗盘后3个交易日内出现反包阳线，收盘价>大阳线收盘价或洗盘日开盘价
  - 4. 持续强势：反包后至今天的收盘价都在大阳线上方

## 趋势起点 · `TrendStartStrategy`

- 源码 [strategy/disabled/trend_start_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/disabled/trend_start_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 归档 / 实验性。分类 趋势。
- 参数 `boll_multiplier=2`, `boll_period=20`, `macd_fast=12`, `macd_signal=9`, `macd_slow=26`。
- 已迁移。依赖沪深日 OHLCV 和最近 30 根完整行情。
- 核心规则 MACD 正轴金叉、收盘上穿布林中轨、阳线、站上 MA5 及量能配合。
  - MACD参数: fast=12, slow=26, signal=9
  - 布林带参数: period=20, multiplier=2
  - 1. MACD金叉在0轴上方：DIF > DEA 且 DIF > 0
  - 2. 布林带上穿中轨：收盘价从下往上穿越BOLL中轨
  - 3. 当日阳线：收盘价 > 开盘价
  - 4. 站上5日线：收盘价 > MA5
  - 5. 成交量放大：今日成交量 > 1.2倍5日均量

## W 底 · `WBottomStrategy`

- 源码 [strategy/disabled/w_bottom_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/disabled/w_bottom_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 归档 / 实验性。分类 形态。
- 参数 `bottom_diff_threshold=0.03`, `long_ma_period=30`, `low_window=5`, `max_break_days=5`, `min_gap=10`, `min_pattern_days=10`, `neckline_break_ratio=1.01`, `pattern_days=40`, `short_ma_period=10`, `support_days=3`, `support_ratio=0.02`, `volume_expand_ratio=1.5`, `volume_ma_period=5`, `volume_shrink_ratio=0.8`。
- 已迁移。依赖沪深日 OHLCV 和最近 114 根完整行情。
- 核心规则 比较双底的高度和间距、颈线突破、缩量与放量，并校验支撑和趋势。
  - 0. 快速过滤：最近5天内是否有涨幅超过5%的交易日
  - 1. 放量确认：5日内出现涨幅超过8%的交易日，且成交量是前5日均量的1.5倍以上
  - 2. W形态过滤：最近40个交易日内形成双底结构，两个低点价格差异不超过3%，间隔至少10个交易日，颈线位>=L1*110%
  - 3. 颈线突破确认：放量日收盘价突破颈线（突破1%），且前一日收盘价低于颈线
  - 4. 趋势确认：10日均线在30日均线之上
  - 5. 支撑位不破：突破颈线后至今收盘价不低于颈线2%

## 金叉未绿 · `GoldenCrossNotGreenStrategy`

- 源码 [strategy/disabled/golden_cross_not_green.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/disabled/golden_cross_not_green.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 归档 / 实验性。分类 趋势。
- 参数 `dea_above_zero=True`, `dif_above_zero=True`, `macd_fast=12`, `macd_signal=9`, `macd_slow=26`, `max_green_bars=3`。
- 已迁移。依赖沪深日 OHLCV 和最近 30 根完整行情。
- 核心规则 MACD 金叉及零轴上下位置，通过绿柱根数约束。
  - 1. DIF > 0（零轴上方）
  - 2. DEA > 0（零轴上方）
  - 3. DIF上穿DEA（金叉）
  - 4. 金叉前绿柱数量 ≤ 3
  - 5. 布林带张口扩大（当周宽度 > 前周宽度）

## 低位 TD9 · `LowTD9Strategy`

- 源码 [strategy/disabled/low_td9_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/disabled/low_td9_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 归档 / 实验性。分类 反转。
- 参数 `countdown_offset=2`, `countdown_target=9`, `enable_cancellation=True`, `enable_low_filter=False`, `enable_ma60=True`, `enable_perfection=True`, `low_drawdown_max=0.85`, `low_drawdown_window=60`, `max_upwave=0.3`, `min_data_len=120`, `min_near_run=7`, `setup_offset=4`, `setup_window=9`。
- 已迁移。依赖沪深日 OHLCV 和最近 120 根完整行情。
- 核心规则 递推 TD Setup / Countdown、撤销逻辑、完美性、近期连续性及配置启用的低位和 MA60 门槛。
  - 前置：买入 Setup 完成（连续9根 close[t] < close[t-4]）
  - 核心：买入 Countdown 今日完成第9根（close[t] <= close[t-2] 连续累计）
  - 取消规则：Countdown 期间出现卖出 Setup 完成则作废
  - 完美信号硬门槛：第8或第9根低点 < 第6、7根低点

## 低波趋势 · `LowVolTrendStrategy`

- 源码 [strategy/disabled/low_vol_trend_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/disabled/low_vol_trend_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 归档 / 实验性。分类 趋势。
- 参数 源码默认值。
- 迁移受阻。缺历史全市场低波排名和基准指数序列。
- 规则依据 依赖跨股票历史低波排名、指数状态和个股趋势/ADX 等组合。仅靠个股日线无法还原。

## 恐慌反包 · `PanicReversalStrategy`

- 源码 [strategy/disabled/panic_reversal_strategy.py](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/strategy/disabled/panic_reversal_strategy.py)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 归档 / 实验性。分类 反转。
- 参数 源码默认值。
- 迁移受阻。成交额门槛依赖元单位，非涨停判定需核对参考价。
- 规则依据 先确认近期恐慌下跌，再判断反包、量比、成交额及非涨停状态。绝对成交额阈值不能用相对成交量代替。

## 碗口反弹 · `BowlReboundStrategy`

- 源码 [RELEASE_NOTES.md](https://github.com/ling-0729/KHunter/blob/0dae22b01f039eb83f58e2f340d9f7880b005e92/RELEASE_NOTES.md)，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。
- 状态 归档 / 实验性。分类 反转。
- 参数 `bottom_flat_tol_pct=5.0`, `bottom_max_days=60`, `bottom_min_days=5`, `breakout_max_pct=5.0`, `enable_volume_filter=True`, `neck_lookback=60`, `lead_in_days=20`, `max_daily_change_pct=3.0`, `max_drop_pct=60.0`, `max_rise_from_bottom_pct=30.0`, `max_slope_ratio=0.02`, `max_wave_pct=10.0`, `min_bottom_days=5`, `max_curve_r2=0.0`, `min_curve_r2=0.0`, `max_segment_r2=0.0`, `min_segment_r2=0.6`, `segment_r2_agg=both`, `min_cycle_days=30`, `min_drop_pct=8.0`, `require_prev_below=True`, `require_two_phase=True`, `vol_avg_days=5`, `volume_ratio_min=1.0`。
- 迁移受阻。固定提交只有发布记录和参数，没有策略源码。
- 规则依据 发布记录提到已归档，参数表仍有圆弧底设置，但固定提交没有判定入口。具体逻辑保持未知。
