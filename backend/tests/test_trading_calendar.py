from datetime import date
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from trading_calendar import CalendarError, TradingCalendar, refresh


def day(value):
    return date.fromisoformat(value)


def test_cache_fallback_and_holiday_boundary(tmp_path):
    path = tmp_path / "calendar.json"
    days = list(map(day, ("2026-09-30", "2026-10-08", "2026-10-09", "2026-10-12")))
    _, state = refresh(path, lambda: days, source="synthetic")
    assert state == "provider"

    def offline():
        raise TimeoutError("offline")

    calendar, state = refresh(path, offline)
    assert state.startswith("cache")
    assert calendar.next_session(days[0]) == days[1]
    assert calendar.next_session(days[2]) == days[3]
    with pytest.raises(CalendarError, match="休市"):
        calendar.next_session(day("2026-10-03"))
    with pytest.raises(CalendarError, match="下一交易日"):
        calendar.next_session(days[-1])
    with pytest.raises(CalendarError, match="未覆盖"):
        calendar.next_session(day("2026-09-29"))


def test_invalid_provider_cannot_replace_valid_cache(tmp_path):
    path = tmp_path / "calendar.json"
    first = day("2026-09-30")
    second = day("2026-10-08")
    refresh(path, lambda: [first, second], source="synthetic")
    calendar, state = refresh(path, lambda: [first, first])
    assert state.startswith("cache")
    assert calendar.next_session(first) == second
    with pytest.raises(CalendarError):
        TradingCalendar([])
