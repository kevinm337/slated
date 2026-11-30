"""Cost and speed: tokens, dollars and time for every real run."""

import time
from contextlib import contextmanager

from ..knowledge.database import now


@contextmanager
def measured_run(conn, command):
    """Yield (run id, record). record(call) stores one model call under this run."""
    with conn:
        run_id = conn.execute("INSERT INTO runs (command, at) VALUES (?, ?)",
                              (command, now())).lastrowid

    def record(call):
        with conn:
            conn.execute("INSERT INTO llm_calls (run_id, part, model, tokens_in, tokens_out,"
                         " searches, cost_usd, seconds, error) VALUES (:run_id, :part, :model, :tokens_in,"
                         " :tokens_out, :searches, :cost_usd, :seconds, :error)",
                         {**call, "run_id": run_id})

    started, ok = time.monotonic(), False
    try:
        yield run_id, record
        ok = True
    finally:
        with conn:
            conn.execute("UPDATE runs SET seconds = ?, ok = ? WHERE id = ?",
                         (round(time.monotonic() - started, 3), ok, run_id))


def report(conn, run_id=None):
    lines = []
    for run in conn.execute("SELECT * FROM runs WHERE ? IS NULL OR id = ? ORDER BY id", (run_id, run_id)):
        calls = conn.execute(
            "SELECT part, COUNT(*) n, SUM(tokens_in) i, SUM(tokens_out) o, SUM(cost_usd) c,"
            " SUM(seconds) s, SUM(cost_usd IS NULL AND error IS NULL) unpriced FROM llm_calls"
            " WHERE run_id = ? GROUP BY part ORDER BY MIN(id)", (run["id"],)).fetchall()
        total = sum(c["c"] or 0 for c in calls)
        lines.append(f"run {run['id']} {run['command']} {run['at']}: {run['seconds'] or 0:.1f}s, "
                     f"{sum(c['i'] for c in calls)} tokens in, {sum(c['o'] for c in calls)} out, "
                     f"${total:.4f}" + (" (some calls unpriced)" if any(c["unpriced"] for c in calls) else ""))
        lines += [f"    {c['part']:<18} {c['n']} calls  {c['i']} in  {c['o']} out  "
                  f"${c['c'] or 0:.4f}  {c['s']:.1f}s" for c in calls]
    return "\n".join(lines) or "no runs recorded"
