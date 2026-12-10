"""Bounded shared OHLCV retrieval for signals, using the existing MySQL source."""
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime, time
from functools import lru_cache
import os
from pathlib import Path
import re
from threading import Lock
from time import monotonic

from market_data import TABLES
import mysql_check
from next_picks import PREFIXES, SHANGHAI, expected_dates
from technical_signals import CATALOG, evaluate, history_window, prepare_frame
from trading_calendar import CalendarError, cache_path, load_cache

WINDOW = 135
MAX_ROWS = 900_000
_LOCK = Lock()


def cutoff(raw_day=None, *, before=False, now=None):
    now = now or datetime.now(SHANGHAI)
    calendar = load_cache(cache_path())
    history, _ = expected_dates(calendar, now)
    end = history[-1]
    if raw_day:
        day = date.fromisoformat(raw_day)
        if not calendar.is_session(day):
            raise CalendarError("所选日期为休市日")
        if before:
            idx = calendar.days.index(day)
            if not idx:
                raise CalendarError("缺少上一交易日")
            day = calendar.days[idx - 1]
        if day > end:
            raise CalendarError("所选日线尚未收盘")
        end = day
    idx = calendar.days.index(end)
    return tuple(day.isoformat() for day in calendar.days[max(0, idx + 1 - WINDOW):idx + 1])


def code_list(raw):
    codes = tuple(dict.fromkeys(raw.split(","))) if raw else ()
    if len(codes) > 50 or any(not re.fullmatch(r"[0-9]{6}", code) for code in codes):
        raise ValueError("请输入不超过 50 个六位股票代码")
    return tuple(sorted(codes))


@lru_cache(maxsize=3)
def _read(sessions, codes, bucket):
    import pymysql

    path = Path(os.environ.get("MARKET_MYSQL_CONFIG", mysql_check.ROOT / ".env"))
    values, port = mysql_check.config(path)
    grouped = defaultdict(list)
    names = defaultdict(set)
    total = 0
    days = {int(day.replace("-", "")): day for day in sessions}
    dates_sql = ",".join(["%s"] * len(days))
    extra = " AND gpdm IN (" + ",".join(["%s"] * len(codes)) + ")" if codes else ""
    with closing(mysql_check.connect(values, port, pymysql)) as conn, conn.cursor(pymysql.cursors.SSCursor) as cursor:
        cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        for market, table in TABLES.items():
            cursor.execute(f"SELECT gpdm, `date`, open, high, low, close, vol FROM `{table}` "
                           f"WHERE `date` IN ({dates_sql}){extra} LIMIT %s",
                           (*days, *codes, MAX_ROWS - total + 1))
            for code, day, *ohlcv in cursor:
                total += 1
                if total > MAX_ROWS:
                    raise ValueError("信号查询超出历史行数上限")
                if re.fullmatch(r"[0-9]{6}", code or "") and code.startswith(PREFIXES[market]):
                    grouped[code].append((days[day], *ohlcv))
        if grouped:
            cursor.execute("SELECT gpdm, gpmc FROM gp_dmmc LIMIT 20001")
            for index, (code, name) in enumerate(cursor, 1):
                if index > 20000:
                    raise ValueError("证券名称表超出上限")
                if code in grouped and name:
                    names[code].add(name)
    return grouped, {code: next(iter(values)) for code, values in names.items() if len(values) == 1}


def market_history(sessions, codes=()):
    with _LOCK:
        return _read(sessions, codes, int(monotonic() // 180))


def stock_signals(sessions, codes, *, detail=False, scope=()):
    histories, names = market_history(sessions, scope or codes)
    stocks = []
    for code in codes:
        try:
            frame = prepare_frame(histories.get(code, ()), sessions)
        except ValueError:
            frame = prepare_frame((), sessions)
        signals = [evaluate(rule, frame, sessions, code, names.get(code), trace=detail) for rule in CATALOG]
        counts = Counter(signal["status"] for signal in signals)
        item = {"code": code, "name": names.get(code), "counts": dict(counts)}
        item["signals"] = signals if detail else [
            {"id": signal["id"], "name": signal["name"]} for signal in signals if signal["status"] == "triggered"
        ]
        stocks.append(item)
    return {"asOf": sessions[-1], "stocks": stocks}


def scan(sessions, rule, *, codes=()):
    meta = CATALOG[rule]
    if meta["blocked"]:
        return {"asOf": sessions[-1], "scanned": 0, "stocks": [],
                "counts": {"unavailable": 1}, "unavailable": meta["blocked"]}
    # All requests for a given recent session reuse a bounded history window for a rule.
    # Larger-window strategies request more data explicitly.
    sessions = sessions[-history_window(meta):]
    histories, names = market_history(sessions, codes)
    counts = Counter()
    stocks = []
    for code, bars in histories.items():
        if not any(row[0] == sessions[-1] for row in bars):
            continue
        try:
            frame = prepare_frame(bars, sessions)
        except ValueError:
            counts["insufficient_data"] += 1
            continue
        signal = evaluate(rule, frame, sessions, code, names.get(code))
        counts[signal["status"]] += 1
        if signal["status"] == "triggered":
            stocks.append({"code": code, "name": names.get(code), "close": float(frame.iloc[0]["close"])})
    return {"asOf": sessions[-1], "scanned": sum(counts.values()), "counts": dict(counts),
            "stocks": sorted(stocks, key=lambda row: row["code"])}
