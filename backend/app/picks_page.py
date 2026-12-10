"""Next-session picks view for the localhost dashboard."""
from datetime import date, datetime, time
from html import escape
from urllib.parse import parse_qs

from next_picks import CalendarError, DataError, RULE_VERSION, SHANGHAI, holdings_codes, results


def stock_cells(item):
    name = escape(item["name"] or "缺失")
    color = "signal-gain-up" if item["gain_pct"] > 0 else "signal-gain-down" if item["gain_pct"] < 0 else ""
    return (f"<td>{item['code']}</td><td>{name}</td><td>{item['market']}</td>"
            f"<td>{item['close']:.2f}</td><td class='{color}'>{item['gain_pct']:+.2f}%</td>"
            f"<td>{item['volume_ratio']:.2f}×</td>")


def table(headers, rows, *, annotated=False):
    return ('<div class="table"><table><thead><tr>'
            + "".join(f'<th scope="col">{heading}</th>' for heading in headers)
            + '</tr></thead><tbody>' + "".join((row if annotated else f"<tr>{row}</tr>") for row in rows)
            + "</tbody></table></div>")


HEADERS = ("代码", "名称", "市场", "信号日收盘", "信号日涨幅", "成交量 / 近 5 日均量")


def render(query):
    params = parse_qs(query)
    value = params.get("holdings", [""])[0]
    requested = params.get("date", [""])[0]
    if params.get("load") != ["1"]:
        from urllib.parse import urlencode

        href = escape("/picks?" + urlencode({"load": 1, "holdings": value[:400], "date": requested[:10]}), quote=True)
        return page(f'<p id="loading" role="status">正在读取沪深日线并筛选，请稍候。</p>'
                    f'<a id="load-picks" href="{href}">直接读取结果</a>', LOAD_SCRIPT)
    try:
        holdings = holdings_codes(value)
        input_error = ""
    except ValueError as exc:
        holdings = ()
        input_error = f'<p role="alert">{escape(str(exc))}</p>'

    from signal_ui import assets, controls, panel

    signal_assets = ""
    signal_controls = ""
    try:
        now = datetime.now(SHANGHAI)
        if requested:
            try:
                day = date.fromisoformat(requested)
            except ValueError as exc:
                raise DataError("信号日格式无效") from exc
            chosen = datetime.combine(day, time(15), SHANGHAI)
            if chosen > now:
                raise DataError("所选日期的收盘行情尚未形成")
            data = results(chosen)
            if data["signal_day"] != day:
                raise DataError("所选日期为休市日")
        else:
            data = results()
    except (CalendarError, DataError) as exc:
        status = f'<p class="status" role="status">{escape(str(exc))}</p>'
        buys = sells = '<p>待行情就绪</p>'
    except Exception:
        status = '<p class="status" role="status">行情读取失败，请检查本机 MySQL 连接和依赖。</p>'
        buys = sells = '<p>待行情就绪</p>'
    else:
        checked = data["checked_at"].strftime("%H:%M:%S")
        total = data["total"]
        status = (f'<div class="summary"><div><small>信号日</small><strong>{data["signal_day"]}</strong></div>'
                  f'<div><small>下一交易日</small><strong>{data["target_day"]}</strong></div>'
                  f'<div><small>全市场买入候选</small><strong>{total}</strong></div></div>'
                  f'<p class="source">沪深 MySQL 日线 · 上海 {data["counts"]["sh"]} 条 · 深圳 '
                  f'{data["counts"]["sz"]} 条 · 北京时间 {checked} 检查</p>')
        held = set(holdings)
        buy_rows = []
        codes = []
        for index, item in enumerate(data["buys"], 1):
            if item["code"] in held:
                continue
            code = item["code"]
            codes.append(code)
            gain = item["gain_pct"]
            price = item["close"]
            name = escape(item["name"] or "", quote=True)
            why = escape(f"收盘突破前 20 日最高价 {item['breakout_pct']:+.2f}%，成交量为前 5 日均量 {item['volume_ratio']:.2f} 倍。", quote=True)
            buy_rows.append(
                f'<tr data-signal-code="{code}" data-name="{name}" data-price="{price}" '
                f'data-change="{gain}" data-strategy="盘后 20 日突破" data-why="{why}">'
                f"<td>{index}</td>{stock_cells(item)}<td>{item['breakout_pct']:+.2f}%</td>"
                '<td class="signal-tags">待读取</td></tr>'
            )
        buys = (table(("排名", *HEADERS, "高于前 20 日最高价", "技术信号"), buy_rows, annotated=True)
                if buy_rows else '<p role="status">当前无买入候选可显示。</p>')
        if codes:
            signal_assets = assets(codes, str(data["signal_day"]))
            signal_controls = controls() + panel()
        status += f'<p class="source">可计算 {len(data["evaluated"])} 只 · 收盘日线确认</p>'
        if total > len(data["buys"]):
            buys += '<p class="source">展示市场排名前 15 的候选，已填写的持仓从买入列表中隐藏。</p>'
        sell_rows = []
        for code in holdings:
            item = data["evaluated"].get(code)
            if item:
                state = "卖出候选 · 跌破前 10 日最低收盘" if item["exit"] else "未触发退出"
                sell_rows.append(stock_cells(item) + f"<td>{state}</td>")
            else:
                sell_rows.append(f'<td>{code}</td><td colspan="6">有效历史不足，无法判断</td>')
        sells = (table((*HEADERS, "退出信号"), sell_rows) if sell_rows
                 else "<p>输入持仓代码后查看退出信号。</p>")

    date_field = escape(requested[:10], quote=True)
    historical = '<p class="source">历史信号日查询</p>' if requested else ""
    return page(f"""<form method="get" action="/picks">
<label for="signal-day">信号日期（留空使用最近已收盘日）</label>
<input type="date" name="date" id="signal-day" value="{date_field}">
<button type="submit">查看日期</button></form>{historical}{status}
<section><h2>买入候选</h2>{signal_controls}{buys}</section>{signal_assets}
<section><h2>持仓卖出检查</h2><form method="get" action="/picks">
<input type="hidden" name="date" value="{date_field}">
<label for="holdings">持仓代码（逗号分隔）</label>
<input id="holdings" name="holdings" value="{escape(value[:400], quote=True)}" placeholder="例如 000001, 600000">
<button type="submit">查看信号</button></form>{input_error}{sells}</section>
<details><summary>筛选规则与数据限制</summary><p>{RULE_VERSION}。买入要求收盘价突破前 20 个交易日最高价，当日涨幅介于 0% 至 7%，成交量至少达到前 5 日均量。退出规则为持仓收盘跌破前 10 日最低收盘价。策略效果待验证。实际成交还取决于次日价格、停牌及交易限制，日线复权口径待核对。</p></details>""")


LOAD_SCRIPT = """<script>
const link = document.querySelector('#load-picks');
fetch(link.href).then(response => {
    if (!response.ok) throw new Error();
    return response.text();
}).then(html => {
    const next = new DOMParser().parseFromString(html, 'text/html').querySelector('main');
    if (!next) throw new Error();
    document.querySelector('main').replaceWith(next);
    const asset = next.querySelector('script[src="/assets/technical-signals.js"]');
    if (asset) {
        const script = document.createElement('script');
        script.src = asset.getAttribute('src');
        asset.replaceWith(script);
    }
}).catch(() => {
    document.querySelector('#loading').textContent = '读取结果失败，请重试。';
});
</script>"""


def page(content, script=""):
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>次日选股 · EMarket</title>
<style>
body{{margin:0;background:#f4f7f5;color:#172c25;font:16px system-ui,sans-serif}}
main{{max-width:1080px;margin:auto;padding:32px 20px}} a{{color:#1d644e}} h1{{font-size:2.2rem}}
section{{margin:32px 0}} .summary{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}}
.summary div,.status{{background:white;border:1px solid #cbdad2;padding:16px;border-radius:8px}}
.summary strong{{display:block;font-size:1.2rem;margin-top:6px}}
.source,small{{color:#48635a}} .table{{overflow:auto}}
.table{{overflow:auto}}
table{{width:100%;border-collapse:collapse;background:white;white-space:nowrap}}
th,td{{text-align:left;padding:10px; border-bottom:1px solid #dbe6e0}}
th{{background:#e2eee8}} label{{display:block;margin-bottom:6px}}
input,button{{font:inherit;padding:8px}} input{{width:min(420px, 92%);margin:0 8px 8px 0}}
button{{background:#1d644e;color:white;border:1px solid #1d644e;border-radius:4px}}
@media(max-width:550px){{.summary{{grid-template-columns:repeat(2,1fr)}}}}
</style><main><a href="/">返回首页</a> · <a href="/signals">技术信号</a><h1>次日选股</h1>{content}</main>{script}</html>"""
