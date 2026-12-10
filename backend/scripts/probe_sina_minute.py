"""Inspect recent unadjusted one-minute Sino-market bars without storing payloads."""
import argparse
from collections import Counter
from datetime import date, datetime, time, timedelta
import json
import re


def expected_minutes(day):
    starts = (datetime.combine(day, time(9, 31)), datetime.combine(day, time(13, 1)))
    return {start + timedelta(minutes=i) for start in starts for i in range(120)}


def summarize(frame, day):
    timestamps = [datetime.fromisoformat(value) for value in frame["day"]]
    counts = Counter(value.date().isoformat() for value in timestamps)
    clock = datetime.combine(day, time(14, 30))
    available = set(timestamps)
    quoted = frame.loc[frame["day"] == clock.isoformat(sep=" ")]
    return {
        "rows": len(frame),
        "fields": list(frame),
        "first": str(min(timestamps)) if timestamps else None,
        "last": str(max(timestamps)) if timestamps else None,
        "sessions": dict(sorted(counts.items())),
        "duplicate_timestamps": len(timestamps) - len(available),
        "sample_date": str(day),
        "missing_session_minutes": [str(value.time()) for value in sorted(expected_minutes(day) - available)],
        "bar_label_1430": quoted.to_dict("records"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("symbols", nargs="+")
    parser.add_argument("--date", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    if len(args.symbols) > 3 or any(not re.fullmatch(r"(sh|sz)\d{6}", symbol) for symbol in args.symbols):
        parser.error("provide up to three symbols, for example sh600519")
    import akshare as ak

    if ak.__version__ != "1.20.76":
        parser.error(f"this probe requires AKShare 1.20.76 (found {ak.__version__})")
    failed = False
    for symbol in args.symbols:
        try:
            frame = ak.stock_zh_a_hist_min_sina(symbol=symbol, period="1", adjust="")
            if frame.empty:
                raise ValueError("empty response")
            report = summarize(frame, args.date)
            print(json.dumps({"symbol": symbol, **report}, ensure_ascii=True), flush=True)
            failed |= len(report["bar_label_1430"]) != 1
        except Exception as exc:
            failed = True
            print(json.dumps({"symbol": symbol, "error_type": type(exc).__name__, "error": str(exc)}), flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
