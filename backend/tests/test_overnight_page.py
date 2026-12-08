from datetime import date
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from overnight_page import read_strategy_output, render


def test_page_distinguishes_missing_close_empty_and_real(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKET_OVERNIGHT_RESULTS", str(tmp_path))
    query = "date=2026-09-30"
    path = tmp_path / "2026-09-30.json"
    assert "缺少 14:30 快照" in render(query)
    payload = {"decision_at": "2026-09-30T14:30:00+08:00",
               "snapshot_at": "2026-09-30T15:00:00+08:00",
               "snapshot_complete": True, "candidates": []}
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert read_strategy_output(date(2026, 9, 30), tmp_path) == (None, [])
    payload["snapshot_at"] = "2026-09-30T14:29:00+08:00"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert "数据齐全但无候选" in render(query)
    payload["candidates"] = [{"rank": 1, "code": "000001", "name": "<unsafe>"}]
    path.write_text(json.dumps(payload), encoding="utf-8")
    page = render(query)
    assert "真实结果" in page and "&lt;unsafe&gt;" in page
    assert "<td>缺失</td>" in page
    assert "演示数据" in render("demo=1")
