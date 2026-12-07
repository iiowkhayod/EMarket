import importlib.util
import io
import threading
import urllib.error
from email.message import Message
from pathlib import Path
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location("market_app", Path(__file__).parents[1] / "app" / "main.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


def test_rss_dedup_preserves_first_seen(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "DB", str(tmp_path / "test.db"))
    app.initialize()
    data = b'''<rss><channel><item><title>Official update</title><link>https://example.org/a?utm_source=x</link><pubDate>Mon, 07 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>'''
    items = list(app.parse_rss(data))
    assert items[0]["published_at"] == "2026-12-07T12:00:00+00:00"
    assert app.save(items, "first") == 1
    assert app.save(items, "second") == 0
    with app.connect() as c:
        row = c.execute("SELECT * FROM news").fetchone()
    assert row["first_seen_at"] == "first"
    assert row["canonical_url"] == "https://example.org/a"


def test_rejects_dangerous_link():
    import pytest
    with pytest.raises(ValueError):
        app.canonical_url("javascript:alert(1)")


def test_background_collection_starts_pauses_and_preserves_first_seen(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "DB", str(tmp_path / "test.db"))
    app.initialize()
    calls = []
    attempted = threading.Event()
    data = b'<rss><channel><item><title>Update</title><link>https://example.org/a</link></item></channel></rss>'

    def open_feed(request, timeout):
        calls.append(request.full_url)
        return io.BytesIO(data)

    monkeypatch.setattr(app.urllib.request, "urlopen", open_feed)
    collector = app.Collector(interval=60, enabled=False)
    original_collect = collector.collect

    def collect(automatic=False):
        result = original_collect(automatic)
        if automatic and result is not None:
            attempted.set()
        return result

    monkeypatch.setattr(collector, "collect", collect)
    worker = threading.Thread(target=collector.run, daemon=True)
    worker.start()
    try:
        assert collector.collect(automatic=True) is None
        assert not calls
        collector.set_enabled(True)
        assert attempted.wait(2)
        with app.connect() as connection:
            first_seen = connection.execute("SELECT first_seen_at FROM news").fetchone()[0]
        collector.set_enabled(False)
        assert collector.status()["next_run_in_seconds"] is None
        assert collector.collect()["message"] == "received 1 entries; inserted 0"
        assert calls == [app.RSS, app.RSS]
        with app.connect() as connection:
            assert [row[0] for row in connection.execute("SELECT first_seen_at FROM news")] == [first_seen]
    finally:
        collector.stop()
        worker.join(2)
    assert not worker.is_alive()


def test_timeout_backoff_and_rate_limit_apply_to_automatic_and_manual_pulls(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "DB", str(tmp_path / "test.db"))
    app.initialize()
    clock = [100]
    monkeypatch.setattr(app, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    attempts = []

    def open_feed(request, timeout):
        attempts.append(request.full_url)
        if len(attempts) < 3:
            raise urllib.error.URLError(TimeoutError("timed out"))
        headers = Message()
        headers["Retry-After"] = "300"
        raise urllib.error.HTTPError(request.full_url, 429, "Too Many Requests", headers, io.BytesIO())

    monkeypatch.setattr(app.urllib.request, "urlopen", open_feed)
    collector = app.Collector(interval=900)
    assert collector.collect(automatic=True)["status"] == "error"
    assert collector.status()["next_run_in_seconds"] == 60
    clock[0] += 60
    assert collector.collect(automatic=True)["status"] == "error"
    assert collector.status()["next_run_in_seconds"] == 120
    clock[0] += 120
    assert collector.collect(automatic=True)["retry_after"] == 300
    collector.set_enabled(False)
    collector.set_enabled(True)
    clock[0] += 299
    assert collector.collect(automatic=True) is None
    assert collector.collect()["retry_after"] == 1
    assert len(attempts) == 3
    with app.connect() as connection:
        assert connection.execute("SELECT status FROM provider_health").fetchone()[0] == "rate_limited"


def test_manual_pull_reports_busy_while_background_pull_is_running(monkeypatch):
    running = threading.Event()
    release = threading.Event()

    def fetch():
        running.set()
        release.wait(2)
        return {"status": "ok", "message": "received", "retry_after": None}

    monkeypatch.setattr(app, "fetch", fetch)
    collector = app.Collector(interval=900)
    worker = threading.Thread(target=collector.run, daemon=True)
    worker.start()
    try:
        assert running.wait(2)
        assert collector.status()["running"]
        assert collector.collect()["status"] == "busy"
    finally:
        collector.stop()
        release.set()
        worker.join(2)
    assert not worker.is_alive()
