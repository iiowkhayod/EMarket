"""Offline client tests: replay captured wire bytes through the fetch layer.

The fixtures under ``backend/tests/fixtures/`` were captured as UTF-8 text for
readability, so each test re-encodes them back to the source's real wire
encoding (GB18030 for sina, GBK for tencent, UTF-8 for cninfo/Tushare) before
handing them to the mocked HTTP layer. This exercises the same decode path as
a real request without touching the network.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

APP = Path(__file__).parents[1] / "app"
FIXTURES = Path(__file__).parent / "fixtures"


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, APP / filename)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


providers = _load("providers", "providers.py")
client = _load("providers_client", "providers_client.py")


def _wire_bytes(name, encoding):
    return (FIXTURES / name).read_text(encoding="utf-8").encode(encoding)


def _capture(monkeypatch, http_attr, name, encoding):
    calls = {}

    def fake(url, headers=None, data=None):
        calls["url"] = url
        calls["headers"] = headers
        calls["data"] = data
        return _wire_bytes(name, encoding)

    monkeypatch.setattr(client, http_attr, fake)
    return calls


def test_fetch_cninfo_announcements(monkeypatch):
    calls = _capture(monkeypatch, "_http_post", "cninfo_announcement.json", "utf-8")
    meta, rows = client.fetch_cninfo_announcements("2026-12-05", "2026-12-05", page_size=3)
    assert meta["total_announcement"] == 1604
    assert meta["has_more"] is True and meta["total_pages"] == 534
    assert len(rows) == 3
    first = rows[0]
    assert first["sec_code"] == "000797"
    assert first["date"].isoformat() == "2026-12-05"
    assert first["adjunct_url"] == "http://static.cninfo.com.cn/finalpage/2026-12-05/1225710436.pdf"
    # cninfo rejects requests without the required headers; verify they are sent.
    assert calls["headers"]["Referer"].startswith("http://www.cninfo.com.cn/")
    assert calls["headers"]["X-Requested-With"] == "XMLHttpRequest"


def test_fetch_cninfo_stock_master(monkeypatch):
    _capture(monkeypatch, "_http_get", "cninfo_stock_master_slice.json", "utf-8")
    rows = client.fetch_cninfo_stock_master()
    assert rows[0]["code"] == "000001" and rows[0]["name"] == "平安银行"
    categories = {r["category"] for r in rows}
    assert categories == {"A股", "B股", "CDR"}
    assert any(r["code"] == "689009" and r["name"] == "九号公司" for r in rows)


def test_fetch_sina_quotes(monkeypatch):
    calls = _capture(monkeypatch, "_http_get", "sina_quotes.txt", "gb18030")
    quotes = {q["symbol"]: q for q in client.fetch_sina_quotes(["sh600000", "sz000001"])}
    assert quotes["sh600000"]["name"] == "浦发银行"
    assert quotes["sh600000"]["current"] == 10.42
    assert quotes["sh600000"]["date"] == "2026-12-07"
    assert quotes["sh600000"]["status"] == "00"
    assert quotes["sz000001"]["name"] == "平安银行"
    # sina requires a Referer; verify the client sends one.
    assert calls["headers"]["Referer"] == "https://finance.sina.com.cn/"


def test_fetch_tencent_quotes(monkeypatch):
    _capture(monkeypatch, "_http_get", "tencent_quotes.txt", "gbk")
    quotes = client.fetch_tencent_quotes(["sh600000", "sz000001"])
    assert len(quotes) == 2
    sh = quotes[0]
    assert sh["market_flag"] == "1" and sh["code"] == "600000"
    assert sh["current"] == 10.42 and sh["currency"] == "CNY"
    assert quotes[1]["market_flag"] == "51"


def test_fetch_tushare_trade_cal_requires_token():
    with pytest.raises(client.ProviderAuthError):
        client.fetch_tushare_trade_cal("")


def test_fetch_tushare_trade_cal_40101(monkeypatch):
    _capture(monkeypatch, "_http_post", "tushare_trade_cal_no_token.json", "utf-8")
    with pytest.raises(client.ProviderAuthError) as exc:
        client.fetch_tushare_trade_cal("bad-token")
    assert "40101" in str(exc.value)
