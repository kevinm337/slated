"""Conflict resolver: confirm merges that embeddings suggest, and pick the standing date."""

import json

from ..llm import array, nullable, obj, tool
from . import vector_index

TOOL = tool("resolve", "Say whether each pair is one event, and which date stands.", {
    "pairs": array(obj({"index": {"type": "integer"}, "same_event": {"type": "boolean"},
                        "standing_id": nullable("integer", "id whose date stands if same_event."),
                        "reason": {"type": "string"}}))})

SYSTEM = ("Each pair comes from two official pages. same_event is true only if both describe the "
          "same real-world event. If their dates disagree, the date from the organization "
          "responsible for the event stands; otherwise the more recently seen one.")


def _key(a, b):
    return json.dumps([a["date_start"], a["date_end"], b["date_start"], b["date_end"]])


def resolve(conn, llm):
    """Ask only about pairs that are new or whose dates moved, then rebuild the clusters."""
    events = {r["id"]: r for r in conn.execute("SELECT * FROM events")}
    asked = {(r["a"], r["b"]): r["dates"] for r in conn.execute("SELECT * FROM pairs")}
    pending = [(a, b) for a, b in vector_index.cross_source_pairs(conn)
               if asked.get((a, b)) != _key(events[a], events[b])]
    standing = {}
    if pending:
        fields = ("id", "event", "company", "product", "date_text", "quote", "source_url", "last_seen")
        data = [{"index": i, "events": [{f: events[e][f] for f in fields} for e in pair]}
                for i, pair in enumerate(pending)]
        answer = llm.structured("conflict_resolver", SYSTEM,
                                f"<data>\n{json.dumps(data)}\n</data>", TOOL)
        with conn:
            for item in answer["pairs"]:
                if not 0 <= item["index"] < len(pending):
                    continue
                a, b = pending[item["index"]]
                conn.execute("INSERT OR REPLACE INTO pairs (a, b, dates, same) VALUES (?, ?, ?, ?)",
                             (a, b, _key(events[a], events[b]), item["same_event"]))
                if item["same_event"] and item["standing_id"] in (a, b):
                    standing[(a, b)] = item["standing_id"], item["reason"]
    rebuild(conn, events, standing)


def rebuild(conn, events, standing):
    parent = {i: i for i in events}

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    for row in conn.execute("SELECT a, b FROM pairs WHERE same = 1"):
        if row["a"] in events and row["b"] in events:
            parent[root(row["b"])] = root(row["a"])
    before = {r["standing_event_id"]: r["reason"] for r in conn.execute("SELECT * FROM clusters")}
    chosen = {event_id: reason for event_id, reason in standing.values()}
    with conn:
        conn.execute("UPDATE events SET cluster_id = NULL")
        conn.execute("DELETE FROM clusters")
        for top in sorted({root(i) for i in events}):
            members = [i for i in events if root(i) == top]
            if len(members) < 2:
                continue
            picked = next((i for i in members if i in chosen), None) \
                or next((i for i in members if i in before), None) \
                or max(members, key=lambda i: (events[i]["last_seen"], -i))
            reason = chosen.get(picked) or before.get(picked) or "most recently seen"
            conn.execute("INSERT INTO clusters (id, standing_event_id, reason) VALUES (?, ?, ?)",
                         (top, picked, reason))
            conn.executemany("UPDATE events SET cluster_id = ? WHERE id = ?",
                             [(top, i) for i in members])
