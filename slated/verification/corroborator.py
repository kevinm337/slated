"""Corroborator: an agent that looks for a second source; code confirms it."""

from urllib.parse import urlsplit

from .. import dates
from ..errors import PageSkipped
from ..llm import nullable, tool
from ..text import normalize, stems

TOOL = tool("report_source", "Report one independent source, or nulls if there is none.", {
    "url": nullable("string"),
    "quote": nullable("string", "Copied exactly from that page, with the event and its date.")})

SYSTEM = ("Find one page from a different organization that states the same event with its date. "
          "Report nulls rather than a weak match.")
_SECOND_LEVEL = {"co", "com", "org", "gov", "ac", "net", "edu"}


def site(url):
    parts = (urlsplit(url).hostname or "").split(".")
    long = len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in _SECOND_LEVEL
    return ".".join(parts[-3:] if long else parts[-2:])


def corroborate(llm, event, fetch):
    """Return {url, quote} confirmed on an independent page, or None."""
    answer = llm.agent("corroborator", SYSTEM,
                       f"<data>\n{event['event']}\nDate: {event['date_text']}\n"
                       f"First source: {event['source_url']}\n</data>", TOOL)
    url, quote = answer["url"], answer["quote"]
    if not url or not quote or site(url) == site(event["source_url"]):
        return None
    try:
        page = fetch(url)
    except PageSkipped:
        return None
    overlaps = any(m.start and m.start.isoformat() <= event["date_end"]
                   and m.end.isoformat() >= event["date_start"] for m in dates.find_dates(quote))
    if normalize(quote) in normalize(page.text) and overlaps \
            and len(stems(event["event"]) & stems(quote)) >= 2:
        return {"url": url, "quote": quote}
    return None
