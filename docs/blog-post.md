# My tests all passed, and my main feature was broken

I built Slated, a timeline of what is officially scheduled. You pick a year and see upcoming
events, each quoted from and linked to the page that announced it. When a date moves, the move is
logged.

The hard part is trust. Ask a language model what will happen in 2028 and it mixes announced plans
with guesses. So in Slated the model only proposes. Plain code checks that the quote is really on
the page, that the year and month match the quote, and that the date has not passed. A second model
call judges whether the quote supports the event. Anything the two cannot settle waits for a person.

## What the scripted tests missed

I had 108 passing tests, all using scripted model answers. I broke 20 safety checks one at a time to
see whether the tests would notice. They caught all 20.

Then I ran the real model. The first page went perfectly: four events on the EU AI Act timeline,
four stored, matching the labels I had approved. It cost $0.0016 and took 17.7 seconds.

A harder test page went badly. When I moved a chip's ship date from 2027 to 2028, the judge rejected
the new date because it disagreed with the stored one. Logging date moves is the point of the
project, and it failed every time.

I reworded the judge's instructions, and the same page went from 0 of 6 date moves logged to 6 of 6. I
thought it was fixed.

## It was not fixed

Then I wrote small scored cases for every layer. The judge still failed about half the time when two
similar events were in one request. It was comparing one event's date with another's. I measured it on
the four cases I had been using, and on six new ones I had not tuned on, eight times each:

| Judge | Cases I tuned on | New cases |
|---|---|---|
| Reworded instructions | 25 of 32 | 39 of 48 |
| Two questions, two calls | 28 of 32 | 47 of 48 |
| Two questions, one event per call | 32 of 32 | 48 of 48 |

Better wording did not solve it. Giving the model less to confuse did. The question "does the quote
support this date?" no longer sees any other date.

I also changed the code around it. A rejected update to a known event now goes to a person instead of
being dropped.

Another fix caused its own problem. Telling the extractor to include softer plans made it split one EU
entry into two. One more sentence mostly cured that: on nine later runs, the extractor alone scored 4
of 4 on eight, and 4 of 5 on one. After the rule checker it was 4 of 4 on all nine.

## What these numbers do not show

Four labels on one page is a small test, and the other cases are ones I made up. The "new" cases were new
when I wrote them, but I ran them again after each change to the judge, so they are not untouched any
more. The target is 100 labels. Only one source is on, because several company sites restrict automated
reading in their terms. The slip predictor says nothing until it has enough history to beat a plain
average.

## What I would tell someone starting

Scripted tests show that the parts are connected. They do not show that the model does its part. Run
the real model early, on a case you expect to be hard, several times, and write the numbers down. Then
doubt the first fix.
