"""Read dates in plain code. Anything this cannot read goes to the date normalizer."""

import calendar
import re
from dataclasses import dataclass
from datetime import date

_MONTHS = {name.lower(): i for i, name in enumerate(calendar.month_name) if name}
_MONTHS.update({name.lower(): i for i, name in enumerate(calendar.month_abbr) if name})
_MONTHS["sept"] = 9
_M = "(?P<m>" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\.?"
_Y = r"(?P<y>(?:19|20|21)\d\d)(?!\d)"
_D = r"(?P<d>\d{1,2})(?:st|nd|rd|th)?"
_PATTERNS = [(kind, re.compile(p, re.I)) for kind, p in [
    ("day", rf"(?<!\d){_D}\s+(?:of\s+)?{_M},?\s+{_Y}"),
    ("day", rf"\b{_M}\s+{_D},?\s+{_Y}"),
    ("day", rf"(?<!\d){_Y}-(?P<mn>\d\d)-(?P<d>\d\d)(?!\d)"),
    ("unclear", rf"(?<!\d)\d{{1,2}}[/.]\d{{1,2}}[/.]{_Y}"),
    ("unclear", rf"\b(?:fiscal(?:\s+year)?|FY)\s*{_Y}"),
    ("month", rf"\b{_M},?\s+(?:of\s+)?{_Y}"),
    ("quarter", rf"\bQ(?P<n>[1-4])\s*(?:of\s+)?,?\s*{_Y}"),
    ("quarter", rf"\b(?P<word>first|second|third|fourth)\s+quarter\s+(?:of\s+)?{_Y}"),
    ("half", rf"\bH(?P<n>[12])\s*(?:of\s+)?{_Y}"),
    ("half", rf"\b(?P<word>first|second)\s+half\s+(?:of\s+)?{_Y}"),
    ("third", rf"\b(?P<word>early|mid|late)[\s-]+(?:in\s+)?{_Y}"),
    ("unclear", rf"\b(?:spring|summer|autumn|fall|winter|end|beginning|start|middle)"
                rf"\s+(?:of\s+)?{_Y}"),
    ("year", rf"(?<!\d){_Y}"),
]]
_ORDER = {"first": 1, "second": 2, "third": 3, "fourth": 4, "early": 1, "mid": 2, "late": 3}


@dataclass(frozen=True)
class Mention:
    text: str
    kind: str
    year: int
    month: int | None
    day: int | None
    start: date | None
    end: date | None


def month_range(year, first, last):
    return date(year, first, 1), date(year, last, calendar.monthrange(year, last)[1])


def _mention(kind, match):
    g = match.groupdict()
    year, month, day = int(g["y"]), None, None
    start = end = None
    if kind in ("day", "month"):
        month = _MONTHS[g["m"].lower()] if g.get("m") else int(g["mn"])
    if kind == "day":
        day = int(g["d"])
        start = end = date(year, month, day)  # ValueError if impossible
    elif kind == "month":
        start, end = month_range(year, month, month)
    elif kind in ("quarter", "half", "third"):
        size = {"quarter": 3, "half": 6, "third": 4}[kind]
        number = int(g["n"]) if g.get("n") else _ORDER[g["word"].lower()]
        start, end = month_range(year, (number - 1) * size + 1, number * size)
    elif kind == "year":
        start, end = month_range(year, 1, 12)
    return Mention(match.group(0), kind, year, month, day, start, end)


def find_dates(text):
    """Every date in the text, most specific reading first, none overlapping."""
    found, taken = [], []
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            if any(match.start() < b and a < match.end() for a, b in taken):
                continue
            try:
                mention = _mention(kind, match)
            except ValueError:
                continue
            taken.append(match.span())
            found.append((match.start(), mention))
    return [mention for _, mention in sorted(found, key=lambda pair: pair[0])]


def strip_dates(text):
    for mention in find_dates(text):
        text = text.replace(mention.text, " ")
    return text


def stated_range(event):
    """The range given by the event's own year, month and day."""
    if event["month"] is None:
        return month_range(event["year"], 1, 12)
    if event["day"] is None:
        return month_range(event["year"], event["month"], event["month"])
    day = date(event["year"], event["month"], event["day"])
    return day, day
