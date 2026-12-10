"""Regenerate the parameter and criteria appendix from the pinned local rule catalog."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from technical_signals import CATALOG, COMMIT, REPOSITORY, strategy_class


def main():
    print(f"# KHunter 策略审计\n\n上游提交 [`{COMMIT}`]({REPOSITORY}/tree/{COMMIT})。")
    print("""
核对范围为 README、LICENSE、`strategy/strategy_registry.py`、正式与归档策略、`config/strategy_params.yaml`、`config/strategy_order.yaml`、`utils/technical.py`、`utils/td_sequential.py` 与 `trading/technical_indicators.py`。配置里的历史条目不等于策略已启用。仓库中的 `trading/ptrade/test_strategy.py` 主要验证 PTrade 接线，未发现覆盖这些选股谓词的上游单元测试。

上游 MIT 允许复用，随移植代码保留完整许可证和衍生来源声明。运行时只导入经过检查的 OHLCV 策略或指标模块。阈值以固定提交的 YAML 生效值和源码默认值为准。下表概述组合条件，每项还附源码和配置参数。源码判定优先于上游文案。

全部启用项均只用已完结的日 K。隔夜盘中页面展示前一已收盘交易日的技术信号，当前日盘中版本不可用。数据适配将历史限制在最近 90 至 135 个市场交易日，具体取 `max(90, 最少根数 + 5)`；递推指标的起始值可能与原项目完整历史不同。最少根数为 EMarket 防止短窗口误判的完整连续日线门槛，部分严于上游。异常、缺失和不连续日线不以零补齐。历史复权和当时可得性尚未核实。

启明星、多金叉共振、趋势起点和趋势加速等策略中的上游估算市值展示已剔除，多方炮不走未启用的向量辅助输出。未加入任何上游交易权重、持仓、交易闸门或执行逻辑。涨停相关两项仍遵从源码固定涨幅启发式，但范围限有名称的普通沪深主板；不足以验证实际涨停价。
""")
    for rule in CATALOG.values():
        print(f"## {rule['name']} · `{rule['symbol']}`\n")
        path = rule["file"]
        print(f"- 源码 [{path}]({REPOSITORY}/blob/{COMMIT}/{path})，入口 `select_stocks`，另核对同类的 `quick_filter` 与指标计算。")
        state = "归档 / 实验性" if rule["lifecycle"] == "experimental" else "正式"
        print(f"- 状态 {state}。分类 {rule['category']}。")
        print(f"- 参数 {', '.join(f'`{key}={value}`' for key, value in rule['params'].items() if 'weight' not in key) or '源码默认值'}。")
        if rule["blocked"]:
            print(f"- 迁移受阻。{rule['blocked']}。")
            print(f"- 规则依据 {BLOCKED_RULES[rule['id']]}")
        else:
            instance = strategy_class(rule["id"])(params=dict(rule["params"]))
            print(f"- 已迁移。依赖沪深日 OHLCV 和最近 {rule['min_bars']} 根完整行情。")
            print(f"- 核心规则 {SUMMARIES[rule['id']]}")
            for condition in instance.get_selection_criteria() or []:
                print(f"  - {condition}")
        print()


SUMMARIES = {
    "golden_triangle_strategy": "三组均线交叉形成 A/B/C，交叉间隔与 C 点涨幅、量比、均线排列和 MA60 上行一起判定。",
    "multi_golden_cross": "从最近窗口取均线、KDJ、MACD 金叉日期，要求三者时间差符合配置。",
    "main_uptrend_dip_buy_strategy": "先找上涨波段和回调，再检查回调中最近反弹高点与当日长阳、突破幅度及成交量。",
    "limit_up_pullback_strategy": "筛选历史涨幅及量能符合阈值的锚点，并检查其后回调时长、深度、支撑、缩量和选股日反弹。",
    "resistance_breakout": "今日前 70 日平台、前高年龄、振幅、突破、当日涨幅及前五日量比同时成立。源码允许收盘恰等于前高。",
    "immortal_guidance_strategy": "回看上影和放量候选，检测趋势统计、支撑、反包与确认窗口；形态日可以早于展示日。",
    "strategy_2560_selection": "收盘上穿 MA25、5 日均量上穿 60 日均量、收盘高于 MA10、涨幅及含当日的短均量比同时成立。",
    "morning_star": "前三根日 K 中旧阴线、居中小实体、最新长阳站上 MA5，按源码的长阳与实体条件判定。",
    "multi_party_cannon": "仅最新两阳夹一阴，检查涨幅、回吐、收缩和扩量、第三日突破和已启用的均线过滤。",
    "oversold_rebound_strategy": "排除窗口内次新，历史峰值回撤和当日反弹约束成立，且必须底背离，再满足底分型、低位 TD9 或启明星之一。",
    "bottom_trend_inflection": "深跌与启动锚点加量价条件，再检查 MACD 底背离和确认日。",
    "trend_acceleration_inflection": "回归趋势显著性和斜率、放量长阳、局部低点及其距离、趋势确认组合。",
    "limit_up_sideways_strategy": "历史锚点涨幅及量能达标，随后的横盘日数、高低范围和缩量达标。",
    "strong_wash_weak_to_strong": "先有放量大阳，再找洗盘阴线及指定窗口内的反包与持续强势。",
    "trend_start_strategy": "MACD 正轴金叉、收盘上穿布林中轨、阳线、站上 MA5 及量能配合。",
    "w_bottom_strategy": "比较双底的高度和间距、颈线突破、缩量与放量，并校验支撑和趋势。",
    "golden_cross_not_green": "MACD 金叉及零轴上下位置，通过绿柱根数约束。",
    "low_td9_strategy": "递推 TD Setup / Countdown、撤销逻辑、完美性、近期连续性及配置启用的低位和 MA60 门槛。",
}
BLOCKED_RULES = {
    "leader_strategy": "当日涨停池且恰为二连板，最后封板早于 11:00，换手 5% 至 25%，流通市值低于 300 亿元；今日量大于昨量且至多两倍；排除开盘即涨停和窗口内除昨日外的涨停。",
    "new_stock_drawdown_strategy": "截至选股日全历史 20 至 120 根，收盘价 1 至 500 元，距上市以来最高点回撤至少 50%。",
    "low_stabilize_strategy": "近 20 日动量倒数 200 名。当日阳线且相对昨量增长至少 20%，再满足最近 3 根 TD9 或当日第二个底分型。",
    "low_vol_trend_strategy": "依赖跨股票历史低波排名、指数状态和个股趋势/ADX 等组合。仅靠个股日线无法还原。",
    "panic_reversal_strategy": "先确认近期恐慌下跌，再判断反包、量比、成交额及非涨停状态。绝对成交额阈值不能用相对成交量代替。",
    "bowl_rebound_disabled": "发布记录提到已归档，参数表仍有圆弧底设置，但固定提交没有判定入口。具体逻辑保持未知。",
}

if __name__ == "__main__":
    main()
