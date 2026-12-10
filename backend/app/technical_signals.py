"""Read-only KHunter pattern evaluation, separate from EMarket strategy ranking."""
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache
import importlib
import inspect
import json
import linecache
import math
from pathlib import Path
import sys

ROOT = Path(__file__).with_name("khunter_rules")
REPOSITORY = "https://github.com/ling-0729/KHunter"
COMMIT = "0dae22b01f039eb83f58e2f340d9f7880b005e92"
VERSION = "khunter-adapter-1"
CATALOG = {rule["id"]: rule for rule in json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))}
LIMIT_PATTERNS = ("limit_up_pullback_strategy", "limit_up_sideways_strategy")
OHLCV = ("open", "high", "low", "close", "volume")


def condition(name, passed, value=None, operator=None, threshold=None, explanation=None):
    return {"name": name, "passed": passed, "actualValue": value, "operator": operator,
            "threshold": threshold, "explanation": explanation}


def scalar(value):
    if isinstance(value, (str, bool)):
        return value
    if isinstance(value, (int, float)) and math.isfinite(value):
        return round(float(value), 8)
    if hasattr(value, "item") and getattr(value, "ndim", 1) == 0:
        return scalar(value.item())
    return None


def public_rule(rule):
    return {key: rule[key] for key in ("id", "name", "category", "lifecycle", "blocked", "min_bars")}


def answer(rule, day, status, note, conditions=(), evidence=(), *, provisional=False, criteria=()):
    return {**public_rule(rule), "status": status, "interpretation": note,
            "conditions": list(conditions), "criteria": list(criteria), "evidence": list(evidence),
            "parameters": {key: value for key, value in rule["params"].items()
                           if "weight" not in key},
            "limits": ["收盘 OHLCV，复权及源数据历史可得时间未独立核验。",
                       "技术形态独立显示，不参与选股和排序。"],
            "evaluatedAt": datetime.now(timezone.utc).isoformat(), "dataAsOf": day,
            "timeframe": "1d", "provisional": provisional,
            "source": {"repository": REPOSITORY, "commit": COMMIT, "file": rule["file"],
                       "implementationVersion": VERSION}}


@lru_cache
def strategy_class(rule_id):
    meta = CATALOG[rule_id]
    module = importlib.import_module("khunter_rules." + meta["module"])
    return getattr(module, meta["symbol"])


@contextmanager
def trace_rule(enabled, events):
    """Capture executed guard outcomes and their numeric locals for details only."""
    if not enabled or sys.gettrace() is not None:
        yield
        return

    def trace(frame, event, arg):
        if "khunter_rules" not in frame.f_globals.get("__name__", ""):
            return None
        if event == "return" and (arg is False or arg is None or isinstance(arg, list) and not arg):
            line = frame.f_lineno
            path = frame.f_code.co_filename
            previous = linecache.getline(path, line - 1).strip()
            if previous.startswith("if ") or previous.startswith("elif "):
                values = {}
                for key, value in frame.f_locals.items():
                    if key.startswith("_") or key in ("stock_code", "stock_name", "self"):
                        continue
                    actual = scalar(value) if isinstance(value, (float, int)) or type(value).__module__.startswith("numpy") and getattr(value, "ndim", 1) == 0 else None
                    if actual is not None:
                        values[key] = actual
                events.append(condition(frame.f_code.co_name, False,
                                        ", ".join(f"{key}={value}" for key, value in list(values.items())[-12:]),
                                        explanation=previous))
        return trace

    previous = sys.gettrace()
    sys.settrace(trace)
    try:
        yield
    finally:
        sys.settrace(previous)


def run_upstream(rule_id, frame, code, name, day, trace=False):
    rule = CATALOG[rule_id]
    strategy = strategy_class(rule_id)(params=dict(rule["params"]))
    criteria = strategy.get_selection_criteria() or []
    checks = []
    # Upstream failures must surface to the caller instead of looking like a non-match.
    with trace_rule(trace, checks):
        quick = getattr(strategy, "_quick_filter_with_lookback", strategy.quick_filter)
        if not quick(frame):
            return [], criteria, checks
        prepared = strategy.calculate_indicators(frame)
        keys = inspect.signature(strategy.select_stocks).parameters
        kwargs = {key: value for key, value in (("stock_code", code), ("selection_date", day)) if key in keys}
        matches = strategy.select_stocks(prepared, name or "", **kwargs)
        return matches, criteria, checks


def evidence_from(matches):
    lines = []
    for match in matches[:3]:
        for key, value in match.items():
            if key in ("reason", "reasons", "key_date", "key_date_type", "date") or any(
                part in key for part in ("ratio", "pct", "_details", "resistance", "days_since")
            ):
                if isinstance(value, dict):
                    lines.extend(f"{k}: {actual}" for k, v in value.items()
                                 if (actual := scalar(v)) is not None and "score" not in k)
                elif key in ("reason", "reasons") and isinstance(value, list):
                    lines.extend(str(v) for v in value if isinstance(v, str))
                elif (actual := scalar(value)) is not None:
                    lines.append(f"{key}: {actual}")
    return list(dict.fromkeys(lines))[:30]


def prepare_frame(bars, sessions):
    import pandas as pd

    bars = [row for row in bars if row[0] in sessions]
    if len({row[0] for row in bars}) != len(bars):
        raise ValueError("存在同日重复行情")
    frame = []
    for row in sorted(bars, reverse=True):
        day, *raw = row
        try:
            o, h, low, c, v = (float(value) for value in raw)
            valid = all(math.isfinite(value) and value > 0 for value in (o, h, low, c, v))
            if not valid or not low <= min(o, c) <= max(o, c) <= h:
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        frame.append((day, o, h, low, c, v))
    return pd.DataFrame(frame, columns=("date", *OHLCV))


def history_window(rule):
    return max(90, rule["min_bars"] + 5)


def measured_conditions(rule, frame):
    """Underlying values for the two platform/crossover rules with direct inequalities."""
    p = rule["params"]
    close = frame["close"]
    vol = frame["volume"]
    today = close.iloc[0]
    prev = close.iloc[1]
    gain = (today - prev) / prev
    if rule["id"] == "resistance_breakout":
        win = frame.iloc[1:p["lookback_days"] + 1]
        high, low = win["high"].max(), win["low"].min()
        age = int(win["high"].iloc[::-1].idxmax())
        span = (high - low) / low * 100
        vr = vol.iloc[0] / vol.iloc[1:p["volume_ma_period"] + 1].mean()
        threshold = high * (1 + p["breakout_ratio"])
        def checks(label, value, operator, limit, passed):
            return condition(label, bool(passed), scalar(value), operator, scalar(limit))
        return [checks("前高距今（交易日）", age, ">=", p["min_peak_days"], age >= p["min_peak_days"]),
                checks("平台振幅（%）", span, "<=", p["max_range_pct"], span <= p["max_range_pct"]),
                checks("收盘价与平台最高价", today, ">=", threshold, today >= threshold),
                checks("当日涨幅（%）", gain * 100, ">", p["min_change_pct"] * 100, gain > p["min_change_pct"]),
                checks("当日量 / 前期均量", vr, ">=", p["volume_ratio"], vr >= p["volume_ratio"])]
    if rule["id"] == "strategy_2560_selection":
        n, ns, nl = p["ma_period"], p["vol_ma_short"], p["vol_ma_long"]
        ma_t, ma_p = close.iloc[:n].mean(), close.iloc[1:n + 1].mean()
        short, long = vol.iloc[:ns].mean(), vol.iloc[:nl].mean()
        old_short, old_long = vol.iloc[1:ns + 1].mean(), vol.iloc[1:nl + 1].mean()
        ma10 = close.iloc[:p["ma10_period"]].mean()
        ratio = vol.iloc[0] / short
        def checks(label, value, operator, limit, passed):
            return condition(label, bool(passed), scalar(value), operator, scalar(limit))
        return [
            checks("今收盘 / MA25", today, ">", ma_t, today > ma_t),
            checks("昨收盘 / 昨 MA25", prev, "<=", ma_p, prev <= ma_p),
            checks("今日短均量 / 长均量", short, ">", long, short > long),
            checks("昨日短均量 / 长均量", old_short, "<=", old_long, old_short <= old_long),
            checks("收盘价 / MA10", today, ">", ma10, today > ma10),
            checks("当日涨幅（%）", gain * 100, ">=", p["min_price_change"] * 100, gain >= p["min_price_change"]),
            checks("当日量 / 含当日的短均量", ratio, ">=", p["min_volume_ratio"], ratio >= p["min_volume_ratio"]),
        ]
    return []


def evaluate(rule_id, frame, sessions, code, name=None, *, provisional=False, trace=False):
    rule = CATALOG[rule_id]
    day = sessions[-1]
    if provisional:
        return answer(rule, day, "unavailable", "未验收盘中累计 OHLCV，暂停盘中判定。", provisional=True)
    if rule["blocked"]:
        return answer(rule, day, "unavailable", rule["blocked"])
    if rule_id in LIMIT_PATTERNS and (
        not code.startswith(("000", "001", "002", "003", "600", "601", "603", "605"))
        or not name or "ST" in name.upper() or "退" in name
    ):
        return answer(rule, day, "unavailable", "源码固定涨幅推断仅展示于已知名称的普通沪深主板；其他板块和风险警示股需要真实涨停价。")
    minimum = rule["min_bars"]
    have = set(frame["date"].tolist())
    complete = len(sessions) >= minimum and all(session in have for session in sessions[-minimum:])
    history = condition("最近完整连续日线", complete, sum(day in have for day in sessions[-minimum:]), ">=", minimum)
    if not complete:
        return answer(rule, day, "insufficient_data", "最近窗口缺少完整日线（历史短、停牌、缺失或异常 OHLCV）。", [history])
    contiguous = 0
    for session in reversed(sessions):
        if session not in have:
            break
        contiguous += 1
    frame = frame.iloc[:min(contiguous, history_window(rule))].reset_index(drop=True)
    try:
        matches, criteria, checks = run_upstream(rule_id, frame, code, name, day, trace)
        checks = [history, condition("源码组合条件", bool(matches), len(matches), ">", 0,
                                    "采用对应规则配置与源码的快速过滤、指标及判定流程。"),
                  *(measured_conditions(rule, frame) if trace else []), *checks[-5:]]
        if rule_id in LIMIT_PATTERNS:
            criteria = [*criteria, "涨停由源码固定涨幅阈值推断，未查询交易所涨停参考价。"]
        return answer(rule, day, "triggered" if matches else "not_triggered",
                      "规则成立" if matches else "规则未成立", checks, evidence_from(matches), criteria=criteria)
    except Exception as exc:
        return answer(rule, day, "error", f"计算异常（{type(exc).__name__}）", [history])
