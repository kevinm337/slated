"""Slated command line. Run with --help for the commands; the parts are in slated/."""

import argparse
import json
import logging
import os
import sys
from datetime import date

from dotenv import load_dotenv

from slated import config, pipeline
from slated.errors import LLMError, PageSkipped
from slated.ingestion import document_reader, source_finder
from slated.ingestion.fetcher import fetch_page
from slated.knowledge import database, vector_index
from slated.knowledge.embeddings import Embedder
from slated.product import api, ask, digest, server, slip_predictor
from slated.quality import cost_speed, test_set
from slated.verification import corroborator


def open_db():
    return database.open_with_state(config.DB_PATH, config.STATE_PATH)


def has_key():
    load_dotenv(config.ROOT / ".env")
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def make_llm(record):
    import anthropic

    from slated.llm import LLM
    return LLM(anthropic.Anthropic(), record)


def export(conn):
    database.write_state(conn, config.STATE_PATH)
    api.write(conn, config.TIMELINE_PATH)


def with_llm(command, work):
    """Run work(conn, llm, fetch) measured, then export. work returns an exit code."""
    if not has_key():
        print("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add it there.")
        return 1
    conn, run_id, code = open_db(), None, 1
    try:
        with cost_speed.measured_run(conn, command) as (run_id, record):
            llm = make_llm(record)
            fetch = pipeline.fetch_once_a_day(
                conn, lambda url: fetch_page(url, lambda d, k: document_reader.read(d, k, llm)),
                date.today())
            code = work(conn, llm, fetch)
    except LLMError as error:
        print(f"FAILED {error}")
    print(cost_speed.report(conn, run_id))
    export(conn)
    conn.close()
    return code


def check_key(args):
    """Ask the API about the model. This costs nothing and shows the key works."""
    import anthropic

    if not has_key():
        print("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add it there.")
        return 1
    try:
        anthropic.Anthropic().models.retrieve(config.model())
    except anthropic.AuthenticationError:
        print("FAILED the API key was rejected")
    except anthropic.PermissionDeniedError:
        print(f"FAILED the API key is not allowed to use {config.model()}")
    except anthropic.NotFoundError:
        print(f"FAILED the API does not know the model {config.model()}")
    except anthropic.APIStatusError as error:
        print(f"FAILED API error {error.status_code}")
    except anthropic.APIConnectionError:
        print("FAILED could not reach the API")
    else:
        print(f"The key works and can see {config.model()}.")
        return 0
    return 1


def run(args):
    def work(conn, llm, fetch):
        outcomes, failures = pipeline.run(conn, llm, Embedder(), config.load_sources(), fetch)
        for source, status, results in outcomes:
            print(f"{source['name']}: {status}")
            for result, event, detail in results:
                print(f"  {result.upper():<10} {event['date_text']:<14} {event['event']}  ({detail})")
                print(f"             quote: {' '.join(event['quote'].split())}")
        for failure in failures:
            print(f"ALERT {failure}")
        return 1 if failures else 0
    return with_llm("run", work)


def show(args):
    conn = open_db()
    print("EVENTS")
    for e in api.timeline(conn)["events"]:
        print(f"  {e['date']:<14} {e['event']}  [{e['commitment']}; {e['company'] or 'unknown'}]")
        for s in e["sources"]:
            print(f"                 {s['url']}\n                 \"{' '.join(s['quote'].split())}\"")
        for c in e["changes"]:
            print(f"                 moved {c['from']} -> {c['to']} ({c['at']})")
    for table, shown in (("rejections", ("at", "event", "date_text", "reason")),
                         ("skips", ("at", "source_url", "reason")),
                         ("reviews", ("id", "status", "kind", "reason"))):
        print(table.upper())
        for row in conn.execute(f"SELECT * FROM {table} ORDER BY id"):
            print("  " + " | ".join(str(row[c]) for c in shown))
    return 0


def review(args):
    conn = open_db()
    if args.decision == "list":
        for row in conn.execute("SELECT * FROM reviews WHERE status = 'pending' ORDER BY id"):
            print(f"{row['id']}  {row['kind']}  {row['source_url']}\n    {row['reason']}\n    {row['payload']}")
        return 0
    if args.id is None:
        print("give the review id")
        return 2
    print(database.decide_review(conn, args.id, args.decision == "approve"))
    export(conn)
    return 0


def sources(args):
    conn = open_db()
    if args.decision == "list":
        for s in config.load_sources(enabled_only=False):
            print(f"{'on ' if s['enabled'] else 'off'} {s['name']}  {s['url']}\n    {s['note']}")
        for c in conn.execute("SELECT * FROM candidates WHERE status = 'pending'"):
            print(f"candidate  {c['name']}  {c['url']}\n    {c['reason']}")
        return 0
    row = conn.execute("SELECT * FROM candidates WHERE url = ? AND status = 'pending'",
                       (args.url,)).fetchone()
    if row is None:
        print("no pending candidate with that url")
        return 1
    with conn:
        conn.execute("UPDATE candidates SET status = ? WHERE url = ?", (args.decision + "d", args.url))
    if args.decision == "approve":
        listed = config.load_sources(enabled_only=False)
        listed.append({"name": row["name"], "kind": "other", "enabled": True, "url": row["url"], "publisher": None,
                       "note": f"Proposed by the source finder: {row['reason']}"})
        config.SOURCES_PATH.write_text(json.dumps(listed, indent=2) + "\n")
    export(conn)
    print(args.decision + "d")
    return 0


def find_sources(args):
    def work(conn, llm, fetch):
        tracked = {s["url"] for s in config.load_sources(enabled_only=False)}
        for found in source_finder.find(llm, args.topic, tracked, fetch, date.today()):
            with conn:
                conn.execute("INSERT OR IGNORE INTO candidates (url, name, reason, at) VALUES (?, ?, ?, ?)",
                             (found["url"], found["name"], found["reason"], database.now()))
            print(f"candidate {found['url']}: {found['reason']}")
        return 0
    return with_llm("find-sources", work)


def corroborate(args):
    def work(conn, llm, fetch):
        rows = conn.execute("SELECT * FROM events WHERE date_end >= ? AND id NOT IN (SELECT event_id"
                            " FROM corroborations) ORDER BY id LIMIT ?",
                            (date.today().isoformat(), args.limit)).fetchall()
        for row in rows:
            found = corroborator.corroborate(llm, row, fetch) or {"url": None, "quote": None}
            with conn:
                conn.execute("INSERT INTO corroborations (event_id, url, quote, at) VALUES (?, ?, ?, ?)",
                             (row["id"], found["url"], found["quote"], database.now()))
            print(f"{row['event']}: {found['url'] or 'no second source'}")
        return 0
    return with_llm("corroborate", work)


def ask_question(args):
    def work(conn, llm, fetch):
        embedder = Embedder()
        vector_index.refresh(conn, embedder)
        claims = ask.ask(conn, llm, embedder, args.question)
        for claim in claims:
            print(f"- {claim['text']}")
            for e in claim["events"]:
                print(f"    {e['url']}\n    \"{' '.join(e['quote'].split())}\"")
        if not claims:
            print("The database does not answer that.")
        return 0
    return with_llm("ask", work)


def write_digest(args):
    def work(conn, llm, fetch):
        print(digest.weekly(conn, llm, date.today()))
        return 0
    return with_llm("digest", work)


def evaluate(args):
    from slated.evaluate import evaluate as score

    labels = test_set.load(config.LABELS_PATH, args.drafts)
    approved = len(test_set.load(config.LABELS_PATH))
    print(f"{approved} approved labels of {test_set.GOAL}" + (", drafts included" if args.drafts else ""))
    if not labels:
        print("No approved labels. Set \"approved\": true in tests/labeled_events.json, or use --drafts.")
        return 1

    def work(conn, llm, fetch):
        print(score(llm, fetch, labels))
        return 0
    return with_llm("evaluate", work)


def score_layers(args):
    from slated.quality import layer_scores

    def work(conn, llm, fetch):
        scores = layer_scores.score(llm, Embedder(), database.open_db(":memory:"))
        print(layer_scores.report(scores))
        return 0 if all(passed == total for _, _, passed, total in scores) else 1
    return with_llm("score-layers", work)


def cost(args):
    print(cost_speed.report(open_db()))
    return 0


def slip(args):
    print(json.dumps(slip_predictor.predict(open_db(), date.today()), indent=2))
    return 0


def search(args):
    conn, embedder = open_db(), Embedder()
    vector_index.refresh(conn, embedder)
    for i in vector_index.search(conn, embedder, args.query):
        row = conn.execute("SELECT * FROM events WHERE id = ?", (i,)).fetchone()
        print(f"{row['date_text']:<14} {row['event']}  {row['source_url']}")
    return 0


def export_command(args):
    export(open_db())
    print(f"wrote {config.STATE_PATH} and {config.TIMELINE_PATH}")
    return 0


def serve(args):
    if not config.WEB_DIST.exists():
        print("Build the page first: cd web && npm install && npm run build")
        return 1

    def measured_llm(conn):
        with conn:
            run_id = conn.execute("INSERT INTO runs (command, at, seconds, ok) VALUES ('ask (page)', ?, 0, 1)",
                                  (database.now(),)).lastrowid

        def record(call):
            with conn:
                conn.execute("INSERT INTO llm_calls (run_id, part, model, tokens_in, tokens_out, searches,"
                             " cost_usd, seconds, error) VALUES (:run_id, :part, :model, :tokens_in,"
                             " :tokens_out, :searches, :cost_usd, :seconds, :error)",
                             {**call, "run_id": run_id})
                conn.execute("UPDATE runs SET seconds = seconds + ? WHERE id = ?", (call["seconds"], run_id))
        return make_llm(record)

    httpd = server.make_server(open_db, measured_llm if has_key() else None, Embedder(),
                               config.WEB_DIST, args.port)
    print(f"http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def main():
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Slated timeline pipeline")
    parser.add_argument("--demo", action="store_true", help="offline run of all 26 parts")
    parser.add_argument("--show", action="store_true", help="print what is stored")
    parser.set_defaults(action=run)
    commands = parser.add_subparsers(metavar="command")

    def command(name, action, help_text):
        sub = commands.add_parser(name, help=help_text)
        sub.set_defaults(action=action)
        return sub

    command("run", run, "read every enabled source (the default)")
    command("check-key", check_key, "check that the API key works (free)")
    sub = command("review", review, "human review queue")
    sub.add_argument("decision", choices=["list", "approve", "reject"], nargs="?", default="list")
    sub.add_argument("id", type=int, nargs="?")
    sub = command("sources", sources, "list sources, approve or reject candidates")
    sub.add_argument("decision", choices=["list", "approve", "reject"], nargs="?", default="list")
    sub.add_argument("url", nargs="?")
    command("find-sources", find_sources, "propose official pages").add_argument("topic")
    command("corroborate", corroborate, "look for second sources").add_argument(
        "--limit", type=int, default=3)
    command("ask", ask_question, "answer a question with sources").add_argument("question")
    command("digest", write_digest, "summarize the week's date changes")
    command("evaluate", evaluate, "precision and recall against the labels").add_argument(
        "--drafts", action="store_true", help="include labels nobody approved yet")
    command("score-layers", score_layers, "score every layer on fixed cases")
    command("cost", cost, "tokens, dollars and time per run")
    command("slip", slip, "odds that dates move")
    command("search", search, "search events").add_argument("query")
    command("export", export_command, "write the JSON files")
    command("serve", serve, "open the timeline page on this Mac").add_argument(
        "--port", type=int, default=8000)
    args = parser.parse_args()
    if args.demo:
        from slated.demo import run_demo
        return run_demo()
    if args.show:
        return show(args)
    try:
        return args.action(args)
    except PageSkipped as skip:
        print(f"SKIPPED {skip}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
