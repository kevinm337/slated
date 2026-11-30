"""Judge model: settle what code cannot, meaning and identity.

Code can show that a quote is on the page, but not that it describes the event, or that two
wordings are one event. So the judge sees every new or moved event.

Each question is its own call about one event, on purpose. Asked together, the model mixed up an
event's new date with an older record's, or with another event's, and rejected real date moves.
"""

import json

from ..llm import nullable, tool

SUPPORT_TOOL = tool("judge_support", "Judge the event against its quote.", {
    "reason": {"type": "string"}, "supported": {"type": "string", "enum": ["yes", "no", "unsure"]}})
IDENTITY_TOOL = tool("judge_identity", "Match the event to an older record of the same event.", {
    "reason": {"type": "string"}, "same_as": nullable("integer", "id of the matching record, or null.")})

SUPPORT = ("Compare the event and its date only with the quote. Reason first. supported: yes if the "
           "quote says this event is planned for this date; no if it does not, or if that date belongs "
           "to something else; unsure otherwise.")
IDENTITY = ("The event was found on a page whose older records are listed. Find the older record it "
            "updates. Companies move dates, so when the subject and what happens to it are the same, "
            "it is the same event, however far apart the dates are. It is different only if the "
            "subject, product version, place, or a year or edition in its name differs. Reason first. "
            "same_as is the matching record's id, or null.")


def _ask(llm, system, tool_definition, data):
    return llm.structured("judge", system, f"<data>\n{json.dumps(data)}\n</data>", tool_definition, 4000)


def judge(llm, items):
    """items: [{event, date, quote, candidates}]. Returns one verdict per item, in order."""
    verdicts = []
    for item in items:
        own = {k: item[k] for k in ("event", "date", "quote")}
        support = _ask(llm, SUPPORT, SUPPORT_TOOL, own)
        offered = {c["id"] for c in item["candidates"]}
        same_as = None
        if offered:
            same_as = _ask(llm, IDENTITY, IDENTITY_TOOL,
                           {**own, "older_records": item["candidates"]})["same_as"]
        verdicts.append({"supported": support["supported"], "reason": support["reason"],
                         "same_as": same_as if same_as in offered else None})
    return verdicts
