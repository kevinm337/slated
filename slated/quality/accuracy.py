"""Accuracy scores: compare extracted events with the labels."""

from ..text import normalize, stems


def _overlap(a, b):
    a, b = stems(a["event"] + " " + a["quote"]), stems(b["event"] + " " + b["quote"])
    return len(a & b) / len(a | b) if a | b else 0.0


def _same_quote(a, b):
    a, b = normalize(a["quote"]), normalize(b["quote"])
    return a in b or b in a


def score(labels, events, minimum=0.3):
    """Match one to one on wording, best first, then compare dates."""
    pairs = sorted(((1 + _overlap(x, e) if _same_quote(x, e) else _overlap(x, e), i, j)
                    for i, x in enumerate(labels) for j, e in enumerate(events)), reverse=True)
    matched, used = {}, set()
    for value, i, j in pairs:
        if value >= minimum and i not in matched and j not in used:
            matched[i] = j
            used.add(j)

    def same_date(label, event):
        return all(label[p] == event[p] for p in ("year", "month", "day"))

    right = [(i, j) for i, j in matched.items() if same_date(labels[i], events[j])]
    wrong = [(labels[i], events[j]) for i, j in matched.items() if (i, j) not in right]
    return {
        "labels": len(labels), "extracted": len(events), "correct": len(right),
        "precision": len(right) / len(events) if events else None,
        "recall": len(right) / len(labels) if labels else None,
        "missed": [x for i, x in enumerate(labels) if i not in matched],
        "wrong_date": wrong,
        "extra": [e for j, e in enumerate(events) if j not in used]}


def report(name, result):
    def percent(value):
        return "n/a" if value is None else f"{value:.0%}"
    lines = [f"{name}: precision {percent(result['precision'])} "
             f"({result['correct']}/{result['extracted']}), recall {percent(result['recall'])} "
             f"({result['correct']}/{result['labels']})"]
    lines += [f"  MISSED     {x['event']}" for x in result["missed"]]
    lines += [f"  WRONG DATE {e['event']}: got {e['date_text']}, label says "
              f"{x['year']}-{x['month']}-{x['day']}" for x, e in result["wrong_date"]]
    lines += [f"  EXTRA      {e['event']} ({e['date_text']})" for e in result["extra"]]
    return "\n".join(lines)
