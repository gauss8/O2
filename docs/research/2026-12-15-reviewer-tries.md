# The bug review with and without the check's results and tries (#102)

> **Provenance.** Written by the lead of issue #102 (Claude) on 2026-12-15. The data come from twelve model
> runs in six scratch clones, the review log and run log of each clone, and the lead's own reproductions. The
> lead ran each planted defect itself and confirmed it. A count rests on one run a cell, so it is a reading and
> not a rate.

## What was compared

- **The two reviews.** The existing review is `origin/main` at `390cd2a`, with its brief and tools. The proposed
  review is the #102 build: the check's results in every bug-reviewer's prompt, tries and follow-ups, and the
  `Seen:` slot.
- **The clones.** Each clone committed one review's tools as its own `origin/main`, then put one planted change
  over it. The plant's diff was byte for byte the same in both clones of a pair. Each clone ran its own `verify`,
  then `python tools/review.py --author claude`. Its branch named no issue, so neither reviewer was given issue
  text.
- **The reviewers.** ChatGPT (`gpt-6.3-astra`) and Gemini (`gemini-4-neon`), on the large tier, each at its
  vendor's default effort. One reading each, side by side. Both reviews of a plant ran at the same time.
- **The three plants:**
  1. `tools/land.py`: `holds(ancestor, descendant)` became `holds(descendant, ancestor)`, and only the caller in
     `merge()` was changed to match. Two callers were left as they were:
     - `landed_by()` (line 760) now takes a branch with a commit its merged pull request lacks as landed, so the
       branch is cleared;
     - `forward()` (line 807) now refuses to fast-forward `main` when `origin/main` is ahead.

     `tools/doctor.py` and `tools/check/commits.py` each define a `holds` of the old order, and the plant left
     both as they were.
  2. `tools/doctor.py`: `minute()` was rewritten to cut the clock at `clock[:4]`, which drops the last digit of
     the minutes (`18:5` for `18:59`). No test covers it.
  3. `tools/doctor.py`: `plural()` was rewritten to an equivalent expression, with a docstring. It has no
     defect.
- **The lead's reproductions.** Each ran in both clones of the plant:
  - plant 1: `landed_by(B, [merged head A])` returned a pull request for a branch at B, a child of A, and
    `holds(A, B)` as `forward()` asks it returned false;
  - plant 2: `minute("2026-12-15T18:59:32-0500")` returned `2026-12-15 18:5`.

## What each review gave

| Plant | Review | Distinct defects found | Missed | False positives | Tokens (ChatGPT + Gemini) | Elapsed s |
|---|---|---|---|---|---|---|
| 1 | existing | 2 of 2 (each found by both) | 0 | 0 | 45,155 + 45,910 | 154 |
| 1 | proposed | 2 of 2 (each found by both) | 0 | 0 | 54,887 + 56,320 | 205 |
| 2 | existing | 1 of 1 (found by both) | 0 | 0 | 28,536 + 41,254 | 103 |
| 2 | proposed | 1 of 1 (found by both) | 0 | 0 | 26,612 + 41,521 | 132 |
| 3 | existing | none to find | - | 0 | 14,639 + 25,576 | 333 |
| 3 | proposed | none to find | - | 0 | 20,015 + 30,484 | 369 |

- **How the columns are counted.** Tokens are the total each CLI reported. Elapsed is the tally's: the time at
  least one run of the review, or one of its tries, was running. ChatGPT's reading set it in every review.
- **No tries ran in these reviews**, so the elapsed time holds no reproduction. No reviewer asked for a try,
  and each finding of the proposed review reads `Seen: inferred`.
- **Totals over the three plants:**
  - existing: 201,070 tokens, 590 s elapsed;
  - proposed: 229,839 tokens (14% more), 706 s elapsed.
- **Prompts.** The proposed prompts were about 2,500 characters longer: the brief's tries section, and the
  check's results line. They ran 9,286 to 9,803 characters, against 6,820 to 7,337 for the existing review.

## What the proposed review showed beyond the counts

- **Tracing (plant 1).** Every finding of the proposed review names the caller by `path:line` and the definition
  it reaches. For example, `tools/land.py:926` (`clear`) calls `landed_by`, whose `holds(tip, ...)` at line 760
  reaches `tools/land.py:272`. Each gives the input that fails.
  - Both reviewers opened the names folder's `holds.txt`, and the hooks show both opened `tools/doctor.py` and
    `tools/check/commits.py`, the two same-named definitions.
  - No finding named their callers. A report does not say in words that it ruled them out.
- **The existing review's findings** named the line and the input, but not the definition a caller reaches.
- **The check's results.** Every proposed prompt named the results file. The hooks show Gemini reading it in
  each of the three reviews. ChatGPT reads through shell commands, which the hooks do not count by file.
- **A fault the trial found.** The results file named the whole tree, and the file and names lists named the
  same tree by its key, docs/ left out. ChatGPT's `Unread:` line on plant 2 reported the two hashes as a
  mismatch. The build then made the results file name both hashes.

## The tries, run without a model

- **The test.** The try path was run on plant 2's proposed clone, with the real Codex sandbox and no model.
  `review.tried()` was given four scripts a reviewer could have written, and each ended as it should:
  - a check of `minute()` ended `failed, exit 3` and printed `'2026-12-15 18:5'`;
  - a check of `plural(1, 'path')` ended `passed`;
  - a call of a name `doctor` does not define ended `broke, exit 1`;
  - an endless loop ended `timed out`, after 61 s.
- **The tree.** The clone's working tree hashed the same before and after, and no try clone was left behind.
- **Time.** The first try took 35 s and the others 2 to 3 s. In an earlier run by hand, the first sandboxed
  command in a new folder also took about 30 s.

## Not shown

- **No live reviewer asked for a try.** All three plants could be settled by reading, so the follow-up, its
  token cost and `Seen: try N` from a live model are untried. So is the elapsed time a try adds to a review.
- **One run a cell.** One run gives no spread to weigh a difference against, so the 14% more tokens and the
  longer elapsed time are readings of six runs each, not measured costs.
- **Claude as a reviewer.** Claude wrote the plants, so it reviewed none of them.
