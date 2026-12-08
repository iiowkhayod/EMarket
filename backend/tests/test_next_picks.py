from datetime import date, datetime, timedelta
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from next_picks import DataError, SHANGHAI, expected_dates, holdings_codes, screen
from trading_calendar import TradingCalendar


def weekday_sessions():
    start = date(2026, 11, 2)
    return [start + timedelta(days=i) for i in range(40) if (start + timedelta(days=i)).weekday() < 5]


def test_before_close_and_weekend_pick_correct_signal_day():
    calendar = TradingCalendar(weekday_sessions())
    monday = datetime(2026, 12, 7, 14, 59, tzinfo=SHANGHAI)
    history, next_day = expected_dates(calendar, monday)
    assert history[-1] == date(2026, 12, 4) and next_day == monday.date()
    history, next_day = expected_dates(calendar, monday.replace(hour=15))
    assert history[-1] == monday.date() and next_day == date(2026, 12, 8)


def test_screen_blocks_partial_market_and_computes_exit_separately():
    dates = weekday_sessions()[:21]
    bars, names = [], {}
    for market, prefix in (("sh", "600"), ("sz", "000")):
        for offset in range(105):
            code = f"{prefix}{offset:03}"
            names[code] = "ST 示例" if offset == 2 else "示例"
            for index, day in enumerate(dates):
                close = 10 if index < 20 else {0: 10.4, 1: 9.5, 2: 10.4}.get(offset, 10)
                bars.append((market, code, int(day.strftime("%Y%m%d")), close, close, 100))
    buys, evaluated, counts, total = screen(bars, names, dates)
    assert {row["code"] for row in buys} == {"600000", "000000"}
    assert counts == {"sh": 105, "sz": 105} and total == 2
    assert evaluated["000001"]["exit"] is True
    assert evaluated["000000"]["exit"] is False
    sparse = [row for row in bars if not (row[0] == "sz" and row[2] == int(dates[-1].strftime("%Y%m%d")))]
    with pytest.raises(DataError, match="SZ"):
        screen(sparse, names, dates)


def test_holdings_keep_leading_zeros_and_reject_invalid_codes():
    assert holdings_codes("000001，600000 000001") == ("000001", "600000")
    with pytest.raises(ValueError):
        holdings_codes("abc")
