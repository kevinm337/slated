"""Date normalizer: give every event a date range.

Code reads the dates it can; only vague wording goes to the model, and code bounds the answer.
"""

import json
from datetime import date

from .. import dates
from ..llm import array, obj, tool

TOOL = tool("normalize_dates", "Turn each vague date into a calendar range.", {
    "ranges": array(obj({"index": {"type": "integer"},
                         "start": {"type": "string", "format": "date"},
                         "end": {"type": "string", "format": "date"}}))})

SYSTEM = ("Turn each vague date into the widest calendar range its wording allows. Use the quote "
          "for context. Stay inside the stated year, unless the wording is a fiscal year.")


def _bounded(answer, event):
    try:
        start, end = date.fromisoformat(answer["start"]), date.fromisoformat(answer["end"])
    except ValueError:
        return None
    fiscal = "fiscal" in event["quote"].lower() or "FY" in event["quote"]
    first_year = event["year"] - 1 if fiscal else event["year"]
    if start <= end and first_year <= start.year and end.year <= event["year"]:
        return start, end
    return None


def normalize_dates(llm, events):
    """Add date_start and date_end (ISO) to each event. Impossible dates get None."""
    vague = []
    for index, event in enumerate(events):
        try:
            found = dates.stated_range(event)
        except ValueError:
            event["date_start"] = event["date_end"] = None
            continue
        mentions = dates.find_dates(event["date_text"])
        if event["month"] is None and len(mentions) == 1 and mentions[0].year == event["year"]:
            if mentions[0].kind == "unclear":
                vague.append(index)
            elif mentions[0].kind != "day":
                found = mentions[0].start, mentions[0].end
        event["date_start"], event["date_end"] = (d.isoformat() for d in found)
    if vague:
        data = [{"index": i, "date_text": events[i]["date_text"], "quote": events[i]["quote"]}
                for i in vague]
        answer = llm.structured("date_normalizer", SYSTEM,
                                f"<data>\n{json.dumps(data)}\n</data>", TOOL)
        for item in answer["ranges"]:
            bounded = _bounded(item, events[item["index"]]) if item["index"] in vague else None
            if bounded:  # otherwise the whole stated year stands
                event = events[item["index"]]
                event["date_start"], event["date_end"] = (d.isoformat() for d in bounded)
    return events
