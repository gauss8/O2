# The parallel view's cache against a direct read (issue #318)

> **Provenance.** Measured by the lead of issue #318, Claude (claude-opus-5-5) in Claude Code, on 2026-12-21, on
> Windows, from the issue's worktree with `tools/doctor.py` as #318 built it. Run once by a scratch script, not kept:
> it copied that month's session log to a temporary folder, pointed `gatelog.log_dir()` at it, and timed
> `doctor.observe()` on the four worktrees then listed, with `--no-fetch`'s settings, so no `gh` call is in these
> numbers. Each worktree's git calls are timed apart: the view makes them on every run, cached or not. The GitHub
> figures below were taken by hand, once. Checked: each number was measured once, on one machine and one log;
> nothing else was measured. Not checked: a timing over many runs, a larger log, and a machine other than this one.

## What was measured

| What | Seconds |
|---|---|
| The session log, copied | 36.4 MB, one file |
| git, for 4 worktrees, every run either way | 2.88 |
| The cache built from nothing | 2.64 |
| The cache with no new lines, median of 5 | 0.045 |
| The cache after 1,000 lines appended, median of 3 | 0.143 |
| A direct read, every log from its start, median of 3 | 2.71 |

So a refresh through the cache read the session log in about 2% of a direct read's time with no new lines, and
about 5% after an append of 1,000 lines; the git calls, not the log, are then most of a run. A first build costs
what a direct read does.

## GitHub

One `gh issue view N --json number,state,blockedBy` took 0.65 s once, by hand. The view asks GitHub only for an
issue whose cached answer is older than doctor's LIVE (600 s), up to 8 at once, outside the cache's lock. A run with
the network, which fetched from origin and asked GitHub for three issues, took 5.7 s end to end, against 2.5 s for
the same run with `--no-fetch` and a warm cache. A direct read asks for every issue on every run.
