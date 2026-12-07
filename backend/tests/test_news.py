import importlib.util
from pathlib import Path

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
