"""Run each upstream probe in isolation with a bounded total request time."""
import argparse
import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

CASES = {
    "tool_trade_date_hist_sina": {},
    "calendar_trade_date_hist_sina": {},
    "stock_industry_category_cninfo": {},
    "stock_industry_change_cninfo": {"symbol": "000001", "start_date": "20200101", "end_date": "20261208"},
    "stock_notice_report": {"symbol": "全部", "date": "20260930"},
    "stock_news_em": {"symbol": "000001"},
    "stock_zh_a_hist_min_em": {"symbol": "000001", "period": "1"},
}


def probe(name):
    import akshare as ak
    function = getattr(ak, name)
    frame = function(**CASES[name])
    info = {"status": "PASS" if len(frame) else "FAIL (empty)", "rows": len(frame),
            "columns": list(frame.columns), "signature": str(inspect.signature(function))}
    for col in frame.columns.intersection(["trade_date", "发布时间", "公告日期", "时间", "变动日期", "变更日期", "终止日期", "起始日期", "行业分类日期"]):
        dates = frame[col].dropna().astype(str)
        if len(dates):
            info[col] = {"min": dates.min(), "max": dates.max(),
                         "dates": len(set(value[:10] for value in dates)),
                         "duplicates": int(dates.duplicated().sum()),
                         "date_only": bool(dates.str.fullmatch(r"\d{4}-\d{2}-\d{2}").all())}
            if col == "时间":
                info["sessions_at_1430"] = len(set(value[:10] for value in dates if value[11:16] == "14:30"))
    if name.endswith("trade_date_hist_sina"):
        days = list(frame["trade_date"])
        info["nulls"] = int(frame["trade_date"].isna().sum())
        info["weekends"] = sum(day.weekday() >= 5 for day in days)
        info["holiday_window"] = [str(day) for day in days if "2026-09-24" <= str(day) <= "2026-10-12"]
    if name in ("stock_news_em", "stock_notice_report"):
        info["http_links"] = sum(int(frame[col].astype(str).str.match(r"https?://").sum())
                                 for col in frame.columns if "链接" in col or "网址" in col)
    print(json.dumps(info, ensure_ascii=True))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*")
    parser.add_argument("--child", choices=CASES)
    args = parser.parse_args()
    if args.child:
        probe(args.child)
        return
    for name in args.names or CASES:
        if name not in CASES:
            parser.error(f"Unknown probe: {name}")
        try:
            result = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--child", name],
                                    capture_output=True, encoding="utf-8", errors="replace",
                                    env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=45)
            print(name, result.stdout.strip() if result.returncode == 0 else result.stderr.strip().splitlines()[-1],
                  flush=True)
        except subprocess.TimeoutExpired:
            print(name, "TimeoutExpired: 45 seconds", flush=True)


if __name__ == "__main__":
    main()
