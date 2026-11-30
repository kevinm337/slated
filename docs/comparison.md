# How Slated compares with what exists

Checked on 2026-11-30. Two FutureTimeline pages were read in full. Quantumrun and Metaculus refused automated
reading (HTTP 403), so their columns come from search results only.

| | Slated | FutureTimeline.net | Quantumrun | Metaculus |
|---|---|---|---|---|
| What it lists | Officially announced dates | Announced dates and predictions | Forecasts | Questions people forecast |
| Items for 2027 | 2 | about 10 on its 2027 page | 38 on its 2027 page | not checked |
| Source for each item | Quote and link to the official page | Footnotes on every item read, mostly news or Wikipedia | Footnote numbers; targets not seen | Not checked |
| Quote checked against the source by code | Yes | Not seen | Not seen | Not applicable |
| Says when a date moves | Yes; none has moved yet | **Yes**, notes such as "moved from 2027 to 2037" | Not seen | Not applicable |
| Updates automatically | Daily run by schedule, first scheduled run not yet seen | Not seen; looks hand-written | Not seen | Not applicable |
| Confidence shown | Committed or hoped, from the wording | Not seen | A likelihood on some entries | Forecast probabilities |
| Data file | JSON | Not seen | Not seen | Not checked |

## Is Slated clearly better?

**Not yet.** FutureTimeline covers far more and already records date moves. That
contradicts [ADR-001](../Document/ADR-001-Slated-architecture.md), which says nobody else has that history.

What Slated does that was not seen elsewhere: it stores the exact official wording for every item, checks
that wording by code before storing, and publishes the result as data. That is a narrow advantage. To be
clearly better it needs many more sources and a record of real moves.

## Sources

- [FutureTimeline, latest predictions](https://www.futuretimeline.net/latest-predictions.htm) and [2027](https://www.futuretimeline.net/21stcentury/2027.htm) (read)
- [Quantumrun 2027](https://quantumrun.com/future-timeline/2027) and its [technology page](https://quantumrun.com/future-timeline/2027/future-timeline-subpost-technology) (search results)
- [Metaculus FAQ](https://www.metaculus.com/faq) (search results)
