# Slated

Pick a year and see what is officially scheduled for it. Every item is quoted from, and links
to, the page that announced it. When a date moves, the move is logged.

The design is in [ADR-001](Document/ADR-001-Slated-architecture.md). All 26 parts are written and
tested offline with scripted model answers. The real model has run on one source so far.
The site is at https://kevinm337.github.io/slated/. [How it compares](docs/comparison.md) with other timelines.

## Set up

Needs Python 3.11 or newer, and Node 20.19 or newer for the page.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env                       # then add your Anthropic API key to .env
(cd web && npm install && npm run build)   # the timeline page
```

`.env` is ignored by git. Never commit it.

## Run

Put `.venv/bin/python timeline_pipeline.py` before each command.

| Command | What it does | Uses the key |
|---|---|---|
| `--demo` | Runs all 26 parts offline (downloads the embedding model once) | no |
| `run` | Reads every enabled source | yes |
| `--show` | Events, changes, rejections, skips, reviews | no |
| `review list`, `review approve 3`, `review reject 3` | Human review queue | no |
| `evaluate`, `evaluate --drafts` | Precision and recall against the labels | yes |
| `score-layers` | Scores every layer on small made-up cases | yes, web search |
| `check-key` | Checks that the API key works (free) | yes |
| `cost` | Tokens, dollars and time per run | no |
| `serve` | Page, API, search and ask at http://127.0.0.1:8000 | ask only |
| `ask "question"` | Answer with sources | yes |
| `search "words"` | Search events | no |
| `digest` | Summary of the week's date changes | yes |
| `corroborate` | Look for second sources | yes, web search |
| `find-sources "topic"` | Propose official pages | yes, web search |
| `sources list`, `sources approve URL` | Manage sources | no |
| `slip` | Odds that dates move | no |
| `export` | Write the JSON files | no |

Tests: `.venv/bin/python -m pytest` (no key or network).

A run stops calling the model after `SLATED_MAX_RUN_USD` (default 0.25). `TIMELINE_MODEL` changes
the model.

## How the layers communicate

[slated/pipeline.py](slated/pipeline.py) is the only file that connects them.

```text
fetch -> changed? -> injection guard -> classifier          1 ingestion
      -> extractor -> date normalizer -> commitment scorer  2 extraction
      -> rule checker -> judge -> store / review / reject   3 verification
      -> database + change log -> entities -> vectors -> merge and resolve   4 knowledge
      -> JSON -> page, ask, digest, slip odds               5 product
every model call -> llm.py -> tokens, cost and time         6 quality
```

## The 26 parts

| Part | File |
|---|---|
| Source finder | [source_finder.py](slated/ingestion/source_finder.py) |
| Fetcher | [fetcher.py](slated/ingestion/fetcher.py), [robots.py](slated/ingestion/robots.py) |
| Change detector | [change_detector.py](slated/ingestion/change_detector.py) |
| Page classifier | [page_classifier.py](slated/ingestion/page_classifier.py) |
| Document reader | [document_reader.py](slated/ingestion/document_reader.py) |
| Injection guard | [injection_guard.py](slated/ingestion/injection_guard.py) |
| LLM extractor | [extractor.py](slated/extraction/extractor.py) |
| Date normalizer | [date_normalizer.py](slated/extraction/date_normalizer.py), [dates.py](slated/dates.py) |
| Commitment scorer | [commitment_scorer.py](slated/extraction/commitment_scorer.py) |
| Rule checker | [rule_checker.py](slated/verification/rule_checker.py) |
| Judge model | [judge.py](slated/verification/judge.py) |
| Corroborator | [corroborator.py](slated/verification/corroborator.py) |
| Embeddings | [embeddings.py](slated/knowledge/embeddings.py) |
| Entity linker | [entity_linker.py](slated/knowledge/entity_linker.py) |
| Conflict resolver | [conflict_resolver.py](slated/knowledge/conflict_resolver.py) |
| Events database, Change log | [database.py](slated/knowledge/database.py) |
| Vector index | [vector_index.py](slated/knowledge/vector_index.py) |
| API | [api.py](slated/product/api.py), [server.py](slated/product/server.py) |
| Timeline page | [web/src/app](web/src/app) |
| Ask with sources | [ask.py](slated/product/ask.py) |
| Weekly digest | [digest.py](slated/product/digest.py) |
| Slip predictor | [slip_predictor.py](slated/product/slip_predictor.py) |
| Test set | [test_set.py](slated/quality/test_set.py), [labeled_events.json](tests/labeled_events.json) |
| Accuracy scores | [accuracy.py](slated/quality/accuracy.py), [layer_scores.py](slated/quality/layer_scores.py), [evaluate.py](slated/evaluate.py) |
| Cost and speed | [cost_speed.py](slated/quality/cost_speed.py), [llm.py](slated/llm.py) |

## Results so far (2026-11-30, claude-haiku-5-5)

| Measure | Result |
|---|---|
| EU AI Act page, 4 approved labels, 9 runs, after the rule checker | precision 4/4 and recall 4/4 every run |
| Same, extractor alone | recall 4/4 every run; precision 4/4 on 8 runs, 4/5 on 1 |
| Every layer on fixed made-up cases, 3 runs | 56/56 each run |
| Judge on 10 cases, 8 trials | 80/80 (64/80 before it was split into single questions) |
| Real date move logged, 6 trials on a made-up page | 6/6 |
| Different product wrongly logged as a move, 6 trials | 0/6 |
| First real run | 17.7 s, $0.0016 |

Four labels is a small test, and the prompts were tuned on these pages and cases. The corroborator and
source finder are scored only on searching; their fetch step has not been tried on a real site.

## Daily run on GitHub

[daily.yml](.github/workflows/daily.yml) runs the pipeline, commits the JSON copy of the database
so the change log survives, publishes the page, and opens an issue on failure. Add the secret
`ANTHROPIC_API_KEY` and set Pages to deploy from GitHub Actions. It also checks the key each day for free.
It has run when started by hand; no scheduled run has happened yet.

## Decisions

The owner confirmed D9 (topic: announced tech milestones) and D12 (name: Slated, with Horizon Log planned for
public launch after its name checks) on 2026-11-30. ADR-001 still calls them proposed.

## Known limits

- Prices for models other than Haiku 5.5, and the web search price, are not confirmed.
- Pages that need JavaScript cannot be read.
- The slip predictor stays silent until 20 watched events and 5 slips, and until it beats the
  plain overall rate.
- An event removed from its page stays listed; its source shows when it was last seen.
