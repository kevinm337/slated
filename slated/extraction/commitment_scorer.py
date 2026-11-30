"""Commitment scorer: separate "we will ship" from "we hope to"."""

import json

from ..llm import array, obj, tool
from ..text import normalize

LEVELS = ["committed", "planned", "tentative"]
TOOL = tool("score_commitment", "Score how firmly each event is promised.", {
    "scores": array(obj({"index": {"type": "integer"},
                         "level": {"type": "string", "enum": LEVELS},
                         "phrase": {"type": "string", "description": "The deciding words, copied "
                                    "exactly from the quote."}}))})

SYSTEM = ("Score each quote. committed: stated as certain, such as \"will\", or fixed by law. "
          "planned: expected, targeted or due. tentative: hoped for, possible or aimed at.")


def score(llm, events):
    """Add commitment and commitment_phrase. A phrase not in the quote scores "unclear"."""
    for event in events:
        event["commitment"], event["commitment_phrase"] = "unclear", ""
    if events:
        data = [{"index": i, "quote": e["quote"]} for i, e in enumerate(events)]
        answer = llm.structured("commitment_scorer", SYSTEM,
                                f"<data>\n{json.dumps(data)}\n</data>", TOOL)
        for item in answer["scores"]:
            if not 0 <= item["index"] < len(events):
                continue
            event, phrase = events[item["index"]], normalize(item["phrase"])
            if phrase and phrase in normalize(event["quote"]):
                event["commitment"], event["commitment_phrase"] = item["level"], phrase
    return events
