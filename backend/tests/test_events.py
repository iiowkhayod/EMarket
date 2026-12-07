import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
import events
import main


def test_local_events_versions_sources_and_idempotence(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", str(tmp_path / "events.db"))
    main.initialize()
    items = [
        ("Company A reports supply disruption", "a"),
        ("Company A reports supply disruption", "repost"),
        ("Company A reports supply disruption | update: plant reopens", "update"),
        ("Company A reports earnings", "different"),
        ("A walk in the park", "irrelevant"),
        ("Rumor: Company A supply changes", "rumor"),
    ]
    main.save([{"title": t, "url": "https://example.org/" + u, "published_at": None} for t, u in items], "2026-12-07T00:00:00+00:00")
    assert events.process() == 6
    assert events.process() == 0
    with main.connect() as c:
        all_events = events.list_events(c)
    assert len(all_events) == 4
    supply = next(e for e in all_events if len(e["revisions"]) == 2)
    assert [r["revision"] for r in supply["revisions"]] == [2, 1]
    assert len(supply["revisions"][1]["sources"]) == 2
    assert supply["revisions"][0]["sources"][0]["canonical_url"].endswith("update")
    assert supply["revisions"][1]["sources"][0]["published_at"] is None
    assert next(e for e in all_events if e["identity_title"] == "a walk in the park")["revisions"][0]["review_status"] == "needs_review"
    assert next(e for e in all_events if e["identity_title"].startswith("rumor"))["revisions"][0]["fact_status"] == "rumor"
    assert all(r["fact_status"] != "confirmed" for e in all_events for r in e["revisions"])


def test_same_title_outside_window_stays_separate(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", str(tmp_path / "events.db"))
    main.initialize()
    for index, day in enumerate(("01", "20")):
        main.save([{"title": "Company A reports earnings", "url": f"https://example.org/{index}", "published_at": None}], f"2026-12-{day}T00:00:00+00:00")
    events.process()
    with main.connect() as c:
        assert len(events.list_events(c)) == 2
