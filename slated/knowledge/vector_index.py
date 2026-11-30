"""Vector index: search over events. Every vector fits in memory, so the search is exact."""

import numpy as np

from .. import config


def _text(row):
    return " ".join(filter(None, [row["company"], row["product"], row["event"]]))


def refresh(conn, embedder):
    rows = conn.execute("SELECT e.*, v.text AS stored FROM events e"
                        " LEFT JOIN vectors v ON v.event_id = e.id").fetchall()
    stale = [r for r in rows if r["stored"] != _text(r)]
    if stale:
        vectors = embedder.encode([_text(r) for r in stale])
        with conn:
            conn.executemany("INSERT OR REPLACE INTO vectors (event_id, text, vector)"
                             " VALUES (?, ?, ?)",
                             [(r["id"], _text(r), v.astype(np.float32).tobytes())
                              for r, v in zip(stale, vectors)])


def _load(conn):
    rows = conn.execute("SELECT event_id, vector FROM vectors ORDER BY event_id").fetchall()
    matrix = [np.frombuffer(r["vector"], dtype=np.float32) for r in rows]
    return [r["event_id"] for r in rows], np.array(matrix)


def search(conn, embedder, query, limit=8, minimum=0.15):
    """Event ids closest to the query, best first."""
    ids, matrix = _load(conn)
    if not ids:
        return []
    scores = matrix @ embedder.encode([query])[0]
    return [ids[i] for i in np.argsort(-scores)[:limit] if scores[i] >= minimum]


def cross_source_pairs(conn, minimum=config.SIMILAR):
    """Pairs of events on different sources that may be the same event."""
    ids, matrix = _load(conn)
    if len(ids) < 2:
        return []
    source = {r["id"]: r["source_url"] for r in conn.execute("SELECT id, source_url FROM events")}
    scores = matrix @ matrix.T
    return [(ids[i], ids[j]) for i in range(len(ids)) for j in range(i + 1, len(ids))
            if scores[i, j] >= minimum and source[ids[i]] != source[ids[j]]]
