"""Events database and change log, in SQLite, with a JSON copy that git can keep."""

import json
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, source_url TEXT NOT NULL, event TEXT NOT NULL,
    year INTEGER NOT NULL, month INTEGER, day INTEGER,
    date_text TEXT NOT NULL, date_start TEXT NOT NULL, date_end TEXT NOT NULL,
    quote TEXT NOT NULL, commitment TEXT NOT NULL, commitment_phrase TEXT NOT NULL,
    company TEXT, product TEXT, linked INTEGER NOT NULL DEFAULT 0, cluster_id INTEGER,
    first_seen TEXT NOT NULL, last_seen TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id),
    old_text TEXT NOT NULL, old_start TEXT NOT NULL, old_end TEXT NOT NULL,
    new_text TEXT NOT NULL, new_start TEXT NOT NULL, new_end TEXT NOT NULL,
    old_quote TEXT NOT NULL, new_quote TEXT NOT NULL, changed_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS rejections (
    id INTEGER PRIMARY KEY, source_url TEXT NOT NULL, event TEXT NOT NULL,
    date_text TEXT NOT NULL, quote TEXT NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS skips (
    id INTEGER PRIMARY KEY, source_url TEXT NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, source_url TEXT NOT NULL,
    reason TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
    at TEXT NOT NULL, UNIQUE (kind, source_url, payload));
CREATE TABLE IF NOT EXISTS page_state (
    url TEXT PRIMARY KEY, fingerprint TEXT, last_fetch TEXT, allowed_fingerprint TEXT);
CREATE TABLE IF NOT EXISTS entities (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL,
    key TEXT NOT NULL, UNIQUE (kind, key));
CREATE TABLE IF NOT EXISTS clusters (
    id INTEGER PRIMARY KEY, standing_event_id INTEGER NOT NULL REFERENCES events(id),
    reason TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pairs (
    a INTEGER NOT NULL, b INTEGER NOT NULL, dates TEXT NOT NULL, same INTEGER NOT NULL,
    PRIMARY KEY (a, b));
CREATE TABLE IF NOT EXISTS corroborations (
    event_id INTEGER PRIMARY KEY REFERENCES events(id), url TEXT, quote TEXT, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS candidates (
    url TEXT PRIMARY KEY, name TEXT NOT NULL, reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS digests (week_ending TEXT PRIMARY KEY, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY, command TEXT NOT NULL, at TEXT NOT NULL, seconds REAL, ok INTEGER);
CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id), part TEXT NOT NULL,
    model TEXT NOT NULL, tokens_in INTEGER NOT NULL, tokens_out INTEGER NOT NULL,
    searches INTEGER NOT NULL, cost_usd REAL, seconds REAL NOT NULL, error TEXT);
CREATE TABLE IF NOT EXISTS vectors (event_id INTEGER PRIMARY KEY, text TEXT NOT NULL, vector BLOB NOT NULL);
"""
# vectors are left out: they can be computed again
TABLES = ["events", "changes", "rejections", "skips", "reviews", "page_state", "entities",
          "clusters", "pairs", "corroborations", "candidates", "digests", "runs", "llm_calls"]


def open_db(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def open_with_state(db_path, state_path):
    """Open the database, rebuilding it from the JSON copy when the file is missing.

    GitHub Actions starts every run on a clean machine, so without this the change log
    would be lost each day.
    """
    rebuild = not db_path.exists() and state_path.exists()
    conn = open_db(db_path)
    if rebuild:
        state = json.loads(state_path.read_text())
        with conn:
            for table in TABLES:
                for row in state.get(table, []):
                    marks = ", ".join("?" * len(row))
                    conn.execute(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({marks})",
                                 list(row.values()))
    return conn


def write_state(conn, state_path):
    state = {t: [dict(r) for r in conn.execute(f"SELECT * FROM {t} ORDER BY rowid")] for t in TABLES}
    state_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = state_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, indent=1, ensure_ascii=False) + "\n")
    temporary.replace(state_path)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def known_events(conn, source_url):
    return conn.execute("SELECT * FROM events WHERE source_url = ? ORDER BY id",
                        (source_url,)).fetchall()


def compare(old, new):
    """Compare two ISO date ranges: "unchanged" (same or vaguer), "refined" or "changed"."""
    if new[0] <= old[0] and old[1] <= new[1]:
        return "unchanged"
    if old[0] <= new[0] and new[1] <= old[1]:
        return "refined"
    return "changed"


def save_event(conn, event, source_url):
    """Store a checked event. Return (result, event id).

    event["known_id"] is the confirmed match, if any. Results: "new"; "unchanged"; "changed"
    (the date moved and was logged); "refined" (a narrower range inside the old one).
    """
    stamp = now()
    row = conn.execute("SELECT * FROM events WHERE id = ? AND source_url = ?",
                       (event["known_id"], source_url)).fetchone()
    with conn:
        if row is None:
            cursor = conn.execute(
                "INSERT INTO events (source_url, event, year, month, day, date_text, date_start,"
                " date_end, quote, commitment, commitment_phrase, first_seen, last_seen)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (source_url, event["event"], event["year"], event["month"], event["day"],
                 event["date_text"], event["date_start"], event["date_end"], event["quote"],
                 event["commitment"], event["commitment_phrase"], stamp, stamp))
            return "new", cursor.lastrowid

        old, new = ((r["date_start"], r["date_end"]) for r in (row, event))
        result = compare(old, new)
        if result == "unchanged":
            conn.execute("UPDATE events SET last_seen = ? WHERE id = ?", (stamp, row["id"]))
            return result, row["id"]
        if result == "changed":
            conn.execute(
                "INSERT INTO changes (event_id, old_text, old_start, old_end, new_text, new_start,"
                " new_end, old_quote, new_quote, changed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (row["id"], row["date_text"], *old, event["date_text"], *new, row["quote"],
                 event["quote"], stamp))
        conn.execute(
            "UPDATE events SET year = ?, month = ?, day = ?, date_text = ?, date_start = ?,"
            " date_end = ?, quote = ?, commitment = ?, commitment_phrase = ?, last_seen = ?"
            " WHERE id = ?",
            (event["year"], event["month"], event["day"], event["date_text"], *new, event["quote"],
             event["commitment"], event["commitment_phrase"], stamp, row["id"]))
        return result, row["id"]


def mark_seen(conn, source_url):
    with conn:
        conn.execute("UPDATE events SET last_seen = ? WHERE source_url = ? AND date_end >= ?",
                     (now(), source_url, now()[:10]))


def save_rejection(conn, event, source_url, reason):
    with conn:
        conn.execute("INSERT INTO rejections (source_url, event, date_text, quote, reason, at)"
                     " VALUES (?, ?, ?, ?, ?, ?)", (source_url, event["event"],
                     event["date_text"], event["quote"], reason, now()))


def save_skip(conn, source_url, reason):
    with conn:
        conn.execute("INSERT INTO skips (source_url, reason, at) VALUES (?, ?, ?)",
                     (source_url, reason, now()))


def add_review(conn, kind, source_url, reason, payload):
    """Queue something for a person. The same item is never queued twice."""
    with conn:
        conn.execute("INSERT OR IGNORE INTO reviews (kind, source_url, reason, payload, at)"
                     " VALUES (?, ?, ?, ?, ?)",
                     (kind, source_url, reason, json.dumps(payload, sort_keys=True), now()))


def decide_review(conn, review_id, approve):
    """Apply a person's decision. Return what happened."""
    row = conn.execute("SELECT * FROM reviews WHERE id = ? AND status = 'pending'",
                       (review_id,)).fetchone()
    if row is None:
        return "no pending review with that id"
    payload, outcome = json.loads(row["payload"]), "rejected"
    if approve and row["kind"] == "injection":
        with conn:
            conn.execute("UPDATE page_state SET allowed_fingerprint = ? WHERE url = ?",
                         (payload["fingerprint"], row["source_url"]))
        outcome = "page will be read on the next run"
    elif approve:
        result, event_id = save_event(conn, payload, row["source_url"])
        outcome = f"{result} (event {event_id})"
    with conn:
        conn.execute("UPDATE reviews SET status = ? WHERE id = ?",
                     ("approved" if approve else "rejected", review_id))
    return outcome
