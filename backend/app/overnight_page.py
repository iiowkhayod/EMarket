"""Render precomputed strategy output for one signal date."""
from datetime import date, datetime, time, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from trading_calendar import CalendarError, cache_path, load_cache

CHINA = timezone(timedelta(hours=8))
# Synthetic rows demonstrate rendering without asserting a strategy output on real stocks.
DEMO = [
    {"rank": 1, "code": "DEMO01", "name": "演示标的甲", "exchange": "SH", "change_pct": 3.24,
     "volume_ratio": 1.6, "turnover_pct": 6.2, "float_cap": 6800000000,
     "mechanical_rank": 2, "news_rank": 1, "rank_change": 1, "news_score": 0.6},
    {"rank": 2, "code": "DEMO02", "name": "演示标的乙", "exchange": "SZ", "change_pct": 4.1,
     "volume_ratio": 1.4, "turnover_pct": None, "float_cap": 7600000000,
     "mechanical_rank": 1, "news_rank": 2, "rank_change": -1, "news_score": 0},
]
DEMO_DAY = date(2026, 9, 30)
FIELDS = (("rank", "排名"), ("code", "股票代码"), ("name", "名称"), ("exchange", "市场"),
          ("change_pct", "14:30 涨幅（%）"), ("volume_ratio", "量比"),
          ("volume_shares", "累计成交量（股）"), ("turnover_pct", "换手率（%）"),
          ("float_cap", "流通市值（元）"), ("mechanical_rank", "机械排名"),
          ("news_rank", "新闻重排"), ("rank_change", "名次变化"), ("news_score", "新闻分"),
          ("evidence", "证据"))


def read_strategy_output(day, directory):
    path = directory / f"{day.isoformat()}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        signal = datetime.fromisoformat(data["decision_at"])
        snapshot = datetime.fromisoformat(data["snapshot_at"])
        expected = datetime.combine(day, time(14, 30), CHINA)
        if (data["snapshot_complete"] is not True or signal.tzinfo is None
                or snapshot.tzinfo is None or signal != expected
                or not timedelta(0) <= signal - snapshot <= timedelta(minutes=2)):
            raise ValueError("快照不符合回放时点")
        rows = data["candidates"]
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError("候选格式错误")
    except (OSError, ValueError, TypeError, KeyError):
        return None, []
    return snapshot.astimezone(CHINA).isoformat(sep=" ", timespec="seconds"), rows


def render(query):
    params = parse_qs(query)
    demo = params.get("demo") == ["1"]
    raw = params.get("date", [datetime.now(CHINA).date().isoformat()])[0]
    invalid = False
    try:
        day = DEMO_DAY if demo else date.fromisoformat(raw)
    except ValueError:
        day = datetime.now(CHINA).date()
        invalid = True
    try:
        next_day = str(load_cache(cache_path()).next_session(day))
    except CalendarError as exc:
        next_day = str(exc)

    if demo:
        snapshot, rows = f"{day} 14:30:00+08:00", DEMO
        message = "演示数据 · 合成候选，仅用于展示"
    elif invalid:
        snapshot, rows, message = None, [], "信号日格式无效"
    else:
        directory = Path(os.environ.get("MARKET_OVERNIGHT_RESULTS", ".market-local/overnight"))
        snapshot, rows = read_strategy_output(day, directory)
        message = ("缺少 14:30 快照" if snapshot is None else
                   "数据齐全但无候选" if not rows else "真实结果")
    def cell(value):
        return escape(str(value)) if value is not None and value != "" else "缺失"

    def evidence_links(evidence):
        links = []
        for item in evidence if isinstance(evidence, list) else []:
            url = item.get("source_url") if isinstance(item, dict) else None
            if not isinstance(url, str):
                continue
            try:
                parsed = urlsplit(url)
                if parsed.scheme in ("https", "http") and parsed.hostname:
                    label = item.get("matched") or "公告原文"
                    links.append(f'<a href="{escape(url, quote=True)}" rel="noreferrer">{escape(str(label))}</a>')
            except ValueError:
                continue
        return " · ".join(links) or "缺失"

    from signal_ui import assets, controls, panel

    codes = []
    body_rows = []
    for row in rows:
        cols = "".join(
            f"<td>{evidence_links(row.get(key)) if key == 'evidence' else cell(row.get(key))}</td>"
            for key, _ in FIELDS)
        code = str(row.get("code", ""))
        if not demo and len(rows) <= 50 and len(code) == 6 and code.isascii() and code.isdecimal():
            codes.append(code)
            name = cell(row.get("name"))
            price = cell(row.get("price"))
            change = cell(row.get("change_pct"))
            why = escape("现有 14:30 隔夜回放：涨幅、成交量、换手、流通市值、历史放量和均线排列通过规则。", quote=True)
            body_rows.append(f'<tr data-signal-code="{code}" data-name="{name}" data-price="{price}" data-change="{change}" data-strategy="14:30 隔夜" data-why="{why}">{cols}<td class="signal-tags">待读取</td></tr>')
        else:
            body_rows.append(f"<tr>{cols}</tr>")
    headers = "".join(f'<th scope="col">{caption}</th>' for _, caption in FIELDS)
    signal_block = ""
    if codes:
        headers += '<th scope="col">技术信号（上一交易日）</th>'
        signal_block = controls() + panel() + assets(codes, str(day), before=True)
    elif rows and not demo and len(rows) > 50:
        signal_block = '<p>候选超过 50 只，请使用技术信号视图查阅。</p>'
    table = f"<table><thead><tr>{headers}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>" if rows else ""
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>隔夜选股 · EMarket</title>
<style>
body{{font:16px system-ui;color:#152c38;background:#f5f8fa;margin:0}}
main{{max-width:1450px;margin:auto;padding:36px 24px}} a{{color:#00645b}}
h1{{margin:24px 0 12px}} form{{display:inline-block;margin:0 20px 12px 0}}
input,button{{font:inherit;padding:7px 10px}} button{{background:#00645b;color:white;border:0;border-radius:4px}}
dl{{display:flex;flex-wrap:wrap;gap:20px;background:white;padding:16px;border:1px solid #cedce2}}
dt{{font-size:.85rem;color:#36535f}} dd{{margin:4px 0 0}}
.status{{border-left:4px solid #a05b14;background:#fff4df;padding:12px}}
section{{overflow:auto}} table{{width:100%;border-collapse:collapse;background:white;white-space:nowrap}}
td,th{{text-align:left;padding:12px;border-bottom:1px solid #cedce2}} th{{background:#e7eff3}}
</style><main><a href="/">返回情报首页</a> · <a href="/signals">技术信号</a><h1>隔夜选股</h1>
<form method="get" action="/overnight"><label>信号日 <input name="date" type="date" value="{day}" required></label>
<button type="submit">查看结果</button></form>
<a href="/overnight?demo=1">查看演示</a>
<dl><div><dt>信号时点</dt><dd>{day} 14:30（北京时间）</dd></div>
<div><dt>行情快照时间</dt><dd>{cell(snapshot)}</dd></div>
<div><dt>下一交易日</dt><dd>{cell(next_day)}</dd></div>
<div><dt>候选数</dt><dd>{len(rows) if snapshot else "—"}</dd></div></dl>
<p class="status" role="status">{message}</p>{signal_block}<section aria-label="候选结果">{table}</section>
</main></html>"""
