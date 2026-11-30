"""Test set: hand-labeled events. Only labels a person approved count."""

import json
from datetime import date

from ..text import normalize

GOAL = 100
FIELDS = {"page_url", "as_of", "event", "year", "month", "day", "quote", "approved"}


def load(path, include_drafts=False):
    labels = json.loads(path.read_text())
    for label in labels:
        if set(label) != FIELDS:
            raise ValueError(f"label fields must be {sorted(FIELDS)}: {label}")
        date.fromisoformat(label["as_of"])
    return [x for x in labels if x["approved"] or include_drafts]


def bad_quotes(labels, page_text):
    """Labels whose quote is not on the page they name."""
    return [x for x in labels if normalize(x["quote"]) not in normalize(page_text)]
