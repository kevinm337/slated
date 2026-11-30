"""API: the data behind the page, as one JSON document (the static API of ADR question 6)."""

import json
from datetime import date

from .. import config
from ..knowledge.database import now
from . import slip_predictor


def timeline(conn, today=None):
    today = today or date.today()
    names = {s["url"]: s["name"] for s in config.load_sources(enabled_only=False)}
    rows = conn.execute("SELECT * FROM events ORDER BY date_start, id").fetchall()
    standing = {r["id"]: r for r in conn.execute("SELECT * FROM clusters")}
    backing = {r["event_id"]: r for r in
               conn.execute("SELECT * FROM corroborations WHERE url IS NOT NULL")}
    moves = {}
    for r in conn.execute("SELECT * FROM changes ORDER BY changed_at, id"):
        moves.setdefault(r["event_id"], []).append(
            {"from": r["old_text"], "to": r["new_text"], "later": r["new_start"] > r["old_start"],
             "at": r["changed_at"], "old_quote": r["old_quote"], "new_quote": r["new_quote"]})
    slips, events = slip_predictor.predict(conn, today), []
    for row in rows:
        cluster = standing.get(row["cluster_id"])
        if cluster and cluster["standing_event_id"] != row["id"]:
            continue  # shown under the event whose date stands
        members = [r for r in rows if cluster and r["cluster_id"] == row["cluster_id"]] or [row]
        sources = [{"url": m["source_url"], "name": names.get(m["source_url"], m["source_url"]),
                    "quote": m["quote"], "date": m["date_text"], "last_seen": m["last_seen"]}
                   for m in members]
        extra = backing.get(row["id"])
        events.append({
            "id": row["id"], "event": row["event"], "year": row["year"],
            "date": row["date_text"], "date_start": row["date_start"], "date_end": row["date_end"],
            "passed": row["date_end"] < today.isoformat(), "commitment": row["commitment"],
            "company": row["company"], "product": row["product"], "sources": sources,
            "conflict": cluster["reason"] if cluster
            and len({(m["date_start"], m["date_end"]) for m in members}) > 1 else None,
            "corroborated_by": {"url": extra["url"], "quote": extra["quote"]} if extra else None,
            "changes": [c for m in members for c in moves.get(m["id"], [])],
            "slip": slips["companies"].get(row["company"])})
    digest = conn.execute("SELECT * FROM digests ORDER BY week_ending DESC LIMIT 1").fetchone()
    return {"generated_at": now(), "years": sorted({e["year"] for e in events}), "events": events,
            "slip_predictor": {k: v for k, v in slips.items() if k != "companies"},
            "digest": dict(digest) if digest else None}


def write(conn, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(timeline(conn), indent=1, ensure_ascii=False) + "\n")
