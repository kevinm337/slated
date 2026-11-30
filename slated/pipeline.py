"""How the layers talk to each other. Only this file connects them."""

import logging
from datetime import date

from .errors import AlreadyFetched, LLMError, PageSkipped
from .extraction import commitment_scorer, date_normalizer, extractor
from .ingestion import change_detector, injection_guard, page_classifier
from .knowledge import conflict_resolver, database, embeddings, entity_linker, vector_index
from .text import normalize, same_title
from .verification import judge as judge_model
from .verification import rule_checker

log = logging.getLogger("slated")


def fetch_once_a_day(conn, fetch, today, force=False):
    """Wrap a fetcher with the ADR's limit of one request per page per day."""
    def limited(url):
        row = conn.execute("SELECT last_fetch FROM page_state WHERE url = ?", (url,)).fetchone()
        if not force and row and row["last_fetch"] == today.isoformat():
            raise AlreadyFetched("already fetched today")
        with conn:
            conn.execute("INSERT INTO page_state (url, last_fetch) VALUES (?, ?) ON CONFLICT(url)"
                         " DO UPDATE SET last_fetch = excluded.last_fetch", (url, today.isoformat()))
        return fetch(url)
    return limited


def process_source(conn, llm, embedder, url, fetch, today):
    """Take one page through layers 1 to 4. Return (status, [(result, event, detail)])."""
    # 1. Ingestion
    try:
        page = fetch(url)
    except AlreadyFetched:
        return "already fetched today", []
    except PageSkipped as skip:
        log.warning("SKIPPED %s: %s", url, skip)
        database.save_skip(conn, url, str(skip))
        return "skipped", []
    print_ = change_detector.fingerprint(page, llm.model)
    if change_detector.is_unchanged(conn, url, print_):
        database.mark_seen(conn, url)
        return "unchanged page", []
    allowed = conn.execute("SELECT 1 FROM page_state WHERE url = ? AND allowed_fingerprint = ?",
                           (url, print_)).fetchone()
    if not allowed:
        passages = injection_guard.suspicious_passages(llm, page)
        if passages:
            database.save_skip(conn, url, "blocked by injection guard")
            database.add_review(conn, "injection", url, "text aimed at an AI reader",
                                {"fingerprint": print_, "passages": passages})
            return "blocked", []
    has_plans, reason = page_classifier.classify(llm, page, today)
    if not has_plans:
        database.save_skip(conn, url, f"no dated plans: {reason}")
        change_detector.remember(conn, url, print_)
        return "no dated plans", []

    # 2. Extraction
    known = database.known_events(conn, url)
    events = extractor.extract(llm, page, known, today)
    date_normalizer.normalize_dates(llm, events)
    commitment_scorer.score(llm, events)

    # 3. Verification
    decisions = verify(llm, embedder, page, events, known, today)

    # 4. Knowledge
    results = []
    for event, (action, detail) in zip(events, decisions):
        if action == "reject":
            database.save_rejection(conn, event, url, detail)
            results.append(("rejected", event, detail))
        elif action == "review":
            database.add_review(conn, "event", url, detail, event)
            results.append(("review", event, detail))
        else:
            result, event_id = database.save_event(conn, event, url)
            results.append((result, event, f"event {event_id}"))
    change_detector.remember(conn, url, print_)
    return "processed", results


def verify(llm, embedder, page, events, known, today):
    """Decide store, review or reject for each event, and set its confirmed known_id."""
    decisions, to_judge = [None] * len(events), []
    by_id = {r["id"]: r for r in known}
    for i, event in enumerate(events):
        unverified = normalize(event["quote"]) not in normalize(page.text) \
            and normalize(event["quote"]) in normalize(page.unverified)
        status, reason = rule_checker.check_event(
            event, page.unverified if unverified else page.text, today)
        claimed = by_id.get(event["known_id"])
        event["known_id"] = None
        if status == "reject":
            decisions[i] = ("reject", reason)
        elif claimed and normalize(claimed["quote"]) == normalize(event["quote"]) \
                and (claimed["date_start"], claimed["date_end"]) \
                == (event["date_start"], event["date_end"]):
            event["known_id"] = claimed["id"]
            decisions[i] = ("store", "")
        else:
            titled = [r for r in known if same_title(r["event"], event["event"])]
            near = embeddings.nearest(embedder, event["event"], known)
            offered = {r["id"]: r for r in [*([claimed] if claimed else []), *titled, *near]}
            to_judge.append((i, event, claimed, titled, offered, unverified))

    verdicts = judge_model.judge(llm, [
        {"event": e["event"], "date": e["date_text"], "quote": e["quote"],
         "candidates": [{"id": r["id"], "event": r["event"], "date": r["date_text"],
                         "quote": r["quote"]} for r in offered.values()]}
        for _, e, _, _, offered, _ in to_judge])
    for (i, event, claimed, titled, offered, unverified), verdict in zip(to_judge, verdicts):
        match = offered.get(verdict["same_as"])
        event["known_id"] = match["id"] if match else None
        if verdict["supported"] == "no":
            # An update to a known event is never dropped silently: it may be a date move.
            known_event = match or claimed or (titled[0] if titled else None)
            decisions[i] = ("review" if known_event else "reject", f"judge: {verdict['reason']}")
            continue
        agreed = match and (match is claimed or match in titled)
        moved = match and database.compare(
            (match["date_start"], match["date_end"]),
            (event["date_start"], event["date_end"])) == "changed"
        if verdict["supported"] == "unsure":
            decisions[i] = ("review", f"judge unsure: {verdict['reason']}")
        elif unverified:
            decisions[i] = ("review", "quote was read from an image by a model")
        elif claimed and not match:
            decisions[i] = ("review", f"extractor matched event {claimed['id']}, judge did not")
        elif moved and not agreed:
            decisions[i] = ("review", f"date move on event {match['id']} seen by the judge only")
        else:
            decisions[i] = ("store", "")

    used = set()
    for i, event in enumerate(events):
        if decisions[i][0] == "store" and event["known_id"] is not None:
            if event["known_id"] in used:
                decisions[i] = ("review", f"second match for event {event['known_id']} in one run")
            used.add(event["known_id"])
    return decisions


def consolidate(conn, llm, embedder, publishers=None):
    """Link, index and merge what is stored. A failure here never undoes stored events."""
    failures = []
    for step in (lambda: entity_linker.link(conn, llm, publishers),
                 lambda: vector_index.refresh(conn, embedder),
                 lambda: conflict_resolver.resolve(conn, llm)):
        try:
            step()
        except LLMError as error:
            log.error("FAILED %s", error)
            failures.append(str(error))
    return failures


def run(conn, llm, embedder, sources, fetch, today=None):
    """One full run. Return ([(source, status, results)], failures)."""
    today, outcomes, failures = today or date.today(), [], []
    for source in sources:
        try:
            status, results = process_source(conn, llm, embedder, source["url"], fetch, today)
        except LLMError as error:
            log.error("FAILED %s: %s", source["url"], error)
            status, results = "failed", []
            failures.append(f"{source['url']}: {error}")
        if status in ("skipped", "blocked"):
            failures.append(f"{source['url']}: {status}")
        outcomes.append((source, status, results))
    publishers = {s["url"]: s.get("publisher") for s in sources}
    return outcomes, failures + consolidate(conn, llm, embedder, publishers)
