"""Run the extractor on the labeled pages and score it, before and after the rule checker."""

import hashlib
from datetime import date

from . import config
from .extraction import date_normalizer, extractor
from .ingestion.fetcher import Page
from .quality import accuracy, test_set
from .verification import rule_checker


def cached_page(url, fetch):
    """Labels describe one version of a page, so that version is kept (and not committed)."""
    path = config.CACHE_DIR / "pages" / f"{hashlib.sha256(url.encode()).hexdigest()[:16]}.txt"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(fetch(url).text)
    return Page(url, path.read_text())


def evaluate(llm, fetch, labels):
    lines = []
    for url, as_of in sorted({(x["page_url"], x["as_of"]) for x in labels}):
        mine = [x for x in labels if (x["page_url"], x["as_of"]) == (url, as_of)]
        page, today = cached_page(url, fetch), date.fromisoformat(as_of)
        stale = test_set.bad_quotes(mine, page.text)
        events = extractor.extract(llm, page, [], today)
        date_normalizer.normalize_dates(llm, events)
        kept = [e for e in events if rule_checker.check_event(e, page.text, today)[0] != "reject"]
        lines.append(url)
        lines += [f"  LABEL QUOTE NOT ON PAGE: {x['event']}" for x in stale]
        lines.append(accuracy.report("extractor alone", accuracy.score(mine, events)))
        lines.append(accuracy.report("after rule checker", accuracy.score(mine, kept)))
    return "\n".join(lines)
