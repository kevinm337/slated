"""Weekly digest: summarize the week's date changes. Code lists the facts and checks the summary."""

import json
from datetime import timedelta

from ..llm import tool
from ..text import years_in

TOOL = tool("write_digest", "Summarize the date changes.", {"summary": {"type": "string"}})
SYSTEM = "Summarize these date changes in two or three plain sentences. Add no facts or opinions."


def weekly(conn, llm, today):
    since = (today - timedelta(days=7)).isoformat()
    rows = conn.execute("SELECT c.*, e.event, e.source_url FROM changes c JOIN events e"
                        " ON e.id = c.event_id WHERE c.changed_at >= ? ORDER BY c.id", (since,)).fetchall()
    if not rows:
        text = "No dates moved this week."
    else:
        facts = [f"- {r['event']}: {r['old_text']} -> {r['new_text']} ({r['source_url']})" for r in rows]
        data = [{"event": r["event"], "old": r["old_text"], "new": r["new_text"]} for r in rows]
        summary = llm.structured("digest", SYSTEM, f"<data>\n{json.dumps(data)}\n</data>",
                                 TOOL, 4000)["summary"]
        if not years_in(summary) <= years_in(json.dumps(data)):
            summary = f"{len(rows)} dates moved this week."  # it named a year not in the data
        text = "\n".join([summary, "", *facts])
    with conn:
        conn.execute("INSERT OR REPLACE INTO digests (week_ending, text) VALUES (?, ?)",
                     (today.isoformat(), text))
    return text
