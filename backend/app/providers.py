"""Pure parsers for audited data sources.

No network, no database, no side effects: these functions turn the raw
responses captured in ``backend/tests/fixtures/`` into normalized records.
Field contracts and time semantics are recorded in ``docs/provider-audit.md``;
keeping the parsers here means the audit is reproducible offline and A6/A7
can reuse the same field mapping without re-deriving it.
"""
from __future__ import annotations

import datetime as _dt
import re

BEIJING = _dt.timezone(_dt.timedelta(hours=8))
CNINFO_STATIC_BASE = "http://static.cninfo.com.cn/"


# --- 巨潮资讯 cninfo (http://www.cninfo.com.cn) -----------------------------

def cninfo_announcement_date(announcement_time_ms):
    """cninfo ``announcementTime`` is epoch milliseconds that always resolve to
    00:00:00+08:00 (Beijing midnight). It is a *disclosure date*, not the exact
    disclosure instant, so only the date is meaningful."""
    return _dt.datetime.fromtimestamp(int(announcement_time_ms) / 1000.0, BEIJING).date()


def cninfo_parse_announcements(payload):
    """Normalize ``hisAnnouncement/query`` results.

    ``adjunctUrl`` is relative to ``http://static.cninfo.com.cn/`` and is
    normalized to an absolute URL here."""
    out = []
    for item in (payload.get("announcements") or []):
        adjunct = item.get("adjunctUrl")
        if adjunct and not adjunct.startswith(("http://", "https://")):
            adjunct = CNINFO_STATIC_BASE + adjunct
        out.append({
            "sec_code": item.get("secCode"),
            "sec_name": item.get("secName"),
            "org_id": item.get("orgId"),
            "announcement_id": item.get("announcementId"),
            "title": item.get("announcementTitle"),
            "date": cninfo_announcement_date(item["announcementTime"]),
            "adjunct_url": adjunct,
            "adjunct_type": item.get("adjunctType"),
            "page_column": item.get("pageColumn"),
        })
    return out


def cninfo_parse_stock_master(payload):
    """Normalize the securities master (``szse_stock.json``). The file is UTF-8
    and, despite its name, contains the full A/B/CDR securities list, not only
    SZSE-listed names."""
    return [
        {
            "code": item.get("code"),
            "name": item.get("zwjc"),
            "pinyin": item.get("pinyin"),
            "category": item.get("category"),
            "org_id": item.get("orgId"),
        }
        for item in (payload.get("stockList") or [])
    ]


# --- 新浪行情 hq.sinajs.cn ---------------------------------------------------

def sina_parse_quote(line):
    """Parse one ``var hq_str_<symbol>="..."`` line (GB18030 text).

    A-share layout: 0 name, 1 open, 2 prev close, 3 current, 4 high, 5 low,
    8 volume(shares), 9 amount(yuan), 30 date, 31 time(HH:MM:SS), 32 status
    (00 = normal trading). Trailing extra fields are ignored."""
    match = re.match(r'var\s+hq_str_([A-Za-z0-9]+)="(.*)"', line.strip())
    if not match:
        raise ValueError("not a sina quote line")
    symbol, body = match.group(1), match.group(2)
    fields = body.split(",")

    def num(index):
        try:
            return float(fields[index])
        except (IndexError, ValueError, TypeError):
            return None

    return {
        "symbol": symbol,
        "name": fields[0] if fields else None,
        "open": num(1),
        "prev_close": num(2),
        "current": num(3),
        "high": num(4),
        "low": num(5),
        "volume_shares": num(8),
        "amount_yuan": num(9),
        "date": fields[30] if len(fields) > 30 else None,
        "time": fields[31] if len(fields) > 31 else None,
        "status": fields[32] if len(fields) > 32 else None,
    }


def sina_parse_quotes(text):
    return [sina_parse_quote(line) for line in text.splitlines()
            if line.strip().startswith("var hq_str_")]


# --- 腾讯行情 qt.gtimg.cn -----------------------------------------------------

def tencent_parse_quote(line):
    """Parse one ``v_<symbol>="..."`` line (GBK text).

    Stable leading fields: 0 market flag (1=SSE, 51=SZSE), 1 name, 2 code,
    3 current, 4 prev close, 5 open, 6 volume(lots). 30 is a Beijing local
    timestamp ``YYYYMMDDHHMMSS``; 82 is the currency (CNY)."""
    body = line.split("=", 1)[1].strip().strip('";')
    fields = body.split("~")

    def num(index):
        try:
            return float(fields[index])
        except (IndexError, ValueError, TypeError):
            return None

    return {
        "market_flag": fields[0] if len(fields) > 0 else None,
        "name": fields[1] if len(fields) > 1 else None,
        "code": fields[2] if len(fields) > 2 else None,
        "current": num(3),
        "prev_close": num(4),
        "open": num(5),
        "volume_lots": num(6),
        "timestamp_beijing": fields[30] if len(fields) > 30 else None,
        "currency": fields[82] if len(fields) > 82 else None,
    }


def tencent_parse_quotes(text):
    return [tencent_parse_quote(line) for line in text.splitlines()
            if line.strip().startswith("v_")]


# --- Tushare Pro (api.tushare.pro) ------------------------------------------

def tushare_error(payload):
    """Tushare returns HTTP 200 with a business ``code``; missing/invalid
    tokens surface as ``code`` 40101 rather than an HTTP error."""
    return {"code": payload.get("code"), "msg": payload.get("msg")}
