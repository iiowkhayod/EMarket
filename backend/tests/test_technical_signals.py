from datetime import date, timedelta
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from technical_signals import CATALOG, evaluate, prepare_frame


def series(size=135, close=10, vol=100):
    start = date(2026, 3, 1)
    dates = tuple(str(start + timedelta(days=i)) for i in range(size))
    return dates, [(day, close, close, close, close, vol) for day in dates]


def resistance(final=10.6, volume=180):
    sessions, bars = series()
    bars[-21] = (sessions[-21], 10, 10.6, 10, 10, 100)
    bars[-1] = (sessions[-1], 10, final, 10, final, volume)
    return sessions, bars


def check(rule, sessions, bars, **kwargs):
    return evaluate(rule, prepare_frame(bars, sessions), sessions, "600001", "测试股份", **kwargs)


def test_resistance_rule_includes_exact_price_and_volume_threshold():
    rule = "resistance_breakout"
    sessions, bars = resistance()
    result = check(rule, sessions, bars, trace=True)
    assert result["status"] == "triggered"
    assert any("resistance" in entry for entry in result["evidence"])
    assert result["source"]["commit"] == "0dae22b01f039eb83f58e2f340d9f7880b005e92"
    sessions, bars = resistance(volume=179.99)
    assert check(rule, sessions, bars)["status"] == "not_triggered"


def test_2560_cross_seed():
    sessions, bars = series()
    for i in range(-6, 0):
        day = sessions[i]
        bars[i] = (day, 9.8, 9.8, 9.8, 9.8, 80)
    bars[-1] = (sessions[-1], 9.8, 10.5, 9.8, 10.5, 250)
    assert check("strategy_2560_selection", sessions, bars)["status"] == "triggered"
    bars[-1] = (sessions[-1], 9.8, 10.5, 9.8, 10.5, 80)
    assert check("strategy_2560_selection", sessions, bars)["status"] == "not_triggered"


@pytest.mark.parametrize("rule", tuple(CATALOG))
def test_all_rules_do_not_turn_missing_or_provisional_into_negative(rule):
    sessions, bars = series()
    info = CATALOG[rule]
    empty = check(rule, sessions, bars[:-1])
    assert empty["status"] == ("unavailable" if info["blocked"] else "insufficient_data")
    result = check(rule, sessions, bars, provisional=True)
    assert result["status"] == "unavailable" and result["provisional"]
    if not info["blocked"]:
        result = check(rule, sessions, bars)
        assert result["status"] in ("triggered", "not_triggered"), (rule, result)


def test_null_and_future_bar_are_never_used_as_daily_data():
    sessions, bars = resistance()
    day, o, h, low, c, _ = bars[-1]
    bars[-1] = (day, o, h, low, c, None)
    bars.append(("2027-01-01", 99, 99, 99, 99, 500))
    assert check("resistance_breakout", sessions, bars)["status"] == "insufficient_data"
    bars[-2] = (day, o, h, low, c, -10)
    assert check("resistance_breakout", sessions, bars)["status"] == "insufficient_data"
