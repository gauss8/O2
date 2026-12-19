# Second readings by size of change

What the review log says a second reading finds, by the size of the change it is a second reading of: the
numbers `SMALL` in `tools/review.py` was set from (issue #283).

> **Provenance.** Counted on 2026-12-19 by the lead of issue #283, Claude, from this repository's review log
> and run log for December 2026 as they stood at 01:50 that day, and from the trees those logs name, which
> git still held. A scratch script made the counts and is not kept; "How it was counted" says what it did. No
> model run was started. The counts were made once: the number of second readings, 133, agrees with
> `python tools/review.py --tally`, and nothing else was checked against a second count.

## The question

The dev ruled on 2026-12-19 that a small code change skips the reading of its fixes, and that the lead sets
the size from the review log: the size under which second readings found nothing new.

## How it was counted

- A second reading is a `reading` record of the review log with `round` 2 and `status` `ok`. The log holds
  133, in 84 of its 136 reviews, from 2026-12-09 to 2026-12-19.
- Each run's prompt in the run log names its diff file, whose name holds the first eight characters of the
  tree the diff starts from and of the tree read. All 136 reviews resolved to trees git still held. A tree
  here is the tree without `docs/`, as a review reads it.
- The size of a change is the lines `git diff --numstat --no-renames` adds and removes between two such
  trees, tests included. For a second reading it is the size of the whole change as that reading read it,
  fixes included: from where its review's first reading started to the tree the second reading read. That
  is the size the rule measures.
- A finding counts as raised by a second reading when its record has `round` 2, its review and its reviewer;
  as fixed or dismissed by its last `outcome` record.
- The cost of a second reading is the tokens and seconds of every run of the run log tagged with its review,
  `round` 2 and its reviewer, a failed attempt and a follow-up among them. Claude's 7 second readings carry no
  token count there, so the token columns are short by those.

## Every second reading in the log

| Lines in the change | Second readings | That raised a finding then fixed | Findings raised | Fixed | Dismissed | Tokens | Seconds |
|---|---|---|---|---|---|---|---|
| 0 to 31 | 1 | 0 | 1 | 0 | 1 | 39,458 | 55 |
| 32 to 49 | 2 | 1 | 2 | 2 | 0 | 48,155 | 176 |
| 50 to 99 | 8 | 3 | 7 | 5 | 2 | 381,404 | 655 |
| 100 to 149 | 11 | 7 | 24 | 18 | 6 | 625,661 | 1,276 |
| 150 to 199 | 13 | 10 | 34 | 23 | 11 | 861,788 | 1,814 |
| 200 to 299 | 21 | 20 | 70 | 55 | 15 | 1,605,557 | 3,705 |
| 300 to 499 | 24 | 21 | 104 | 99 | 5 | 2,411,952 | 5,195 |
| 500 to 999 | 33 | 31 | 196 | 161 | 35 | 4,262,245 | 9,420 |
| 1,000 and more | 20 | 17 | 128 | 115 | 13 | 2,242,165 | 5,514 |
| All | 133 | 110 | 566 | 478 | 88 | 12,478,385 | 27,810 |

The six smallest:

| Lines, fixes included | Lines at the first reading | Lines of fixes | Issue | Reviewer | Raised | Fixed | Dismissed | Tokens | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| 14 | 12 | 10 | #166 | Gemini | 1 | 0 | 1 | 39,458 | 55 |
| 32 | 23 | 15 | #171 | ChatGPT | 2 | 2 | 0 | 31,027 | 94 |
| 34 | 30 | 8 | #164 | ChatGPT | 0 | 0 | 0 | 17,128 | 82 |
| 50 | 39 | 17 | #134 | Gemini | 0 | 0 | 0 | 62,917 | 88 |
| 50 | 39 | 17 | #134 | ChatGPT | 2 | 1 | 1 | 35,143 | 97 |
| 72 | 56 | 20 | none named | ChatGPT | 3 | 3 | 0 | 38,451 | 86 |

## The second readings today's rules still make

Since #191 landed (2026-12-15 22:56) a reviewer reads fixes again only when they change more than 49 lines or
reach more than 30 lines from each line a fixed finding names, and Gemini's bug-reviewer never does (#192).
The 27 second readings since then, Gemini's bug-reviewer left out, are the kind a size rule could spare:

| Lines in the change | Second readings | That raised a finding then fixed | Findings raised | Fixed | Dismissed | Tokens | Seconds |
|---|---|---|---|---|---|---|---|
| 0 to 99 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 100 to 149 | 1 | 0 | 1 | 0 | 1 | 101,399 | 209 |
| 150 to 199 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 200 to 299 | 1 | 1 | 4 | 3 | 1 | 270,662 | 454 |
| 300 to 499 | 2 | 2 | 5 | 5 | 0 | 297,686 | 492 |
| 500 to 999 | 11 | 10 | 72 | 53 | 19 | 1,713,625 | 3,864 |
| 1,000 and more | 12 | 9 | 53 | 45 | 8 | 873,781 | 2,173 |
| All | 27 | 22 | 135 | 106 | 29 | 3,257,153 | 7,192 |

Of the 58 reviews opened since then, 12 read a change of under 150 lines, and one of the 12 had a second
reading.

## What it gives

- The smallest change in which a second reading raised a finding that was then fixed was 32 lines, fixes
  included (#171: 23 lines at the first reading, 15 lines of fixes, two findings, both fixed). So the log
  supports a size of 32 at most: a change of fewer than 32 lines.
- Under 32 lines the log holds one second reading, of a change of 14 lines, which raised one finding,
  dismissed. The size rests on that one reading and on no other evidence.
- Every row from 32 lines up holds a second reading that raised a finding then fixed, so no larger size is
  one "under which second readings found nothing new". In the changes of 32 to 99 lines, 4 of 10 second
  readings raised one; from 200 lines up, 89 of 98 did.
- At 32, the rule would have spared no second reading made since #191 landed: the smallest change read a
  second time since then was 141 lines. What it spares is a reading the 49-line and 30-line rule would still
  call for in a change that small: fixes that reach a file or a line no finding names.
- The two builds issue #283 names are not small: #157's review read a change of 604 lines and #273's one of
  1,217. Their cost was first readings and second readings of large changes, which this rule leaves as they
  were.

## The text rule, replayed

The same 136 changes, as their first readings read them, were put to the text test of `tools/review.py` as
#283 built it. 8 are text alone, and all 8 were prose by the rule before it (every path a `.md` file outside
`crates/` and `tools/`); 9 are small changes of code; 119 are code. No change in the log was a change of
comments and docstrings alone under `tools/` or `crates/`. In #157's change, 20 of 27 paths are text by the
test and 7 are code: two `.toml` files, a test and two tools whose strings changed inside statements, a tool
that gives its docstring to its parser as its usage, and a Rust file whose doc comment changed.

## Not shown

- What a single reading misses: only findings a second reading raised are counted, never a defect no reading
  found. Issue #57's set of planted defects is for that.
- The house-reviewer on a small change: its 6 second readings in the log were all of changes of 569 lines or
  more.
- Whether a finding marked fixed was a defect: the count takes the lead's `--fixed` as it stands.
