# What a follow-up changes after every try failed

> **Provenance.** Counted on 2026-12-19 by the lead of issue #300, Claude, from this repository's review log and
> run log for December 2026 as they stood at 11:36 that day, when the review log was last written. A scratch
> script made the counts and is not kept; "How it was counted" says what it did. No model run was started. The
> counts were made once; the pairing of findings was spot-checked by hand for each finding counted as added after
> every try failed, and nothing else was checked against a second count.

What the review log says a bug-reviewer's follow-up changes in its reading's report when every try of that
reading ended `failed`: whether the run can be skipped (issue #300, under #161).

## The question

On 2026-12-19 waiting on review cost seven leads 89 minutes, and ChatGPT's bug-reviewer was the slower of the
two on every first reading. After its tries run, its follow-up reads their outcomes serially: 29.7 minutes over
issues #270, #283, #271 and #238 that night, and every ChatGPT try in them ended `failed`. If a follow-up after
tries that all failed changes nothing a lead acts on, `tools/review.py` could keep the first report and skip it.

## How it was counted

- A follow-up is a `reading` record of the review log that names a `follow` run. The log holds 47, from
  2026-12-15, when tries began (#102), to 2026-12-19.
- The first report is the output of the last run the reading's `runs` names with `status` `ok`; the follow-up's
  is the output of its `follow` run. Both are in the run log, and each was parsed by `tools/review.py`'s own
  `parsed()`. In all 47 the follow-up's findings number what the log kept for the reading.
- A finding of the first report is paired with one of the follow-up's in the same file, its line within 15 of
  the other's or its claim alike by half or more, the most alike first. A first finding left unpaired is
  dropped; a follow-up finding left unpaired is added. A paired finding is reworded when its claim or its
  failure differs at all, and its `Seen:` line changed when the start of that line differs.
- An added finding is joined to its `finding` record by review, reviewer, round, path and line; its outcome is
  its last `outcome` record, an outcome in a later review of the change included. It is shared when the lead
  joined it (`same`) to another vendor's finding.
- A report carries no severity, so none was measured.

## What it found

After every try failed: 36 follow-ups, 31 of ChatGPT's and 5 of Gemini's.

| | ChatGPT | Gemini |
|---|---|---|
| Follow-ups | 31 | 5 |
| Seconds, all of them | 7,056 (mean 228) | 205 (mean 41) |
| Findings in the first reports | 167 | 14 |
| Dropped | 0 | 1 |
| Added | 23, in 13 follow-ups | 0 |
| Added, then fixed | 18 | 0 |
| Added, then dismissed | 5 | 0 |
| Added and shared with another reviewer | 0 | 0 |
| Paired and reworded | 122 of 167 | 0 of 13 |
| Paired, `Seen:` changed | 61 of 167 | 7 of 13 |

- Of the 18 added and then fixed, the lead reproduced one before fixing it (#193); three are kept as observed
  from a try that failed (#193, #158, #271), the rest inferred.
- The 5 dismissed were dismissed as not reachable here: an import of the standard library shadowed by a file
  of the same name (#158), a stamp format no stamp was written in (#263), a cargo target folder no
  configuration puts there and two test runs at once on one target folder (#273), and a check's cached rule
  held against its source at the cost of loading the registry on every query (#271).
- Gemini's one drop (#246) withdrew the reading's only finding; the follow-up gave `Findings: none`.
- On the night of the question, issues #270, #283, #271 and #238 had 8 follow-ups taking 1,782 seconds. They
  added 7 findings: 6 fixed and 1 dismissed.
- With some try not `failed` (`passed` or `broke`): 11 follow-ups, 7 of ChatGPT's and 4 of Gemini's. ChatGPT's
  added 9 and dropped 1; Gemini's added none and dropped 1.

## What it means

A follow-up after tries that all failed does change what a lead acts on. ChatGPT's added a finding in 13 of 31
such follow-ups, and 18 of its 23 added findings were then fixed, none of them raised by the other reviewer of
the reading: about 6.5 minutes of follow-up per finding fixed. So `tools/review.py` keeps the follow-up, and
issue #300 changes nothing there. Gemini's 5 added nothing and cost 3.4 minutes in all.

## What was not measured

- Whether the added findings came from the tries' outcomes or only from a second run's time to think: the
  follow-up is the reviewer's first prompt again with its report and its tries, so the two cannot be told apart.
- Whether a second reading, or the other reviewer's next reading, would have raised the added findings without
  the follow-up.
- Whether a reworded finding or a changed `Seen:` line changed what the lead did with it.
- The pairing is by place and wording, not by the defect: a first finding replaced by a new claim near it counts
  as reworded, so the added count is a floor.
