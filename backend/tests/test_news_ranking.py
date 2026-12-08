from datetime import date, timedelta
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
from news_ranking import baseline_signals, replay, replay_series


def bars(code, prices):
    start = date(2026, 11, 23)
    sessions = [start + timedelta(days=i) for i in range(15) if (start + timedelta(days=i)).weekday() < 5]
    return [{"exchange": "sz", "code": code, "date": session.isoformat(),
             "available_at": f"{session}T15:10:00+08:00", "close": close, "high": close + 0.1}
            for session, close in zip(sessions, prices)]


def event(code, **changes):
    return {"exchange": "sz", "code": code, "available_at": "2026-12-07T15:15:00+08:00",
            "event_id": "E1", "revision": 1, "source_kind": "issuer_disclosure",
            "status": "confirmed", "title": "关于收到中标通知书的公告",
            "source_url": "https://example.org/announcement", **changes}


def fixture():
    prices = [10] * 10 + [11]
    return {"decision_at": "2026-12-07T16:00:00+08:00",
            "bars": bars("000001", prices) + bars("000002", prices) + bars("000003", [10] * 11)}


def test_rules_implement_crossings_and_use_previous_channel():
    def series(closes):
        return [(None, close, close + 0.1) for close in closes]

    assert set(baseline_signals(series([10] * 10 + [11]))) == {"ma_cross", "channel_breakout"}
    assert baseline_signals(series([10] * 11)) == {}
    assert "rsi_rebound" in baseline_signals(series([15, 14, 13, 12, 11, 10, 9, 8, 12]))


def test_overlay_reranks_same_pool_and_compares_paired_outcomes():
    snapshot = fixture()
    snapshot["news"] = [event("000002"), event("000002"), event("000003", event_id="E2")]
    snapshot["outcomes"] = [{"exchange": "sz", "code": "000001", "net_return": 0.01},
                            {"exchange": "sz", "code": "000002", "net_return": 0.02}]
    rule = replay(snapshot, top_k=1)["rules"]["channel_breakout"]
    assert rule["candidate_count"] == 2
    assert rule["baseline"][0]["code"] == "000001"
    assert rule["overlay"][0]["code"] == "000002"
    assert len(rule["overlay"][0]["evidence"]) == 1
    assert rule["outcomes"]["delta"] == pytest.approx(0.01)
    snapshot["outcomes"].pop()
    assert replay(snapshot, top_k=1)["rules"]["channel_breakout"]["outcomes"]["status"] == "incomplete"


def test_future_unconfirmed_and_retracted_evidence_do_not_rank():
    snapshot = fixture()
    snapshot["news"] = [event("000002"),
                        event("000002", revision=2, title="关于澄清未收到中标通知书的公告"),
                        event("000002", event_id="future", available_at="2026-12-07T16:01:00+08:00"),
                        event("000002", event_id="rumor", status="rumor"),
                        event("000002", event_id="media", source_kind="media")]
    rule = replay(snapshot, top_k=2)["rules"]["channel_breakout"]
    assert rule["overlay"] == rule["baseline"]
    assert all(not row["evidence"] for row in rule["overlay"])
    snapshot["bars"][-12]["available_at"] = "2026-12-07T16:01:00+08:00"
    # The current daily bar for 000002 was unavailable at the decision time.
    assert replay(snapshot, top_k=2)["rules"]["channel_breakout"]["candidate_count"] == 1


def test_series_counts_missing_outcomes_and_rejects_duplicate_dates():
    snapshot = fixture()
    options = {"top_k": 1, "alpha": 0.2}
    summary = replay_series([snapshot], **options)["summary"]["ma_cross"]
    assert summary["candidate_sessions"] == 1
    assert summary["sessions_without_paired_outcomes"] == 1
    assert summary["mean_paired_delta"] is None
    with pytest.raises(ValueError, match="one decision"):
        replay_series([snapshot, snapshot], **options)


def test_overnight_filter_uses_only_fresh_quotes_and_prior_daily_bars():
    day = date(2026, 12, 7)
    dates = [day - timedelta(days=i) for i in range(1, 100)
             if (day - timedelta(days=i)).weekday() < 5]
    history = [{"exchange": "sz", "code": "000001", "date": str(session),
                "available_at": f"{session}T15:10:00+08:00", "close": 9.41 + index / 100,
                "high": 9.51 + index / 100, "volume_shares": 30_000_000 if index >= 55 else 10_000_000}
               for index, session in enumerate(sorted(dates[:60]))]
    history.append({**history[-1], "date": str(day), "available_at": f"{day}T14:29:00+08:00",
                    "close": 20, "high": 21})
    quote = {"exchange": "sz", "code": "000001", "price": 10.4, "volume_shares": 40_000_000,
             "float_shares": 600_000_000, "observed_at": f"{day}T14:29:00+08:00",
             "available_at": f"{day}T14:29:05+08:00"}
    snapshot = {"mode": "overnight", "decision_at": f"{day}T14:30:00+08:00",
                "bars": history, "intraday": [quote]}
    from trading_calendar import TradingCalendar

    snapshot["snapshot_complete"] = True
    report = replay(snapshot, calendar=TradingCalendar([day, day + timedelta(days=1)]))
    assert report["next_trade_date"] == "2026-12-08"
    assert report["snapshot_at"] == "2026-12-07T14:29:00+08:00"
    assert report["candidates"][0]["turnover_pct"] == pytest.approx(6.6667)
    assert report["candidates"][0]["mechanical_rank"] == report["candidates"][0]["news_rank"] == 1
    result = report["rules"]["overnight_momentum"]
    assert result["candidate_count"] == 1
    assert result["baseline"][0]["raw_signal"] == pytest.approx(0.04)
    quote["available_at"] = f"{day}T14:31:00+08:00"
    stale = replay(snapshot)
    assert stale["rules"]["overnight_momentum"]["candidate_count"] == 0
    assert stale["snapshot_complete"] is False
    assert stale["snapshot_at"] is None
