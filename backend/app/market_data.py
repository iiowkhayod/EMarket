"""Bounded, read-only daily bars from the configured MySQL source."""
import argparse
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import re
import sys

import mysql_check

TABLES = {"sh": "gp_main_sh", "sz": "gp_main_sz"}
MAX_ROWS = 10000


class QueryLimitError(ValueError):
    pass


def read_bars(cursor, market, start, end, codes=()):
    codes = tuple(dict.fromkeys(codes))
    if len(codes) > 50 or any(not re.fullmatch(r"[0-9]{6}", code) for code in codes):
        raise QueryLimitError("最多查询 50 个六位股票代码")
    if start > end or (end - start).days >= (31 if codes else 1):
        raise QueryLimitError("按代码查询最多 31 个自然日，全市场查询限单日")
    if market not in (*TABLES, "both"):
        raise QueryLimitError("未知市场")

    cursor.execute("START TRANSACTION READ ONLY")
    params = (int(start.strftime("%Y%m%d")), int(end.strftime("%Y%m%d")))
    code_filter = ""
    if codes:
        code_filter = " AND gpdm IN (" + ",".join(["%s"] * len(codes)) + ")"
        params += codes
    bars = []
    for exchange, table in TABLES.items():
        if market not in (exchange, "both"):
            continue
        cursor.execute(
            f"SELECT gpdm, `date`, open, high, low, close, amount, vol FROM `{table}` "
            f"WHERE `date` BETWEEN %s AND %s{code_filter} LIMIT %s",
            (*params, MAX_ROWS - len(bars) + 1),
        )
        bars.extend({"exchange": exchange, "source_table": table, **row} for row in cursor.fetchall())
        if len(bars) > MAX_ROWS:
            raise QueryLimitError("结果超过 10000 条，请缩小查询范围")

    names = {}
    if bars:
        present = sorted({bar["gpdm"] for bar in bars})
        placeholders = ",".join(["%s"] * len(present))
        cursor.execute(f"SELECT gpdm, gpmc FROM gp_dmmc WHERE gpdm IN ({placeholders})", present)
        for row in cursor.fetchall():
            if row["gpmc"]:
                names.setdefault(row["gpdm"], set()).add(row["gpmc"])
    for bar in bars:
        matches = names.get(bar["gpdm"], set())
        bar["gpmc"] = next(iter(matches)) if len(matches) == 1 else None
    return sorted(bars, key=lambda row: (-row["date"], row["exchange"], row["gpdm"]))


def main():
    parser = argparse.ArgumentParser(description="读取沪深日线及股票名称")
    parser.add_argument("--market", choices=(*TABLES, "both"), default="both")
    parser.add_argument("--date", type=date.fromisoformat, help="查询结束日，默认北京时间当天")
    parser.add_argument("--start", type=date.fromisoformat, help="查询开始日，默认与结束日相同")
    parser.add_argument("--code", action="append", default=[])
    args = parser.parse_args()
    end = args.date or datetime.now(timezone(timedelta(hours=8))).date()
    try:
        values, port = mysql_check.config()
        import pymysql
        from pymysql.cursors import DictCursor

        with mysql_check.connect(values, port, pymysql) as connection:
            with connection.cursor(DictCursor) as cursor:
                bars = read_bars(cursor, args.market, args.start or end, end, args.code)
    except QueryLimitError as exc:
        parser.error(str(exc))
    except Exception as exc:
        code = exc.args[0] if exc.args and isinstance(exc.args[0], int) else ""
        print("行情查询失败", type(exc).__name__, code, file=sys.stderr)
        return 1
    print(json.dumps(bars, default=decimal_text, allow_nan=False))
    return 0


def decimal_text(value):
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError("Unexpected result type")


if __name__ == "__main__":
    sys.exit(main())
