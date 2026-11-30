"""Rule checker: plain code that decides what it can, and says when it cannot.

ADR D5 is the first three rules. The rest close gaps found while testing it.
"""

import re

from .. import config, dates
from ..text import normalize, stems, years_in

MIN_WORDS = 3


def check_event(event, page_text, today):
    """Return (status, reason). status is "accept", "reject" or "unsure"."""
    quote = normalize(event["quote"])
    year, month, day = event["year"], event["month"], event["day"]

    if not event["event"].strip():
        return "reject", "event has no description"
    if not quote or quote not in normalize(page_text):
        return "reject", "quote is not on the page"
    if not re.search(rf"(?<!\d){year}(?!\d)", quote):
        return "reject", f"year {year} is not in the quote"
    if not today.year <= year <= config.MAX_YEAR:
        return "reject", f"year {year} is out of range ({today.year} to {config.MAX_YEAR})"
    if month is None and day is not None:
        return "reject", "day given without a month"
    try:
        _, end = dates.stated_range(event)
    except ValueError:
        return "reject", f"{year}-{month}-{day} is not a real date"
    if end < today or (event.get("date_end") or end.isoformat()) < today.isoformat():
        return "reject", "date has already passed"
    if len(re.findall(r"[^\W\d_]{2,}", dates.strip_dates(quote))) < MIN_WORDS:
        return "reject", "quote does not describe an event"

    mentions = [m for m in dates.find_dates(quote) if m.year == year]
    if month is not None:
        exact = [m for m in mentions if m.month == month and day in (None, m.day)]
        if not exact and mentions and all(m.month is not None for m in mentions):
            return "reject", "month or day does not match the quote"
        if not exact:
            return "unsure", "month or day is not stated plainly in the quote"
    if len(years_in(quote)) > 1 or len({(m.month, m.day, m.start) for m in mentions}) > 1:
        return "unsure", "quote holds more than one date"
    if not stems(event["event"]) & stems(quote):
        return "unsure", "description and quote share no words"
    return "accept", ""
