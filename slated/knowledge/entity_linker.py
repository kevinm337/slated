"""Entity linker: link each event to its company and product."""

import json
import re

from ..llm import array, nullable, obj, tool
from ..text import normalize

TOOL = tool("link_entities", "Name the organization and product behind each event.", {
    "links": array(obj({"index": {"type": "integer"},
                        "company": nullable("string", "Organization responsible for the event."),
                        "product": nullable("string", "Product, law or program concerned.")}))})

SYSTEM = ("Name the organization responsible for each event and the product, law or program it "
          "concerns. The page address shows who published the page; use the publisher when the "
          "quote names nobody. Use the shortest common name and add no details that are not in the "
          "text or address. Use a known name when it is the same thing. Use null only when neither "
          "text nor address shows it.")
_SUFFIX = re.compile(r"[\s,]+(?:inc|corp|corporation|ltd|llc|plc|gmbh|co|company)\.?$", re.I)


def key(name):
    return _SUFFIX.sub("", normalize(name)).casefold()


def canonical(conn, kind, name):
    """One spelling per entity: the first one seen."""
    if not name or not key(name):
        return None
    with conn:
        conn.execute("INSERT OR IGNORE INTO entities (kind, name, key) VALUES (?, ?, ?)",
                     (kind, normalize(name), key(name)))
    return conn.execute("SELECT name FROM entities WHERE kind = ? AND key = ?",
                        (kind, key(name))).fetchone()["name"]


def link(conn, llm, publishers=None):
    """publishers maps a page to its publisher, used when the model names nobody."""
    rows = conn.execute("SELECT * FROM events WHERE linked = 0").fetchall()
    if not rows:
        return
    known = [r["name"] for r in conn.execute("SELECT name FROM entities ORDER BY name")]
    data = [{"index": i, "event": r["event"], "quote": r["quote"], "page": r["source_url"]}
            for i, r in enumerate(rows)]
    answer = llm.structured("entity_linker", SYSTEM, f"Known names: {json.dumps(known)}\n"
                            f"<data>\n{json.dumps(data)}\n</data>", TOOL)
    for item in answer["links"]:
        if 0 <= item["index"] < len(rows):
            company = canonical(conn, "company", item["company"] or (publishers or {}).get(
                rows[item["index"]]["source_url"]))
            product = canonical(conn, "product", item["product"])
            with conn:
                conn.execute("UPDATE events SET company = ?, product = ?, linked = 1 WHERE id = ?",
                             (company, product, rows[item["index"]]["id"]))
