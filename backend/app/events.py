"""Conservative, local title-only event processing; no inferred facts."""
import hashlib
import json
import re
import sqlite3
import sys
import unicodedata
from datetime import datetime, timezone

import main

RULE_VERSION = "title-v1"
UPDATE = re.compile(r"\s+\|\s+update:\s+", re.IGNORECASE)


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def describe(title):
    text = normalize(title)
    kinds = (("policy", ("tariff", "policy", "regulation", "政策", "关税")),
             ("supply", ("supply", "production", "供应", "停产")),
             ("earnings", ("earnings", "财报", "业绩")),
             ("macro", ("interest rate", "federal reserve", "inflation", "利率", "通胀")))
    kind = next((name for name, words in kinds if any(w in text for w in words)), "other")
    status = "rumor" if any(w in text for w in ("rumor", "rumour", "传闻", "传言")) else "reported" if any(w in text for w in ("reportedly", "reports", "据报道")) else "unknown"
    # Unknown titles remain available for review, never silently discarded.
    return kind, status, "needs_review" if kind == "other" or status in ("unknown", "rumor") else "unverified"


def initialize(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS local_events (
      id TEXT PRIMARY KEY, identity_title TEXT NOT NULL, first_seen_at TEXT NOT NULL,
      rule_version TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS local_event_revisions (
      event_id TEXT NOT NULL REFERENCES local_events(id), revision INTEGER NOT NULL,
      title TEXT NOT NULL, normalized_title TEXT NOT NULL, event_type TEXT NOT NULL,
      fact_status TEXT NOT NULL, review_status TEXT NOT NULL, created_at TEXT NOT NULL,
      PRIMARY KEY(event_id, revision), UNIQUE(event_id, normalized_title)
    );
    CREATE TABLE IF NOT EXISTS local_event_sources (
      news_id INTEGER PRIMARY KEY REFERENCES news(id), event_id TEXT NOT NULL,
      revision INTEGER NOT NULL,
      FOREIGN KEY(event_id, revision) REFERENCES local_event_revisions(event_id, revision)
    );
    """)


def within_window(a, b):
    try:
        x, y = datetime.fromisoformat(a), datetime.fromisoformat(b)
        return x.tzinfo is not None and y.tzinfo is not None and abs((x - y).total_seconds()) <= 7 * 86400
    except (TypeError, ValueError):
        return False


def process():
    main.initialize()
    with main.connect() as c:
        c.execute("PRAGMA foreign_keys=ON")
        initialize(c)
        c.execute("BEGIN IMMEDIATE")
        rows = c.execute("""SELECT n.* FROM news n LEFT JOIN local_event_sources s ON s.news_id=n.id
                            WHERE s.news_id IS NULL ORDER BY n.first_seen_at,n.id""").fetchall()
        for row in rows:
            title = row["title"]
            full = normalize(title)
            parts = UPDATE.split(title, maxsplit=1)
            base = normalize(parts[0])
            # Exact title only within seven days. An explicit update marker names its base;
            # ambiguous or unrecognized headlines remain separate, not guessed together.
            events = c.execute("SELECT * FROM local_events WHERE identity_title=? ORDER BY first_seen_at,id", (base,)).fetchall()
            matches = [e for e in events if within_window(e["first_seen_at"], row["first_seen_at"])]
            event = matches[0] if len(matches) == 1 else None
            if not event:
                event_id = hashlib.sha256((RULE_VERSION + "\0" + row["canonical_url"]).encode()).hexdigest()[:24]
                c.execute("INSERT INTO local_events VALUES (?,?,?,?)", (event_id, full, row["first_seen_at"], RULE_VERSION))
            else:
                event_id = event["id"]
            existing = c.execute("SELECT revision FROM local_event_revisions WHERE event_id=? AND normalized_title=?", (event_id, full)).fetchone()
            if existing:
                rev = existing[0]
            else:
                rev = c.execute("SELECT COALESCE(MAX(revision),0)+1 FROM local_event_revisions WHERE event_id=?", (event_id,)).fetchone()[0]
                kind, status, review = describe(title)
                c.execute("INSERT INTO local_event_revisions VALUES (?,?,?,?,?,?,?,?)", (event_id, rev, title, full, kind, status, review, datetime.now(timezone.utc).isoformat()))
            c.execute("INSERT INTO local_event_sources VALUES (?,?,?)", (row["id"], event_id, rev))
        return len(rows)


def list_events(c):
    result = []
    for event in c.execute("SELECT * FROM local_events ORDER BY first_seen_at DESC,id").fetchall():
        item = dict(event)
        revisions = [dict(r) for r in c.execute("SELECT * FROM local_event_revisions WHERE event_id=? ORDER BY revision DESC", (event["id"],))]
        for revision in revisions:
            revision["sources"] = [dict(r) for r in c.execute("""SELECT n.id,n.title,n.provider,n.canonical_url,n.published_at,n.first_seen_at
                FROM local_event_sources s JOIN news n ON n.id=s.news_id WHERE s.event_id=? AND s.revision=? ORDER BY n.first_seen_at,n.id""", (event["id"], revision["revision"]))]
        item["revisions"] = revisions
        result.append(item)
    return result


if __name__ == "__main__":
    print(json.dumps({"processed_news": process(), "rule_version": RULE_VERSION}))
