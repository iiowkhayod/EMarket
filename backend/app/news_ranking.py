"""Replay daily-bar selection with and without a point-in-time news overlay."""

import argparse
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
import json
import math
from pathlib import Path
import re
from statistics import mean
import unicodedata


SHANGHAI = timezone(timedelta(hours=8))
DAILY_RULES = ("ma_cross", "channel_breakout", "rsi_rebound")
OVERNIGHT_RULE = "overnight_momentum"
NEWS_RULES = {
    "收到中标通知书": 0.6,
    "签订重大合同": 0.6,
    "业绩预增": 0.5,
    "业绩预亏": -0.6,
    "终止重大合同": -0.8,
    "被立案调查": -1.0,
}


def timestamp(value):
    time = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if time.utcoffset() is None:
        raise ValueError("timestamps must include a time zone")
    return time


def stock_key(row):
    exchange, code = row["exchange"], row["code"]
    if exchange not in ("sh", "sz") or not re.fullmatch(r"[0-9]{6}", code):
        raise ValueError("expected a Shanghai or Shenzhen six-digit stock code")
    return exchange, code


def rsi(closes):
    changes = [after - before for before, after in zip(closes, closes[1:])]
    gain = mean(max(change, 0) for change in changes)
    loss = mean(max(-change, 0) for change in changes)
    return 100 * gain / (gain + loss) if gain + loss else 50


def baseline_signals(bars):
    closes = [bar[1] for bar in bars]
    signals = {}
    if len(bars) >= 11:
        previous_gap = mean(closes[-6:-1]) / mean(closes[-11:-1]) - 1
        gap = mean(closes[-5:]) / mean(closes[-10:]) - 1
        if previous_gap <= 0 < gap:
            signals["ma_cross"] = gap
        previous_high = max(bar[2] for bar in bars[-11:-1])
        if closes[-1] > previous_high:
            signals["channel_breakout"] = closes[-1] / previous_high - 1
    if len(bars) >= 9:
        old_rsi = rsi(closes[-9:-1])
        new_rsi = rsi(closes[-8:])
        if old_rsi <= 30 < new_rsi:
            signals["rsi_rebound"] = new_rsi - old_rsi
    return signals


def visible_bars(rows, decision_at, *, overnight):
    bars = defaultdict(dict)
    day = decision_at.astimezone(SHANGHAI).date()
    for row in rows:
        trading_day = date.fromisoformat(row["date"])
        if timestamp(row["available_at"]) > decision_at or trading_day > day or (overnight and trading_day == day):
            continue
        key = stock_key(row)
        close, high = float(row["close"]), float(row["high"])
        if not (math.isfinite(close) and math.isfinite(high) and 0 < close <= high):
            raise ValueError("expected finite daily prices with 0 < close <= high")
        if trading_day in bars[key]:
            raise ValueError("duplicate daily bar for a stock")
        bars[key][trading_day] = (trading_day, close, high, row.get("volume_shares"))
    return {
        key: [history[day] for day in sorted(history)]
        for key, history in bars.items()
        if overnight or day in history
    }


def overnight_signals(rows, bars, decision_at, *, metrics=None):
    seen = set()
    for row in rows:
        observed = timestamp(row["observed_at"])
        available = timestamp(row["available_at"])
        if not decision_at - timedelta(minutes=2) <= observed <= available <= decision_at:
            continue
        key = stock_key(row)
        if key in seen:
            raise ValueError("expected one eligible intraday quote per stock")
        seen.add(key)
        history = bars.get(key, [])
        if len(history) < 60 or any(bar[3] is None for bar in history[-20:]):
            continue
        price, volume, shares = (float(row[name]) for name in ("price", "volume_shares", "float_shares"))
        previous_volumes = [float(bar[3]) for bar in history[-20:]]
        if any(not math.isfinite(value) or value <= 0
               for value in (price, volume, shares, *previous_volumes)):
            raise ValueError("overnight momentum requires positive prices, volumes and float shares")
        closes = [bar[1] for bar in history[-59:]] + [price]
        gain = price / closes[-2] - 1
        average5 = mean(previous_volumes[-5:])
        averages_by_window = [mean(closes[-window:]) for window in (5, 10, 20, 60)]
        ma5, ma10, ma20, ma60 = averages_by_window
        if metrics is not None:
            metrics[key] = {"name": row.get("name"), "change_pct": round(gain * 100, 4),
                            "volume_ratio": round(volume / average5, 4),
                            "volume_shares": volume, "turnover_pct": round(volume / shares * 100, 4),
                            "float_cap": round(price * shares, 2), "observed_at": observed}
        if (0.03 <= round(gain, 10) <= 0.05 and volume > average5
                and 0.05 <= volume / shares <= 0.10 and 5e9 <= price * shares <= 20e9
                and average5 > mean(previous_volumes) * 1.2 and price > ma5 > ma10 > ma20 > ma60):
            yield gain, key


def visible_news(rows, decision_at):
    revisions = {}
    cutoff = decision_at - timedelta(hours=48)
    for row in rows:
        available_at = timestamp(row["available_at"])
        if available_at > decision_at:
            continue
        identity = stock_key(row), row["event_id"]
        revision = row["revision"], available_at
        previous = revisions.get(identity)
        if previous and revision == previous[0] and row != previous[1]:
            raise ValueError("conflicting records for the same event revision")
        if previous is None or revision > previous[0]:
            revisions[identity] = (revision, row)
    evidence = defaultdict(list)
    for (key, event_id), ((revision, available_at), row) in sorted(revisions.items()):
        if (available_at < cutoff or row["status"] != "confirmed"
                or row["source_kind"] != "issuer_disclosure" or not row.get("source_url")):
            continue
        title = unicodedata.normalize("NFKC", row["title"])
        if any(word in title for word in ("澄清", "否认", "未收到", "未签订", "不涉及")):
            continue
        matches = [(word, score) for word, score in NEWS_RULES.items() if word in title]
        if not matches or min(score for _, score in matches) < 0 < max(score for _, score in matches):
            continue
        phrase, weight = max(matches, key=lambda match: abs(match[1]))
        age_hours = (decision_at - available_at).total_seconds() / 3600
        evidence[key].append({
            "event_id": event_id, "revision": revision, "source_url": row.get("source_url"),
            "available_at": available_at.isoformat(), "matched": phrase,
            "weight": weight * 2 ** (-age_hours / 24),
        })
    return evidence


def averages(baseline, overlay, rows):
    if rows is None or not baseline:
        return None
    outcomes = {}
    for row in rows:
        key = stock_key(row)
        if key in outcomes:
            raise ValueError("duplicate realized outcome for a stock")
        value = row.get("net_return")
        if value is not None and not math.isfinite(float(value)):
            raise ValueError("net return must be finite")
        outcomes[key] = float(value) if value is not None else None

    picks = [{stock_key(row) for row in arm} for arm in (baseline, overlay)]
    missing = (picks[0] | picks[1]) - {key for key, value in outcomes.items() if value is not None}
    if missing:
        return {"status": "incomplete", "missing_union_outcomes": len(missing)}
    base, adjusted = (mean(outcomes[key] for key in sorted(arm)) for arm in picks)
    return {"status": "paired", "baseline_mean": base, "overlay_mean": adjusted, "delta": adjusted - base}


def replay(snapshot, *, top_k=10, alpha=0.2, calendar=None):
    decision_at = timestamp(snapshot["decision_at"])
    local_decision = decision_at.astimezone(SHANGHAI)
    decision_time = local_decision.time()
    mode = snapshot.get("mode", "daily")
    if mode not in ("daily", "overnight"):
        raise ValueError("expected mode daily or overnight")
    overnight = mode == "overnight"
    if overnight and decision_time != time(14, 30):
        raise ValueError("overnight replay requires a 14:30 decision in Shanghai time")
    if not overnight and decision_time < time(15, 0):
        raise ValueError("daily-bar replay requires an after-close decision")
    if top_k < 1 or not 0 <= alpha <= 1:
        raise ValueError("expected top_k >= 1 and 0 <= alpha <= 1")
    next_day = calendar.next_session(local_decision.date()) if overnight and calendar is not None else None
    bars = visible_bars(snapshot["bars"], decision_at, overnight=overnight)
    news = visible_news(snapshot.get("news", []), decision_at)
    metrics = {}
    if overnight:
        candidates = {OVERNIGHT_RULE: list(overnight_signals(
            snapshot["intraday"], bars, decision_at, metrics=metrics))}
    else:
        candidates = {rule: [] for rule in DAILY_RULES}
        for key, history in bars.items():
            for rule, value in baseline_signals(history).items():
                candidates[rule].append((value, key))

    results = {}
    for rule, selected in candidates.items():
        levels = sorted({value for value, _ in selected})
        ranks = {value: index / max(1, len(levels) - 1) for index, value in enumerate(levels)}
        ranked = []
        for value, (exchange, code) in selected:
            evidence = news[(exchange, code)]
            news_score = max(-1, min(1, sum(item["weight"] for item in evidence)))
            ranked.append({"exchange": exchange, "code": code, "raw_signal": value,
                           "baseline_score": ranks[value], "news_score": news_score,
                           "combined_score": ranks[value] + alpha * news_score, "evidence": evidence})
        baseline = sorted(ranked, key=lambda row: (-row["baseline_score"], stock_key(row)))
        overlay = sorted(ranked, key=lambda row: (-row["combined_score"], -row["baseline_score"], stock_key(row)))
        results[rule] = {"candidate_count": len(ranked), "baseline": baseline[:top_k], "overlay": overlay[:top_k],
                         "outcomes": averages(baseline[:top_k], overlay[:top_k], snapshot.get("outcomes"))}
    result = {"mode": mode, "decision_at": decision_at.isoformat(), "alpha": alpha, "top_k": top_k, "rules": results}
    if overnight:
        complete = (snapshot.get("snapshot_complete") is True and bool(metrics)
                    and len(metrics) == len(snapshot["intraday"]))
        result.update({
            "next_trade_date": next_day.isoformat() if next_day else None,
            "snapshot_complete": complete,
            "snapshot_at": max(item["observed_at"] for item in metrics.values()).isoformat() if complete else None,
            "candidates": [],
        })
        if complete:
            baseline_ranks = {stock_key(row): index for index, row in enumerate(baseline, 1)}
            for rank, row in enumerate(overlay, 1):
                key = stock_key(row)
                details = {k: v for k, v in metrics[key].items() if k != "observed_at"}
                result["candidates"].append({**row, **details, "rank": rank,
                                             "mechanical_rank": baseline_ranks[key],
                                             "news_rank": rank, "rank_change": baseline_ranks[key] - rank})
    return result


def replay_series(snapshots, *, top_k, alpha, calendar=None):
    runs = [replay(snapshot, top_k=top_k, alpha=alpha, calendar=calendar) for snapshot in snapshots]
    if not runs or len({run["mode"] for run in runs}) != 1:
        raise ValueError("expected a nonempty snapshot array with a single experiment mode")
    days = [timestamp(run["decision_at"]).astimezone(SHANGHAI).date() for run in runs]
    if days != sorted(set(days)):
        raise ValueError("expected snapshots in increasing order with one decision per trading day")
    summary = {}
    for rule in runs[0]["rules"]:
        sessions = [run["rules"][rule] for run in runs if run["rules"][rule]["candidate_count"]]
        paired = [result["outcomes"] for result in sessions
                  if result["outcomes"] and result["outcomes"]["status"] == "paired"]
        summary[rule] = {
            "candidate_sessions": len(sessions),
            "paired_sessions": len(paired),
            "sessions_without_paired_outcomes": len(sessions) - len(paired),
            "mean_paired_delta": mean(row["delta"] for row in paired) if paired else None,
        }
    return {"summary": summary, "sessions": runs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="point-in-time JSON snapshot or ordered snapshot array")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--alpha", type=float, default=0.2)
    parser.add_argument("--publish-overnight", type=Path, metavar="DIRECTORY",
                        help="write a complete single-day overnight result for the results page")
    args = parser.parse_args()
    try:
        snapshot = json.loads(args.input.read_text(encoding="utf-8-sig"))
        evaluate = replay_series if isinstance(snapshot, list) else replay
        items = snapshot if isinstance(snapshot, list) else [snapshot]
        calendar = None
        if any(item.get("mode") == "overnight" for item in items):
            from trading_calendar import cache_path, load_cache

            calendar = load_cache(cache_path())
        result = evaluate(snapshot, top_k=args.top_k, alpha=args.alpha, calendar=calendar)
        if args.publish_overnight:
            if not result.get("snapshot_complete"):
                raise ValueError("publishing requires one overnight session with a complete point-in-time snapshot")
            directory = args.publish_overnight
            directory.mkdir(parents=True, exist_ok=True)
            day = timestamp(result["decision_at"]).astimezone(SHANGHAI).date()
            from tempfile import NamedTemporaryFile

            with NamedTemporaryFile(dir=directory, delete=False, mode="w", encoding="utf-8") as handle:
                temp = Path(handle.name)
            try:
                temp.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf-8")
                temp.replace(directory / f"{day}.json")
            finally:
                temp.unlink(missing_ok=True)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
