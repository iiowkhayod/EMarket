"""Signal workbench shared by daily and overnight results."""
from html import escape
import json
from urllib.parse import parse_qs

from technical_signals import CATALOG, public_rule

OPTIONS = {"ensure_ascii": False, "allow_nan": False}


def js_config(codes, date="", before=False, names=()):
    data = {"codes": codes, "date": date, "before": before, "names": names,
            "catalog": [public_rule(meta) for meta in CATALOG.values()]}
    return json.dumps(data, **OPTIONS).replace("<", "\\u003c")


def controls(*, browse=False):
    return f"""<div class="signal-controls">
<label>代码或名称<input id="signal-search" type="search" placeholder="搜索股票"></label>
<label>原有策略<select id="signal-strategy"><option value="">全部</option></select></label>
<label>信号类别<select id="signal-category"><option value="">全部</option></select></label>
<label>具体信号<select id="signal-filter" {'required' if browse else 'multiple size="2"'}></select></label>
<label>组合<select id="signal-mode"><option value="or">任一命中</option><option value="and">全部命中</option></select></label>
<label>排序<select id="signal-sort"><option value="">原始顺序</option><option value="price">价格 ↓</option><option value="change">涨幅 ↓</option></select></label>
<label class="signal-toggle"><input type="checkbox" id="signal-experimental"> 显示实验性</label>
<button id="signal-refresh" type="button">{'扫描' if browse else '刷新信号'}</button>
<button id="signal-clear" type="button">清除筛选</button>
</div>"""


def assets(codes, date="", before=False, *, browse=False):
    return f"""<link rel="stylesheet" href="/assets/technical-signals.css">
<script id="signal-config" type="application/json">{js_config(codes, date, before, ['browse'] if browse else [])}</script>
<script src="/assets/technical-signals.js" defer></script>"""


def panel():
    return """<p id="signal-state" role="status">等待读取技术信号</p>
<aside id="signal-panel" aria-label="技术信号详情" tabindex="-1" hidden>
<button type="button" id="signal-close">关闭详情</button><div id="signal-detail"></div>
</aside>"""


def browse_page():
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>技术信号 · EMarket</title>
{assets([], browse=True)}
<main class="signal-workbench"><nav><a href="/">情报首页</a> · <a href="/picks">次日选股</a> · <a href="/overnight">隔夜选股</a></nav>
<h1>技术信号</h1>
<p>扫描家庭服务器实际收录的沪深 A 股日线。请选择一个信号。</p>
<label>收盘日期 <input type="date" id="signal-date"></label>
{controls(browse=True)}{panel()}
<section class="signal-table"><table><thead><tr><th>代码</th><th>名称</th><th>收盘</th><th>详情</th></tr></thead>
<tbody id="signal-browse-rows"></tbody></table></section></main></html>"""


def api_payload(query):
    from signal_data import code_list, cutoff, scan, stock_signals

    params = parse_qs(query)
    mode = params.get("mode", ["tags"])[0]
    codes = code_list(params.get("codes", [""])[0])
    sessions = cutoff(params.get("date", [None])[0], before=params.get("before") == ["1"])
    if mode == "scan":
        rule = params.get("rule", [""])[0]
        if rule not in CATALOG:
            raise ValueError("请选择一个有效信号")
        return scan(sessions, rule, codes=codes)
    if mode not in ("tags", "detail") or not codes or (mode == "detail" and len(codes) != 1):
        raise ValueError("缺少有效的股票代码或查询类型")
    scope = code_list(params.get("scope", [""])[0])
    if scope and not set(codes).issubset(scope):
        raise ValueError("查询范围不包含请求的股票")
    return stock_signals(sessions, codes, detail=mode == "detail", scope=scope if mode == "detail" else ())
