"""Local P0-A news ingestion slice. No trading or generated analysis."""
import hashlib
import json
import math
import os
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB = os.environ.get("MARKET_DB", "market.db")
RSS = "https://www.federalreserve.gov/feeds/press_all.xml"
PROVIDER = "Federal Reserve RSS"


def now():
    return datetime.now(timezone.utc).isoformat()


def canonical_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
        raise ValueError("invalid article URL")
    pairs = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid")]
    return urllib.parse.urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path or "/", urllib.parse.urlencode(pairs), ""))


def connect():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def initialize():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS news (
          id INTEGER PRIMARY KEY, canonical_url TEXT NOT NULL UNIQUE,
          title TEXT NOT NULL, provider TEXT NOT NULL, published_at TEXT,
          first_seen_at TEXT NOT NULL, fetched_at TEXT NOT NULL,
          content_hash TEXT NOT NULL, license_scope TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS provider_health (
          provider TEXT PRIMARY KEY, status TEXT NOT NULL, checked_at TEXT NOT NULL,
          message TEXT NOT NULL
        );
        """)


def parse_rss(data):
    root = ET.fromstring(data)
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        url = (item.findtext("link") or "").strip()
        if not title or not url:
            continue
        try:
            url = canonical_url(url)
            raw = item.findtext("pubDate")
            dt = parsedate_to_datetime(raw) if raw else None
            published = dt.astimezone(timezone.utc).isoformat() if dt and dt.tzinfo else None
        except (ValueError, TypeError, OverflowError):
            continue
        yield {"title": title, "url": url, "published_at": published}


def save(items, fetched):
    inserted = 0
    with connect() as c:
        for item in items:
            digest = hashlib.sha256(item["title"].encode("utf-8")).hexdigest()
            result = c.execute("""INSERT OR IGNORE INTO news
              (canonical_url,title,provider,published_at,first_seen_at,fetched_at,content_hash,license_scope)
              VALUES (?,?,?,?,?,?,?,?)""", (item["url"], item["title"], PROVIDER,
              item["published_at"], fetched, fetched, digest, "link and title only; verify source terms"))
            inserted += result.rowcount
    return inserted


def retry_after_seconds(value):
    if not value:
        return 0
    try:
        if value.isascii() and value.isdigit():
            return float(int(value))
        retry_at = parsedate_to_datetime(value)
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        return max(0, (retry_at - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return 0


def fetch():
    checked = now()
    retry_after = None
    try:
        request = urllib.request.Request(RSS, headers={"User-Agent": "MarketIntelligence/0.1 (local personal research)"})
        with urllib.request.urlopen(request, timeout=15) as response:
            data = response.read(2_000_001)
            if len(data) > 2_000_000:
                raise ValueError("feed exceeds size limit")
        items = list(parse_rss(data))
        if not items:
            raise ValueError("feed contains no valid items")
        count = save(items, checked)
        status, message = "ok", f"received {len(items)} entries; inserted {count}"
    except urllib.error.HTTPError as exc:
        with exc:
            if exc.code in (429, 503) and exc.headers:
                retry_after = retry_after_seconds(exc.headers.get("Retry-After"))
        status = "rate_limited" if exc.code == 429 else "error"
        message = f"upstream HTTP {exc.code}"
    except (OSError, ValueError, ET.ParseError) as exc:
        status, message = "error", f"{type(exc).__name__}: {str(exc)[:300]}"
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO provider_health VALUES (?,?,?,?)", (PROVIDER, status, now(), message))
    return {"status": status, "message": message, "retry_after": retry_after}


class Collector:
    def __init__(self, interval, enabled=True):
        self.interval = interval
        self.enabled = enabled
        self.condition = threading.Condition()
        self.fetch_lock = threading.Lock()
        self.next_run = 0
        self.cooldown_until = 0
        self.failures = 0
        self.stopped = False

    def status(self):
        with self.condition:
            remaining = max(0, self.next_run - time.monotonic())
            return {"enabled": self.enabled, "interval_seconds": self.interval,
                    "next_run_in_seconds": math.ceil(remaining) if self.enabled else None,
                    "running": self.fetch_lock.locked()}

    def set_enabled(self, enabled):
        with self.condition:
            if enabled and not self.enabled:
                self.next_run = max(time.monotonic(), self.cooldown_until)
            self.enabled = enabled
            self.condition.notify_all()

    def collect(self, automatic=False):
        if not self.fetch_lock.acquire(blocking=automatic):
            return {"status": "busy", "message": "another pull is running"}
        try:
            with self.condition:
                current = time.monotonic()
                if automatic and (self.stopped or not self.enabled or self.next_run > current):
                    return None
                if self.cooldown_until > current:
                    return {"status": "rate_limited", "message": "upstream cooldown",
                            "retry_after": math.ceil(self.cooldown_until - current)}
            try:
                result = fetch()
            except (OSError, sqlite3.Error) as exc:
                result = {"status": "error", "message": f"local storage: {type(exc).__name__}",
                          "retry_after": None}
            with self.condition:
                current = time.monotonic()
                if result["status"] == "ok":
                    self.failures = 0
                    delay = self.interval
                else:
                    self.failures = min(self.failures + 1, 10)
                    delay = min(self.interval, 60 * 2 ** (self.failures - 1))
                retry_after = result.pop("retry_after")
                if result["status"] == "rate_limited" or retry_after:
                    delay = max(delay, retry_after or 0)
                    self.cooldown_until = current + delay
                    result["retry_after"] = math.ceil(delay)
                self.next_run = current + delay
                self.condition.notify_all()
            return result
        finally:
            self.fetch_lock.release()

    def run(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.stopped or self.enabled)
                if self.stopped:
                    return
                delay = self.next_run - time.monotonic()
                if delay > 0:
                    self.condition.wait(min(delay, 3600))
                    continue
            self.collect(automatic=True)

    def stop(self):
        with self.condition:
            self.stopped = True
            self.condition.notify_all()


COLLECTOR = Collector(
    interval=max(60, int(os.environ.get("MARKET_RSS_INTERVAL_SECONDS", "900"))),
    enabled=os.environ.get("MARKET_RSS_AUTO", "1") != "0",
)


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, content, kind="application/json; charset=utf-8"):
        body = content if isinstance(content, bytes) else content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = urllib.parse.urlsplit(self.path)
        if route.path == "/signals":
            from signal_ui import browse_page
            return self.respond(200, browse_page(), "text/html; charset=utf-8")
        if route.path == "/api/technical-signals":
            from signal_ui import api_payload
            try:
                return self.respond(200, json.dumps(api_payload(route.query), ensure_ascii=False, allow_nan=False))
            except ValueError as exc:
                return self.respond(422, json.dumps({"error": str(exc)}, ensure_ascii=False))
            except Exception:
                return self.respond(503, json.dumps({"error": "技术信号行情暂不可用"} , ensure_ascii=False))
        assets = {"/assets/technical-signals.js": "text/javascript; charset=utf-8",
                  "/assets/technical-signals.css": "text/css; charset=utf-8"}
        if route.path in assets:
            from pathlib import Path
            path = Path(__file__).with_name("assets") / route.path.rsplit("/", 1)[1]
            return self.respond(200, path.read_bytes(), assets[route.path])
        if route.path == "/picks":
            from picks_page import render
            return self.respond(200, render(route.query), "text/html; charset=utf-8")
        if route.path == "/overnight":
            from overnight_page import render
            return self.respond(200, render(route.query), "text/html; charset=utf-8")
        if self.path == "/api/events":
            import events
            with connect() as c:
                events.initialize(c)
                rows = events.list_events(c)
            return self.respond(200, json.dumps(rows, ensure_ascii=False))
        if self.path == "/api/news":
            with connect() as c:
                rows = [dict(r) for r in c.execute("SELECT * FROM news ORDER BY first_seen_at DESC, id DESC LIMIT 100")]
            return self.respond(200, json.dumps(rows, ensure_ascii=False))
        if self.path == "/api/health/providers":
            with connect() as c:
                rows = [dict(r) for r in c.execute("SELECT * FROM provider_health")]
            return self.respond(200, json.dumps(rows, ensure_ascii=False))
        if self.path == "/api/collection":
            return self.respond(200, json.dumps(COLLECTOR.status()))
        if self.path == "/":
            return self.respond(200, PAGE, "text/html; charset=utf-8")
        return self.respond(404, '{"error":"not_found"}')

    def do_POST(self):
        # Only a local browser origin can trigger fetching; no arbitrary URLs accepted.
        origin = self.headers.get("Origin")
        if origin not in ("http://127.0.0.1:8765", "http://localhost:8765"):
            return self.respond(403, '{"error":"origin_not_allowed"}')
        if self.path == "/api/fetch":
            result = COLLECTOR.collect()
            status = {"ok": 200, "busy": 409, "rate_limited": 429}.get(result["status"], 502)
            return self.respond(status, json.dumps(result, ensure_ascii=False))
        if self.path in ("/api/collection/pause", "/api/collection/resume"):
            COLLECTOR.set_enabled(self.path.endswith("/resume"))
            return self.respond(200, json.dumps(COLLECTOR.status()))
        return self.respond(404, '{"error":"not_found"}')


PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Market Intelligence · 数据接入</title><style>body{font:16px system-ui;max-width:960px;margin:2rem auto;padding:0 1rem;color:#203040}li{margin:1em 0}small{display:block;color:#556}button{padding:.6em}a{overflow-wrap:anywhere}</style><h1>数据接入与健康状态</h1><nav><a href="/picks">次日选股</a> · <a href="/overnight">隔夜选股</a> · <a href="/signals">技术信号</a></nav>
<p>本地新闻源：美联储官方 RSS</p>
<button id="fetch">立即拉取官方 RSS</button>
<button id="toggle" disabled>暂停自动拉取</button>
<p id="schedule">正在读取自动拉取状态</p>
<p id="health">正在读取最近一次拉取结果</p>
<p id="feedback" role="status"></p>
<h2>本地事件</h2><p>运行事件处理命令后显示；仅按标题保守匹配，状态不是事实确认。</p><ul id="events"></ul>
<ul id="news"></ul>
<script>
const toggle = document.querySelector('#toggle');
const feedback = document.querySelector('#feedback');
async function get(path) {
    const response = await fetch(path);
    if (!response.ok) throw new Error('HTTP ' + response.status);
    return response.json();
}
async function refresh() {
    const [schedule, health, rows, events] = await Promise.all([
        get('/api/collection'), get('/api/health/providers'), get('/api/news'), get('/api/events')
    ]);
    toggle.textContent = schedule.enabled ? '暂停自动拉取' : '恢复自动拉取';
    toggle.dataset.action = schedule.enabled ? 'pause' : 'resume';
    toggle.disabled = toggle.dataset.pending === 'true';
    document.querySelector('#schedule').textContent = schedule.running ? '正在拉取' :
        schedule.enabled ? '距下次拉取约 ' + schedule.next_run_in_seconds + ' 秒' : '自动拉取已暂停';
    document.querySelector('#health').textContent = health.length ? health.map(x =>
        x.provider + '：' + x.status + '；' + x.message + '；检查时间 ' + x.checked_at
    ).join(' / ') : '尚未拉取';
    const list = document.querySelector('#news');
    list.replaceChildren();
    const eventList = document.querySelector('#events');
    eventList.replaceChildren();
    for (const event of events) {
        const item = document.createElement('li');
        const heading = document.createElement('strong');
        heading.textContent = '事件 ' + event.id + ' · 当前版本 ' + event.revisions[0].revision;
        item.append(heading);
        for (const rev of event.revisions) {
            const section = document.createElement('div');
            const text = document.createElement('p');
            text.textContent = '版本 ' + rev.revision + ' · ' + rev.title + ' · 类型 ' + rev.event_type + ' · 事实状态 ' + rev.fact_status + ' · ' + rev.review_status;
            section.append(text);
            for (const source of rev.sources) {
                const link = document.createElement('a');
                const info = document.createElement('small');
                link.href = source.canonical_url;
                link.target = '_blank'; link.rel = 'noopener noreferrer'; link.textContent = source.title;
                info.textContent = source.provider + '；发布时间（UTC）：' + (source.published_at || '未知') + '；首次观测（UTC）：' + source.first_seen_at;
                section.append(link, info);
            }
            item.append(section);
        }
        eventList.append(item);
    }
    for (const x of rows) {
        const li = document.createElement('li');
        const link = document.createElement('a');
        const dates = document.createElement('small');
        link.href = x.canonical_url;
        link.rel = 'noopener noreferrer';
        link.target = '_blank';
        link.textContent = x.title;
        dates.textContent = '来源：' + x.provider + '；发布时间（UTC）：' + (x.published_at || '未知') + '；首次采集（UTC）：' + x.first_seen_at;
        li.append(link, dates);
        list.append(li);
    }
}
async function run(button, path) {
    button.disabled = true;
    button.dataset.pending = 'true';
    feedback.textContent = '';
    try {
        const response = await fetch(path, {method: 'POST'});
        const result = await response.json();
        feedback.textContent = result.retry_after ? result.message + '，请在 ' + result.retry_after + ' 秒后重试' : result.message || '';
        if (!response.ok && !result.message) throw new Error('HTTP ' + response.status);
        await refresh();
    } catch (error) {
        feedback.textContent = '操作失败：' + error.message;
    } finally {
        delete button.dataset.pending;
        button.disabled = false;
    }
}
const fetchButton = document.querySelector('#fetch');
fetchButton.onclick = () => run(fetchButton, '/api/fetch');
toggle.onclick = () => run(toggle, '/api/collection/' + toggle.dataset.action);
function refreshStatus() {
    refresh().catch(error => {
        document.querySelector('#health').textContent = '读取状态失败：' + error.message;
    });
}
refreshStatus();
setInterval(refreshStatus, 5000);
</script></html>"""


if __name__ == "__main__":
    initialize()
    with ThreadingHTTPServer(("127.0.0.1", 8765), Handler) as server:
        threading.Thread(target=COLLECTOR.run, name="rss-collector", daemon=True).start()
        print("Local development server: http://127.0.0.1:8765", flush=True)
        try:
            server.serve_forever()
        finally:
            COLLECTOR.stop()
