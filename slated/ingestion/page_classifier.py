"""Page classifier: screen out pages with no dated plans before the larger steps."""

from ..llm import tool

TOOL = tool("classify_page", "Say whether the page states dated future plans.", {
    "has_dated_plans": {"type": "boolean"}, "reason": {"type": "string"}})

SYSTEM = ("Decide whether a page states at least one scheduled future event with a year, such "
          "as a launch or a law taking effect. If in doubt, answer true.")


def classify(llm, page, today):
    answer = llm.structured("page_classifier", SYSTEM,
                            f"Today is {today}.\n<page>\n{page.text}\n{page.unverified}\n</page>",
                            TOOL, 4000)
    return answer["has_dated_plans"], answer["reason"]
