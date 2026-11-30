"""Ask with sources: answer from the database and cite every claim."""

import json

from ..knowledge import vector_index
from ..llm import array, obj, tool
from ..text import years_in

TOOL = tool("answer", "Answer as separate claims, each citing event ids.", {
    "claims": array(obj({"text": {"type": "string"}, "event_ids": array({"type": "integer"})}))})

SYSTEM = ("Answer the question using only the events given. Make each claim one sentence and cite "
          "the ids of the events that state it. If the events do not answer it, return no claims.")


def ask(conn, llm, embedder, question, limit=8):
    """Return claims with their events. A claim the cited events cannot back is dropped."""
    ids = vector_index.search(conn, embedder, question, limit)
    for year in years_in(question):
        ids += [r["id"] for r in conn.execute("SELECT id FROM events WHERE year = ? LIMIT 20", (year,))]
    found = {i: conn.execute("SELECT * FROM events WHERE id = ?", (i,)).fetchone()
             for i in dict.fromkeys(ids)}
    if not found:
        return []
    fields = ("id", "event", "date_text", "company", "product", "quote", "commitment")
    data = []
    for row in found.values():
        past = conn.execute("SELECT old_text, new_text FROM changes WHERE event_id = ?",
                            (row["id"],)).fetchall()
        data.append({**{f: row[f] for f in fields}, "date_changes": [dict(p) for p in past]})
    answer = llm.structured("ask", SYSTEM, f"Question: {question}\n"
                            f"<data>\n{json.dumps(data)}\n</data>", TOOL, 4000)
    claims = []
    for claim in answer["claims"]:
        cited = [found[i] for i in claim["event_ids"] if i in found]
        backing = " ".join(json.dumps(d) for d in data if d["id"] in claim["event_ids"])
        if cited and years_in(claim["text"]) <= years_in(backing):
            claims.append({"text": claim["text"], "events": [
                {"id": r["id"], "event": r["event"], "date": r["date_text"], "quote": r["quote"],
                 "url": r["source_url"]} for r in cited]})
    return claims
