"""Network clients for the audited public providers.

Each client performs only HTTP I/O and delegates field/time semantics to the
pure parsers in ``providers.py``. Authorization-required sources (Tushare)
raise :class:`ProviderAuthError` instead of returning partial data, so callers
can surface a clear "needs token" status.

Real responses are exercised in manual smoke tests and captured under
``backend/tests/fixtures/``; the offline tests in ``test_provider_clients.py``
replay those bytes through the same code path, so the wiring is verifiable
without network access.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

import providers


class ProviderAuthError(RuntimeError):
    """A source requires credentials or permission we do not have."""


USER_AGENT = "MarketIntelligence/0.1 (local personal research)"
_TIMEOUT = 15


def _http_get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        return resp.read()


def _http_post(url, headers=None, data=None):
    req = urllib.request.Request(url, headers=headers or {}, data=data)
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        return resp.read()


# --- 巨潮资讯 cninfo ---------------------------------------------------------

def fetch_cninfo_announcements(start, end, page_num=1, page_size=30, column="szse", stock=None):
    """Query disclosure announcements for a date range.

    ``start``/``end`` are ``YYYY-MM-DD`` strings. Returns ``(meta, rows)`` where
    ``meta`` holds paging totals and ``rows`` are normalized announcement dicts.
    """
    data = urllib.parse.urlencode({
        "pageNum": str(page_num), "pageSize": str(page_size), "column": column,
        "tabName": "fulltext", "plate": "", "stock": stock or "",
        "searchkey": "", "secid": "", "category": "", "trade": "",
        "seDate": f"{start}~{end}", "sortName": "", "sortType": "",
        "isHLtitle": "true",
    }).encode("utf-8")
    headers = {
        "User-Agent": USER_AGENT,
        "Referer": "http://www.cninfo.com.cn/new/commonUrl/pageOfSearch?url=disclosure/list/search",
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    raw = _http_post("http://www.cninfo.com.cn/new/hisAnnouncement/query", headers, data)
    payload = json.loads(raw.decode("utf-8"))
    meta = {
        "total_announcement": payload.get("totalAnnouncement"),
        "total_record_num": payload.get("totalRecordNum"),
        "has_more": payload.get("hasMore"),
        "total_pages": payload.get("totalpages"),
    }
    return meta, providers.cninfo_parse_announcements(payload)


def fetch_cninfo_stock_master():
    """Download the securities master and return normalized rows.

    The endpoint is ``szse_stock.json`` but (despite its name) contains the
    full A/B/CDR list; see docs/provider-audit.md."""
    raw = _http_get("http://www.cninfo.com.cn/new/data/szse_stock.json", {"User-Agent": USER_AGENT})
    payload = json.loads(raw.decode("utf-8"))
    return providers.cninfo_parse_stock_master(payload)


# --- 行情（新浪 / 腾讯）-------------------------------------------------------

def fetch_sina_quotes(symbols):
    """Fetch realtime snapshots from hq.sinajs.cn (GB18030 wire encoding)."""
    if isinstance(symbols, str):
        symbols = [symbols]
    url = "https://hq.sinajs.cn/list=" + ",".join(symbols)
    raw = _http_get(url, {"User-Agent": USER_AGENT, "Referer": "https://finance.sina.com.cn/"})
    return providers.sina_parse_quotes(raw.decode("gb18030", "replace"))


def fetch_tencent_quotes(symbols):
    """Fetch realtime snapshots from qt.gtimg.cn (GBK wire encoding)."""
    if isinstance(symbols, str):
        symbols = [symbols]
    url = "https://qt.gtimg.cn/q=" + ",".join(symbols)
    raw = _http_get(url, {"User-Agent": USER_AGENT})
    return providers.tencent_parse_quotes(raw.decode("gbk", "replace"))


# --- Tushare Pro（授权门控）---------------------------------------------------

def fetch_tushare_trade_cal(token, exchange="SSE", start="20261201", end="20261207"):
    """Trading calendar via Tushare Pro ``trade_cal``.

    Missing/invalid tokens surface as business error code 40101 (the upstream
    returns HTTP 200 with that code). The success path is unverified: no token
    is configured, so this is auth-gated and returns the raw ``data`` field only
    once a valid token is supplied and the response is confirmed."""
    if not token:
        raise ProviderAuthError(
            "Tushare Pro requires a token; trade_cal without one returns code 40101 "
            "(msg: 您上传Token！). Register and set a token before use.")
    data = json.dumps({
        "api_name": "trade_cal",
        "token": token,
        "params": {"exchange": exchange, "start_date": start, "end_date": end},
        "fields": "",
    }).encode("utf-8")
    raw = _http_post("http://api.tushare.pro",
                     {"Content-Type": "application/json", "User-Agent": USER_AGENT}, data)
    payload = json.loads(raw.decode("utf-8"))
    error = providers.tushare_error(payload)
    if error["code"] != 0:
        if error["code"] == 40101:
            raise ProviderAuthError(f"Tushare auth failed: {error['msg']} (code {error['code']})")
        raise RuntimeError(f"Tushare error {error['code']}: {error['msg']}")
    return payload.get("data")
