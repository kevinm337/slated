"""LLM extractor: return each event with its date and source quote. Nothing is trusted yet."""

from ..llm import array, nullable, obj, tool

TOOL = tool("record_events", "Record every officially scheduled future event on the page.", {
    "events": array(obj({
        "known_id": nullable("integer", "The id from the known events if this is the same event, "
                                        "even when its date moved. Otherwise null."),
        "event": {"type": "string", "description": "What will happen, in one short sentence."},
        "year": {"type": "integer"},
        "month": nullable("integer", "1 to 12, or null if not stated."),
        "day": nullable("integer", "1 to 31, or null if not stated."),
        "date_text": {"type": "string", "description": "The date exactly as the quote words it."},
        "quote": {"type": "string", "description": "Copied exactly from the page in one unbroken "
                  "stretch that holds the date and the event, and no other event's date."},
    }))})

SYSTEM = """\
You extract officially scheduled future events from one page.

Record every event the page itself plans for a stated date after today, including plans it
words as expected, targeted or hoped for; another step scores how firm each one is. Do not
record past events, other people's predictions, or anything from your own knowledge. Give a month or day only when the
page states it. Record each event once: when the page repeats a date in an introduction or
summary, use the main entry. When a page lists entries by date, one dated entry is one event,
even if details are listed under it. If there are none, record an empty list."""


def extract(llm, page, known, today):
    listed = "\n".join(f"id {r['id']}: {r['event']} ({r['date_text']})" for r in known) or "none"
    text = "\n".join(t for t in (page.text, page.unverified) if t)
    return llm.structured(
        "extractor", SYSTEM,
        f"Today is {today}.\n\nKnown events from this page:\n<data>\n{listed}\n</data>\n\n"
        f"<page>\n{text}\n</page>", TOOL)["events"]
