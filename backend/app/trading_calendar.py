"""Exchange sessions from an explicit provider and an atomic local cache."""
import argparse
from bisect import bisect_right
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

DEFAULT_CACHE = Path(__file__).resolve().parents[2] / ".market-local" / "calendar.json"


class CalendarError(ValueError):
    pass


class TradingCalendar:
    def __init__(self, days):
        self.days = tuple(sorted(days))
        if not self.days or len(self.days) != len(set(self.days)):
            raise CalendarError("交易日历为空或含重复日期")
        self.sessions = frozenset(self.days)

    def is_session(self, day):
        if not self.days[0] <= day <= self.days[-1]:
            raise CalendarError("缓存未覆盖所选日期")
        return day in self.sessions

    def next_session(self, day):
        if not self.is_session(day):
            raise CalendarError("所选日期为休市日")
        index = bisect_right(self.days, day)
        if index == len(self.days):
            raise CalendarError("缓存未覆盖下一交易日")
        return self.days[index]


def akshare_days():
    import akshare as ak
    frame = ak.calendar_trade_date_hist_sina()
    return [date.fromisoformat(str(value)) for value in frame["trade_date"]]


def cache_path():
    return Path(os.environ.get("MARKET_CALENDAR_CACHE", DEFAULT_CACHE))


def load_cache(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return TradingCalendar(date.fromisoformat(value) for value in data["sessions"])
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise CalendarError("无可用的本地交易日历，请先刷新缓存") from exc


def refresh(path, provider=akshare_days, *, source="akshare:sina"):
    try:
        calendar = TradingCalendar(provider())
    except Exception as exc:
        return load_cache(path), f"cache ({type(exc).__name__}: {exc})"
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
    try:
        tmp.write_text(json.dumps({
            "source": source, "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "sessions": [day.isoformat() for day in calendar.days],
        }), encoding="utf-8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return calendar, "provider"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="刷新或读取本地沪深交易日历")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--next", type=date.fromisoformat)
    args = parser.parse_args()
    try:
        calendar, source = refresh(cache_path()) if args.refresh else (load_cache(cache_path()), "cache")
        print(f"{source}: {len(calendar.days)} sessions, {calendar.days[0]} through {calendar.days[-1]}")
        if args.next:
            print(calendar.next_session(args.next))
    except CalendarError as exc:
        parser.exit(1, str(exc) + "\n")
