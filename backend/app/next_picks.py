"""Screen the latest completed Shanghai/Shenzhen session using read-only day bars."""
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
import math
import os
from pathlib import Path
import re
from statistics import mean, median
from threading import Lock
from time import monotonic

from market_data import TABLES
import mysql_check
from trading_calendar import CalendarError, cache_path, load_cache

SHANGHAI = timezone(timedelta(hours=8))
PREFIXES = {"sh": ("600", "601", "603", "605", "688", "689"),
            "sz": ("000", "001", "002", "003", "300", "301")}
RULE_VERSION = "daily-breakout-20-v1"
WINDOW = 21
CACHE_SECONDS = 120
MAX_ROWS = 160_000
MAX_BUYS = 15
CLOSE_TIME = time(15)


class DataError(ValueError):
    pass


def expected_dates(calendar, now):
    day = now.astimezone(SHANGHAI).date()
    if not calendar.days[0] <= day <= calendar.days[-1]:
        raise CalendarError("交易日历未覆盖今天，请刷新本机日历")
    end = bisect_right(calendar.days, day)
    if day in calendar.sessions and now.astimezone(SHANGHAI).time() < CLOSE_TIME:
        end -= 1
    sessions = calendar.days[max(0, end - WINDOW):end]
    if len(sessions) != WINDOW:
        raise CalendarError("交易日历需要至少 21 个已收盘交易日")
    return sessions, calendar.next_session(sessions[-1])


def load_market(sessions):
    import pymysql

    path = Path(os.environ.get("MARKET_MYSQL_CONFIG", mysql_check.ROOT / ".env"))
    try:
        values, port = mysql_check.config(path)
    except (OSError, ValueError) as exc:
        raise DataError("行情连接配置不可用，请检查本机 MySQL 配置") from exc

    days = [int(day.strftime("%Y%m%d")) for day in sessions]
    placeholders = ",".join(["%s"] * len(days))
    bars = []
    names = defaultdict(set)
    with closing(mysql_check.connect(values, port, pymysql)) as conn, conn.cursor() as cursor:
        cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        for market, table in TABLES.items():
            cursor.execute(
                f"SELECT gpdm, `date`, high, close, vol FROM `{table}` "
                f"WHERE `date` IN ({placeholders}) LIMIT %s",
                (*days, MAX_ROWS - len(bars) + 1),
            )
            bars.extend((market, *row) for row in cursor.fetchall())
            if len(bars) > MAX_ROWS:
                raise DataError("行情数量异常，筛选已停止")
        cursor.execute("SELECT gpdm, gpmc FROM gp_dmmc LIMIT 20001")
        rows = cursor.fetchall()
        if len(rows) > 20000:
            raise DataError("证券名称表数量异常，筛选已停止")
        for code, name in rows:
            if name:
                names[code].add(name.strip())
    return bars, {code: next(iter(options)) for code, options in names.items() if len(options) == 1}


def screen(rows, names, sessions):
    days = tuple(int(day.strftime("%Y%m%d")) for day in sessions)
    histories = defaultdict(dict)
    duplicate_keys = set()
    breadth = Counter()
    for market, code, day, high, close, vol in rows:
        if market not in PREFIXES or not re.fullmatch(r"[0-9]{6}", code or ""):
            continue
        if day not in days or not code.startswith(PREFIXES[market]):
            continue
        key = (market, code)
        if day in histories[key]:
            duplicate_keys.add(key)
            continue
        try:
            metrics = tuple(float(value) for value in (high, close, vol))
        except (TypeError, ValueError, OverflowError):
            continue
        if all(math.isfinite(value) and value > 0 for value in metrics) and metrics[0] >= metrics[1]:
            histories[key][day] = metrics
            breadth[market, day] += 1

    counts = {market: breadth[market, days[-1]] for market in TABLES}
    for market, count in counts.items():
        normal = median(breadth[market, day] for day in days[-6:-1])
        if normal == 0 or count < 100 or count < normal * 0.90:
            raise DataError(f"{market.upper()} {sessions[-1]} 日线尚未齐备（有效 {count} 条）")

    buys, evaluated = [], {}
    for (market, code), history in histories.items():
        if (market, code) in duplicate_keys or any(day not in history for day in days):
            continue
        series = [history[day] for day in days]
        if any(not 0.75 <= after[1] / before[1] <= 1.25 for before, after in zip(series, series[1:])):
            continue
        close = series[-1][1]
        gain = close / series[-2][1] - 1
        volume_ratio = series[-1][2] / mean(bar[2] for bar in series[-6:-1])
        high20 = max(bar[0] for bar in series[:-1])
        low10 = min(bar[1] for bar in series[-11:-1])
        name = names.get(code)
        item = {"code": code, "market": market.upper(), "name": name, "close": close,
                "gain_pct": gain * 100, "volume_ratio": volume_ratio,
                "breakout_pct": (close / high20 - 1) * 100, "exit": close < low10}
        evaluated[code] = item
        if (name and "ST" not in name.upper() and "退" not in name
                and close > high20 and 0 < gain <= 0.07 and volume_ratio >= 1):
            buys.append(item)
    buys.sort(key=lambda item: (-item["breakout_pct"], -item["volume_ratio"], item["code"]))
    return buys[:MAX_BUYS], evaluated, counts, len(buys)


_lock = Lock()


@lru_cache(maxsize=2)
def _screen_for(sessions, bucket):
    rows, names = load_market(sessions)
    return screen(rows, names, sessions), datetime.now(SHANGHAI)


def results(now=None):
    now = now or datetime.now(SHANGHAI)
    calendar = load_cache(cache_path())
    sessions, following = expected_dates(calendar, now)
    with _lock:
        (buys, evaluated, counts, total), checked_at = _screen_for(sessions, int(monotonic() // CACHE_SECONDS))
    return {"signal_day": sessions[-1], "target_day": following, "checked_at": checked_at,
            "buys": buys, "evaluated": evaluated, "counts": counts, "total": total}


def holdings_codes(value):
    if len(value) > 400:
        raise ValueError("最多输入 50 个六位持仓代码")
    codes = tuple(dict.fromkeys(re.split(r"[\s,，;；]+", value.strip()))) if value.strip() else ()
    if len(codes) > 50 or any(not re.fullmatch(r"[0-9]{6}", code) for code in codes):
        raise ValueError("请填写六位股票代码，最多 50 个")
    return codes
