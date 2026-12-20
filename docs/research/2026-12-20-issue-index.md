# The issue index: what `--issue NN` costs by a scan and through the index, and `--checks`

> **Provenance.** Measured by the lead of issue #313, Claude in Claude Code, on 2026-12-20, on the dev's PC
> (Windows 11, Python 3.14, the stdlib's SQLite). Other sessions were working on the same machine at the same time:
> another lead was building issue #341 and a ChatGPT session was live, so the absolute times are noisy. The scan's
> median for one command was 1.4 s in a quiet moment and 1.8 to 4.3 s under that load. Sources: copies of this
> repository's run log, held-run stubs, session log, review log and gate log as they stood that day, in the git
> directory of a scratch clone outside the repository; and the tools as issue #313 built them, before the review's
> fixes. Those fixes changed where the stubs are read, how a lost place is caught, which key texts are pruned, and
> parts of `--checks`; none of them changed the query path that was timed. Checked: every time below is one complete
> command, from the start of its process to its exit, in that clone; every comparison of two reports is byte for
> byte, of stdout, stderr and the exit code. Not checked: a quiet machine or a second machine; logs ten times this
> size; peak memory.

## What was measured

- The scan: `python tools/dispatch.py --issue NN --scan`, which reads every file of the four logs.
- The index: `python tools/dispatch.py --issue NN`, which brings the index up to the four logs and reads only the
  records that can change the report: those the issue names, the records reached from them by a run's id, a
  review, a native subagent or a session's start, and every record in the issue's window.
- Two issues: #270, landed on 2026-12-19, and #327, landed on 2026-12-20 on a busy day.
- "After an append": before each run, one run record and 31 session records of another issue were added to the
  newest files, so the index had lines to read before it could answer.
- `--index`, nothing new: what bringing the index up to date costs when nothing was added. That is the fixed cost
  any command that reads the index pays.
- `--checks`: its scan of the gate log.

## The times

Milliseconds, complete command. `n` is how many times the command ran.

| Issue | Command | n | Median | p95 |
|---|---|---|---|---|
| #270 | scan | 31 | 4,340 | 4,726 |
| #270 | scan, after an append | 31 | 1,770 | 1,996 |
| #270 | index, nothing new | 31 | 719 | 814 |
| #270 | index, after an append | 31 | 775 | 843 |
| #270 | cold build, by the first `--issue` | 7 | 3,543 | 3,697 |
| #327 | scan | 31 | 1,935 | 3,087 |
| #327 | scan, after an append | 31 | 1,800 | 3,033 |
| #327 | index, nothing new | 31 | 770 | 860 |
| #327 | index, after an append | 31 | 740 | 779 |
| #327 | cold build, by the first `--issue` | 7 | 3,937 | 6,683 |
| — | `--index`, nothing new | 31 | 544 | 601 |
| — | cold build, `--index` | 7 | 3,660 | 10,403 |
| — | `--checks`, a scan | 31 | 584 | 733 |

The #270 scan's first 31 runs were taken while the machine was at its busiest. The scans after an append are
the fairer comparison.

In process, with the interpreter already started and the index already built, the two ways were timed for every
issue number from 1 to 343: 353.5 s by scan against 41.5 s through the index in all, about 1.0 s against 0.12 s
an issue.

Disk: the index file was 8.47 MB beside 50.3 MB of logs, about 17%. The issue index's rows hold every record of
the four logs, where the reads index (#270) held only the records with a run's id: that index alone was 1.4 MB.

## The bar, and the default

The bar was fixed before any timing, and it is #270's: the index is the default for `--issue` only if, at today's
volume, for the complete command after an append,
- its median is at most half the scan's median, and
- its p95 is under the scan's median,
- and the reports are identical.

Measured:
- #270: 775 ms against the scan's 1,770 ms (44%), p95 843 ms.
- #327: 740 ms against 1,800 ms (41%), p95 779 ms.
- Every issue number from 1 to 343 gave the same report both ways, and the index answered each.

So `--issue NN` reads through the index, and `--issue NN --scan` reads every log.

`--checks` reads every record of the gate log, so an index could only add its own cost. Bringing the index up to
date with nothing new (544 ms) costs nearly what the whole `--checks` scan costs (584 ms). `--checks` scans.

Read whole, the gate log took 0.06 s and the review log 0.03 s, against the session log's 0.56 s and the run log's
0.10 s, within a 1.45 s `--issue` (in process, 2026-12-20, before the build). The dev chose to index the gate log
and the review log anyway (2026-12-20).

## The same report

On copies of the logs, `--issue NN` and `--issue NN --scan` gave the same stdout, stderr and exit code for every NN
from 1 to 343, and the index answered every one: it never fell back to the scan. The tests in
`tools/tests/test_dispatch.py` (`IssueUsage`) hold each fixture's report to the scan's in the same way.
