"""Source finder: an agent that proposes official pages. A person approves each one."""

from ..errors import PageSkipped
from ..llm import array, obj, tool
from . import page_classifier

TOOL = tool("report_sources", "Report official pages that list dated future plans.", {
    "sources": array(obj({"url": {"type": "string"}, "name": {"type": "string"},
                          "why_official": {"type": "string"}}))})

SYSTEM = ("Find official pages, published by the company or authority itself, that list dated "
          "future plans on the given topic. Skip news coverage, forecasts and social media.")


def find(llm, topic, tracked_urls, fetch, today):
    """Return candidates that can be fetched and hold dated plans."""
    answer = llm.agent("source_finder", SYSTEM, f"Topic: {topic}\nAlready tracked:\n"
                       + "\n".join(sorted(tracked_urls)), TOOL)
    good, seen = [], set(tracked_urls)
    for source in answer["sources"]:
        if source["url"] in seen:
            continue
        seen.add(source["url"])
        try:
            page = fetch(source["url"])
        except PageSkipped:
            continue
        has_plans, reason = page_classifier.classify(llm, page, today)
        if has_plans:
            good.append({**source, "reason": reason})
    return good
