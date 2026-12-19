# The reads index: what one run's read audit costs by a scan and through an index

What `python tools/dispatch.py --reads ID` costs when it scans every log and when it finds the run through the
reads index, at the logs' volume on 2026-12-19 and at ten times that. Measured for issue #270.

> **Provenance.** Measured by the lead of issue #270, Claude in Claude Code, on 2026-12-19, on the dev's PC
> (Windows 11, Python 3.14.4, SQLite 3.50.4), while other sessions worked on the same machine. Sources: copies
> of this repository's run log and session log as they stood that day, in two scratch clones outside the
> repository, and the tools as issue #270 built them. The times, and the comparisons of the
> complete command, were taken before the build's last review fix, which changed one query of the lookup; the
> comparison of every run id was made after it. Checked: every time
> below is one complete command, from the start of its process to its exit, and every comparison of two reports
> is byte for byte. Not checked: a quiet machine, a second machine, or logs that grew to ten times by use and
> not by copying.

## What was measured

- The scan: `python tools/dispatch.py --reads ID --scan`, which reads every file of both logs.
- The index: `python tools/dispatch.py --reads ID`, which brings the reads index up to the logs and opens the
  one run's records.
- The run looked up: one whose worker left 31 session records, the median for a run in these logs.
- Current volume: 3 files, 35.0 MB. Ten times: the same logs ten times over, as ten months' files, every
  `dispatch_id` rewritten in each copy so that no two months share one: 21 files, 349.5 MB.
- Each command ran in a scratch clone whose own git directory held the logs, so the spool sweep and every
  other step of the command ran as it does in use, and no real log was touched.
- "After an append": before each run, one new run record and its 31 session records were added to the newest
  files, and the new run was looked up, so the index had lines to read before it could answer.
- Peak memory is the peak working set of the Python process, not of the `git` processes it starts.

## The times

Milliseconds, complete command. `n` is how many times the command ran.

| Volume | Command | n | Median | p95 | Peak memory |
|---|---|---|---|---|---|
| Current | scan | 31 | 834 | 997 | 197 MB |
| Current | scan, after an append | 31 | 835 | 1,127 | 201 MB |
| Current | index, nothing new | 31 | 279 | 339 | 37 MB |
| Current | index, after an append | 31 | 305 | 348 | 37 MB |
| Current | index, after an append, by the id's first 8 characters | 31 | 299 | 336 | 37 MB |
| Current | cold build, `--index` | 7 | 837 | 925 | 93 MB |
| Current | cold build, by the first `--reads ID` | 7 | 926 | 975 | 93 MB |
| Current | `--index`, nothing new | 31 | 220 | 254 | 37 MB |
| Ten times | scan | 15 | 7,755 | 16,711 | 1,205 MB |
| Ten times | scan, after an append | 15 | 6,476 | 6,998 | 1,206 MB |
| Ten times | index, nothing new | 15 | 284 | 327 | 37 MB |
| Ten times | index, after an append | 15 | 327 | 362 | 37 MB |
| Ten times | index, after an append, by the id's first 8 characters | 15 | 304 | 346 | 37 MB |
| Ten times | cold build, `--index` | 5 | 6,524 | 7,276 | 101 MB |
| Ten times | cold build, by the first `--reads ID` | 5 | 6,358 | 7,692 | 101 MB |
| Ten times | `--index`, nothing new | 15 | 267 | 306 | 37 MB |

Disk: the index was 1.42 MB at the current volume and 13.54 MB at ten times, about 4% of the logs it indexes.

The scan's time and memory grew with the logs: ten times the volume cost about eight times the time and six
times the memory. The index's did not: a lookup after an append took 305 ms at the current volume and 327 ms at
ten times. A cold build costs about what one scan costs, once.

## The same report

- For the complete command at each volume, the scan's and the index's standard output, standard error and exit
  status were the same bytes for an exact id, the id's first 8 characters, an id no run has, a prefix several
  runs share, and the first and third of those with `--expect`.
- In one process over the current-volume copy, the two were the same for 852 lookups: each of the
  662 run ids in full, every fifth by its first 8 characters, every twenty-fifth by its first 2 and its
  first 1, and three prefixes no run or many runs have. The index answered every one; none fell back to a scan.

## The bar, and where the numbers fell

Issue #270 keeps the index opt-in "unless repeated lookups including refresh show a clear gain with identical
results". The lead fixed what that means before the index was timed: at the current volume, for the complete
command after an append, the index's median at most half the scan's median and its p95 under the scan's median,
and the two reports identical for every run id.

- Median: 305 ms against 835 ms, 37% of the scan's.
- p95: 348 ms against a scan median of 835 ms. The slowest of the 31 indexed runs, 361 ms, was faster than the
  fastest of the 31 scans, 762 ms.
- Identical: as above.

The numbers are over the bar, so `--reads ID` reads through the index, and `--scan` asks for the scan.

## What this does not show

- The machine was shared with other sessions' builds and reviews, so each time carries their noise; the two
  commands ran in turn under the same load.
- About 190 ms of every command is Python starting and the tool's imports, timed once with `--path`: the index
  cannot go under it.
- The tenfold logs are copies, so their records have today's sizes, and the run looked up is in the newest
  file.
- One run was looked up for the times. A run with many more records reads more places.
- Not timed: a lookup while another process holds the index, and a CLI whose sandbox refuses the git
  directory; both answer from a copy of the index in memory.
