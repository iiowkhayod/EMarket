"""Local P0-A news ingestion slice. No trading or generated analysis."""
import hashlib
import html
import json
import os
import sqlite3
import threading
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB = os.environ.get("MARKET_DB", "market.db")
RSS = os.environ.get("RSS_FEED", "https://www.federalreserve.gov/feeds/press_all.xml")
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8765"))
LOCK = threading.Lock()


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
              VALUES (?,?,?,?,?,?,?,?)""", (item["url"], item["title"], "Federal Reserve RSS",
              item["published_at"], fetched, fetched, digest, "link and title only; verify source terms"))
            inserted += result.rowcount
    return inserted


def fetch():
    with LOCK:
        checked = now()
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
        except Exception as exc:
            status, message = "error", f"{type(exc).__name__}: {str(exc)[:300]}"
        with connect() as c:
            c.execute("INSERT OR REPLACE INTO provider_health VALUES (?,?,?,?)", ("Federal Reserve RSS", status, now(), message))
        return {"status": status, "message": message}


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
        if self.path == "/api/news":
            with connect() as c:
                rows = [dict(r) for r in c.execute("SELECT * FROM news ORDER BY first_seen_at DESC, id DESC LIMIT 100")]
            return self.respond(200, json.dumps(rows, ensure_ascii=False))
        if self.path == "/api/health/providers":
            with connect() as c:
                rows = [dict(r) for r in c.execute("SELECT * FROM provider_health")]
            return self.respond(200, json.dumps(rows, ensure_ascii=False))
        if self.path == "/":
            return self.respond(200, PAGE, "text/html; charset=utf-8")
        return self.respond(404, '{"error":"not_found"}')

    def do_POST(self):
        # Only a local browser origin can trigger fetching; no arbitrary URLs accepted.
        origin = self.headers.get("Origin")
        if origin not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return self.respond(403, '{"error":"origin_not_allowed"}')
        if self.path == "/api/fetch":
            result = fetch()
            return self.respond(200 if result["status"] == "ok" else 502, json.dumps(result, ensure_ascii=False))
        return self.respond(404, '{"error":"not_found"}')


PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Market Intelligence · 数据接入</title><style>body{font:16px system-ui;max-width:960px;margin:2rem auto;padding:0 1rem;color:#203040}li{margin:1em 0}small{display:block;color:#556}button{padding:.6em}a{overflow-wrap:anywhere}</style><h1>数据接入与健康状态</h1><p>本地开发切片：仅展示真实的美联储官方新闻；不是投资建议。行情、公司披露和分析尚未接入。</p><button id="fetch">立即拉取官方 RSS</button><p id="health">加载中</p><ul id="news"></ul><script>
async function refresh(){let h=await (await fetch('/api/health/providers')).json();document.querySelector('#health').textContent=h.length?h.map(x=>x.provider+'：'+x.status+'；'+x.message+'；检查时间 '+x.checked_at).join(' / '):'尚未拉取';let rows=await (await fetch('/api/news')).json();let list=document.querySelector('#news');list.replaceChildren();for(let x of rows){let li=document.createElement('li'),a=document.createElement('a'),s=document.createElement('small');a.href=x.canonical_url;a.rel='noopener noreferrer';a.target='_blank';a.textContent=x.title;s.textContent='来源：'+x.provider+'；发布时间（UTC）：'+(x.published_at||'未知')+'；首次采集（UTC）：'+x.first_seen_at;li.append(a,s);list.append(li)}}document.querySelector('#fetch').onclick=async()=>{let b=document.querySelector('#fetch');b.disabled=true;try{await fetch('/api/fetch',{method:'POST'});await refresh()}catch(e){document.querySelector('#health').textContent='请求失败：'+e}finally{b.disabled=false}};refresh();</script></html>"""


if __name__ == "__main__":
    initialize()
    print(f"Local development server: http://{HOST}:{PORT}", flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
