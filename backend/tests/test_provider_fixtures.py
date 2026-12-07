"""Offline fixture tests for the audited data sources.

Each test loads a real response captured on 2026-12-07 (see
``backend/tests/fixtures/``) and checks the field/time-semantics contract
documented in ``docs/provider-audit.md``. No network access is used, so the
audit is reproducible even when the upstream source is blocked or rate-limited.
"""
import datetime
import importlib.util
import json
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"

spec = importlib.util.spec_from_file_location("providers", Path(__file__).parents[1] / "app" / "providers.py")
providers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(providers)


def _load(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_cninfo_announcement_time_is_beijing_midnight():
    # 1796400000000 ms == 2026-12-04T16:00:00Z == 2026-12-05 00:00:00+08:00.
    assert providers.cninfo_announcement_date(1796400000000) == datetime.date(2026, 12, 5)


def test_cninfo_parse_announcements_from_fixture():
    payload = json.loads(_load("cninfo_announcement.json"))
    assert payload["totalAnnouncement"] == 1604
    rows = providers.cninfo_parse_announcements(payload)
    assert len(rows) == 3
    first = rows[0]
    assert first["sec_code"] == "000797"
    assert first["sec_name"] == "中国武夷"
    assert first["date"] == datetime.date(2026, 12, 5)
    assert first["adjunct_type"] == "PDF"
    # adjunctUrl is relative in the raw payload and must be normalized.
    assert first["adjunct_url"] == "http://static.cninfo.com.cn/finalpage/2026-12-05/1225710436.pdf"


def test_cninfo_parse_stock_master_from_fixture():
    payload = json.loads(_load("cninfo_stock_master_slice.json"))
    assert payload["total_entries"] == 6271
    assert payload["categories"] == {"A股": 6193, "B股": 77, "CDR": 1}
    rows = providers.cninfo_parse_stock_master(payload)
    assert rows[0] == {
        "code": "000001", "name": "平安银行", "pinyin": "payh",
        "category": "A股", "org_id": "gssz0000001",
    }
    cdr = [r for r in rows if r["category"] == "CDR"][0]
    assert cdr["code"] == "689009" and cdr["name"] == "九号公司" and cdr["org_id"] == "9900039199"


def test_sina_parse_quotes_from_fixture():
    quotes = {q["symbol"]: q for q in providers.sina_parse_quotes(_load("sina_quotes.txt"))}
    sh = quotes["sh600000"]
    assert sh["name"] == "浦发银行"
    assert sh["current"] == 10.42
    assert sh["prev_close"] == 10.41
    assert sh["date"] == "2026-12-07"
    assert sh["time"] == "15:34:58"
    assert sh["status"] == "00"
    assert quotes["sz000001"]["name"] == "平安银行"
    assert quotes["sz000001"]["current"] == 12.18


def test_tencent_parse_quotes_from_fixture():
    quotes = providers.tencent_parse_quotes(_load("tencent_quotes.txt"))
    assert len(quotes) == 2
    sh = quotes[0]
    assert sh["market_flag"] == "1"
    assert sh["name"] == "浦发银行"
    assert sh["code"] == "600000"
    assert sh["current"] == 10.42
    assert sh["prev_close"] == 10.41
    assert sh["open"] == 10.39
    assert sh["timestamp_beijing"] == "20261207161453"
    assert sh["currency"] == "CNY"
    assert quotes[1]["market_flag"] == "51"
    assert quotes[1]["code"] == "000001"


def test_tushare_missing_token_contract():
    payload = json.loads(_load("tushare_trade_cal_no_token.json"))
    error = providers.tushare_error(payload)
    assert error["code"] == 40101
    assert error["msg"] == "您上传Token！"
