"""Slip predictor: the odds that a date moves later, learned from the change log.

A beta-binomial model: each company's record is pulled toward the overall rate, so a company
with two events is not called 100% late. It says nothing until there is enough history.
"""

from datetime import date

MIN_EVENTS, MIN_SLIPS, MIN_DAYS, PRIOR_WEIGHT = 20, 5, 30, 4


def history(conn, today):
    """[(company, slipped)] for events watched long enough, or whose date already moved."""
    slipped = {r["event_id"] for r in
               conn.execute("SELECT event_id FROM changes WHERE new_start > old_start")}
    moved = {r["event_id"] for r in conn.execute("SELECT event_id FROM changes")}
    rows = conn.execute("SELECT id, company, first_seen FROM events"
                        " WHERE company IS NOT NULL").fetchall()
    return [(r["company"], r["id"] in slipped) for r in rows if r["id"] in moved
            or (today - date.fromisoformat(r["first_seen"][:10])).days >= MIN_DAYS]


def odds(records):
    overall = (sum(s for _, s in records) + 1) / (len(records) + 2)
    result = {}
    for company in {c for c, _ in records}:
        own = [s for c, s in records if c == company]
        result[company] = {"odds": (sum(own) + PRIOR_WEIGHT * overall) / (len(own) + PRIOR_WEIGHT),
                           "events": len(own), "slips": sum(own)}
    return result


def brier(records):
    """Leave-one-out error of the model and of the plain overall rate; lower is better."""
    model = base = 0.0
    for i, (company, slipped) in enumerate(records):
        rest = records[:i] + records[i + 1:]
        rate = (sum(s for _, s in rest) + 1) / (len(rest) + 2)
        model += (odds(rest).get(company, {"odds": rate})["odds"] - slipped) ** 2
        base += (rate - slipped) ** 2
    return model / len(records), base / len(records)


def predict(conn, today):
    records = history(conn, today)
    slips = sum(s for _, s in records)
    if len(records) < MIN_EVENTS or slips < MIN_SLIPS:
        return {"ready": False, "have": {"events": len(records), "slips": slips},
                "need": {"events": MIN_EVENTS, "slips": MIN_SLIPS}, "companies": {}}
    model, base = brier(records)
    return {"ready": model < base, "brier": model, "brier_base_rate": base,
            "companies": odds(records) if model < base else {}}
