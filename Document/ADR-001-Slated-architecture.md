# ADR-001: Slated architecture

Nov 12, 2026 · @Kevin Mathew

## Status and summary

Status: proposed. Slated will be built as a six-layer pipeline that reads official pages daily, extracts dated future events with an LLM, and stores only what it can match to the source text.

Slated is a website where you pick a year and see what is officially scheduled for it, such as product launches, new chips, and laws taking effect. Every item links to the page that announced it. When a company moves a date, Slated logs the change, and that history shows whose plans tend to slip.

Version 1 exists as one Python script covering five of the 26 planned parts. The other 21 are a roadmap, added one at a time with an accuracy number for each.

## Context

Future timelines already exist, but the ones found are written by hand or are forecasts. None found links every item to its source and updates automatically, though that was not checked thoroughly.

| Existing site                                                                                    | What it does                                                           | Where it falls short                                   |
|--------------------------------------------------------------------------------------------------|------------------------------------------------------------------------|--------------------------------------------------------|
| [FutureTimeline.net](https://futuretimeline.net/archive/latest-predictions/22.htm)               | Year-by-year predictions, running since 2008                           | Written and updated by hand                            |
| [Quantumrun](https://www.quantumrun.com/future-timeline/2025/future-timeline-subpost-technology) | Technology forecasts by year                                           | Forecasts, not sourced schedules                       |
| [Metaculus](https://www.longtermwiki.com/wiki/metaculus)                                         | Probability forecasts from thousands of people, scored on track record | Answers set questions, not a schedule of announcements |

The project is judged by one rule: can it be clearly better than what exists. It is not required to be the first of its kind.

**Goals**

- A working project on a personal GitHub that shows a data pipeline, LLM extraction, and accuracy checks.

- A blog post about something built.

- A first version running within two weeks.

**Non-goals**

- Predicting events that nobody has announced.

- A guaranteed hit or sale. This is unlikely to be sold or to earn much, and the value is the working system and its measured results.

## Decisions

Twelve decisions define the design. D9 and D12 are proposed and still need confirming.

| \#  | Decision                                                                                                                  | Reason                                                                                                                                                          |
|-----|---------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------|
| D1  | Show what is officially scheduled, not predictions                                                                        | An LLM asked about the future mixes announced plans with guesses, and a reader cannot tell them apart                                                           |
| D2  | Use official sources only, and store a quote and a link with every event                                                  | A reader can check each item, and so can code                                                                                                                   |
| D3  | Split the system into six layers: ingestion, extraction, verification, knowledge, product, quality                        | Each layer can be tested and replaced without touching the others                                                                                               |
| D4  | Extract events with an LLM through a forced tool call that returns structured data                                        | Pages vary too much for hand-written parsers, and the forced call guarantees the fields                                                                         |
| D5  | Run a plain-code rule checker before anything is stored                                                                   | The quote must appear on the page, the year must appear in the quote, and the year must be in range, so invented events are rejected without trusting the model |
| D6  | Store events in SQLite with a change log of every date move                                                               | SQLite is enough to start, and the history feeds the slip predictor                                                                                             |
| D7  | Build the test set and accuracy scores before adding more AI parts                                                        | Every later addition needs a before-and-after number                                                                                                            |
| D8  | Add AI parts one at a time, in the build order below                                                                      | Building 26 parts at once would take months and none would be measured                                                                                          |
| D9  | First topic: announced tech milestones across companies, covering AI models, chips, EVs, and laws (proposed)              | Space launches already have automatic trackers                                                                                                                  |
| D10 | Stack: Python pipeline, Claude API with a configurable model, GitHub Actions for the daily run, SQLite, Angular front end | Known tools and a free scheduler, and the model provider can be swapped                                                                                         |
| D11 | Keep the API key in an environment variable, never in code, chat, or GitHub                                               | A leaked key can be used by anyone                                                                                                                              |
| D12 | Name the product Slated (proposed)                                                                                        | It means scheduled to happen; working title while building; the planned public name is Horizon Log, since slated.com and slated.ai are already in use           |

## Architecture

The system is six layers holding 26 parts, and nothing reaches the product layer without passing verification.

![Slated architecture: 6 layers, 26 parts](architecture.png)

```text
Every page passes through five layers, and a sixth measures them all
[LLM] = large language model   [ML] = other machine learning   [code] = plain code

1. Ingestion
   [LLM]  Source finder      [code] Fetcher            [code] Change detector
   [LLM]  Page classifier    [LLM]  Document reader    [LLM]  Injection guard
        |
        v
2. Extraction
   [LLM]  LLM extractor      [LLM]  Date normalizer    [LLM]  Commitment scorer
        |
        v
3. Verification
   [code] Rule checker       [LLM]  Judge model        [LLM]  Corroborator
        |
        v
4. Knowledge
   [ML]   Embeddings         [LLM]  Entity linker      [LLM]  Conflict resolver
   [code] Events database    [code] Change log         [code] Vector index
        |
        v
5. Product
   [code] API                [code] Timeline page      [LLM]  Ask with sources
   [LLM]  Weekly digest      [ML]   Slip predictor

6. Quality checks on every layer
   [code] Test set           [code] Accuracy scores    [code] Cost and speed
```


A page enters at ingestion, becomes structured events in extraction, is checked in verification, and is merged and stored in knowledge before the product layer shows it. The quality layer sits outside that flow and scores every other layer.

## Components

The design has 26 parts: 13 use a large language model, 2 use other machine learning, and 11 are plain code. Five are built, and the rest carry the roadmap step where they are added.

| Part              | Layer            | Type            | Job                                                                      | When    |
|-------------------|------------------|-----------------|--------------------------------------------------------------------------|---------|
| Source finder     | 1\. Ingestion    | LLM agent       | Finds official pages not yet tracked                                     | Step 12 |
| Fetcher           | 1\. Ingestion    | Plain code      | Downloads each source page once a day                                    | Built   |
| Change detector   | 1\. Ingestion    | Plain code      | Skips pages that have not changed, which cuts API cost                   | Step 3  |
| Page classifier   | 1\. Ingestion    | Small LLM       | Screens out pages with no dated plans before the large model reads them  | Step 4  |
| Document reader   | 1\. Ingestion    | LLM with vision | Reads PDFs and slide decks                                               | Step 11 |
| Injection guard   | 1\. Ingestion    | LLM             | Blocks hidden text on a page that tells the model to record a fake event | Step 5  |
| LLM extractor     | 2\. Extraction   | LLM             | Returns each event with its date, source quote, and link                 | Built   |
| Date normalizer   | 2\. Extraction   | LLM             | Turns vague dates such as a quarter or "late 2027" into a date range     | Step 4  |
| Commitment scorer | 2\. Extraction   | LLM             | Separates "we will ship" from "we hope to"                               | Step 6  |
| Rule checker      | 3\. Verification | Plain code      | Rejects any event whose quote or year is not on the page                 | Built   |
| Judge model       | 3\. Verification | LLM             | Reviews items the rule checker cannot settle                             | Step 8  |
| Corroborator      | 3\. Verification | LLM agent       | Looks for a second independent source                                    | Step 11 |
| Embeddings        | 4\. Knowledge    | Other ML        | Merges the same event found on several sources                           | Step 7  |
| Entity linker     | 4\. Knowledge    | LLM             | Links each event to its company and product                              | Step 9  |
| Conflict resolver | 4\. Knowledge    | LLM             | Decides which date stands when sources disagree                          | Step 9  |
| Events database   | 4\. Knowledge    | Plain code      | Stores events with their sources                                         | Built   |
| Change log        | 4\. Knowledge    | Plain code      | Records every date move                                                  | Built   |
| Vector index      | 4\. Knowledge    | Plain code      | Powers search over events                                                | Step 7  |
| API               | 5\. Product      | Plain code      | Serves the data to the page                                              | Step 2  |
| Timeline page     | 5\. Product      | Plain code      | Pick a year and see what is scheduled, with links                        | Step 2  |
| Ask with sources  | 5\. Product      | LLM             | Answers questions from the database and cites each claim                 | Step 10 |
| Weekly digest     | 5\. Product      | LLM             | Summarizes the week's date changes                                       | Step 10 |
| Slip predictor    | 5\. Product      | Other ML        | Estimates the odds a date moves, from each company's history             | Step 13 |
| Test set          | 6\. Quality      | Plain code      | 100 hand-labeled events to score against                                 | Step 1  |
| Accuracy scores   | 6\. Quality      | Plain code      | Measures extraction accuracy after every change                          | Step 1  |
| Cost and speed    | 6\. Quality      | Plain code      | Tracks spend and run time per run                                        | Step 1  |

## Build order

Version 1 ships in two weeks with the five built parts running on real pages. Everything after that is added in 13 steps, each measured against the test set.

**Version 1, weeks one and two**

1.  Confirm one topic.

2.  Collect official source pages, starting with five and growing to 20 or 30.

3.  Run the script on them with a real API key.

4.  Check every stored item by hand against its source.

5.  Build a simple page: pick a year, see the list, with a link on every item.

6.  Re-run daily and let the change log record date moves.

7.  Publish it and write the post.

**Roadmap after version 1**

1.  Test set, accuracy scores, and cost and speed tracking.

2.  Timeline page and API.

3.  Change detector.

4.  Page classifier and date normalizer.

5.  Injection guard.

6.  Commitment scorer.

7.  Embeddings and vector index, once the same event shows up on several sources.

8.  Judge model.

9.  Entity linker and conflict resolver.

10. Ask with sources and weekly digest.

11. Document reader and corroborator.

12. Source finder, last, because pages an agent finds need every check above.

13. Slip predictor, once months of date changes are logged.

## Alternatives considered

Six alternatives were rejected, most because their output could not be verified or measured.

| Alternative                                       | Why it was rejected                                                                                                                   |
|---------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------|
| Ask an LLM directly what will happen in each year | It writes a confident list that mixes announced plans with guesses, and nothing can be checked                                        |
| Have many AI models vote on predictions           | Models learn from similar data, so agreement between them does not make a guess true                                                  |
| A hand-written timeline                           | It already exists, and it does not update itself when plans slip                                                                      |
| Space missions as the first topic                 | Automatic launch trackers such as Next Spaceflight and RocketLaunch.Live already cover it (named from memory, not checked)            |
| Build all 26 parts at once                        | It would take one person months, and no part would have an accuracy number                                                            |
| A Pinterest-style social app instead              | It is empty until thousands of people post, it competes with Pinterest itself, and hosting and moderating images costs money and time |

## Consequences

This is a sound roadmap and a fairly standard design for AI extraction. It becomes a good architecture only once layers 1 to 3 run on real pages and are measured.

**Strengths**

- Verification is built in. Nothing is stored until it is checked against the source text.

- It has a quality layer. A test set and accuracy scores are what experienced AI engineers look for first.

- The change log is useful raw material. Nobody else has that history, and the slip predictor depends on it.

**Weaknesses**

- It is too much for one person to build at once, and a reviewer would ask why a solo project needs 26 parts.

- Several parts only earn their place at scale. Ten sources do not need the entity linker, the conflict resolver, or the source finder.

- The unglamorous parts are missing: retry handling, failure alerts, a human review queue, and respect for each site's scraping rules.

- Thirteen LLM parts could get expensive, since each adds a model call per page unless calls are batched or routed.

**What to expect**

- The design is not novel, and the diagram alone will not convince an engineer at a large company.

- A working slice with numbers will, for example "94% of extracted dates match the source".

- A hit or a sale is unlikely. The dependable return is the portfolio project, the blog post, and a concrete answer in interviews.

## Current state

Version 1 is one file, timeline_pipeline.py, and its offline test passes. The live page fetch and the real API call have not been run yet.

**What the script does on each run**

1.  Fetches each page listed in SOURCES and strips it to text.

2.  Sends the text to the model with a forced record_events tool call, along with the events already known for that page.

3.  Checks every returned event against the page text and logs each rejection with its reason.

4.  Stores new events in SQLite and writes a change-log row whenever a known event's date moves.

**What the offline test showed**

- Two real events from a sample page were stored.

- An invented "flying cars in 2030" event was rejected because its quote was not on the page.

- A date that slipped from 2027 to 2028 between two runs was logged as a change.

**How to run it**

pip install anthropic requests beautifulsoup4  
python timeline_pipeline.py --demo \# offline test, no key or network  
export ANTHROPIC_API_KEY=... \# set in the shell, never in the file  
python timeline_pipeline.py \# real run over SOURCES  
python timeline_pipeline.py --show \# print stored events, changes, rejections

The model defaults to claude-haiku-5-5 and can be changed with the TIMELINE_MODEL environment variable.

## Open questions

All seven now have a working answer. Four were looked up on 14 Nov 2026, and three are assumptions made to keep the build moving, so overrule any of them.

| \#  | Question           | Answer                                                                                                                                                                                                                                                                                                                                                                                                            | Basis                                                                                                                                      |
|-----|--------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------|
| 1   | First topic        | Announced tech milestones, starting with chips and AI regulation, because those pages state dates plainly                                                                                                                                                                                                                                                                                                         | Assumed                                                                                                                                    |
| 2   | First five sources | [EU AI Act implementation timeline](https://ai-act-service-desk.ec.europa.eu/en/ai-act/timeline/timeline-implementation-eu-ai-act), [NVIDIA newsroom](https://nvidianews.nvidia.com), [Intel newsroom](https://newsroom.intel.com), [Microsoft 365 roadmap](https://www.microsoft.com/en-us/microsoft-365/roadmap), and one EV maker's official newsroom                                                          | EU page opened and confirmed to list dated future items; the other four assumed                                                            |
| 3   | Scraping rules     | The robots.txt files could not be opened from this session. Working rule: one request per page per day, the bot named in its user agent, the script reads robots.txt before each fetch and skips disallowed pages, and only a short quote and a link are stored                                                                                                                                                   | Not checked; rule assumed                                                                                                                  |
| 4   | API cost           | Claude Haiku 5.5 costs \$0.10 per million input tokens and \$0.50 per million output tokens for prompts up to 100,000 tokens. At 30 pages a day that is about 5 cents a day, roughly \$1.35 a month. The Batch API halves it                                                                                                                                                                                      | [Pricing page](https://platform.claude.com/docs/en/about-claude/pricing) checked; estimate assumes 10,000 tokens in and 1,000 out per page |
| 5   | Name               | Slated is in use twice: slated.com is a [film investment marketplace](https://the-web-radar.com/companies/slated.com) and slated.ai is an [AI scheduling tool](https://www.producthunt.com/posts/slated-ai). Keep Slated as the working title while building, and launch publicly as Horizon Log after a trademark, domain, and app store check                                                                   | Two sites checked; trademarks and app stores not searched                                                                                  |
| 6   | Hosting            | GitHub Actions runs the daily job and commits the data as a JSON file, and GitHub Pages serves the page. Version 1 has no server, so the API is that JSON file                                                                                                                                                                                                                                                    | Assumed                                                                                                                                    |
| 7   | Prior work         | The closest found cover AI models only. [AI Release Tracker](https://aireleasetracker.com/) shows expected next releases as estimates from past release gaps, not sourced announcements. [AI Understanding's tracker](https://aiunderstanding.org/research/ai-release-tracker) keeps source links but no planned dates and no verification. Nothing found tracks sourced dates across companies with a change log | One search round, not exhaustive                                                                                                           |

**Still to do**

- [ ] Open robots.txt and the terms of use for each of the five sources.

- [ ] Name the EV maker newsroom for the fifth source.

- [ ] Search trademarks, domains, and the app stores for Horizon Log before launch.

- [ ] Overrule any assumed answer above.

## References

These pages came up in web searches during the design conversation and were read as search results, not opened in full.

- [FutureTimeline.net predictions archive](https://futuretimeline.net/archive/latest-predictions/22.htm)

- [FutureTimeline.net latest updates](https://mail.futuretimeline.net/latest.htm)

- [Quantumrun technology predictions by year](https://www.quantumrun.com/future-timeline/2025/future-timeline-subpost-technology)

- [Metaculus overview, Longterm Wiki](https://www.longtermwiki.com/wiki/metaculus)

- [Tool use with Claude, Claude API docs](https://platform.claude.com/docs/en/build-with-claude/tool-use/overview)

- [Define tools, Claude API docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools?m=1)
