"""review: the landing gate. Both vendors that did not write a change read it, and the tree gets a stamp.

A change under crates/ is also read against the house rulebook, by the vendor that wrote it.

Usage, from the repo root:
    python tools/review.py                    take the review's next step for the tree as it stands
        --author VENDOR                       who wrote the change, when it is not the tool running this
        --issue NN                            the issue the change is for, when the branch does not name it
        --without VENDOR                      go on without a reviewer that cannot answer: on Tyler's word only
        --restart                             drop the review that is open and open another, in which each reviewer
                                              reads only what it has not, and never past its cap (step 4)
        --timeout SECONDS                     how long one reviewer may take
    python tools/review.py --fixed N [N ...]  record that findings were fixed
    python tools/review.py --dismiss N WHY    record that a finding is dismissed, with the lead's reason
    python tools/review.py --status           print the review, and how the stamp stands for this tree
    python tools/review.py --scratch          make a scratch clone of the tree a review reads, outside the repo
    python tools/review.py --same N M [...]   record that findings report one defect
    python tools/review.py --apart N M        record that two findings report two defects
    python tools/review.py --confirmed N HOW  record that the lead reproduced a finding, and how
        --review ID                           of the review ID in the review log, not the one held here
    python tools/review.py --tally [ID]       what each review and each reviewer gave, from the logs; ID: one review

Run it after verify --focused has passed and before Tyler is asked for the commit. It reads the working tree, so what is
reviewed is what would be committed. A reviewer reports and the lead acts: this script gives no verdict on
the change, only a stamp that says each finding was closed.

The next step is the first of these that applies:
    1. No review is open. One starts: the two vendors that are not the author's each run the `bug-reviewer`
       brief (harness/agents/) on its tier, read-only through tools/dispatch.py, side by side. When the
       change touches crates/, the author's vendor runs the `house-reviewer` brief beside them, on that
       brief's tier: it holds the change to .agents/skills/house-review/SKILL.md, and what that asks for is
       a context that never saw the author's view, not another vendor. No reviewer is shown another's
       report, and each vendor has one brief in a review. A reviewer that read the change in an earlier review
       of it does not read it whole again: step 4 says what it reads.
    2. A reviewer has not reported. It is run again. A run that failed is tried once more by itself; a
       vendor whose CLI is missing, that ran out of time, or whose report cannot be parsed has not reviewed.
       Run again after another reviewer's answer to the round was written (its reading saved, or its report
       refused), it does not read apart from that answer, which it may open: a `--` line says so, and its
       reading's record in the review log has `apart: false`, which the tally does not read. A reading's
       record made before `apart` was kept has none.
    3. A finding is neither fixed nor dismissed. Nothing runs: the findings print, numbered.
    4. The tree has changed since a reviewer read it. A reviewer with a finding marked fixed reads the diff
       since the tree it read once more, only when those fixes call for it (Tyler, 2026-12-14): when they
       change more than FIX_LINES lines, added and removed, or a line more than FIX_REACH lines from every
       line that a finding marked fixed names, whichever reviewer raised it, a file none names included; or
       when a finding of its own marked fixed has no change within FIX_REACH lines of it, a fix made elsewhere.
       Otherwise it does not read again, and the stamp names its fixes as not read back. Why: a fix of a few lines
       at the place a finding named is checked by that finding, the lead's reproduction of it and verify, and a
       second reading costs minutes; a fix that grows or reaches elsewhere is code no reviewer has read, and
       that is where second readings found things: 325 of the 758 findings in the review log by 2026-12-14
       were raised in one. FIX_LINES is 49 and FIX_REACH 30, the lead's pick by Tyler's rule (2026-12-15,
       #191): of the options measured on the reviews since #163, the one that skips the most second readings
       and leaves unread no fixed finding of one that read 50 lines of fixes or more. Replayed, those reviews
       held 18 calls outside ONCE and text: 49 and 30 skip 5 of them, 20 and 5 skipped 3, and a wider reach
       up to 100 or a line limit up to 67 skips no more. Left out of the count and of the files held to a named
       line, unless a finding marked fixed names the file (Tyler, 2026-12-15, #190): any change under
       tools/tests/, which verify
       runs, and a `.claude/skills/` copy left the same as its `.agents/skills/` source that the same fixes
       change, which the `skill-copy` check holds. Tests added beside a fix helped call for 11 of the 16
       second readings to 2026-12-15, and 2 of those readings' 79 findings were in tests. calls_for() holds
       the rule. One whose findings were all dismissed does not read again. There is no third reading. This
       holds for either brief, but a vendor of ONCE, Gemini, reads a change once as a `bug-reviewer` whatever
       its fixes call for (Tyler, 2026-12-15): its second readings raised little for their cost. It still
       reads every change first, and the stamp names its fixes as not read back. No reviewer reads in its
       place: one that reads its own fixes again is given the whole diff since it read, Gemini's fixes in it,
       and one with no fix of its own does not read again.
       The cap holds across every review of the change, a restart included (Tyler, 2026-12-18, #263): a change is
       read at most twice by each reviewer, a vendor and its brief, and no flag and no word reads it a third time.
       The change is its branch, which names its issue, so `--issue` never moves the count; a new review on a
       detached HEAD, which no branch names, is refused, as is one when the review log cannot be read. When a
       review opens, begin() gives each reviewer every reading it made of the change in earlier reviews, from the
       review log and from the review it replaces, so a record the log lost still counts (earlier()); and each
       fix of theirs it has not read since it was marked. Then, at the open, a reviewer new to the change reads it
       whole; one with a reading and under its cap (cap(): READINGS, and one for Gemini's bug-reviewer and for
       every reviewer of a text change) reads as its second reading only the diff since the tree it last read,
       told its fixes from the earlier review (since(); when the branch has moved on origin/main, the paths the
       change touches as that tree held them, put back on this one, so main's own move is not in it); and one at
       its cap reads nothing. Where a restart would give no reviewer a reading, a tree that changed again, by a
       fix or by a move of where the branch left origin/main, gets the stamp in place of a request for --restart,
       written for where the branch leaves origin/main now; and the stamp names, for each reviewer, what changed
       since its last reading as not read back (unread_change()). --without still only waives.
    5. The stamp is written, and the dismissals print for the lead's report to Tyler.

While reviewers read side by side, each report is previewed as it comes in: once its run has ended, its
report parses, and the tree outside docs/ is still the one they read, its findings print under a `-- preview:`
line while another reviewer still reads, so the lead can reproduce one before the last run ends. A preview
with a finding reaches the terminal as it comes, as does a run that ended with no report that counts and a tree
that moved; a preview with no finding is kept with the rest of the output, below. A preview goes to this
command's output and to no file while a reviewer reads; the lead's own CLI may keep that output in
its session's files, which a Codex worker is refused (tools/dispatch.py, `_unread()`). Every attempt of a
reading is held (dispatch.run's `held`): its record, answer and all, reaches the run log only once every run
of the reading has ended, so a reviewer still reading finds no other's answer there. It is provisional: nothing
is saved until every run has ended, so no preview can be closed, waive a reviewer or earn a stamp, and a
second command waits for the run as ever. Findings are numbered in the order their reports came in, and a
number a preview gives is the one its finding keeps. A run that failed, or whose report does not count, gives
no preview; once the tree has moved, no report of the run counts and every preview of it is void. The lead
reproduces a finding in the clone --scratch makes, which holds the tree verify passed: an edit to the
worktree itself moves the tree, and voids the run.

Which review a change gets is decided by what it changes, not only by where (Tyler, 2026-12-19, #283), and
the step that opens a review says which and why on a line that reaches the terminal before any reviewer runs
(kind()): `a text review`, `a short code review` or `a code review`. A later step prints the line with the rest.

A text change is text alone: every path outside docs/ is a `.md` file outside crates/ and tools/ (a skill, a
brief, an instruction file), or a Python or Rust file under crates/ or tools/ that differs only in comments and
docstrings, a Rust doc comment not among them. It is read by one reviewer, once (Tyler, 2026-12-14): the first
vendor of FAST that did not write it, and the `house-reviewer` beside it when the change touches crates/, whose
rulebook is for comments too. Its fixes are not read back, and the stamp lists them as such. A review that began
as a text one writes no stamp once the change holds more: --restart reads it with both reviewers. A change that
is text now, and of which an earlier review carries on a finding of the other vendor's bug-reviewer, keeps both
reviewers, so that the finding stays on the stamp (begin()).
A file under crates/ or tools/ is text only where a test shows it, and whatever the test cannot show is code
(code_why() names the first such path and why): a file added or removed, of another kind, of another mode, no
regular file, not UTF-8, or one that does not parse. A Python file is shown by its syntax tree, which holds no
comment: with each docstring taken out, the tree is the same on both sides (same_python()). The file is read as
bytes, so the line that says how it is encoded is in what the tree holds. A comment that steers a tool, `# noqa`,
`# type:` and their kin (STEERS), is no text: in a file that holds one, every token but plain comments and
docstrings is the same on both sides, so each such comment stays as it is, where it is, and in the file's first
two lines on the same line (steering()). Nor is a docstring the file's own code may read, but to print it: no
docstring is taken out of a file that names `__doc__`, `doctest` or their kin any other way, as one that gives
its docstring to a parser as its usage does (reads_doc()).
A Rust file is shown by a scan that takes out the plain comments and keeps each string and character literal
whole (scanned()): what is left is the same on both sides but for blank space, so `a+b` against `a + b` is code.
A doc comment is no plain comment: it is an attribute to the compiler, a macro is given what it says, and
rustdoc compiles and runs a code block in it as a test. The scan cannot show that a doc comment is neither, so
one added, taken out, reworded or made of a plain comment is code (same_rust()).

A short change, one that adds and removes fewer than SIZE lines outside docs/, is read once by each reviewer
it has, both other vendors' `bug-reviewer` and the `house-reviewer` where it touches crates/: its fixes are not
read back, whatever calls_for() would say, and the stamp lists them as such. The size is that of the tree as it
stands when the second reading would be decided, fixes included, and of the tree each reviewer last read
(spared()): a change whose fixes take it to SIZE lines, and one read at SIZE lines or more that its fixes cut
down, are held to step 4. A change with a binary file, a file whose mode changes or one that is no regular file is
never short (short()), and nor is one that holds a lint or pin file, added, removed or changed, as it stands or as
a reviewer last read it (Tyler, 2026-12-19, #289): those change only on the dev's word, so their fixes are held
to step 4 like any long change's. The lint and pin files are LINT_PIN_NAMES in any folder, LINT_PIN_PATHS and
any file under a LINT_PIN_FOLDERS folder, in any case (lint_pin()). Only the fixes are spared: the cap of step 4 is not
lowered, so a change made after the reading that answers no finding is still read, by --restart, as its second
reading. SIZE is 32, the lead's reading of the review log by Tyler's rule (2026-12-19, #283), which he kept
(#289): of the 133 second readings in the log to that day, the fewest lines of a change in which one raised a
finding that was then fixed were 32, fixes included, and the one second reading of a shorter change, 14 lines,
raised one finding, dismissed.
docs/research/2026-12-19-second-readings-by-size.md has the counts.

What a reviewer is given: the brief; the diff, as a file under local/review/, because a prompt is capped
(dispatch.MAX_PROMPT) and a worker reads nothing outside the repo; the files it changes; and the issue's
title and body when the account gh runs as wrote it. On a second reading, its own findings that were marked
fixed. Never the author's account of the change, so never a reason for a dismissal. The `house-reviewer`'s
diff holds what the change does under crates/ and nothing else: its rulebook is for the code there. A
`house-reviewer` that has not yet read is no longer asked once the change stops touching crates/, and a line says
so; one that has read stays, since its findings are still the lead's to close.

What a reviewer gives back beside its findings: what it left unread, and under `Fault:` what its environment
did to it, a tool call that was refused or failed, a command that printed nothing, a file its brief names
that is not there (tools/check/briefs.py holds that slot's one line). The fault is kept on the reading, in
the open review, the stamp and the review log, and printed beside `unread:`. One that says more than `none`
is printed again on a `--` line of its own, there, under --status and when the stamp is written: it is a
lead for the lead, to name in the build report, and it holds back no stamp. A report without the line still
counts, and its fault reads `not given`: a missing line is not worth another run of a large model. A report
that is refused has no reading to keep its fault on, whether it failed to parse, as one does that cannot
give the diff's last word because the diff would not open, or parsed and was refused for a rulebook left
unread or a tree that moved. Its `Fault:` lines are read all the same, from the whole answer: the fault is
printed under the refusal and written to the review log with it.

Each is told the reads its CLI has (dispatch.READS), since the three read with different calls. For the
`house-reviewer` that line is what names the lookup's `crate` verb, with which it holds a comment's claim about a
crate the change calls to that crate's source as Cargo.lock pins it (#238); it is given none of the lists below,
which issue #65 would give it.

A `bug-reviewer` is given three lines more, to reach a caller the diff does not show: the file list, every path of
the tree it reads; the names list, a row for each place a Python file uses a name the diff defines,
changes or removes, and for each Rust name whose definition or `use` the diff changes, what tools/names.py
prints of the Rust files for it; and the names folder, for a name the diff does not change. Both lists are
files beside the diff, written anew for each reading from the tree it reads, so both reviewers of one tree
are given the same two files and neither holds a word of a report. Each names its tree on its first line and
its count on its last. The names list's Python rows match by name alone, its Rust rows say which definition
each use reaches for sure or possibly, and its last lines name each file it could not read: names_list() has
which. The names folder is under local/names/, named by its tree and written once for it: a file `NAME.txt`
for each name a Python or a Rust file of the tree defines, holding what tools/names.py prints for NAME, each
definition with its signature and each place that may call it. The names list and the folder are made from
one reading of the tree's Python and Rust, which tools/names.py does and keeps.

It is given the check's results too (#102): verify's output for the full or focused pass of this tree,
docs/ in it, which verify.passed_output() gives only for that tree, written beside the diff as one file per tree
for both reviewers. A copy verify kept for another tree is stale: it is never given, the prompt's line reads `none
for this tree`, and a `--` line says so. So a reviewer knows what passed without running the check again.

Tries (#102). Before its report block a bug-reviewer may ask for a try: a line `Try N: what it shows` with a fenced
Python script right under it, which exits SHOWN when it shows the defect and 0 when the case passes. Once every
first run of the reading has ended, the tries run one at a time, MAX_TRIES a reading at most, each in a clone of its
own of the whole tree the reading reads, under Codex's sandbox, which may write that clone alone and reach no
network (dispatch.sandboxed()), for TRY_SECONDS at most; each clone is gone before the next is made, so no worker
and no other try can open one. A try ends `passed`, `failed` (exit SHOWN), `broke` (any other exit: the script
failed itself), `timed out` or `not run` (why: codex missing, a script over TRY_CHARS, a clone not made, a number
given twice, one try too many, a clone of an earlier try left undeleted), each printed and kept on the reading, and
logged as a `try` record only once every run of the reading has ended, since a try may read the review log. A tree
seen to have moved before or after the tries voids the run, though it be moved back. Then each reviewer any of whose
tries ran reads again, in a follow-up: its first prompt, then its own first report and each of its tries, its
script, how it ended and the end of what it printed, cut to fit the prompt's cap; nothing of another reviewer's
investigation is in it, nor in any file. The follow-up is held as every run is, is tried once, and is named on the
reading as `follow`, apart from its attempts, so neither the tally nor dispatch.py --issue counts it a retry. Its
report is the reading's; one that does not count leaves the first. A reviewer that asks for a try gets no preview,
since its report may yet change, and its findings are numbered after those that were previewed. A house-reviewer's
answer runs no try.

Observed or inferred (#102). A finding's `Seen:` line names the try that shows it, or says `inferred`. The finding
is kept, as its `evidence`, as `observed: try N failed` or `observed: try N timed out` only when the line opens with
try N and try N of its own reviewer's reading ended so, by the try's outcome and never the reviewer's word; anything
else, the line left out among them, is `inferred`, and a line that names a try which shows nothing is printed on a
`--` line. The finding prints with it, and its record in the review log carries it.

The diff runs from where the branch left origin/main to the working tree, with docs/ left out: a change
under docs/ is not reviewed. The stamp is keyed the same way, by the hash of the tree without docs/, so a
decisions entry written after the review leaves the stamp standing and any other edit makes it stale.
It also names the base its review measured from, keyed the same way (Tyler, 2026-12-09): one tree can be
reached from two bases, and the diff from the second is not the one that was read. So a stamp is stale for
the same tree measured from another base, as it is when a branch that took in main kept its own side of
every file, and with no base to measure from no stamp stands.
A stamp carries across a moved base all the same (Tyler, 2026-12-15, issue #193), to another tree from another
base, as a clean rebase onto a newer origin/main makes, when four things hold: no path origin/main changed since
the stamp's base is one the change changes; the change from the new base is the one that was read, each path with
the same modes and contents on both sides, so its patch is byte for byte the same; the two changes meet at no
Python name according to tools/names.py, and the new tree passed focused checks. unmoved() holds
the rule, and stale_why() names the first that fails. A file of the change edited, a conflict resolved in it, or a
change of main's that reaches it leaves the stamp stale. The stamp is not rewritten when it carries: a later move
of origin/main is measured from its own base again.
A push is refused without it: the pre-push hook runs the `review-stamp` check (tools/check/reviewed.py),
which reads the stamp through standing() here.

A --fixed on a branch that has moved on origin/main is judged by fixed_since(), path by path: each path is held
to what the move makes of the tree its reviewer read, its mode and its object each carried on alone, and by git's
three-way merge for a file both changed. So a rebase alone fixes nothing, nor does a part of the change that
origin/main also lands, nor a conflict resolved to the side the reviewer read. A rename on origin/main of a file
the change edits is not followed, so a --fixed there is taken on the lead's word.

What is refused, each with a line that says why:
    a tree with neither a focused nor a full pass: no reviewer runs, no stamp is written and no scratch clone
        is made of one, as no review reads it
    an author that is not named: the tool is read from the environment as tools/gatelog.py reads it, and a
        run from a person's own terminal carries no name, so it gives --author
    a report that is not one fenced block at the answer's end, that has no `Unread:` line, that gives
        neither a finding nor `Findings: none`, or whose finding lacks `path:line`, its claim or how it
        fails: it does not count as a review
    a report without the word the diff file ends on: nothing shows that its reviewer read the diff
    a `house-reviewer`'s report whose `Unread:` line says the rulebook went unread, or was read short of its
        end, clause by clause (rulebook_unread()): it read against no rules
    a dismissal whose reason is under three words
    a finding marked fixed while the tree is as its reviewer last read it, which for the `house-reviewer`
        is the part under crates/, the only part it is given again; or, once the branch has moved on
        origin/main, while the tree is what that move makes of the one its reviewer read; or
        marked again once its reviewer has read the fix; and a stamp while a fix not yet read back was
        marked on another tree
    a tree that changed since it was last read when no fix is waiting to be read back, or while one
        reviewer has still to read it: every reviewer reads the one change, so --restart reads it; but once no
        reviewer would read again, the stamp names it as not read back instead (step 4)
    a report on a tree that changed while its reviewer read: what it read is not one tree
    a stamp when where the branch left origin/main moved while the change was read, as a fetch can move it,
        unless no reviewer would read again (step 4)
    a review opened on another branch, or from another place on origin/main; but its own branch moved onto a
        newer origin/main still answers its findings, with --fixed and --dismiss, and --restart then reads the
        change from there (#239); with every finding answered and no reviewer that would read again, the step
        goes on to the stamp
    a new review on a detached HEAD, or when the review log cannot be read: how often each reviewer read the
        change cannot be counted
    a restart while a finding is neither fixed nor dismissed: a finding is never dropped unanswered
    a stamp for a change that touches crates/ from a review that began before it did, and so has no
        `house-reviewer`: --restart reads it with one
    a second command while one is running in this worktree

Where things are kept, none of it committed:
    the open review        `o2-review.json` in this worktree's git directory
    the stamp              `o2-reviewed-tree` beside verify's record: the key, the base's key, the whole tree,
                           the reviewers with each reading and what it gave as unread and as its fault, earlier
                           reviews' readings of the change among them, who was waived, each fix no reviewer read
                           back (an earlier review's named by its id), for each reviewer what changed since its
                           last reading (`unread_change`), the earlier reviews' ids, and the counts. One read by a
                           single bug-reviewer stands only for a change that is text from the base it is asked from
    a scratch clone        `o2-scratch/<worktree>-<path>-<tree>` in the system's temporary folder, which is
                           refused inside the repo where reviewers read: named by this worktree's folder, a hash
                           of its path and the first 12 characters of the tree's hash, it holds the change
                           staged over the branch's commit. It is made whole or not at all, then found again as
                           it was left; the lead deletes it
    the review log         `o2-review-YYYY-MM.jsonl` beside the run log: each reading with its unread, its
                           fault and the ids of its attempts, each finding and each outcome under the reviewer's
                           vendor, model and brief, each waiver, and the lead's records; each names the review's
                           issue and branch, and a reading names the tree it read, where its diff began and its
                           base: what a later review of the change counts
    each run               tools/dispatch.py's log, kind `review`, tagged with the review's id and the round,
                           and a follow-up with `step: follow-up`, written once every run of its reading has
                           ended; its stub, as it ends
    each try               a `try` record in the review log: its reviewer, round, number, outcome, exit and
                           seconds. Its script and output are in its follow-up's prompt alone; its clone is
                           deleted as it ends

The tally, --tally, reads the review log and tools/dispatch.py's run log, starts no model and writes nothing. It
prints a row for each review in the review log, then one for each reviewer, a vendor and its brief, and model, then
a line for each change, its branch, with how many times each reviewer read it in every review of it (changes());
`--tally ID` prints one review in full, with each finding, lead record and attempt a count rests on.
    defects        Inside one review, the findings that the lead's records join are one defect, and a finding
                   nobody joined is one of its own. Two findings of one round, in one file, at most WINDOW lines
                   apart, that the records neither join nor keep apart are an ambiguous pair: listed, and taken
                   as two defects in every count, so a review with one may have fewer defects than it shows.
                   The tally never joins findings itself: which are one is the lead's word (--same, --apart). A
                   record that would join two findings the lead keeps apart, directly or through others, is
                   refused, and the tally applies none such.
    outcomes       A finding's outcome is its last; with none it is unresolved. A defect is fixed when one of its
                   findings is, dismissed when all are, unresolved otherwise, and confirmed when the lead
                   reproduced one (--confirmed). A finding raised in a reading that names no runs was raised
                   before the lead could confirm, so a defect of it has its confirmed unknown, printed with `?`.
                   A reader whose counted readings give another number of findings than the log holds for it
                   has its findings and every count that rests on them printed with `?`.
    credit         Each reviewer and model with a finding in a defect is credited with it: unique when it is the
                   only one, shared otherwise. Two findings of one reviewer that are one defect are one defect.
    attempts       Each run of the run log of kind `review` tagged with the review's id is one attempt, failed
                   ones too: a reading's `runs` name every attempt it took, and its `follow` its follow-up, whose
                   input is `follow-up`. Worker time adds their seconds; elapsed time is how long at least one of
                   them or a try ran, so reviewers reading side by side count once. An attempt whose prompt is
                   that of the same reader's attempt before it in the round is on the same input; one with another
                   prompt, on a new input. A run whose id is in the log twice
                   is one attempt. A reading that names an attempt the run log lacks, or an older one with no
                   attempt there that ended as it did and took its seconds, makes that reader's attempts and time
                   unknown; an attempt with no seconds, its time alone. An older reading that two attempts could be,
                   or one another reading took, is joined to none, and shown as unknown.
    live work      The tally reads this repository's logs alone: a scratch clone has its own, and the tests theirs.
                   A run of another kind than `review` is counted on a line of its own, in no column.

What the review's step prints (#167), as tools/verify.py does and through its held(), live(), state_line() and
ending(). Besides what reaches the terminal as it comes, above, the line that says which review a change gets as
one opens, and a dropped review's dismissals, which no --status can show once the review is gone, nothing does
until the step ends. Then the terminal gets, on exit 0,
one line of counts: no review is owed, or the stamp stands, with who read, the findings fixed and dismissed, the
fixes not read back, the waivers and the faults met; each dismissal and fault is under --status. On any other
code it gets all the step printed, but what reached the terminal already. Either way, then, the state line (the
branch, the tree as it stands, each path staged and each not, the next step) and the path of the full output
file, `local/out/review.txt`. That file holds all of it, previews included, and is written only once the step
has ended: the one left by the step before is removed as a step starts, and a step whose file cannot be removed
runs no reviewer, so while a reviewer reads, no file in the checkout holds another's findings. A step that
passed fails after all when, as it ends, the tree is no longer the one it read, or the stamp does not stand for
that tree from where the branch now leaves origin/main, as a fetch can move it. The other commands print as
they did.

Exit codes: 0 the stamp is written, or is for this tree, or no review is owed, or an outcome was recorded, or
a scratch clone is made or found; 1 the review is still open, or something was refused; 2 usage.
"""

from __future__ import annotations

import argparse
import ast
import codecs
import contextlib
import datetime
import functools
import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tokenize
import warnings
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import comments  # noqa: E402
import commits  # noqa: E402
import dispatch  # noqa: E402
import gatelog  # noqa: E402
import issue  # noqa: E402
import launch  # noqa: E402
import names  # noqa: E402
import skills  # noqa: E402
import verify  # noqa: E402
from briefs import SLOT as FAULT  # noqa: E402

ROOT = TOOLS.parent
BRIEFS = ROOT / "harness" / "agents"
# The two briefs: every change gets the first from both other vendors, a text change from one, and a change
# under HOUSED the second.
BUG, HOUSE = "bug-reviewer", "house-reviewer"
# The top-level folder the house rulebook is for.
HOUSED = "crates"
VENDORS = tuple(dispatch.CLI)
MAIN = "origin/main"
KIND = "review"
STATE = "o2-review.json"
STAMP = "o2-reviewed-tree"
LOCK = "o2-review.lock"
LOG = "o2-review-{month}.jsonl"
DIFFS = "local/review"
# The folder, in the system's temporary folder, where --scratch makes a clone of the tree under review.
SCRATCH = "o2-scratch"
# What a preview tells the lead, under each one.
PROVISIONAL = (
    "   Provisional until every run ends: then it counts if the tree has not moved, and a number here is the one\n"
    "   its finding keeps. Until then nothing closes a finding, waives a reviewer or stamps. Reproduce a finding\n"
    "   in the clone `python tools/review.py --scratch` makes: an edit to this worktree voids every reading."
)
VOID = "no report of this run counts, and every preview of it is void"
# What the review says of a reviewer that reads a round after another's reading of it was saved.
ALONE = (
    "That answer is where this reviewer may open it, so the reading is not apart, and its record in the review "
    "log says `apart: false`. The tally does not read it: weigh a finding both give there yourself."
)
# The top-level folder a review leaves out, and so the stamp's key does too.
UNREVIEWED = "docs"
# What standing() answers.
UNOWED, STAMPED, STALE, UNSTAMPED = "unowed", "stamped", "stale", "unstamped"
# How many paths a stale stamp's reason names at most, when the change and origin/main's both change them.
PATHS_NAMED = 3
# A reviewer reads the whole diff and the files around it, on its vendor's large model.
TIMEOUT = 1800
# How often one reviewer reads one change at most: the whole of it, then the fixes when they call for it.
READINGS = 2
# How many lines the fixes since a reviewer read may change, added and removed, and how far each line they change
# may lie from a line a fixed finding named, before the reviewer reads them: step 4 of the docstring has why.
FIX_LINES = 49
FIX_REACH = 30
# The tools' tests: calls_for() leaves a change to them out unless a fixed finding names the file.
TESTS = "tools/tests/"
# What git reads from the environment that would change which lines calls_for() is shown: the lines of context,
# above `--unified`, and how a path given to it is matched.
DIFF_ENV = (
    "GIT_DIFF_OPTS",
    "GIT_LITERAL_PATHSPECS",
    "GIT_GLOB_PATHSPECS",
    "GIT_NOGLOB_PATHSPECS",
    "GIT_ICASE_PATHSPECS",
)
# The vendors in the order they read a change, fastest first by the run log: the one reviewer of a text change
# is the first of them that did not write it.
FAST = ("chatgpt", "claude", "gemini")
# The vendors whose bug-reviewer reads a change once and never reads its fixes, whatever calls_for() says (Tyler,
# 2026-12-15, issue #192): in the day to 2026-12-15, 8 of Gemini's 11 second readings raised nothing, and each fixed
# finding no other reviewer raised cost about 262,000 tokens. Its fixes are named on the stamp as not read back.
ONCE = ("gemini",)
# What a text change's paths end in, outside CODE.
TEXT = ".md"
# The top-level folders whose files are text to a review only where a test shows that they differ in text alone.
CODE = (HOUSED, "tools")
# The modes of a regular file: a link, a submodule and a file whose mode changes are code.
REGULAR = ("100644", "100755")
# What git is told wherever a review counts or compares a change's lines, so that no setting of the repository's
# or the machine's changes the answer: no outside diff program, no filter, no pairing of renames, one algorithm.
PLAIN_DIFF = ("--no-ext-diff", "--no-textconv", "--no-renames", "--ignore-submodules=none", "--diff-algorithm=myers")
# The Python nodes whose first statement, when it is a string, is a docstring.
DOCUMENTED = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
# A Python comment that steers a tool, and so is no text: a lint or a type check held off, the formatter, coverage,
# the line that says how the file is run or encoded, which the interpreter finds by `coding` after any letters. A
# comment that only holds one of the words is taken for one.
STEERS = re.compile(
    r"#!|#.*?(?:\b(?:noqa|type:|fmt:|pragma|pylint|ruff|mypy|pyright|isort)|coding[:=])", re.IGNORECASE
)
# The lines of a Python file in which a line that says how it is run or encoded counts: its place there is kept.
HEAD_LINES = 2
# What a Python file reads a docstring by, its own or one it is given: a file that names one keeps its docstrings as
# code. The last two run and print them.
READS_DOC = ("__doc__", "getdoc", "get_docstring", "doctest", "pydoc")
# The blank space between Rust tokens, ASCII's alone.
BLANK = re.compile(r"[ \t\n\r\x0b\x0c]+")
# The longest character literal with an escape, `'\u{10FFFF}'`: a longer one is no literal the scan knows.
ESCAPE_MAX = 12
# How many lines a change adds and removes, at the least, for its fixes to be read back when they call for it. A
# change of fewer, a short one, is read once by each reviewer (Tyler, 2026-12-19, #283): the lead's reading of the
# review log, as he ruled, and kept at 32 by his ruling on #289. Of the 133 second readings in the log to
# 2026-12-19, the fewest lines of a change in which one raised a finding that was then fixed were 32, fixes
# included (#171); the one second reading of a shorter change, of 14 lines, raised one finding, dismissed. Every
# size from 32 up has a second reading that raised a finding then fixed, so the log supports no larger size.
# docs/research/2026-12-19-second-readings-by-size.md has the counts.
SIZE = 32
# The lint and pin files: a change that holds one, added, removed or changed, is never short (Tyler, 2026-12-19,
# #289), since they change only on the dev's word. By name in any folder, by whole path, and any file under a
# folder of LINT_PIN_FOLDERS at any depth. They are tools/idleq.py's gate files less the instruction files, which
# are text, and less the rest of tools/, with the dotted names cargo reads as it reads the plain ones, and the two
# other files Ruff takes its settings from, `.ruff.toml` and `pyproject.toml`, in the folder nearest a file it
# checks, and `npm-shrinkwrap.json`, which npm reads in place of `package-lock.json`; a test holds them to idleq's
# list, which this module cannot import. lint_pin() matches them in any case, since a checkout on a file system that
# ignores case, as Windows's does, opens `.RUFF.TOML` when Ruff asks for `.ruff.toml`.
LINT_PIN_NAMES = frozenset(
    "Cargo.toml Cargo.lock clippy.toml .clippy.toml deny.toml ruff.toml .ruff.toml pyproject.toml rustfmt.toml "
    ".rustfmt.toml rust-toolchain.toml sgconfig.yml package.json package-lock.json npm-shrinkwrap.json .npmrc".split()
)
LINT_PIN_PATHS = ("tools/pins.toml",)
LINT_PIN_FOLDERS = (".cargo",)
REASON_WORDS = 3
WAIVED = "waived on the dev's word"
# What the lead does with a fault a reviewer met: "A worker's fault" in .agents/skills/work-issue/build.md.
FAULT_NEXT = "It is a lead and stops no stamp: put right what the build can, and name it in the build report."
STAT_MAX = 6000
EARLIER_MAX = 6000
FENCE = re.compile(r"^\s*(?:```|~~~)")
FIELD = re.compile(rf"^(?:[-*]\s+)?\**(Diff end|Finding|Claim|Fails|Seen|Unread|Findings|{FAULT})\**\s*:\**\s*(.*)$")
# What a reading's fault reads when its report had no `Fault:` line, or one left empty or as the brief has it.
NOT_GIVEN = "not given"
# A fence's own line: its marks, and after backticks nothing that holds another, which a code span would.
FENCE_LINE = re.compile(r"^(?:`{3,}[^`]*|~{3,}.*)$")
# The diff file's last line, which ends in a word drawn for that file. A report gives the word back.
ENDING = "end of diff: {word}"
# What a house-reviewer's `Unread:` line names when it did not read the rules it reports against: the rulebook, or
# either of its files, the house-review skill's SKILL.md and the build-cost.md beside it.
RULEBOOK_FILE = r"(?<![\w-])(?:SKILL|build-cost)\.md"
RULEBOOK = re.compile(rf"{RULEBOOK_FILE}|(?<![\w/.-])rulebook(?!\.\w|[\w/-])", re.IGNORECASE)
# How rulebook_unread() reads an `Unread:` line, clause by clause (#231). A clause ends at a `;`, at a sentence's
# end, and before each joining word, with any comma before it; and at a comma before a rulebook file's name, so that
# each file is judged apart, as in "SKILL.md read in full, build-cost.md timed out".
CONTRAST = r"(?:but|though|although|whereas|while|yet|except)"
JOINING = rf"(?:and|{CONTRAST})"
CLAUSE_END = re.compile(rf";|(?<!e\.g)(?<!i\.e)[.!?](?=\s|$)|,?\s+(?={JOINING}\b)", re.IGNORECASE)
FILE_COMMA = re.compile(rf",\s*(?=`?[\w/.-]*{RULEBOOK_FILE})", re.IGNORECASE)
# A line that opens on `none` and then a mark, as "none: I read the rulebook", says the rest after it.
NONE_FIRST = re.compile(r"^\s*none\s*[:,—–-]\s*", re.IGNORECASE)
READ = re.compile(r"\bread\b", re.IGNORECASE)
# A word that says a read did not happen, or stopped short of the end.
SHORT = (
    r"not|no|none|never|neither|nor|nothing|cannot|unable|failed|denied|refused|unread|unreadable|only|part|"
    r"partly|partial|partially|some|most|half|skimmed|skipped|truncated|cut|stopped|except|without|yet|error|"
    r"missing|absent|unavailable|inaccessible|blocked"
)
NOT_READ = re.compile(rf"\b(?:{SHORT})\b|n['’]t\b|\bto line\b", re.IGNORECASE)
# A clause that says more of the one before it: a joining word, then a word of SHORT or one that points back; or
# a contrast whose own subject is the reviewer, or a word for what it just named, or whose verb has no subject of its
# own, as "but could not finish it" (#242), and that holds a word of SHORT.
AUXILIARY = r"could|couldn|did|didn|was|wasn|were|weren|had|hadn|can|cannot"
QUALIFIES = re.compile(
    rf"{JOINING}\s+(?:{SHORT}|it|its|just)\b"
    rf"|{CONTRAST}\s+(?=(?:I|we|this|that|which|{AUXILIARY})\b).*?(?:\b(?:{SHORT})\b|n['’]t\b)",
    re.IGNORECASE,
)
# What a reviewer lists beside the rulebook as read: the diff, the changed files, or a file by its path.
ALSO = (
    r"(?:the\s+(?:whole\s+)?diff|(?:the|every|each|all)\s+(?:of\s+the\s+)?changed\s+files?|`?\.?[\w-]+(?:[/.][\w-]+)+`?)"
)
# "none of the rulebook", or "none for the rulebook, the diff" (#240): in an `Unread:` line, none of it went unread.
# A word of SHORT before the rulebook, as "none for the diff, not the rulebook", says it went unread after all.
NONE_OF = re.compile(
    rf"(?:and )?none (?:of|for) (?:the )?(?:(?!\b(?:{SHORT})\b)[\w ,/.-])*?(?:rulebook|{RULEBOOK_FILE})(?:,\s*{ALSO})*",
    re.IGNORECASE,
)
# A clause that opens on `and`: one that follows the rulebook named without a verb is the rest of that clause.
AND = re.compile(r"and\b", re.IGNORECASE)
# A whole clause in which the reviewer read one thing of ALSO, as "I read the diff to its end", and a clause that
# opens on `and` and names the rulebook as that verb's object alone, as "and the rulebook to its end", which is the
# rest of it (#242).
EXTENT = r"(?:\s+(?:to\s+(?:its|their|the)\s+end|in\s+full|whole|fully))?"
ACTIVE = re.compile(
    rf"(?:(?:I|we)(?:['’]ve|\s+(?:have|had|also|then|first|fully))?\s+)?read\s+{ALSO}{EXTENT}", re.IGNORECASE
)
# A clause that names the rulebook or a rulebook file alone, as "and build-cost.md in full", after a clause that said
# it read, shares that clause's verb.
OBJECT = re.compile(
    rf"(?:and\s+)?(?:the\s+)?(?:rulebook|`?[\w/.-]*{RULEBOOK_FILE}`?){EXTENT}(?:,\s*then\b.*)?", re.IGNORECASE
)
# A slot of the brief's report block left as the brief has it.
UNFILLED = re.compile(r"<[^<>]*>")
PLACE = re.compile(r"(?P<path>[^\s:][^:]*?):(?P<line>\d+)(?:\s*[-–]\s*(?P<through>\d+))?")
# A hunk's header in a diff: where it starts on each side, and how many lines it holds there.
# What carried_on() gives where no merge says what a path becomes: no file of a tree equals it.
UNTOLD = object()
HUNK = re.compile(rb"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)
# How a row of the names list ends where the name is defined.
DEFINED = " defined"
# How much of a tree's key names its names folder.
FOLDER_KEY = 12
# The lead's records of what findings report: one defect, two, or one the lead reproduced. None decides a stamp.
SAME, APART, CONFIRMED = "same", "apart", "confirmed"
# How many lines apart two findings of one round and file may be and still be one defect to the tally's eye.
WINDOW = 3
# How a reading's status says its last attempt ended: one that was refused after the run had answered ran `ok`.
RAN = {"unparsed": "ok", "moved": "ok"}
# How near an older reading's seconds and a run's must be for the run to be that reading's: both are the one value.
SAME_SECONDS = 0.05
# How much of a claim a line of `--tally ID` shows.
CLAIM_SHOWN = 160
# A bug-reviewer's tries (#102): how many one reading runs, how long a script may be, how long one may run, and the
# exit a script gives when it shows the defect. A try is asked for as a `Try N:` line and a fenced block under it.
MAX_TRIES = 3
TRY_CHARS = 2000
TRY_SECONDS = 60
SHOWN = 3
TRY = re.compile(r"^\s*(?:[-*]\s+)?\**Try\s+(\d{1,3})\**\s*:\**\s*(.*)$")
# Where a try's script is written in its clone, and what runs it there.
TRY_FILE = "local/try.py"
# How a try ended: the script showed the case passing, or failing; it failed itself (an exit that is neither); it
# ran out of time; it never ran. A finding is observed only from a try of its reviewer's that failed or timed out.
PASSED, FAILED, BROKE, TIMED_OUT, NOT_RUN = "passed", "failed", "broke", "timed out", "not run"
OBSERVED = (FAILED, TIMED_OUT)
# How much of a try's output its follow-up is given at most, from its end: its last lines, cut to this.
TRY_LINES = 40
TRY_KEPT = 2000
# What a finding's `Seen:` line asks for, and what a finding that shows no try of its reviewer's is kept as.
# It opens the line: `inferred (try 1 failed for another reason)` names a try and is inferred all the same.
SEEN_TRY = re.compile(r"[\W_]*try\s*#?\s*(\d{1,3})\b", re.IGNORECASE)
# How long a try's line of what it shows may be in a follow-up.
SAYS_MAX = 200
INFERRED = "inferred"
# The follow-up's tag on its run, apart from the reading's attempts.
FOLLOW_UP = "follow-up"
# What the columns of the tally count, printed under it.
TALLY_KEY = (
    "findings: what the reviewers raised. defects: the findings the lead's records join, one defect each; open:\n"
    "the ambiguous pairs, each counted as two defects in every column, so a review with one may have fewer.\n"
    "fixed, dismissed, confirmed, unresolved, unique, shared: defects; a reviewer is credited with each defect\n"
    "it raised, a shared one too. attempts: the model runs of the run log, failed ones too, each once; worker s:\n"
    "their seconds added; elapsed s: the time at least one of them or a reviewer's try was running. `?`: part of\n"
    "the count is unknown."
)


def git(*args: str, stdin: str | None = None) -> str:
    """Run git in the repo and return what it printed; raise if git fails."""
    done = launch.run(
        ["git", *args], cwd=ROOT, input=stdin, capture_output=True, text=True, encoding="utf-8", check=True
    )
    return done.stdout


def raw(*args: str) -> bytes:
    """What a git command printed, as bytes: a file's content is not always UTF-8, and git() reads only that."""
    return launch.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def by_object[T](read: Callable[..., T]) -> Callable[..., T]:
    """`read`, with what it gives for full object ids kept for the process, per repository.

    What an object id names never changes, so neither does what is read from it alone; a ref such as HEAD,
    or a short id, is read every time. Each git call costs a process, and a review asks the same many times.
    """
    answers: dict[tuple, T] = {}

    @functools.wraps(read)
    def reader(*ids: str) -> T:
        if not all(verify.OBJECT_ID.fullmatch(given) for given in ids):
            return read(*ids)
        asked = (ROOT, *ids)
        if asked not in answers:
            answers[asked] = read(*ids)
        return answers[asked]

    return reader


@by_object
def key_of(tree: str) -> str:
    """The tree that `tree` names with docs/ left out: what a review covers, and what its stamp is for."""
    rows = [row for row in git("ls-tree", "-z", tree).split("\0") if row]
    # The folder alone: a file or a link of that name at the top level is not under docs/.
    rows = [row for row in rows if not (row.startswith("040000 tree ") and row.split("\t", 1)[1] == UNREVIEWED)]
    return git("mktree", "-z", stdin="".join(f"{row}\0" for row in rows)).strip()


def kept(name: str) -> Path:
    """A file of this script's in this worktree's git directory, beside verify's record."""
    return verify.git_path(name, ROOT)


def load(name: str = STATE) -> dict | None:
    """The open review, or with STAMP the stamp; None if there is none."""
    path = kept(name)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def standing(key: str, base: str) -> tuple[str, dict | None]:
    """How the stamp stands for the tree whose key is `key`, and the stamp when there is one to read.

    `base` is the key of the tree the change is measured from: where the branch left main. The answer is
    UNOWED when the two keys are one, so nothing outside docs/ changed; STAMPED when the stamp is for
    `key` from `base`, or carries to it across a moved base, as unmoved() decides; STALE when it is for another
    tree, or for this one from another base, and does not carry; UNSTAMPED when no stamp is here. `base` is
    empty when the change can be measured from nowhere: a review is then owed, and no stamp stands for it.
    tools/check/reviewed.py and tools/doctor.py ask this too, so a push, the report and --status give one
    answer; stale_why() says why a STALE stamp stands for no review of this change.

    A record that lacks what stamp() always writes is no stamp: its tree, its base, its review, the time,
    and who read the change or was waived. Neither is one for this tree whose review had no
    `house-reviewer`, read or waived, when the change from `base` touches crates/.
    """
    if key == base:
        return UNOWED, None
    try:
        held = load(STAMP)
    except ValueError:
        held = None  # not JSON, so nothing here wrote it
    if not isinstance(held, dict) or not all(held.get(name) for name in ("key", "base", "at", "review")):
        return UNSTAMPED, None
    if not held.get("reviewers") and not held.get("waived"):
        return UNSTAMPED, None
    # One tree can be reached from two bases, and its review read the diff from one of them alone; a stamp carries
    # to another tree from another base only when unmoved() finds the change the one that was read.
    if (held["key"] != key or held["base"] != base) and unmoved(held, key, base):
        return STALE, held
    # The author's vendor is a reviewer only as the house-reviewer, so its waiver is that brief's.
    house = any(isinstance(row, dict) and row.get("brief") == HOUSE for row in held.get("reviewers") or [])
    if base and housed(base, key) and not house and held.get("author") not in (held.get("waived") or []):
        return UNSTAMPED, None
    # A stamp read by one bug-reviewer, as a text change's is, stands only for a change that is text from `base`.
    rows = [row for row in held.get("reviewers") or [] if isinstance(row, dict)]
    # A row saved before there were two briefs names none, and was a bug-reviewer's, as role() has it.
    bugs = {row.get("vendor") for row in rows if row.get("brief", BUG) == BUG} | set(held.get("waived") or [])
    others = set(VENDORS) - {held.get("author")}
    # One of them at the least, for text too: a house-reviewer's reading, the author's vendor's, is no review of
    # the change by another vendor, and a text change may touch crates/ and so have one (#283).
    if not others <= bugs and not (base and text_alone(base, key) and others & bugs):
        return UNSTAMPED, None
    return STAMPED, held


def stale_why(held: dict, key: str, base: str) -> str:
    """Why a stamp that standing() calls STALE for `key` from `base` stands for no review of it, in a clause."""
    if held["key"] != key and (not base or held["base"] == base):
        return f"the stamp is for tree {str(held['key'])[:12]}, and this tree is {key[:12]}"
    if held["key"] == key or not base:
        now_from = f"from {base[:12]}" if base else f"from nowhere, as where it left {MAIN} is not known"
        return (
            f"the stamp's review measured this tree from base {str(held['base'])[:12]}, and the change is now "
            f"measured {now_from}: the diff is not the one that was read"
        )
    return (
        f"the stamp's review read tree {str(held['key'])[:12]} from base {str(held['base'])[:12]}, and this tree is "
        f"{key[:12]} from base {base[:12]}; the stamp does not carry across, as {unmoved(held, key, base)}"
    )


def carried(held: dict, key: str, base: str) -> str:
    """For a stamp that standing() calls STAMPED for `key` from `base`: a clause that says it carried across a moved
    base, from the tree and base its review read, opening with a comma; "" when it is for this tree from this base."""
    if (held["key"], held["base"]) == (key, base):
        return ""
    return (
        f", carried across a moved base: its review read tree {held['key'][:12]} from base {held['base'][:12]}, "
        f"and since then {MAIN} changed nothing the change touches"
    )


def unmoved(held: dict, key: str, base: str) -> str:
    """Why the stamp `held` does not carry to the tree `key` from the base `base`, in a clause; "" when it does.

    A stamp carries across a moved base (Tyler, 2026-12-15, issue #193, narrowing his ruling of 2026-12-09) when
    four things hold, asked in this order, and the first that does not is named: no path that origin/main changed
    from the stamp's base to this one is a path the change changes; the change from this base is the one that was
    read, row for row, each path with the same modes and contents on both sides, so its patch is byte for byte the
    one the review read; the two changes meet at no Python name, as meeting() asks; and verify passed this tree, docs/
    aside. It never carries without a base, to the empty tree the push check measures from when origin has no main,
    from the stamp's own base, or for the stamp's own tree: one tree from two bases is the case of the 2026-12-09
    ruling, and its diff from the new base undoes what main changed.
    """
    was_key, was_base = held["key"], held["base"]
    if not base or was_base == base or was_key == key:
        return "a stamp carries only to another tree from another base"
    try:
        # The push check measures from the empty tree when origin has no main: there is no main to carry it to.
        if base == git("mktree", stdin="").strip():
            return f"there is no {MAIN} to carry it to"
        if not (is_tree(was_key) and is_tree(was_base)):
            return "the stamp does not name its tree and its base by the full ids of trees"
        why = moved_apart(was_base, was_key, base, key)
        if why:
            return why
        if not any(is_tree(tree) and key_of(tree) == key for tree in verify.review_trees()):
            return "verify has not passed this tree: once it has, the stamp carries"
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        return f"a tree it would compare could not be read: {error}"
    return ""


def is_tree(given: object) -> bool:
    """Whether `given` is the full id of a tree this repository holds, and not a ref or a revision that names one."""
    if not (isinstance(given, str) and verify.OBJECT_ID.fullmatch(given)):
        return False
    done = launch.run(
        ["git", "rev-parse", "--verify", "--quiet", "--end-of-options", f"{given}^{{tree}}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    return done.returncode == 0 and done.stdout.strip() == given


@by_object
def moved_apart(was_base: str, was_key: str, base: str, key: str) -> str:
    """unmoved()'s first three conditions, for the stamp's change from `was_base` to `was_key` and this change from
    `base` to `key`: the first that does not hold, in a clause; "" when all three do."""
    both = sorted(changed_paths(was_base, base) & changed_paths(base, key))
    if both:
        named = ", ".join(both[:PATHS_NAMED]) + (f" and {len(both) - PATHS_NAMED} more" if both[PATHS_NAMED:] else "")
        return f"{MAIN} changed {named} since, and so does the change"
    if rows_of(was_base, was_key) != rows_of(base, key):
        return "the change from the new base is not the one its review read: a file of it differs"
    return meeting(was_base, base, base, key)


@by_object
def changed_paths(start: str, key: str) -> frozenset[str]:
    """Each path that differs between two trees, a folder's files one by one."""
    listed = git("diff-tree", "-r", "-z", "--no-renames", "--name-only", start, key)
    return frozenset(path for path in listed.split("\0") if path)


@by_object
def rows_of(start: str, key: str) -> bytes:
    """git's raw rows for the diff between two trees: each path, with its modes and full blob ids on both sides."""
    return raw("diff-tree", "-r", "-z", "--no-renames", start, key)


@by_object
def tree_facts(tree: str) -> dict[str, dict | None]:
    """names.of_tree() of a whole tree, with nothing kept: standing() writes no file."""
    return names.of_tree(tree, keep=False)


def meeting(their_start: str, their_end: str, start: str, key: str) -> str:
    """Where origin/main's change, from `their_start` to `their_end`, and this one, from `start` to `key`, meet at a
    Python name, in a clause; "" where they do not.

    They meet when both change a definition of one name; when a Python file one of them changes uses or defines,
    anywhere in it, a name the other changes; or when a file one of them changes binds a name it bound before
    otherwise than before, by names.bindings(): its imports and definitions of the name, in order, outside any
    function or class (an import removed, pointed at another module, or moved past another binding of the name), and
    the other changes that name, or the name an import of it stands for, or another name imports give one of those,
    or uses it in a file it changes. Two changes that both rebind one name meet. A file that binds a module name
    otherwise, or one with a `from module import *` on either side whose bindings change at all, may bind any name
    anew, so it meets everything. A use is matched by the name, or by another name that imports give it in any
    Python file of that side's tree, through however many of them. A name is changed when its definition holds a
    changed line, as names.touched() finds it. A changed file is read whole, on each side it is on, and not by the
    lines it changes: a call is a statement of many lines, and a change to one of them changes what the call does.
    Matched by the name alone, so a name of another module meets too: it errs towards a review. A changed Python
    file that does not parse, or is a link, meets everything too.
    """
    theirs, ours = reach(their_start, their_end), reach(start, key)
    if isinstance(theirs, str) or isinstance(ours, str):
        return theirs if isinstance(theirs, str) else str(ours)
    both = sorted(theirs[0] & ours[0])
    if both:
        return f"{MAIN} changed a definition of `{both[0]}` since, and so does the change"
    found = met_at(ours[0], theirs[2])
    if found:
        name, path, line = found
        return f"what {MAIN} changed since uses or defines `{name}`, which the change changes, at {path}:{line}"
    found = met_at(theirs[0], ours[2])
    if found:
        name, path, line = found
        return f"the change uses or defines `{name}`, which {MAIN} changed since, at {path}:{line}"
    both = sorted(theirs[1] & ours[1])
    if both:
        return f"{MAIN} changed since what an import binds `{both[0]}` to, and so does the change"
    found = anew(theirs[1], ours[0], their_end)
    if found:
        name, root = found
        return f"an import {MAIN} changed since binds `{name}` anew, as `{root}`, which the change changes"
    found = anew(ours[1], theirs[0], key)
    if found:
        name, root = found
        return f"an import the change changes binds `{name}` anew, as `{root}`, which {MAIN} changed since"
    found = met_at(theirs[1], ours[2])
    if found:
        name, path, line = found
        return f"the change uses `{name}`, which an import {MAIN} changed since binds anew, at {path}:{line}"
    found = met_at(ours[1], theirs[2])
    if found:
        name, path, line = found
        return f"what {MAIN} changed since uses `{name}`, rebound by an import the change changes, at {path}:{line}"
    return ""


# What a change reaches: each Python file it changes, on each side it is on, as its tree, its path and its facts.
Reached = list[tuple[str, str, dict]]


def reach(start: str, key: str) -> tuple[set[str], set[str], Reached] | str:
    """The Python names the diff from `start` to `key` changes; the names an import of a file it changes bound on the
    side it leaves and binds otherwise, or not, on the side it makes; and what it reaches: each Python file it
    changes, whole, on each side it is on. Instead, a clause, when a changed Python file cannot be read for its names
    or changes its bindings beside a `*` import."""
    moved = sorted(path for path in changed_paths(start, key) if path.endswith(names.NAMED))
    touched: set[str] = set()
    rebound: set[str] = set()
    reached: Reached = []
    for path in moved:
        bound: list[list[tuple[str, tuple]]] = []
        for tree, spans in zip((start, key), lines_of(start, key, path), strict=True):
            held = tree_facts(tree)
            if path not in held:
                bound.append([])
                continue  # not on this side: the diff adds it, or removes it
            facts = held[path]
            if facts is None:
                return f"{path} is changed Python whose names cannot be read"
            bound.append(names.bindings(facts))
            touched |= names.touched(facts, spans)
            reached.append((tree, path, facts))
        if bound[0] != bound[1] and any(name == "*" for side in bound for name, _ in side):
            return f"{path} changes imports or definitions beside a `*` import, which may bind any name anew"
        # Each name's bindings in order: of two, which binds it turns on where each stands. A name the file did not
        # bind before is not bound anew: no use of it there reached anything.
        was, now = ({name: [how for named, how in side if named == name] for name, _ in side} for side in bound)
        for name, before in was.items():
            after = now.get(name, [])
            if before != after:
                # A module bound otherwise: any file may use any name through it, in no line a name of it is on.
                if any(how[0] == "import" and how[3] is None for how in before + after):
                    return f"{path} binds the module name `{name}` otherwise, through which any name may be used"
                # The name each import of it stands for in its module, as `area` for `from sample import area as size`.
                rebound |= {name, *(how[3] for how in before + after if how[0] == "import" and how[3])}
    return touched, rebound, reached


def anew(rebound: set[str], touched: set[str], tree: str) -> tuple[str, str] | None:
    """The first name of `rebound` that is a name of `touched`, or another name imports in `tree` give one, through
    however many: the name and the name of `touched` it stands for. None when there is none."""
    others = aliases(tree, frozenset(touched))
    for name in sorted(rebound):
        if name in touched or name in others:
            return name, others.get(name, name)
    return None


def met_at(wanted: set[str], reached: Reached) -> tuple[str, str, int] | None:
    """The first place `reached` holds that uses or defines a name of `wanted`, by the name or another name imports
    give it in any Python file of that side's tree, through however many: the name, the path and the line. None when
    there is none."""
    for tree, path, facts in reached:
        others = aliases(tree, frozenset(wanted))
        for word, line, _ in names.uses_of(facts):
            name = word if word in wanted else others.get(word)
            if name:
                return name, path, line
    return None


def aliases(tree: str, wanted: frozenset[str]) -> dict[str, str]:
    """Each other name that imports in the Python files of `tree` give a name of `wanted`, through however many
    imports, to the name of `wanted` it stands for."""
    pairs = [pair for found in filter(None, tree_facts(tree).values()) for pair in names.renamed(found)]
    others: dict[str, str] = {}
    grown = True
    while grown:
        grown = False
        for name, other in pairs:
            root = name if name in wanted else others.get(name)
            if root and other not in wanted and other not in others:
                others[other] = root
                grown = True
    return others


def write(name: str, text: str) -> None:
    """Put a file in place whole, so that a reader never finds half of one."""
    path = kept(name)
    scratch = path.with_name(f"{path.name}.new")
    scratch.write_text(text, encoding="utf-8")
    scratch.replace(path)


def save(state: dict) -> None:
    write(STATE, json.dumps(state, indent=1) + "\n")


@contextlib.contextmanager
def alone():
    """Hold this worktree's review for one command: two at once would each save over the other's work.

    Raises FileExistsError, with the lock's path, while another command holds it.
    """
    path = kept(LOCK)
    path.open("x").close()
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


def log(kind: str, state: dict, **facts: object) -> None:
    """Append a record to the review log. Never raises: a review stands whether or not it is logged.

    The record names the review's issue and branch when `state` holds them, as a review's own state does.
    """
    try:
        append(kind, state, **facts)
    except Exception as error:  # noqa: BLE001 - see the docstring
        print(f"review: not logged: {kind} ({type(error).__name__}: {error})", file=sys.stderr)


def append(kind: str, state: dict, **facts: object) -> None:
    """Append a record to the review log, and raise if it cannot be: a lead record is nothing unless it is kept."""
    named = {name: state[name] for name in ("issue", "branch") if name in state}
    entry = {"at": now(), "kind": kind, "review": state["id"], "author": state["author"], **named, **facts}
    path = gatelog.log_dir() / LOG.format(month=time.strftime("%Y-%m"))
    with path.open("a+b") as held:
        # A record cut short leaves no line end: this one starts on a line of its own, and is never joined to it.
        held.seek(0, os.SEEK_END)
        cut = held.tell() > 0 and (held.seek(-1, os.SEEK_END), held.read(1))[1] != b"\n"
        held.write((b"\n" if cut else b"") + (json.dumps(entry) + "\n").encode("utf-8"))


# --- what a reviewer is given


def brief(name: str) -> tuple[str, str]:
    """The brief `name`, BUG or HOUSE: its tier, and its body."""
    path = BRIEFS / f"{name}.md"
    _, front, body = path.read_text(encoding="utf-8").split("---\n", 2)
    tier = re.search(r"^tier:\s*(\S+)", front, re.MULTILINE)
    if tier is None:
        raise ValueError(f"{path.name} names no tier")
    return tier[1], body.strip()


def role(reviewer: dict) -> str:
    """The brief a reviewer of a review runs. A review saved before there were two briefs names none."""
    return reviewer.get("brief", BUG)


@by_object
def housed(start: str, key: str) -> bool:
    """Whether anything under crates/ differs between two trees, so the change owes a house review."""
    return bool(git("diff", "--no-ext-diff", "--name-only", start, key, "--", f"{HOUSED}/").strip())


@by_object
def differing(start: str, key: str) -> tuple[tuple[str, str, str, str, str, str], ...]:
    """Each path that differs between two trees: its path, its mode and object on each side, and its status.

    Renames are not paired, so a file moved is the path it left, removed, and the path it took, added.
    """
    rows = git("diff", "--raw", "-z", "--no-abbrev", *PLAIN_DIFF, start, key).split("\0")
    # `--raw -z` gives each file as `:MODE MODE OBJECT OBJECT STATUS`, then its path.
    heads = (head.lstrip(":").split(" ") for head in rows[0::2] if head)
    return tuple((path, *head[:5]) for head, path in zip(heads, rows[1::2], strict=False))


def text_alone(start: str, key: str) -> bool:
    """Whether the change between two trees is text alone, and some path differs: every path a `.md` file outside
    crates/ and tools/, or a Python or Rust file there that differs only in comments and docstrings. code_why()
    holds the test, and gives why not."""
    return bool(differing(start, key)) and not code_why(start, key)


@by_object
def code_why(start: str, key: str) -> str:
    """Why the change between two trees is code to a review: a clause that names the first path that is not text
    alone, or cannot be shown to be. Nothing when every path that differs is text, or none differs.

    Outside crates/ and tools/ a `.md` file is text, whatever became of it, and any other file is code. Under
    them a file is text when it is a Python or a Rust file on both sides, regular and of one mode, and
    same_python() or same_rust() shows that it differs in text alone: a Python file is given as its bytes, a Rust
    file as the UTF-8 it must be. So a file moved out of tools/ or crates/ counts by the path it left as well,
    removed there, and is code.
    """
    for path, old_mode, new_mode, old, new, status in differing(start, key):
        top = path.split("/", 1)[0]
        if top not in CODE:
            if path.endswith(TEXT):
                continue
            return f"{path} is no `{TEXT}` file"
        # The two kinds of file such a test reads, by what tools/names.py reads them by.
        same = {names.NAMED: same_python, names.RUST: same_rust}.get(posixpath.splitext(path)[1])
        if same is None:
            return f"{path} is under {top}/, and is neither a Python nor a Rust file"
        if status != "M":
            return f"{path} is added or removed"
        if old_mode != new_mode or old_mode not in REGULAR:
            return f"{path} changes its mode, or is no regular file"
        sides = [raw("cat-file", "blob", side) for side in (old, new)]
        if same is same_rust:
            try:
                sides = [side.decode("utf-8") for side in sides]
            except UnicodeDecodeError:
                return f"{path} does not read as UTF-8"
        if not same(*sides):
            return f"{path} changes more than comments and docstrings, or cannot be shown not to"
    return ""


def reads_doc(tree: ast.AST) -> bool:
    """Whether the code of a Python tree may read a docstring: it names one of READS_DOC, as a name, an attribute,
    an import or inside a string, a docstring's own text among them. `__doc__` given to a `print()` is no such
    reading: what is printed is text. The names are the tree's, as the interpreter decodes them."""
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    prints = [call for call in calls if isinstance(call.func, ast.Name) and call.func.id == "print"]
    printed = {id(given) for call in prints for given in call.args if isinstance(given, ast.Name)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            named = "" if id(node) in printed else node.id
        elif isinstance(node, ast.Attribute):
            named = node.attr
        elif isinstance(node, ast.alias):
            named = f"{node.name} {node.asname or ''}"
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            named = node.value
        else:
            continue
        if any(word in named for word in READS_DOC):
            return True
    return False


def bare(source: bytes) -> tuple[str, list[range]] | None:
    """The Python `source` as its syntax tree, printed with no docstring and no line number, and the lines each
    docstring stands on; None when it does not parse, or is nested too deep to print. A comment is in no tree, so
    two sources with one printing differ in comments, docstrings and layout. The source is read as bytes, as the
    interpreter reads it, so the line that says how a file is encoded is in what the tree holds: each string and
    name as that line decodes it.

    A docstring the file's own code may read is no text, since the test cannot show what the code makes of it:
    where reads_doc() says so, no docstring is taken out, and a change to one is code.
    """
    try:
        with warnings.catch_warnings():
            # A warning for an escape a string does not know is the author's to read, not the review's to print.
            warnings.simplefilter("ignore")
            tree = ast.parse(source)
        found = []
        for node in ast.walk(tree):
            body = node.body if isinstance(node, DOCUMENTED) else None
            first = body[0] if body else None
            value = first.value if isinstance(first, ast.Expr) else None
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                found.append((body, first))
        lines = [range(doc.lineno, (doc.end_lineno or doc.lineno) + 1) for _, doc in found]
        if not reads_doc(tree):
            for body, _ in found:
                del body[0]
        return ast.dump(tree), lines
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None


def steering(source: bytes, docstrings: list[range]) -> list[tuple[int, str, int, bool]] | None:
    """What places each comment of the Python `source` that steers a tool (STEERS): every token of the source, in
    turn, but a comment that steers none, the end of a line that holds no code, and a docstring, its strings and
    the end of its statement, which stand on the lines `docstrings` gives. Nothing when no comment steers a tool;
    None when the source cannot be read into tokens.

    A comment that steers is kept with its line when that is one of the first HEAD_LINES, where alone a line that
    says how the file is run or encoded counts, and with whether anything stands before it on its line, a
    docstring too. Two sources with the same tokens have each such comment after the same code and before the
    same, on a line of its own or at a line's end as it was. So a file that holds one is text only where nothing
    but plain comments and its docstrings changes: its layout too is kept.
    """
    try:
        tokens = list(tokenize.tokenize(io.BytesIO(source).readline))
    except (tokenize.TokenError, SyntaxError, ValueError):
        return None
    kept, steers = [], False
    for token in tokens:
        line = token.start[0]
        if token.type == tokenize.COMMENT:
            if STEERS.match(token.string):
                steers = True
                after = bool(token.line[: token.start[1]].strip())
                kept.append((token.type, token.string, line if line <= HEAD_LINES else 0, after))
        elif token.type in (tokenize.STRING, tokenize.NEWLINE) and any(line in lines for lines in docstrings):
            continue
        elif token.type not in (tokenize.NL, tokenize.ENCODING):
            kept.append((token.type, token.string, 0, False))
    return kept if steers else []


def same_python(old: bytes, new: bytes) -> bool:
    """Whether two Python sources are shown to differ in comments and docstrings alone: both parse to one tree once
    each docstring is taken out (bare()), each comment that steers a tool is the same and in the same place
    (steering()), and both or neither open with the mark of UTF-8, which stands before the line that says how a
    file is run."""
    if old.startswith(codecs.BOM_UTF8) != new.startswith(codecs.BOM_UTF8):
        return False
    was, now = bare(old), bare(new)
    if was is None or now is None or was[0] != now[0]:
        return False
    placed = steering(old, was[1])
    return placed is not None and placed == steering(new, now[1])


def scanned(source: str) -> list[str] | None:
    """The Rust `source` with its plain comments taken out; None when a string, a character or a comment in it
    does not end.

    What is left is the text between the literals and each string and character literal, in turn, a literal kept
    whole. A comment counts as one blank, as it does to the compiler, and each run of blanks in the text as one: no
    more is read of the code, so two sources whose tokens are spaced another way do not scan the same. A doc
    comment is no blank and stays whole, as a literal does: the compiler reads it as an attribute, which a macro
    is given with what it says, and rustdoc compiles and runs a code block in it as a test. The scan cannot show
    that a doc comment is neither, so one added, taken out or reworded is a change to the code.
    tools/check/comments.py's spans() says where each comment and literal ends, as it does for the comment
    checks. tools/names.py's rust_tokens() reads the same marks for a name lookup and keeps less than this needs:
    each number as `0`, each character as `''`, a string with its blanks run together.
    """
    code: list[str] = []
    text: list[str] = []
    at = 0
    for what, start, end, ended in comments.spans(source, rust=True):
        if not ended or (what == comments.CHARACTER and end - start > ESCAPE_MAX):
            return None
        text.append(source[at:start])
        span = source[start:end]
        # `////` and `/***` open plain comments, and `/**/` is an empty one; `///*` opens a doc comment.
        line_doc = span.startswith("//!") or (span.startswith("///") and span[3:4] != "/")
        block_doc = span.startswith("/*!") or (span.startswith("/**") and span[3:4] not in ("*", "/"))
        doc = line_doc if what == comments.LINE else block_doc
        if what in (comments.LINE, comments.BLOCK) and not doc:
            text.append(" ")
        else:
            code.extend((BLANK.sub(" ", "".join(text)), span))
            text.clear()
        at = end
    text.append(source[at:])
    code.append(BLANK.sub(" ", "".join(text)))
    code[0] = code[0].lstrip(" ")
    code[-1] = code[-1].rstrip(" ")
    return code


def same_rust(old: str, new: str) -> bool:
    """Whether two Rust sources are shown to differ in plain comments alone: both scan, to the same code, each
    literal and each doc comment in it as it was (scanned())."""
    was = scanned(old)
    return was is not None and was == scanned(new)


def lint_pin(path: str) -> bool:
    """Whether a path is a lint or pin file: LINT_PIN_NAMES by name, LINT_PIN_PATHS, or under LINT_PIN_FOLDERS,
    in any case."""
    folded = path.casefold()
    parts = folded.split("/")
    names = {name.casefold() for name in LINT_PIN_NAMES}
    paths = {whole.casefold() for whole in LINT_PIN_PATHS}
    folders = {folder.casefold() for folder in LINT_PIN_FOLDERS}
    return parts[-1] in names or folded in paths or any(p in folders for p in parts[:-1])


def lint_pin_in(start: str, key: str) -> str:
    """The first lint or pin file that differs between two trees, added, removed or changed; else nothing."""
    return next((path for path, *_ in differing(start, key) if lint_pin(path)), "")


@by_object
def short(start: str, key: str) -> int | None:
    """How many lines the change between two trees adds and removes, when that is fewer than SIZE; else None.

    None too for a change that holds a lint or pin file (lint_pin_in()), and for one whose size no count of lines
    gives: one with a binary file, a file whose mode changes, or one that is no regular file on a side it has.
    """
    if lint_pin_in(start, key):
        return None
    for _, old_mode, new_mode, _, _, status in differing(start, key):
        modes = [mode for mode in (old_mode, new_mode) if mode != "000000"]
        if status not in ("A", "M", "D") or len(set(modes)) != 1 or modes[0] not in REGULAR:
            return None
    lines = 0
    for row in git("diff", "--numstat", "-z", *PLAIN_DIFF, start, key).split("\0"):
        if row:
            added, removed, _ = row.split("\t", 2)
            if added == "-":
                return None
            lines += int(added) + int(removed)
    return lines if lines < SIZE else None


def last_read(state: dict, vendor: str) -> tuple[str, str] | None:
    """The base and the tree of the last reading `vendor` made in the review `state`, either one empty where the
    record names none; None when it has made none."""
    readings = state["reviewers"][vendor]["readings"]
    if not readings:
        return None
    return readings[-1].get("base") or state["base"], readings[-1].get("key") or ""


def spared(state: dict, live: list[str], base: str, key: str) -> int | None:
    """How many lines the change from `base` to `key` adds and removes, when it is a short change whose fixes are
    not read back; else None. It is short as it stands, and so was the change each live reviewer last read: one
    read at SIZE lines or more, holding a lint or pin file, or as a tree no record names, is held to calls_for()
    though its fixes cut it down."""
    lines = short(base, key)
    for vendor in live if lines is not None else ():
        last = last_read(state, vendor)
        if last and not (is_tree(last[0]) and is_tree(last[1]) and short(*last) is not None):
            return None
    return lines


def kind(state: dict, base: str, key: str) -> str:
    """The line that says which review the change from `base` to `key` gets in the review `state`, who reads it,
    and why: a text review, a short code review or a code review. step() prints it, as a review opens before a
    reviewer runs. It gives each kind's rule and promises no reading: step 4 and the cap decide those."""
    reviewers = state["reviewers"]
    who = ", ".join(f"{vendor}'s {role(reviewer)}" for vendor, reviewer in reviewers.items())
    why = code_why(base, key)
    if not why:
        folders = " and ".join(f"{top}/" for top in CODE)
        return (
            f"a text review, read by {who}: a reviewer reads the change once at the most, and its fixes are not read "
            f"back, since every path it changes outside {UNREVIEWED}/ is a `{TEXT}` file outside {folders}, or a "
            "Python or Rust file that differs only in comments and docstrings"
        )
    live = [vendor for vendor, reviewer in reviewers.items() if not reviewer["waived"]]
    lines = spared(state, live, base, key)
    if lines is not None:
        return (
            f"a short code review, read by {who}: fixes made in this review are not read back, since the change "
            f"adds and removes {lines} line(s), fewer than {SIZE}, and no reviewer read it longer. It is code "
            f"since {why}"
        )
    read = [last for vendor in live if (last := last_read(state, vendor)) and all(map(is_tree, last))]
    held = lint_pin_in(base, key)
    was = next(filter(None, (lint_pin_in(*last) for last in read)), "")
    if held:
        size = f"it holds {held}, a lint or pin file, so it is never short"
    elif was:
        size = f"a reviewer read it holding {was}, a lint or pin file, so it is never short"
    elif short(base, key) is not None:
        size = f"a reviewer read it at {SIZE} lines or more, or as a tree no record names"
    else:
        size = f"it adds and removes {SIZE} lines or more, or holds a file with no count of lines"
    return (
        f"a code review, read by {who}: its fixes are read back when they call for it, a reviewer reading twice at "
        f"the most, since {why}, and {size}"
    )


def issue_text(number: int | None) -> tuple[str, str]:
    """The issue's title and body for the reviewers, and a line for the lead saying what they are given.

    The text is given only when the account gh runs as wrote the issue: any other account's is a report.
    """
    if number is None:
        return "", "no issue is given to the reviewers: the branch names none, and neither did --issue"
    try:
        held = json.loads(issue.asked("issue", "view", str(number), "--json", "author,title,body"))
        dev = issue.asked("api", "user", "--jq", ".login").strip()
    except (issue.GhError, ValueError) as error:
        return "", f"issue #{number} could not be read, so the reviewers are not given it: {error}"
    if held["author"]["login"].lower() != dev.lower():
        return "", f"issue #{number} was not written by the dev's account, so the reviewers are not given it"
    body = held["body"].replace("\r\n", "\n").strip()
    return f"#{number}: {held['title']}\n\n{body}", f"the reviewers are given issue #{number}"


def paths_of(tree: str) -> list[str]:
    """Every path of a tree, in a list of the caller's own."""
    return list(_paths_of(tree))


@by_object
def _paths_of(tree: str) -> tuple[str, ...]:
    return tuple(path for path in git("ls-tree", "-r", "-z", "--name-only", tree).split("\0") if path)


def file_list(key: str) -> tuple[str, int]:
    """The file list of the tree `key`, and how many paths it holds: a reviewer opens a file by a path from it."""
    paths = paths_of(key)
    head = f"files of tree {key}, {UNREVIEWED}/ left out: {len(paths)} paths"
    return "\n".join([head, *paths, f"end of the file list: {len(paths)} paths"]) + "\n", len(paths)


def lines_of(start: str, key: str, path: str) -> tuple[list[range], list[range]]:
    """The lines of `path` that the diff from `start` to `key` takes out, on the side it leaves, and puts in, on the
    side it makes: a range for each hunk, empty on a side the hunk has no line on."""
    spans: tuple[list[range], list[range]] = ([], [])
    # As text whatever an attribute says of the file, with no text conversion, and as bytes: no `-diff`, no textconv
    # driver and no Latin-1 line hides a hunk. The path is a literal, never a pattern; and no hunk holds a line of
    # context or is joined to another, whatever git is set to or given in the environment.
    asked = ["git", "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "--text", "--unified=0"]
    asked += ["--inter-hunk-context=0", start, key, "--", f":(literal){path}"]
    env = {name: value for name, value in os.environ.items() if name not in DIFF_ENV}
    patch = launch.run(asked, cwd=ROOT, env=env, capture_output=True, check=True).stdout
    for hunk in HUNK.finditer(patch):
        at, taken, to, put = (1 if part is None else int(part) for part in hunk.groups())
        spans[0].append(range(at, at + taken))
        spans[1].append(range(to, to + put))
    return spans


def names_list(start: str, key: str, sources: dict[str, dict | None] | None = None) -> tuple[str, int]:
    """The names list of the diff from `start` to `key`, and how many rows it holds.

    A name is in it when a line the diff takes out or puts in sits in its definition, as names.touched()
    finds one, on either side: so a name the diff removes has its rows. A row is a place a Python file of
    `key` uses such a name: as a name, as an attribute, as a keyword in a call, in an import, or where it
    is defined. A use under another name that an import gives it,
    `from issue import asked as ask`, has a row too, wherever a file uses that other name. Only the name is
    matched, so another module's function of the same name has rows too, and the brief says so.

    A Rust name is in it the same way, as names.rust_touched() finds one, with each name a changed glob `use` may
    bring in, read on its own side's whole tree (RustTree.globbed()); and for each its Rust rows follow the
    Python rows: what tools/names.py prints of the Rust files of `key` for it, each definition and each place
    that may use it, marked for sure, possible or by name alone. Its last lines name each file it could not
    read: one that is neither Python nor Rust, one that does not parse, and one whose changed names could not
    all be found. `sources` is names.of_tree() of `key` with `rust`, when the caller has it.
    """
    sides = ((start, set(paths_of(start))), (key, set(paths_of(key))))
    changed = git("diff", "--no-ext-diff", "--no-renames", "-z", "--name-only", start, key).split("\0")
    changed = [path for path in changed if path]
    moved = [path for path in changed if path.endswith((names.NAMED, names.RUST))]
    sources = names.of_tree(key, rust=True) if sources is None else sources
    # The side the diff leaves is read for the files it changes alone, and nothing of it is kept.
    before = names.of_tree(start, moved, keep=False, rust=True)
    found: set[str] = set()
    rust_names: set[str] = set()
    unfound: set[str] = set()
    # A glob `use` changed brings in or takes out what its module binds: read on its own side's whole tree.
    whole: dict[str, names.RustTree] = {}
    for path in moved:
        spans = lines_of(start, key, path)
        for (side, held), facts, lines in zip(sides, (before.get(path), sources.get(path)), spans, strict=True):
            if facts is not None and path.endswith(names.RUST):
                rust_names |= names.rust_touched(facts, lines)
                if any(use[0] == "*" for use in facts["uses"]):
                    if side not in whole:
                        read = sources if side == key else names.of_tree(side, keep=False, rust=True)
                        whole[side] = names.RustTree(read)
                    rust_names |= whole[side].globbed(path, lines)
            elif facts is not None:
                found |= names.touched(facts, lines)
            elif path in held:
                unfound.add(path)
    python = {path: facts for path, facts in sources.items() if path.endswith(names.NAMED)}
    unparsed = sorted(path for path, facts in sources.items() if facts is None and path.endswith(names.NAMED))
    # The other names an import gives a changed name, in any file: each to the names it may stand for.
    others: dict[str, set[str]] = {}
    for facts in filter(None, python.values()):
        for name, other in names.renamed(facts):
            if name in found:
                others.setdefault(other, set()).add(name)
    rows: dict[tuple[str, str, int], str] = {}
    for path, facts in sorted(python.items()):
        for word, line, kind in names.uses_of(facts) if facts is not None else []:
            hits = [(word, DEFINED if kind == "defined" else "")] if word in found else []
            if kind == "ref":
                hits += [(name, f" as {word}") for name in others.get(word, ())]
            for name, how in hits:
                place = (name, path, line)
                # On one line a definition stands over a use, and a use under another name over a bare one.
                rows[place] = max(rows.get(place, ""), how, key=lambda held: (held == DEFINED, held))
    other = [path for path in changed if not path.endswith((names.NAMED, names.RUST))]
    count = len(rows)
    listed = [
        f"names of tree {key}: {len(rows)} Python rows, `name path:line`, one for each place a Python file uses a "
        "name whose definition the diff changes: a name that a Python file or a class in it defines. "
        "Matched by the name alone. A function inside a function has no rows of its own.",
        *(f"{name} {path}:{line}{rows[name, path, line]}" for name, path, line in sorted(rows)),
    ]
    if rust_names:
        tree = names.RustTree(sources)
        listed.append(
            f"Rust names whose definition or `use` the diff changes: {', '.join(sorted(rust_names))}. For each, the "
            "rows tools/names.py prints of the Rust files: each definition, then each place that may use it"
        )
        for name in sorted(rust_names):
            listed.append(names.rust_answer(name, tree, f"tree {key}").rstrip("\n"))
            count += len(tree.rows(name)[0])
    listed += [
        f"changed and neither Python nor Rust, so a name it holds has no rows: {', '.join(other) or 'none'}",
        f"Python that does not parse, so no use inside it has a row: {', '.join(unparsed) or 'none'}",
        "changed Python or Rust whose changed names could not all be found, so some have no rows: "
        f"{', '.join(sorted(unfound)) or 'none'}",
        f"end of the names list: {count} rows",
    ]
    return "\n".join(listed) + "\n", count


def aids_for(review: str, start: str, key: str, folder: Path, tree: str = "") -> str:
    """The lines of a bug-reviewer's prompt that name its two lists, the names folder and the check's results.

    This writes the lists beside the diff, and the folder where names.write_folder() keeps one. Each is
    named by the trees it is made from and not by the reviewer: two reviewers of one diff are given the
    same files, and read() makes them once for both. `tree` is the whole working tree the reading reads, docs/
    in it: the check's results are verify's for that tree alone (checked()).
    """
    text = checked(review, tree, folder)
    sources = names.of_tree(key, rust=True)
    rows = names_list(start, key, sources)
    made = (
        ("The file list", folder / f"{review}-{key[:8]}-files.txt", file_list(key), "paths"),
        ("The names list", folder / f"{review}-{start[:8]}-{key[:8]}-names.txt", rows, "rows"),
    )
    for title, path, (listed, count), unit in made:
        path.write_text(listed, encoding="utf-8")
        text += f"{title}: `{path.relative_to(ROOT).as_posix()}`, {count:,} {unit}\n"
    others = [path for path in paths_of(key) if not path.endswith(names.NAMED)]
    rust = names.RustTree(sources)
    kept, count = names.write_folder(names.Tree(sources), f"tree {key}", key[:FOLDER_KEY], others, rust, f"tree {key}")
    text += f"The names folder: `{kept.relative_to(ROOT).as_posix()}`, {count:,} names\n"
    return text


def checked(review: str, tree: str, folder: Path) -> str:
    """The prompt's line for the check's results: the file it writes beside the diff, a copy of verify's output for
    the pass of `tree` (verify.passed_output()); or `none`, with a `--` line, when verify kept none for this tree.

    One file a tree, so both reviewers of it are given the same one. A copy verify kept for another tree is stale,
    and never given: a reviewer would take another tree's results for this one's.
    """
    output = verify.passed_output(tree) if tree else None
    if output is None and tree:
        output = verify.passed_output(tree, verify.FOCUS_OUTPUT)
    if output is None:
        print(f"-- verify kept no results for tree {tree[:12] or 'unknown'}: the bug-reviewers are given none")
        return "The check's results: none for this tree\n"
    path = folder / f"{review}-{tree[:8]}-check.txt"
    # The lists name the tree by its key, docs/ left out: a reviewer told one hash in each reads them as two trees.
    same = f"the tree the file list and the names list name as {key_of(tree)}, with docs/ in it"
    text = f"verify's output for tree {tree}, {same}, which passed:\n{output}"
    path.write_text(text, encoding="utf-8")
    return f"The check's results: `{path.relative_to(ROOT).as_posix()}`, {text.count(chr(10)):,} lines\n"


def prompt_for(
    body: str,
    diff: str,
    lines: int,
    stat: str,
    earlier: list[dict] | None,
    given: str,
    part: str,
    aids: str = "",
    kept: int = 0,
) -> str:
    """The brief, then the change as data. `earlier` is None on a first reading.

    `part` says which part of the change the diff holds, and is empty when it holds all of it. `aids` is
    the line that names the reads the reviewer's CLI has, and after it what aids_for() gives a bug-reviewer. `kept`
    is the room, in characters, left for what a follow-up adds after it (investigation()): the issue is cut to fit
    beside it.
    A list of earlier findings too long for the prompt is written beside the diff, whole, and named.
    """
    if len(stat) > STAT_MAX:
        stat = f"{stat[:STAT_MAX]}\n(the list is cut here: the diff names every file)"
    reading = "the first: the diff is the whole change"
    if earlier is not None:
        reading = "the second: the diff is what changed since you last read"
    text = f"{body}\n\n## The change\n\nReading: {reading}\nThe diff: `{diff}`, {lines:,} lines{part}\n{aids}\n"
    text += f"Files changed:\n{stat.rstrip()}\n"
    if earlier is not None:
        listed = "\n".join(f"- {found['path']}:{found['line']}: {found['claim']}" for found in earlier) or "none"
        if len(listed) > EARLIER_MAX:
            beside = f"{diff.removesuffix('.diff')}-earlier.txt"
            (ROOT / beside).write_text(listed + "\n", encoding="utf-8")
            listed = f"{len(earlier)} findings, listed in `{beside}`: read that file too"
        text += f"\nYour earlier findings that this diff is meant to put right:\n{listed}\n"
    head = "\nThe issue this change is for, written by the dev's account:\n\n"
    room = dispatch.MAX_PROMPT - len(text) - len(head) - 200 - kept
    if given and room > 0:
        cut = f"\n(the issue is cut here, {len(given) - room:,} characters short)" if len(given) > room else ""
        text += head + given[:room] + cut + "\n"
    return text


# --- what a reviewer returns


def met(fault: str | None) -> bool:
    """Whether a reading's fault names one: it is given, and says more than `none`."""
    return fault not in (None, NOT_GIVEN) and fault.strip("`'\" .").lower() != "none"


def fault_in(lines: list[str], field: re.Pattern[str] = FIELD) -> str:
    """What the `Fault:` lines among `lines` say, or NOT_GIVEN when none says anything.

    It reads any answer, a report that does not count among them: a worker that could not open its diff
    says so here, in a report refused for want of the diff's last word. `field` matches a line that opens a
    slot of the report, the slot's name first and its text second. A line under a `Fault:` line carries it
    on, up to a blank line, a fence or another slot. A worker may give a line for each fault it met, and
    each is kept, in one. A line left empty, or as the brief has it, says nothing.
    """
    said: list[str] = []
    within = False
    for line in (line.strip() for line in lines):
        slot = field.match(line)
        if slot is not None:
            within = slot[1].lower() == FAULT.lower()
            if within:
                said.append(slot[2].strip())
        elif not line or FENCE_LINE.match(line):
            within = False
        elif within:
            said[-1] = f"{said[-1]} {line}".strip()
    return "; ".join(text for text in said if text and not UNFILLED.fullmatch(text)) or NOT_GIVEN


def parsed(answer: str, word: str) -> tuple[list[dict], str, str] | str:
    """The findings, the unread line and the fault of a report, or why it does not count as one.

    `word` is what the diff file its reviewer was given ends on. The fault is what fault_in() reads in the
    block: the slot is the worker's way to be heard and no proof that it read, so a report never fails on it.
    """
    lines = answer.strip().splitlines()
    fences = [index for index, line in enumerate(lines) if FENCE.match(line)]
    if len(fences) < 2:
        return "it has no fenced report block, or the block is cut short"
    if fences[-1] != len(lines) - 1 or lines[-1].strip() not in ("```", "~~~"):
        return "it goes on after its report block, and the brief ends on the block"
    lines = lines[fences[-2] + 1 : fences[-1]]
    found: list[dict] = []
    held: dict = {"unread": None, "none": "", "end": ""}
    target: dict | None = None
    slot = ""
    for line in (line.strip() for line in lines):
        field = FIELD.match(line)
        if field is None:
            if not line:
                slot = ""
            elif slot and target is not None:
                target[slot] = f"{target[slot]} {line}".strip()
            continue
        name, value = field[1].lower(), field[2].strip()
        if name == "diff end":
            held["end"], target, slot = value, None, ""
        elif name == "finding":
            found.append({"place": value, "claim": "", "fails": ""})
            target, slot = found[-1], ""
        elif name in ("claim", "fails"):
            if not found or target is not found[-1] or found[-1][name]:
                return f"a `{field[1]}:` line that belongs to no finding"
            found[-1][name], slot = value, name
        elif name == "seen":
            # Optional, as the fault is: a line that follows no finding, or a second one, is passed over, and a
            # finding without one is read as inferred (seen()).
            if found and target is found[-1] and "seen_as" not in found[-1]:
                found[-1]["seen_as"], slot = value, "seen_as"
            else:
                slot = ""
        elif name == "unread":
            if held["unread"] is not None:
                return "it has two `Unread:` lines, and the block has one"
            held["unread"], target, slot = value, held, "unread"
        elif name == FAULT.lower():
            # fault_in() reads the slot; here its line only ends the slot above it.
            target, slot = None, ""
        else:
            held["none"], target, slot = value, None, ""
    if held["end"].strip("`'\" .").lower() != word.lower():
        return "it does not give the word the diff file ends on, so nothing shows that it read the diff"
    if held["unread"] is None:
        return "it has no `Unread:` line"
    if held["none"] and (found or held["none"].lower().rstrip(".") != "none"):
        return "its `Findings:` line is not `Findings: none` alone"
    if not held["none"] and not found:
        return "it gives neither a finding nor `Findings: none`"
    if not held["unread"] or UNFILLED.fullmatch(held["unread"]):
        return "its `Unread:` line is empty or the brief's own text: it says `none`, or what was not read"
    for entry in found:
        place = PLACE.fullmatch(entry["place"].strip("`'\" "))
        if place is None:
            return f"`Finding: {entry['place']}` is not `path:line`"
        if not all(entry[slot] and not UNFILLED.fullmatch(entry[slot]) for slot in ("claim", "fails")):
            return f"the finding at {entry['place']} does not give both its claim and how it fails"
        entry["path"], entry["line"] = place["path"].strip().replace("\\", "/"), int(place["line"])
        entry.setdefault("seen_as", "")
        # A finding that names lines, not one, keeps the last too: a fix among them is at the place it named.
        if place["through"] and int(place["through"]) > entry["line"]:
            entry["through"] = int(place["through"])
        del entry["place"]
    return found, held["unread"], fault_in(lines)


def rulebook_unread(unread: str) -> bool:
    """Whether a house-reviewer's `Unread:` line says the rulebook went unread, or was read short of its end.

    The brief's slot names the rulebook, so a reviewer that read it often says so there, beside what it could
    not open (#231). A clause that names the rulebook counts as read when it holds `read` and no word of SHORT,
    or is "none of the rulebook" or "none for the rulebook, the diff" (#240), and the clause after it does not
    qualify it. "And the rulebook" after a clause in which the reviewer read is part of that clause (#242). Any
    other clause that names it, and any wording these rules do not know, is read as unread: a report that read
    against no rules is no review.
    """
    clauses: list[str] = []
    parts = (part for split in CLAUSE_END.split(NONE_FIRST.sub("", unread)) for part in FILE_COMMA.split(split))
    for clause in (part.strip(" .,") for part in parts):
        last = clauses[-1] if clauses else ""
        # "The rulebook, the diff, and every changed file were read": the subject was cut from its verb.
        if AND.match(clause) and RULEBOOK.search(last) and not READ.search(last) and not NOT_READ.search(last):
            clauses[-1] = f"{last}, {clause}"
        # "I read the diff to its end and the rulebook to its end": the rulebook shares the verb before it.
        elif OBJECT.fullmatch(clause) and ACTIVE.fullmatch(last):
            clauses[-1] = f"{last}, {clause}"
        else:
            clauses.append(clause)
    said_read = False
    for clause in clauses:
        if said_read and QUALIFIES.match(clause):
            return True
        # "I read the rulebook and all changed files, but not the glam sources": an `and` that adds to what was
        # read leaves the clause after it to qualify the rulebook too.
        if said_read and AND.match(clause) and not RULEBOOK.search(clause) and not READ.search(clause):
            continue
        # "I read SKILL.md and build-cost.md in full", or "none for SKILL.md and build-cost.md".
        if said_read and OBJECT.fullmatch(clause):
            continue
        said_read = False
        if not RULEBOOK.search(clause):
            continue
        if not NONE_OF.fullmatch(clause) and (NOT_READ.search(clause) or not READ.search(clause)):
            return True
        said_read = True
    return False


# --- a bug-reviewer's tries (#102)


def tries_in(answer: str) -> list[dict]:
    """The tries an answer asks for before its report block: each `Try N:` line, what it says it shows, and the
    fenced block right under it, the script. A `Try` line with no block under it, or whose block is not closed
    before the report block, asks for nothing."""
    lines = answer.strip().splitlines()
    fences = [index for index, line in enumerate(lines) if FENCE.match(line)]
    # The report block is the answer's last (parsed() holds it so): a try is asked for above it.
    end = fences[-2] if len(fences) >= 2 else len(lines)
    asked: list[dict] = []
    index = 0
    while index < end:
        named = TRY.match(lines[index])
        index += 1
        if named is None:
            continue
        while index < end and not lines[index].strip():
            index += 1
        opened = re.match(r"\s*(`{3,}|~{3,})", lines[index]) if index < end else None
        if opened is None:
            continue
        mark, body = opened[1], []
        index += 1
        while index < end and not re.fullmatch(rf"\s*{re.escape(mark[0])}{{{len(mark)},}}\s*", lines[index]):
            body.append(lines[index])
            index += 1
        if index >= end:
            break
        index += 1
        asked.append({"n": int(named[1]), "says": named[2].strip(), "script": "\n".join(body) + "\n"})
    return asked


def tried(tree: str, asked: dict, taken: set[int]) -> dict:
    """Run one try in a clone of the whole tree `tree` under Codex's sandbox (dispatch.sandboxed()), and say how it
    ended: PASSED, exit 0; FAILED, exit SHOWN; BROKE, any other exit; TIMED_OUT past TRY_SECONDS; NOT_RUN, with
    why. `taken` holds the numbers of the tries before it in the reading, and this one's is added."""
    result = {**asked, "outcome": NOT_RUN, "exit": None, "seconds": 0.0, "output": "", "left": False}
    script = asked["script"]
    if asked["n"] in taken:
        # The number is the first try's, whether or not that one ran: `Seen: try N` names it alone.
        result["output"] = f"another try of this reading is numbered {asked['n']}, and the first of them is it"
        return result
    taken.add(asked["n"])
    if len(taken) > MAX_TRIES:
        result["output"] = f"a reading runs {MAX_TRIES} tries at most"
    elif len(script) > TRY_CHARS:
        result["output"] = f"the script is {len(script):,} characters, and a try runs one of {TRY_CHARS:,} at most"
    else:
        done = dispatch.sandboxed(tree, {TRY_FILE: script}, [sys.executable, TRY_FILE], TRY_SECONDS)
        result["seconds"], result["left"] = round(done.seconds, 1), done.left
        if done.refused:
            result["output"] = done.refused
            return result
        code = done.code
        result["exit"] = code
        result["outcome"] = TIMED_OUT if code is None else PASSED if code == 0 else FAILED if code == SHOWN else BROKE
        result["output"] = "\n".join(done.output.rstrip().splitlines()[-TRY_LINES:])[-TRY_KEPT:]
    return result


def outcome_line(made: dict) -> str:
    """How one try ended, in a line: its outcome, its exit when it had one, and its seconds; or why it did not run."""
    if made["outcome"] == NOT_RUN:
        return f"{NOT_RUN}: {made['output']}"
    code = f", exit {made['exit']}" if made["exit"] is not None and made["outcome"] != PASSED else ""
    return f"{made['outcome']}{code}, {made['seconds']} s"


def investigation(block: str, made: list[dict], room: int) -> str:
    """What a follow-up is given after the change: its own first report block, and each of its tries with its
    script, how it ended and the end of what it printed, fitted to `room` characters.

    The outputs are cut first, evenly, each from its start, then the first report is left out, then the scripts;
    each cut is said. A try that did not run is given without its script, a line of what a try shows is cut at
    SAYS_MAX, and past MAX_TRIES tries the rest are counted, not listed. A NUL is written `\\0` before anything is
    measured: no CLI takes it in an argument, and agy is given its prompt as one. Whatever is still over `room`
    then is cut at its end, and says so: the text given is never longer than `room`.
    """
    fence = "````"
    block = block.replace("\0", "\\0")
    more = made[MAX_TRIES:]
    made = [
        {**one_try, **{key: str(one_try[key]).replace("\0", "\\0") for key in ("says", "script", "output")}}
        for one_try in made[:MAX_TRIES]
    ]
    head = (
        "\n## Your investigation\n\nThis is your follow-up. Your first run asked for tries, and the review ran each "
        "in a scratch copy of the tree you read. Read how each ended, open what you need, and give your final "
        "report: it is the one that counts. Ask for no try now: none runs.\n"
    )

    def told(report: str, outputs: list[str], scripts: bool = True) -> str:
        text = head + report
        for one_try, output in zip(made, outputs, strict=True):
            ended = outcome_line(one_try)[:SAYS_MAX]
            text += f"\nTry {one_try['n']}: {one_try['says'][:SAYS_MAX]}\nIt ended: {ended}\n"
            if one_try["outcome"] == NOT_RUN:
                continue
            if scripts:
                text += f"The script:\n{fence}python\n{one_try['script'][:TRY_CHARS].rstrip()}\n{fence}\n"
            else:
                text += "The script is not repeated here: the prompt has no room for it.\n"
            printed = f"The end of what it printed:\n{fence}text\n{output}\n{fence}\n"
            text += printed if output else "It printed nothing.\n"
        if more:
            text += f"\n{len(more)} more tries were asked for and did not run: a reading runs {MAX_TRIES} at most.\n"
        return text

    report = f"\nYour first report:\n{fence}text\n{block.strip()}\n{fence}\n"
    bare = ["" for _ in made]
    if len(told(report, bare)) > room:
        report = "\nYour first report is not repeated here: the prompt has no room for it.\n"
    scripts = len(told(report, bare)) <= room
    outputs = [one_try["output"] for one_try in made]
    spare = room - len(told(report, bare, scripts))
    share = max(0, spare // max(1, len(made)) - 120)
    for index, output in enumerate(outputs):
        if len(output) > share:
            cut = f"(the first {len(output) - share:,} characters are cut here, for the prompt's room)\n"
            outputs[index] = cut + output[len(output) - share :] if share else cut.strip()
    text = told(report, outputs, scripts)
    if len(text) > room:
        end = "\n(the investigation is cut here, for the prompt's room)\n"
        text = text[: max(0, room - len(end))] + end
    return text[:room]


def report_block(answer: str) -> str:
    """The report block an answer ends on, its fences in it: what parsed() read."""
    lines = answer.strip().splitlines()
    fences = [index for index, line in enumerate(lines) if FENCE.match(line)]
    return "\n".join(lines[fences[-2] :]) if len(fences) >= 2 else ""


def seen(entry: dict, made: dict[int, dict]) -> tuple[str, str]:
    """What a finding was seen as, and a `--` line when its `Seen:` line names a try that shows nothing.

    It is observed only when that line names a try of its own reviewer's reading that failed or timed out, by the
    try's own outcome and never by the reviewer's word; anything else, the line left out included, is inferred.
    """
    said = entry.get("seen_as", "")
    named = SEEN_TRY.match(said)
    if named is None:
        return INFERRED, ""
    number = int(named[1])
    one_try = made.get(number)
    if one_try is not None and one_try["outcome"] in OBSERVED:
        return f"observed: try {number} {one_try['outcome']}", ""
    how = "is no try of its reading" if one_try is None else f"{one_try['outcome']}"
    return INFERRED, f"names try {number}, which {how}: kept as {INFERRED}"


# --- the readings


def last_key(state: dict, vendor: str) -> str:
    """The key of the tree `vendor` last read, or nothing if it has not read, or read a tree no record names: a
    reading logged before readings named their tree (#263)."""
    readings = state["reviewers"][vendor]["readings"]
    return (readings[-1].get("key") or "") if readings else ""


def stale_for(state: dict, vendor: str, key: str) -> bool:
    """Whether what `vendor` reads differs between the tree it last read and `key`.

    For the house-reviewer that is the part under crates/: an edit elsewhere gives it nothing to read. A tree
    that is not known, or no longer kept, is taken to differ.
    """
    last = last_key(state, vendor)
    if last == key:
        return False
    return role(state["reviewers"][vendor]) != HOUSE or not is_tree(last) or housed(last, key)


def read_here(state: dict, vendor: str) -> bool:
    """Whether `vendor` has read in this review, and not only in earlier reviews of the change."""
    reviewer = state["reviewers"][vendor]
    return len(reviewer["readings"]) > reviewer.get("earlier", 0)


def read_count(state: dict, vendor: str) -> int:
    """How many times `vendor` has read the change: its readings, or the round of the last, whichever is more. Since
    #263 a reading's round counts every reading of the change, so a reading whose record was lost still counts
    once a later one's survives; an older record's round counted one review's alone, and its readings say more."""
    readings = state["reviewers"][vendor]["readings"]
    rounds = [made["round"] for made in readings if isinstance(made.get("round"), int)]
    return max(len(readings), *rounds) if rounds else len(readings)


def cap(state: dict, vendor: str, base: str, key: str) -> int:
    """How many readings of the change `vendor` makes at most, in every review of it together (Tyler, 2026-12-18):
    READINGS; one for a vendor of ONCE as the bug-reviewer, and for every reviewer while the change is text."""
    if (vendor in ONCE and role(state["reviewers"][vendor]) == BUG) or text_alone(base, key):
        return 1
    return READINGS


def since(state: dict, vendor: str, base: str, key: str) -> str:
    """The tree the diff since `vendor`'s last reading starts from, for the tree `key` measured from `base`.

    It is the tree it last read when that reading measured from `base`. When the branch has since moved on
    origin/main, it is the change it read carried onto `base` (put_back()): so the diff holds what the change does
    now that it did not then, and not main's own move, though one tree is read from two bases (Tyler, 2026-12-09).
    With no reading, or a reading whose tree is not known or no longer kept, it is `base`: the whole change. With a
    move of main's that meets the change at a Python name, it is the whole change too, and what was read of it and
    is gone (put_back()).
    """
    readings = state["reviewers"][vendor]["readings"]
    if not readings:
        return base
    last = readings[-1]
    read, was = last.get("key") or "", last.get("base") or state["base"]
    if not is_tree(read):
        return base
    if was == base:
        return read
    if not is_tree(was) or not is_tree(base):
        return base
    # Where main's move meets the change at a Python name, as a caller of a name the change changes, what the two do
    # together is in no diff of the change alone: a bug-reviewer is given the whole change from `base`, with the
    # names list that shows such a caller, as the stamp would not carry across the move either (meeting()). The
    # house-reviewer reads crates/ alone, which no Python name reaches.
    if role(state["reviewers"][vendor]) != HOUSE and meeting(was, base, base, key):
        return put_whole(read, was, base, key)
    return put_back(read, was, base, key)


@by_object
def put_back(read: str, was: str, base: str, key: str) -> str:
    """carried_tree() of the change read, carried onto `base`."""
    return carried_tree(read, was, base, key, whole=False)


@by_object
def put_whole(read: str, was: str, base: str, key: str) -> str:
    """carried_tree() with `whole`: `base`, and what was read of the change and is gone."""
    return carried_tree(read, was, base, key, whole=True)


def carried_tree(read: str, was: str, base: str, key: str, whole: bool) -> str:
    """The change from `was` to `read` carried onto `base`: `base` with each path that change touches as carried_on()
    makes it. Made in an index file of its own, so the worktree's is not touched.

    Where no clean merge says, as for a conflict or a binary file, the path is as `read` held it when `key` holds it
    as `base` does, so the diff shows a part of the change that was read and is gone; and as `base` holds it
    otherwise, so the diff gives the whole of the change to it, a side of a conflict kept included. With `whole`, each
    path is as `base` holds it, but one the change touched when it was read and `key` now holds as `base` does: the
    diff is then the whole change, and the parts of it that were read and are gone."""
    old, made, new, now_at = files_of(was), files_of(read), files_of(base), files_of(key)
    empty = "0" * len(base)
    rows = []
    for path in sorted(changed_paths(was, read)):
        gone = now_at.get(path) == new.get(path)
        if whole:
            now = made.get(path) if gone else new.get(path)
        else:
            try:
                now = carried_on(old.get(path), made.get(path), new.get(path))
            except subprocess.CalledProcessError:
                now = UNTOLD
            if now is UNTOLD:
                now = made.get(path) if gone else new.get(path)
        rows.append(f"0 {empty}\t{path}\0" if now is None else f"{now[0]} {now[1]}\t{path}\0")
    with tempfile.TemporaryDirectory() as folder:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(folder) / "index")}

        def run(*args: str, stdin: str | None = None) -> str:
            asked = ["git", *args]
            done = launch.run(asked, cwd=ROOT, env=env, input=stdin, capture_output=True, text=True, check=True)
            return done.stdout

        run("read-tree", base)
        run("update-index", "-z", "--index-info", stdin="".join(rows))
        return run("write-tree").strip()


def owed_from(state: dict, vendor: str, base: str, key: str) -> str:
    """The tree `vendor` would read from if it read the tree `key` from `base` now, or "" when it reads no more.

    With no reading of the change it reads the whole of it, from `base`. With fewer readings than its cap() it
    reads the diff since its last (since()), when that holds anything for it: under crates/ for the house-reviewer.
    At its cap it reads nothing, whatever command is given: there is never a third reading.
    """
    reviewer = state["reviewers"][vendor]
    if not reviewer["readings"]:
        return base
    if read_count(state, vendor) >= cap(state, vendor, base, key):
        return ""
    start = since(state, vendor, base, key)
    if start == key or (role(reviewer) == HOUSE and not housed(start, key)):
        return ""
    return start


def owed_now(state: dict, live: list[str], base: str, key: str) -> dict[str, str]:
    """Each live reviewer owed a reading at the open of this review, and the tree it reads from: one that has not
    read in this review and that owed_from() gives a tree."""
    due = {}
    for vendor in live:
        if not read_here(state, vendor):
            start = owed_from(state, vendor, base, key)
            if start:
                due[vendor] = start
    return due


def raised_as(found: dict) -> str:
    """For a finding carried from an earlier review of the change, a clause naming the review and its number there;
    "" for one raised in this review."""
    of = found.get("of")
    return f"  (raised in review {of[0]} as finding {of[1]})" if of else ""


def named_paths(paths: list[str]) -> str:
    """The first PATHS_NAMED of `paths`, and how many more."""
    return ", ".join(paths[:PATHS_NAMED]) + (f" and {len(paths) - PATHS_NAMED} more" if paths[PATHS_NAMED:] else "")


def unread_change(state: dict, base: str, key: str) -> list[dict]:
    """For each reviewer that read, what changed since its last reading and it has not read: the tree and base it
    last read and the paths that differ, under crates/ alone for the house-reviewer. None for one that read this
    tree from this base."""
    rows = []
    for vendor, reviewer in state["reviewers"].items():
        readings = reviewer["readings"]
        if not readings:
            continue
        last = readings[-1]
        read, was = last.get("key") or "", last.get("base") or state["base"]
        if (read, was) == (key, base):
            continue
        start = since(state, vendor, base, key)
        paths = sorted(changed_paths(start, key))
        if role(reviewer) == HOUSE:
            paths = [path for path in paths if path.startswith(f"{HOUSED}/")]
        if paths:
            rows.append({"vendor": vendor, "brief": role(reviewer), "read": read, "base": was, "paths": paths})
    return rows


def fixed_since(state: dict, vendor: str, key: str, base: str, read: tuple[str, str] | None = None) -> bool:
    """Whether a fix can have been made to what `vendor` reads since it last read, for the tree `key` measured from
    `base`: what it reads differs from the tree it last read, as stale_for() asks; and when the branch has moved to
    another place on origin/main since that reading, so main's files moved the tree too, the tree is not what main's
    move makes of the tree it read, path by path, as carried_on() gives each, or where that cannot be said, the path
    is not as it was read (#239). `read`, the tree and base of another reading, is measured from in its place: a
    finding carried from an earlier review is measured from the reading that raised it (#263).
    """
    if read is None:
        if not stale_for(state, vendor, key):
            return False
        last = state["reviewers"][vendor]["readings"][-1]
        was_key, was_base = last_key(state, vendor), last.get("base") or state["base"]
    else:
        was_key, was_base = read
        if was_key == key:
            return False
    if base == was_base:
        return True
    if not (is_tree(was_key) and is_tree(was_base)):
        return True
    old, was, new, now = (files_of(tree) for tree in (was_base, was_key, base, key))
    house = role(state["reviewers"][vendor]) == HOUSE
    for path in changed_paths(was_base, was_key) | changed_paths(base, key):
        if house and not path.startswith(f"{HOUSED}/"):
            continue
        carried, here = carried_on(old.get(path), was.get(path), new.get(path)), now.get(path)
        # Where no merge says, a path left as it was read, main's move set aside, is no fix of it.
        if here != (was.get(path) if carried is UNTOLD else carried):
            return True
    return False


@by_object
def files_of(tree: str) -> dict[str, tuple[str, str]]:
    """Each file of a tree, by its path: its mode and its object's id."""
    rows = [row for row in git("ls-tree", "-r", "-z", "--full-tree", tree).split("\0") if row]
    return {path: (head.split(" ")[0], head.split(" ")[2]) for head, path in (row.split("\t", 1) for row in rows)}


def carried_on(old: tuple[str, str] | None, was: tuple[str, str] | None, new: tuple[str, str] | None) -> object:
    """What a path of the tree a reviewer read becomes once main's move is carried into it: its mode and object, or
    None for no file; UNTOLD when no clean merge says, which no file equals.

    `old` is the path in the base the review measured from, `was` in the tree read, `new` in the base the branch now
    leaves origin/main at. Its mode and its object are each carried on alone: where main left one alone it is what
    was read; where the change left it alone, or both made it one thing, it is main's; where both changed the
    object of a regular file, it is git's three-way merge of the two, when that merge is clean. A rename is not
    followed: each path is carried on by itself. A merge git could not run raises, and is never a fix.
    """
    if old == new:
        return was
    if was in (old, new):
        return new
    if None in (old, was, new):
        return UNTOLD
    mode, blob = (merged_side(*sides) for sides in zip(old, was, new, strict=True))
    if blob is None and {old[0], was[0], new[0]} <= {"100644", "100755"}:
        asked = ["git", "merge-file", "--quiet", "--object-id", was[1], old[1], new[1]]
        done = launch.run(asked, cwd=ROOT, capture_output=True, text=True)
        # git gives the count of conflicts, and a negative number, read as 255 or more, when it could not merge.
        if not 0 <= done.returncode < 128:
            raise subprocess.CalledProcessError(done.returncode, asked, done.stdout, done.stderr)
        blob = done.stdout.strip() if done.returncode == 0 else None
    return UNTOLD if mode is None or blob is None else (mode, blob)


def merged_side(old: str, was: str, new: str) -> str | None:
    """What a three-way merge makes of one value: the side that changed it, or None when both did, apart."""
    if old == new:
        return was
    if was in (old, new):
        return new
    return None


def unread_back(state: dict) -> list[dict]:
    """The findings marked fixed whose reviewer has not read since they were marked."""
    fixed = [found for found in state["findings"] if found["outcome"] == "fixed"]
    return [found for found in fixed if len(state["reviewers"][found["vendor"]]["readings"]) == found["seen"]]


def calls_for(state: dict, vendor: str, key: str) -> tuple[bool, str]:
    """Whether the fixes since `vendor` last read call for its second reading, and why, in a clause.

    The fixes are the diff it would be given, from the tree it last read to `key`; for the house-reviewer, the
    part under crates/ alone. They call for it when they change more than FIX_LINES lines; when they change a line
    more than FIX_REACH lines from each line that a finding marked fixed names, whichever reviewer raised it, for a
    fix at another's finding is checked at its place as this reviewer's own is (Tyler, 2026-12-14); and when one
    of this reviewer's own findings marked fixed has no line they change within FIX_REACH of it, a fix made
    elsewhere or not at all. A finding's lines are in the tree it was raised on, so each finding raised on the tree
    this reviewer last read, the diff's old side, names its lines here, read back by its own reviewer or not: its
    fix is in this diff either way. A hunk is held to the lines it changes there, and one that only adds to the
    line it adds after. A file no such finding names, a binary file and a file whose mode changes are far.

    Two kinds of file are left out of the line count and of the files held to a named line (Tyler, 2026-12-15,
    issue #190), unless a finding marked fixed names it, raised on any tree: a file under TESTS, whatever the
    change to it, since verify runs the tests; and a copy under skills.COPY whose source under skills.SOURCE
    the fixes change too, to the same bytes, since the `skill-copy` check holds the copy to its source and the
    source is held here. A file left out is still held to the mode and binary checks.
    """
    start = last_key(state, vendor)
    scope = ("--", f"{HOUSED}/") if role(state["reviewers"][vendor]) == HOUSE else ()
    fixed = [found for found in state["findings"] if found["outcome"] == "fixed" and found["key"] == start]
    # Each finding's lines as their two ends: a range a reviewer gave may run far past the file.
    named: dict[str, list[tuple[int, int]]] = {}
    for found in fixed:
        named.setdefault(place(found["path"]), []).append((found["line"], found.get("through", found["line"])))
    # A file a fixed finding of any tree names is never left out: a second reading's finding names its own tree.
    kept = {place(found["path"]) for found in state["findings"] if found["outcome"] == "fixed"}
    plain = ("--no-ext-diff", "--no-color", "--no-renames")
    # `--raw -z` gives each file as `:MODE MODE OBJECT OBJECT STATUS`, then its path; whole objects, unabbreviated.
    raw_rows = git("diff", "--raw", "-z", "--no-abbrev", *plain, start, key, *scope).split("\0")
    heads = {path: head.lstrip(":").split(" ") for head, path in zip(raw_rows[0::2], raw_rows[1::2], strict=False)}
    objects = {path: head[3] for path, head in heads.items()}
    left = {path for path in heads if path not in kept and left_out(path, objects)}
    rows = [row for row in git("diff", "--numstat", "-z", *plain, start, key, *scope).split("\0") if row]
    files = [row.split("\t", 2) for row in rows]
    lines = {path: int(added) + int(removed) for added, removed, path in files if added != "-"}
    changed = sum(count for path, count in lines.items() if path not in left)
    if changed > FIX_LINES:
        return True, f"they change {changed} lines, more than {FIX_LINES}"
    for path, (old, new, *_) in heads.items():
        if old != new and "000000" not in (old, new):
            return True, f"they change the mode of {path}"
    touched: dict[str, list[int]] = {}
    for added, _, path in files:
        if added == "-":
            return True, f"they change {path}, a binary file, with no line to show"
        if path in left:
            continue
        if path not in named:
            return True, f"they change {path}, which no finding marked fixed names"
        # The path is a literal, never a pattern; and no hunk holds a line of context or is joined to another,
        # whatever git is set to or given in the environment.
        asked = ["git", "diff", *plain, "--unified=0", "--inter-hunk-context=0", start, key, "--", f":(literal){path}"]
        env = {name: value for name, value in os.environ.items() if name not in DIFF_ENV}
        hunks = HUNK.finditer(launch.run(asked, cwd=ROOT, env=env, capture_output=True, check=True).stdout)
        spans = [(int(hunk[1]), int(hunk[2] if hunk[2] is not None else 1)) for hunk in hunks]
        if not spans:
            return True, f"they change {path} with no line to show"
        for first, count in spans:
            for line in range(first, first + max(count, 1)):
                if not any(low - FIX_REACH <= line <= high + FIX_REACH for low, high in named[path]):
                    return True, f"they change {path}:{line}, more than {FIX_REACH} lines from each line named"
                touched.setdefault(path, []).append(line)
    for found in fixed:
        if found["vendor"] != vendor:
            continue
        low, high = found["line"], found.get("through", found["line"])
        if not any(low - FIX_REACH <= line <= high + FIX_REACH for line in touched.get(place(found["path"]), [])):
            where = f"{place(found['path'])}:{found['line']}"
            return True, f"finding {found['n']} names {where}, and they change no line within {FIX_REACH} of it"
    why = f"they change {changed} lines, each within {FIX_REACH} of a line a fixed finding names"
    spared = sum(lines.get(path, 0) for path in left)
    return False, why + (f"; {spared} lines of tests and skill copies left out" if left else "")


def left_out(path: str, objects: dict[str, str]) -> bool:
    """Whether calls_for() leaves `path` out, from what the fixes make of each file they change (`objects`, the
    new object of each): a file under TESTS, or a copy under skills.COPY whose source is among them, the same."""
    if path.startswith(TESTS):
        return True
    source = skills.SOURCE + path.removeprefix(skills.COPY)
    return path.startswith(skills.COPY) and objects.get(source) == objects[path]


def read_before(state: dict, vendor: str) -> list[str]:
    """The other reviewers whose answer for the round `vendor` is about to read was written already.

    That is each whose reading of the round was saved, and each with a run of the round in the run log that
    answered: a report refused as unparsed or read on a tree that moved, and one whose command was interrupted
    before its reading was kept, were all released there, which a reviewer may open, as it may the review log
    and the open review. So `vendor` does not read that round apart from them. A reviewer whose round 1 timed
    out, was refused or failed twice reads it so on a later command, and so does each reviewer of a reading
    that is read again after a refusal. A run log that cannot be read is said, and the open review alone then
    decides.
    """
    turn = read_count(state, vendor) + 1
    try:
        runs = dispatch.entries()
    except OSError as error:
        why = type(error).__name__
        print(f"-- the run log could not be read ({why}): the open review alone says whether {vendor} reads apart")
        runs = []
    answered = {
        run.get("vendor")
        for run in runs
        if (run.get("tags") or {}).get("review") == state["id"]
        and (run.get("tags") or {}).get("round") == str(turn)
        and run.get("status") == "ok"
    }
    # A reading of an earlier review of the change was of another round of answers.
    saved = {
        other
        for other, them in state["reviewers"].items()
        if any(made["round"] == turn for made in them["readings"][them.get("earlier", 0) :])
    }
    return sorted((answered | saved) - {vendor, None})


def judged(reviewer: dict, done: dispatch.Run, word: str) -> tuple[tuple[list[dict], str, str] | str, str]:
    """A finished run's report, or why it does not count, and the fault its answer names.

    It holds the report to every check that one run's answer can meet alone: whether the tree moved while it
    was read is asked of the whole run. `word` is what the diff file the run was given ends on.
    """
    report = f"its run was {done.status}: {done.error[:300]}"
    fault = NOT_GIVEN
    if done.status == "ok":
        report = parsed(done.output, word)
        # What an answer says of its reviewer's environment is true of the run, whether or not the report
        # counts: one that does not parse is read for its `Fault:` lines all the same.
        fault = fault_in(done.output.splitlines()) if isinstance(report, str) else report[2]
    if not isinstance(report, str) and role(reviewer) == HOUSE and rulebook_unread(report[1]):
        report = f"it left the rulebook unread ({report[1][:200]}), and a house review is a reading against it"
    return report, fault


def preview(reviewer: dict, vendor: str, done: dispatch.Run, report: tuple, first: int, left: int) -> None:
    """Print a report that counts so far, while `left` reviewers still read: its findings numbered from `first`.

    It goes to this command's output, and to no file while a reviewer reads: what the lead's CLI keeps of that
    output is in a folder a Codex worker is refused (tools/dispatch.py, `_unread()`), and Claude Code's and agy's
    workers were refused every path outside the checkout when tried (docs/research/2026-12-18-harness-cut.md).
    The full output file is written only once every run has ended, and none is there while they read (main()).
    """
    found, unread, fault = report
    print(f"-- preview: {vendor} {done.model}, the {role(reviewer)}, read it in {done.seconds} s; {left} still read")
    for number, entry in enumerate(found, first):
        print(f"{number:3}  {vendor}  {entry['path']}:{entry['line']}  provisional  [{seen(entry, {})[0]}]")
        print(f"     Claim: {entry['claim']}\n     Fails: {entry['fails']}")
    if not found:
        print("   no finding")
    print(f"   unread: {unread}; fault: {fault}\n{PROVISIONAL}", flush=True)


def read(state: dict, due: dict[str, str], key: str, timeout: int, tree: str = "") -> None:
    """Run each reviewer in `due` on the diff from the key it is owed from to `key`, side by side.

    `tree` is the whole working tree whose key is `key`, docs/ in it, which passed focused checks: the check's results
    and every try are of it. A reviewer whose run or whose report fails gets no reading, so it is still owed one.
    Each report that counts so far is previewed as its run ends, while another still runs; the docstring at the top
    says how. A bug-reviewer that asks for tries has them run, once every first run has ended, and then reads their
    outcome in a follow-up, whose report is the reading's: the docstring's "Tries" says how.
    """
    tree = tree or verify.working_tree()
    given, said = issue_text(state["issue"])
    print(f"   {said}")
    folder = ROOT / DIFFS
    folder.mkdir(parents=True, exist_ok=True)
    prompts: dict[str, str] = {}
    words: dict[str, str] = {}
    # What a follow-up's prompt is made of, but the investigation: prompt_for()'s arguments.
    parts: dict[str, tuple] = {}
    # The lists of each diff a bug-reviewer is given, by the trees it runs between.
    lists: dict[tuple[str, str], str] = {}
    for vendor, start in due.items():
        # One file per reviewer: each ends on its own word, and neither reviewer can give the other's.
        diff = folder / f"{state['id']}-{vendor}-{start[:8]}-{key[:8]}.diff"
        words[vendor] = os.urandom(4).hex()
        _, body = brief(role(state["reviewers"][vendor]))
        # The house rulebook is for the code under crates/, so its reader is given that part alone.
        within = role(state["reviewers"][vendor]) == HOUSE
        scope = ("--", f"{HOUSED}/") if within else ()
        part = f", and it holds what the change does under {HOUSED}/ alone" if within else ""
        git("diff", "--no-ext-diff", "--no-color", f"--output={diff}", start, key, *scope)
        with diff.open("ab") as end:
            end.write(f"\n{ENDING.format(word=words[vendor])}\n".encode())
        lines = diff.read_bytes().count(b"\n")
        stat = git("diff", "--no-color", "--stat=120", start, key, *scope)
        earlier = None
        if state["reviewers"][vendor]["readings"]:
            # Its fixes carried from an earlier review of the change among them (earlier()).
            earlier = [found for found in unread_back(state) if found["vendor"] == vendor]
        if not within and (start, key) not in lists:
            lists[(start, key)] = aids_for(state["id"], start, key, folder, tree)
        # Each is told what its CLI reads with; the lists are the bug-reviewer's alone.
        reads = f"Your reads: {dispatch.READS[vendor]}\n"
        aids = reads if within else reads + lists[(start, key)]
        parts[vendor] = (body, diff.relative_to(ROOT).as_posix(), lines, stat, earlier, given, part, aids)
        prompts[vendor] = prompt_for(*parts[vendor])

    # Each attempt of every reviewer, in the order it ended. Each is held: its record, answer and all, reaches the
    # run log only once every run of the reading has ended, so no reviewer still reading can open another's there.
    finished: list[dispatch.Run] = []

    def attempt(vendor: str, reviewer: dict, tags: dict[str, str], prompt: str) -> dispatch.Run:
        done = dispatch.run(vendor, reviewer["name"], prompt, kind=KIND, tags=tags, timeout=timeout, held=True)
        finished.append(done)
        return done

    def tags_of(vendor: str) -> dict[str, str]:
        reviewer = state["reviewers"][vendor]
        return {"review": state["id"], "round": str(read_count(state, vendor) + 1), "brief": role(reviewer)}

    def one(vendor: str) -> list[dispatch.Run]:
        """Every attempt of one reviewer's reading, in order: the last is the one that is judged."""
        reviewer = state["reviewers"][vendor]
        tried_runs = [attempt(vendor, reviewer, tags_of(vendor), prompts[vendor])]
        if tried_runs[-1].status == "failed":
            # Once more: agy returns no answer at all when one of its tool calls is denied.
            tried_runs.append(attempt(vendor, reviewer, tags_of(vendor), prompts[vendor]))
        return tried_runs

    alone = {vendor: read_before(state, vendor) for vendor in prompts}
    for vendor, others in alone.items():
        if others:
            turn = read_count(state, vendor) + 1
            saved = f"{', '.join(others)}'s answer to it was written before"
            print(f"-- {vendor} reads round {turn} alone: {saved}. {ALONE}")

    # Each run in the order it ended, with its report or why that does not count: what a preview showed, in
    # the order it showed it, is what is kept. Beside it, the id of each attempt, for the reading's record.
    runs: dict[str, tuple[dispatch.Run, tuple[list[dict], str, str] | str, str]] = {}
    attempts: dict[str, list[str]] = {}
    # The tries each bug-reviewer asked for, by its vendor; then how each ended, and its follow-up's run.
    asked: dict[str, list[dict]] = {}
    made: dict[str, list[dict]] = {}
    follow: dict[str, dispatch.Run] = {}
    # How many findings the previews numbered, and how many previews printed: one may have no finding.
    shown, previews, void = 0, 0, False
    try:
        with ThreadPoolExecutor(max_workers=len(prompts)) as pool:
            running = {pool.submit(one, vendor): vendor for vendor in prompts}
            for ended in as_completed(running):
                vendor = running[ended]
                tried_runs = ended.result()
                done = tried_runs[-1]
                attempts[vendor] = [ran.dispatch_id for ran in tried_runs]
                report, fault = judged(state["reviewers"][vendor], done, words[vendor])
                runs[vendor] = done, report, fault
                if not isinstance(report, str) and role(state["reviewers"][vendor]) == BUG:
                    asked[vendor] = tries_in(done.output)
                left = len(prompts) - len(runs)
                if not left or void:
                    continue  # the last report is shown with the rest; a void run shows none
                if isinstance(report, str):
                    with verify.live():
                        print(f"-- {vendor} has ended and gives no preview: {report}", flush=True)
                    continue
                if asked.get(vendor):
                    # Its report stands only if its follow-up gives none, so a number shown now could change.
                    with verify.live():
                        print(f"-- {vendor} has ended and asked for {len(asked[vendor])} tries: no preview", flush=True)
                    continue
                # The tree is asked again before each preview: a preview of a tree that moved would be void.
                if key_of(verify.working_tree()) != key:
                    void = True
                    with verify.live():
                        print(f"!! the tree outside {UNREVIEWED}/ changed while the reviewers read: {VOID}", flush=True)
                    continue
                # A preview with a finding reaches the lead as it comes; one with none is kept with the rest.
                with verify.live() if report[0] else contextlib.nullcontext():
                    preview(state["reviewers"][vendor], vendor, done, report, len(state["findings"]) + shown + 1, left)
                shown, previews = shown + len(report[0]), previews + 1
        # Every first run has ended. The tries run one at a time, each in a clone of its own that is gone before
        # the next is made, so no worker and no other try can find one; then the follow-ups, side by side. A tree
        # seen to have moved voids the run, as it does at a preview, though it be moved back later.
        if any(asked.values()) and not void and key_of(verify.working_tree()) != key:
            void = True
            print(f"!! the tree outside {UNREVIEWED}/ changed while the reviewers read: {VOID}")
        if any(asked.values()) and not void:
            # A clone that could not be deleted is one a later try could open: no try runs after it.
            left = False
            for vendor, wanted in asked.items():
                taken: set[int] = set()
                made[vendor] = []
                for one_try in wanted:
                    if left:
                        why = "an earlier try's clone could not be deleted, and a try may not find another's"
                        made[vendor].append({**one_try, "outcome": NOT_RUN, "exit": None, "seconds": 0.0,
                                             "output": why, "left": False})  # fmt: skip
                    else:
                        made[vendor].append(tried(tree, one_try, taken))
                    # When it ended: its record is written later, and the tally reads its span from this.
                    made[vendor][-1]["at"] = now()
                    left = left or made[vendor][-1]["left"]
                    print(f"   {vendor}'s try {made[vendor][-1]['n']}: {outcome_line(made[vendor][-1])}")
            if key_of(verify.working_tree()) != key:
                void = True
                print(f"!! the tree outside {UNREVIEWED}/ changed while the tries ran: {VOID}")
            elif left:
                # A follow-up's worker reads the copies' folder, where the clone that was left lies.
                print("-- a try's clone could not be deleted, so no follow-up runs: each first report stands")
            else:

                def followed(vendor: str) -> dispatch.Run:
                    bare = prompt_for(*parts[vendor][:5], "", *parts[vendor][6:])
                    room = dispatch.MAX_PROMPT - len(bare) - 400
                    told = investigation(report_block(runs[vendor][0].output), made[vendor], room)
                    prompt = prompt_for(*parts[vendor], kept=len(told)) + told
                    reviewer = state["reviewers"][vendor]
                    return attempt(vendor, reviewer, {**tags_of(vendor), "step": FOLLOW_UP}, prompt)

                # A reviewer none of whose tries ran has nothing to read again: its first report stands.
                wanted = [vendor for vendor in made if any(one["outcome"] != NOT_RUN for one in made[vendor])]
                if wanted:
                    with ThreadPoolExecutor(max_workers=len(wanted)) as pool:
                        for vendor, done in zip(wanted, pool.map(followed, wanted), strict=True):
                            follow[vendor] = done
    finally:
        # The pool has waited for every run, so none still reads: each held record is written, in the order its
        # run ended, and so it is when something above raised, an interrupt from the keyboard among them. The
        # tries' records too, only now: the review log is where another reviewer's try could read them.
        dispatch.release(finished)
        for vendor, mine in made.items():
            reviewer = state["reviewers"][vendor]
            facts = {"vendor": vendor, "brief": role(reviewer), "round": read_count(state, vendor) + 1}
            for ended_as in mine:
                why = {"why": ended_as["output"]} if ended_as["outcome"] == NOT_RUN else {}
                log("try", state, **facts, n=ended_as["n"], outcome=ended_as["outcome"], exit=ended_as["exit"],
                    seconds=ended_as["seconds"], **why, at=ended_as.get("at") or now())  # fmt: skip
    # A follow-up's report is its reading's: one that does not count leaves the first, every finding inferred, and
    # the fault it named is kept with the first's.
    for vendor, done in follow.items():
        first_fault = runs[vendor][2]
        report, fault = judged(state["reviewers"][vendor], done, words[vendor])
        if isinstance(report, str):
            stands = f"its first report stands, every finding {INFERRED}"
            print(f"-- {vendor}'s follow-up does not count ({report}): {stands}")
            faults_met = [said for said in (first_fault, fault) if met(said)]
            report, fault = runs[vendor][1], "; ".join(faults_met) or first_fault
            for entry in report[0]:
                entry["seen_as"] = ""
        runs[vendor] = done, report, fault
    # Each reviewer that asked for a try gave no preview, so its findings are numbered after every one that did.
    for vendor in [vendor for vendor in runs if asked.get(vendor)]:
        runs[vendor] = runs.pop(vendor)
    # A reviewer opens the files around the diff as they stand, so a tree that moved was read by nobody: and one
    # that moved back was not one tree to a reviewer that read while it had moved.
    moved = void or key_of(verify.working_tree()) != key
    if moved and not void and previews:
        print(f"!! the tree outside {UNREVIEWED}/ changed while the reviewers read: {VOID}")
    for vendor, (done, report, fault) in runs.items():
        reviewer = state["reviewers"][vendor]
        turn = read_count(state, vendor) + 1
        if moved and not isinstance(report, str):
            report = f"the tree outside {UNREVIEWED}/ changed while it read, so what it read is not one tree"
        mine = made.get(vendor, [])
        spent = round(done.seconds + sum(one_try["seconds"] for one_try in mine), 1)
        if vendor in follow:
            spent = round(spent + runs_first_seconds(finished, attempts[vendor]), 1)
        facts = {"vendor": vendor, "model": done.model, "brief": role(reviewer), "round": turn, "seconds": spent}
        apart = not alone[vendor]
        extra: dict[str, object] = {}
        if mine:
            extra["tries"] = [{"n": one_try["n"], "outcome": one_try["outcome"]} for one_try in mine]
        if vendor in follow:
            extra["follow"] = follow[vendor].dispatch_id
        if isinstance(report, str):
            status = ("moved" if moved else "unparsed") if done.status == "ok" else done.status
            log("reading", state, **facts, status=status, findings=0, fault=fault, runs=attempts[vendor], apart=apart,
                **extra)  # fmt: skip
            print(f"!! {vendor} {done.model}, the {role(reviewer)}, has not reviewed: {report}")
            if met(fault):
                print(f"-- {vendor}, the {role(reviewer)}, met a fault in that run: {fault}\n   {FAULT_NEXT}")
            continue
        found, unread, _ = report
        # A number given twice is the first try's: the second did not run.
        by_number: dict[int, dict] = {}
        for one_try in mine:
            by_number.setdefault(one_try["n"], one_try)
        for entry in found:
            entry["evidence"], note = seen(entry, by_number)
            del entry["seen_as"]
            if note:
                print(f"-- {vendor}'s finding at {entry['path']}:{entry['line']} {note}")
        reading = {"round": turn, "model": done.model, "from": due[vendor], "key": key, "at": now()}
        reading |= {"base": state["base"], "review": state["id"]}
        reviewer["readings"].append({**reading, "seconds": spent, "unread": unread, "fault": fault, **extra})
        state["read"] = key
        entries = []
        for entry in found:
            number = len(state["findings"]) + 1
            raised = {"n": number, "vendor": vendor, "model": done.model, "round": turn, "key": key}
            entries.append({**raised, **entry, "outcome": "open", "reason": ""})
            state["findings"].append(entries[-1])
        # The reading is saved before it is logged: a step that cannot save it stops here, and one whose log record is
        # lost still has it in the review, which a later review of the change counts (earlier()).
        save(state)
        said = {"findings": len(found), "unread": unread, "fault": fault, "runs": attempts[vendor]}
        # Its tree, where its diff began and its base: a later review of the change counts it, and reads from it.
        read_at = {"key": key, "from": due[vendor], "base": state["base"]}
        log("reading", state, **facts, status="ok", **said, apart=apart, **extra, **read_at)
        for entry in entries:
            named = ("n", "path", "line", "claim", "fails", "evidence")
            log("finding", state, **{name: entry[name] for name in named}, **facts)
        read_in = f"{vendor} {done.model}, the {role(reviewer)}, read it in {spent} s"
        print(f"   {read_in}: {len(found)} finding(s); unread: {unread}; fault: {fault}")
        if met(fault):
            print(f"-- {vendor}, the {role(reviewer)}, met a fault in reading {turn}: {fault}\n   {FAULT_NEXT}")


def runs_first_seconds(finished: list[dispatch.Run], ids: list[str]) -> float:
    """The seconds of a reading's attempts before its follow-up, by their ids among the runs that ended."""
    return sum(ran.seconds for ran in finished if ran.dispatch_id in ids)


def faults(reviewers: dict) -> list[str]:
    """A line for each reading whose reviewer met a fault. A reading made before the slot was read has none."""
    return [
        f"{vendor}, the {role(reviewer)}, met a fault in reading {reading['round']}: {reading['fault']}"
        for vendor, reviewer in reviewers.items()
        for reading in reviewer["readings"]
        if met(reading.get("fault"))
    ]


def show(state: dict) -> None:
    """Print the review: who read, each fault a reviewer met, and every finding with what became of it."""
    reviewers = state["reviewers"]
    print(f"== review {state['id']}: {state['author']} wrote the change")
    for vendor, reviewer in reviewers.items():
        read_it = f"{len(reviewer['readings'])} reading(s)" if reviewer["readings"] else "has not reported"
        if reviewer.get("earlier"):
            read_it += f", {reviewer['earlier']} of them in earlier reviews of the change"
        print(f"   {vendor} {reviewer['model']}, the {role(reviewer)}: {WAIVED if reviewer['waived'] else read_it}")
    for line in faults(reviewers):
        print(f"-- {line}")
    for found in state["findings"]:
        missing = "" if (ROOT / found["path"]).is_file() else "  (no file at this path)"
        # A finding raised before #102 has no `evidence`, and says nothing of it.
        how = f"  [{found['evidence']}]" if found.get("evidence") else ""
        ended = f"{found['outcome']}{how}{missing}{raised_as(found)}"
        print(f"{found['n']:3}  {found['vendor']}  {found['path']}:{found['line']}  {ended}")
        print(f"     Claim: {found['claim']}\n     Fails: {found['fails']}")
        if found["reason"]:
            print(f"     Dismissed: {found['reason']}")
    if not state["findings"]:
        print("   no finding")
    try:
        mine = [record for record in entries() if record.get("review") == state["id"]]
    except OSError as error:
        # A hint, and no part of the review: a log that cannot be read costs the hint alone.
        print(f"   the review log could not be read for findings that may be one defect: {error}")
        return
    lead = [record for record in mine if record.get("kind") in (SAME, APART)]
    pairs = defects(state["findings"], lead)["open"]
    if pairs:
        listed = ", ".join(f"{one} and {other}" for one, other in pairs)
        print(f"-- at one place, and maybe one defect: {listed}")
        print("   If a pair is one defect: --same N M; if two: --apart N M. No stamp waits on either")


def branch() -> str:
    """The branch checked out, or nothing when HEAD is detached."""
    try:
        return git("symbolic-ref", "-q", "--short", "HEAD").strip()
    except subprocess.CalledProcessError:
        return ""


def begin(args: argparse.Namespace, base: str, key: str, replaced: dict | None = None) -> dict | int:
    """A new review of the tree `key`, from the key the branch left origin/main at; or the exit code if none starts.

    Each reviewer is given every reading it made of the change in earlier reviews, from the review log and from
    `replaced`, the review this one replaces, whether dropped or stamped; and the fixes of earlier reviews that it
    has not read since they were marked (earlier()).
    """
    author = args.author or gatelog.who()["tool"]
    if author not in VENDORS:
        print(f"review: no tool names itself here, so say who wrote the change: --author {'|'.join(VENDORS)}")
        return 2
    here = branch()
    if not here:
        print(
            "review: HEAD is detached, so no branch names the change, and how often each reviewer has read it cannot "
            "be counted: check out the issue's branch"
        )
        return 1
    try:
        records = entries()
    except OSError as error:
        print(f"review: the review log could not be read ({error}), so how often each reviewer has read this change")
        print("   is not known, and no review starts")
        return 1
    before, carried, reviews = earlier(records, here, replaced)
    reader = next(vendor for vendor in FAST if vendor != author)
    # A change that is text now and was more when an earlier review read it keeps each bug-reviewer a finding of
    # that review is carried on from: a fix of its own that nobody read back stays on the stamp (#283).
    owed = {found["vendor"] for found in carried if found["brief"] == BUG and found["vendor"] != author}
    light = text_alone(base, key) and owed <= {reader}
    if light:
        briefs = {reader: BUG}
    else:
        briefs = {vendor: BUG for vendor in VENDORS if vendor != author}
    if housed(base, key):
        briefs[author] = HOUSE
    reviewers: dict[str, dict] = {}
    for vendor, runs in briefs.items():
        tier, _ = brief(runs)
        try:
            name = dispatch.tier(tier, vendor)
        except KeyError:
            print(f"review: harness/models.toml gives no `{tier}` row for {vendor}; a row is Tyler's word")
            return 1
        model = dispatch.models()[vendor][name]
        made = before.get((vendor, runs), [])
        reviewers[vendor] = {
            "brief": runs, "name": name, "model": model, "waived": "", "readings": made, "earlier": len(made)
        }  # fmt: skip
    number = args.issue if args.issue is not None else commits.current_issue()
    # Every worktree shares the logs, so the second alone does not tell two reviews apart.
    review = f"{time.strftime('%Y%m%d-%H%M%S')}-{os.urandom(2).hex()}"
    # A finding of an earlier review left open, or fixed and not read back, is this review's to close and to name:
    # numbered anew, with the review and number it was raised as. One of a reviewer not asked here is not carried.
    findings = []
    for found in carried:
        reviewer = reviewers.get(found["vendor"])
        if reviewer is None or reviewer["brief"] != found.pop("brief"):
            if found["outcome"] == "open":
                # Never dropped unanswered: its reviewer is asked here only with the author the change had then.
                print(
                    f"review: finding {found['of'][1]} of review {found['of'][0]}, {found['vendor']}'s, is open, and "
                    f"{found['vendor']} is no reviewer of this change with {author} as its author: give the --author "
                    "that review had, then answer it"
                )
                return 1
            continue
        findings.append({**found, "n": len(findings) + 1, "seen": reviewer["earlier"]})
    return {
        "id": review,
        "author": author,
        "issue": number,
        "branch": here,
        "base": base,
        "read": "",
        "reviewers": reviewers,
        "findings": findings,
        "stamped": "",
        # Whether it began as a text review. The key keeps its first name, so that a review opened before the word
        # changed (#289) keeps the guards that refuse it a stamp once the change holds code.
        "prose": light,
        "earlier": reviews,
    }


def earlier(records: list[dict], here: str, replaced: dict | None) -> tuple[dict, list[dict], list[str]]:
    """What earlier reviews of the change on the branch `here` left: each reviewer's readings, oldest first, by its
    vendor and brief; each fix marked in one whose reviewer has not read since; and the reviews' ids.

    The change is the branch, which names its issue (Tyler, 2026-12-18): `--issue` never moves the count. A reading
    is a `reading` record of the review log whose status is `ok`, joined to the readings `replaced` holds: a reading
    the log lost is put back where `replaced` has it in its reviewer's order, and a tree its record lacks is taken
    from there. A finding is carried on, as the findings of the new review, when no outcome answers it, or when its
    last outcome is `fixed` and its reader has not read since: in `replaced`, as unread_back() says, and otherwise
    when no reading of that reader comes after the outcome in the log's order. An outcome given in a later review
    names the finding it answers (`of`), as does the finding carried; and a fix keeps the tree it was marked on.
    """
    mine = [(at, record) for at, record in enumerate(records) if record.get("branch") == here]
    rows: dict[tuple[str, str], list[tuple[tuple, dict, float | None]]] = {}
    for at, record in mine:
        if record.get("kind") != "reading" or record.get("status") != "ok":
            continue
        made = {
            "round": record.get("round"), "model": record.get("model", ""), "from": record.get("from", ""),
            "key": record.get("key", ""), "base": record.get("base", ""), "at": record.get("at", ""),
            "seconds": record.get("seconds"), "unread": record.get("unread", ""),
            "fault": record.get("fault", NOT_GIVEN), "review": record.get("review", ""),
        }  # fmt: skip
        rows.setdefault(reader(record), []).append(((made["review"], made["round"]), made, float(at)))
    for vendor, reviewer in ((replaced or {}).get("reviewers") or {}).items():
        held = rows.setdefault((vendor, role(reviewer)), [])
        after = -1
        kept = [
            {**made, "review": made.get("review") or replaced["id"], "base": made.get("base") or replaced["base"]}
            for made in reviewer.get("readings") or []
        ]
        for index, made in enumerate(kept):
            ident = (made["review"], made.get("round"))
            found = next((place for place, row in enumerate(held) if row[0] == ident), None)
            if found is not None:
                ident, logged, at = held[found]
                held[found] = (ident, {**logged, **{name: value for name, value in made.items() if value}}, at)
                after = found
                continue
            if after < 0:
                # Before the first later reading the log holds, or last when it holds none.
                later = {(one["review"], one.get("round")) for one in kept[index + 1 :]}
                after = next((place for place, row in enumerate(held) if row[0] in later), len(held)) - 1
            held.insert(after + 1, (ident, made, None))
            after += 1
    readings: dict[tuple[str, str], list[dict]] = {}
    # Where each reading stands in the log's order: one the log lost, just after the one before it.
    stands: dict[tuple[str, str], list[float]] = {}
    for who, held in rows.items():
        readings[who] = [made for _, made, _ in held]
        last = -1.0
        for _, _, at in held:
            last = at if at is not None else last + 1e-6
            stands.setdefault(who, []).append(last)
    raised: dict[tuple, dict] = {}
    answered: dict[tuple, tuple[float, str, str]] = {}
    for at, record in mine:
        if record.get("kind") == "finding":
            raised[(record.get("review"), record.get("n"))] = record
        elif record.get("kind") == "outcome":
            of = record.get("of")
            where = tuple(of) if isinstance(of, list) and len(of) == 2 else (record.get("review"), record.get("n"))
            answered[where] = (float(at), str(record.get("outcome", "")), str(record.get("marked", "")))
    # What the review replaced says of its own findings, and of those it carried, is the latest word on them.
    held_by: dict[tuple, tuple[str, str, bool]] = {}
    if replaced:
        unread = unread_back(replaced)
        for found in replaced["findings"]:
            where = tuple(found.get("of") or (replaced["id"], found["n"]))
            raised.setdefault(where, {**found, "brief": role(replaced["reviewers"][found["vendor"]])})
            held_by[where] = (found["outcome"], found.get("marked", ""), found in unread)
    carried = []
    for where, found in raised.items():
        who = reader(found)
        if where in held_by:
            outcome, marked, unread_fix = held_by[where]
        elif where in answered:
            at, outcome, marked = answered[where]
            unread_fix = not any(stood > at for stood in stands.get(who, []))
        else:
            outcome, marked, unread_fix = "open", "", False
        if outcome == "open" or (outcome == "fixed" and unread_fix):
            named = ("model", "round", "path", "line", "through", "claim", "fails", "evidence")
            # The tree and base of the reading that raised it: a fix is measured from there (close(), calls_for()).
            raised_on = next(
                (
                    made
                    for made in readings.get(who, [])
                    if (made["review"], made.get("round")) == (where[0], found.get("round"))
                ),
                {},
            )
            carried.append({
                "of": list(where), "vendor": who[0], "brief": who[1],
                "key": found.get("key") or raised_on.get("key") or "", "base": raised_on.get("base") or "",
                **{name: found[name] for name in named if name in found},
                "outcome": outcome, "reason": "", "marked": marked if outcome == "fixed" else "",
            })  # fmt: skip
    reviews = list(dict.fromkeys(made["review"] for held in readings.values() for made in held if made["review"]))
    return readings, carried, reviews


def stamp(state: dict, tree: str, key: str, base: str | None = None) -> int:
    """Write the stamp for the tree and print what the lead reports to Tyler.

    `base` is where the branch leaves origin/main now; the review's own base when not given. It differs from the
    review's only once no reviewer would read again (#263), and the stamp then names the move as not read back.
    """
    base = base or state["base"]
    reviewers, findings = state["reviewers"], state["findings"]
    count = {outcome: sum(found["outcome"] == outcome for found in findings) for outcome in ("fixed", "dismissed")}
    held = {
        "key": key,
        # Every reading measured from the review's base, unless no reviewer would read again once the branch moved.
        "base": base,
        "tree": tree,
        "head": git("rev-parse", "HEAD").strip(),
        "at": now(),
        "review": state["id"],
        "author": state["author"],
        "reviewers": [
            {
                "vendor": vendor,
                "brief": role(reviewer),
                "model": reviewer["readings"][-1]["model"],
                "readings": reviewer["readings"],
            }
            for vendor, reviewer in reviewers.items()
            if reviewer["readings"]
        ],
        "waived": [vendor for vendor, reviewer in reviewers.items() if reviewer["waived"]],
        # Each fix no reviewer read back, as a text change's never are: the stamp names them, not just counts them.
        # One carried from an earlier review of the change names the review and number it was raised as (`of`).
        "unread_back": [
            {name: found[name] for name in ("n", "of", "vendor", "path", "line", "claim") if name in found}
            for found in unread_back(state)
        ],
        # For each reviewer, what changed since its last reading and it did not read: never read a third time (#263).
        "unread_change": unread_change(state, base, key),
        "earlier": state.get("earlier") or [],
        **count,
    }
    write(STAMP, json.dumps(held) + "\n")
    state["stamped"] = held["at"]
    save(state)
    log("stamp", state, key=key, waived=held["waived"], **count)
    read_by = ", ".join(f"{row['vendor']} {row['model']} ({row['brief']})" for row in held["reviewers"])
    print(f"== reviewed: tree {key[:12]}, {UNREVIEWED}/ left out, read by {read_by or 'no reviewer'}")
    print(f"   {len(findings)} finding(s): {count['fixed']} fixed, {count['dismissed']} dismissed")
    if held["waived"]:
        print(f"   {WAIVED}: {', '.join(held['waived'])}")
    sections = [
        ("dismissed, for the report to the dev:", [found for found in findings if found["outcome"] == "dismissed"]),
        ("fixed, and not read back by the reviewer that raised it:", unread_back(state)),
    ]
    if held["earlier"]:
        print(f"   readings of earlier reviews of the change are counted: {', '.join(held['earlier'])}")
    for row in held["unread_change"]:
        said = f"{row['vendor']} ({row['brief']}) has not read what changed since its last reading"
        print(f"   {said}, and the stamp names it as not read back: {named_paths(row['paths'])}")
    for title, rows in sections:
        if rows:
            print(f"   {title}")
        for found in rows:
            where = f"{found['n']:3}  {found['vendor']}  {found['path']}:{found['line']}"
            print(f"   {where}  {found['claim']}{raised_as(found)}")
            if found["reason"]:
                print(f"        why: {found['reason']}")
    met_by = faults(reviewers)
    for line in met_by:
        print(f"-- {line}")
    if met_by:
        print(f"   {FAULT_NEXT}")
    return 0


def elsewhere(state: dict, base: str, answering: bool = False) -> bool:
    """Whether the open review is for another branch, or for this one as it left origin/main at another place, said.

    `answering`, as --fixed and --dismiss are, a review of this branch is answered wherever the branch now leaves
    origin/main (#239), so that a branch moved onto a newer main with a finding open can answer it and then
    --restart. A detached HEAD names no branch to be the same one, so its review is answered on its own base alone.
    """
    here = branch()
    if state["branch"] != here or (not here and state["base"] != base):
        print(
            f"review: review {state['id']} is open for {state['branch'] or 'a detached HEAD'} as it left {MAIN} "
            "then, and that is not what is checked out now: check that out, or --restart reads this change"
        )
        return True
    if state["base"] == base or answering:
        return False
    print(
        f"review: review {state['id']} measured the change from where {here} left {MAIN} then, and the branch has "
        f"moved to another place on it since: answer each finding still open with --fixed N or --dismiss N WHY, "
        f"then --restart reads the change from where it leaves {MAIN} now"
    )
    return True


def left_main() -> str | None:
    """The key of the tree where this branch left origin/main, or None, said, if that cannot be found."""
    try:
        return key_of(git("merge-base", MAIN, "HEAD").strip())
    except subprocess.CalledProcessError:
        print(f"review: where this branch left {MAIN} could not be found, so there is no diff to read")
        return None


def drop(state: dict) -> None:
    """End an open review with no stamp, and print its dismissals: they are still the lead's to report."""
    kept(STATE).unlink(missing_ok=True)
    log("dropped", state)
    # To the terminal on a pass too: no review is left for --status to show them from.
    with verify.live():
        print(f"review: dropped review {state['id']}")
        for found in state["findings"]:
            if found["outcome"] == "dismissed":
                said = f"{found['n']}, {found['vendor']}, {found['path']}:{found['line']}: {found['claim']}"
                print(f"   it dismissed {said}\n        why: {found['reason']}")


def step(args: argparse.Namespace, tree: str) -> int:
    """Take the review's next step for the working tree, whose hash is `tree`. The docstring lists the steps."""
    if tree not in verify.review_trees():
        print("review: verify has not passed this tree, so no reviewer is run: python tools/verify.py --focused first")
        return 1
    key = key_of(tree)
    base = left_main()
    if base is None:
        return 1
    state = load()
    # The review a new one replaces: its readings count for the change, whether or not the log kept each.
    replaced = state
    # With nothing left to review an open review ends here too, and never with a finding unanswered.
    if state and not state["stamped"] and (args.restart or base == key):
        unclosed = [found["n"] for found in state["findings"] if found["outcome"] == "open"]
        if unclosed:
            numbers = ", ".join(str(number) for number in unclosed)
            print(f"review: review {state['id']} drops no finding unanswered. Fix or dismiss each first: {numbers}")
            return 1
        drop(state)
        state = None
    if base == key:
        print(f"review: nothing outside {UNREVIEWED}/ differs from where the branch left {MAIN}: no review is owed")
        return 0
    if state is None or state["stamped"]:
        how, held = standing(key, base)
        if how == STAMPED:
            print(f"review: this tree has its stamp, from review {held['review']}{carried(held, key, base)}")
            return 0
        if how == STALE:
            print(f"   {stale_why(held, key, base)}")
        # A review of another branch is no reading of this change.
        started = begin(args, base, key, replaced if replaced and replaced.get("branch") == branch() else None)
        if isinstance(started, int):
            return started
        state = started
        print(f"== review {state['id']}: {state['author']} wrote the change")
        # Which review it gets, where the lead sees it before a reviewer runs.
        with verify.live():
            print(f"   {kind(state, base, key)}")
    elif args.author and args.author != state["author"]:
        print(f"review: review {state['id']} is open with {state['author']} as the author: --restart to change it")
        return 2
    elif not capped_move(state, base, key) and elsewhere(state, base):
        return 1
    else:
        print(f"   {kind(state, base, key)}")
    reviewers = state["reviewers"]
    if state.get("prose") and not text_alone(base, key):
        print(
            f"no stamp: review {state['id']} began on a text change, read by one reviewer, and the change now "
            "holds more than text. Both reviewers are owed: --restart reads it with them"
        )
        return 1
    owed = housed(base, key)
    if owed and HOUSE not in map(role, reviewers.values()):
        print(
            f"no stamp: the change touches {HOUSED}/, and review {state['id']} began before it did, so it has no "
            f"{HOUSE}. A house review is owed: --restart reads the change with one"
        )
        return 1
    for vendor in [vendor for vendor, reviewer in reviewers.items() if role(reviewer) == HOUSE]:
        # One that has read stays: its findings are still the lead's to close.
        if not owed and not reviewers[vendor]["readings"]:
            del reviewers[vendor]
            save(state)
            log("unowed", state, vendor=vendor, brief=HOUSE)
            print(f"   the change no longer touches {HOUSED}/, so {vendor} is not asked for a house review")
    if args.without:
        if args.without not in reviewers:
            print(f"review: {args.without} is not a reviewer of this change")
            return 2
        if not reviewers[args.without]["waived"]:
            reviewers[args.without]["waived"] = now()
            log("waived", state, vendor=args.without, model=reviewers[args.without]["model"])
        print(f"   {args.without} is waived, which is the dev's word to give: the stamp will say so")
    live = [vendor for vendor, reviewer in reviewers.items() if not reviewer["waived"]]

    def still_open() -> bool:
        """Save the review; if a reviewer or a finding still stands in the stamp's way, print it."""
        save(state)
        owed = list(owed_now(state, live, base, key))
        waiting = [found for found in state["findings"] if found["outcome"] == "open"]
        if not owed and not waiting:
            return False
        show(state)
        if owed:
            print(f"no stamp: {', '.join(owed)} has not reported. Run this again; --without is the dev's word")
        if waiting:
            print(f"no stamp: {len(waiting)} finding(s) neither fixed nor dismissed: --fixed N, or --dismiss N WHY")
        return True

    # Owed at the open: a reviewer new to the change reads the whole of it; one that read it in an earlier review
    # reads the diff since, as its second reading, when under its cap; one at its cap reads nothing (#263).
    first = owed_now(state, live, base, key)
    # A fix carried from an earlier review is held to the tree it was marked on before its reviewer reads: a reading
    # of the diff since would count as reading it back, though the fix were undone (#263).
    moved_fix = [found["n"] for found in unread_back(state) if found.get("of") and found["marked"] != key]
    if first and moved_fix:
        save(state)  # the review stays open, so the lead can mark each again
        numbers = ", ".join(str(number) for number in moved_fix)
        print(f"no stamp: marked fixed on another tree than this one: {numbers}. Mark each again, or dismiss it")
        return 1
    if first:
        ahead = [vendor for vendor in live if read_here(state, vendor) and last_key(state, vendor) != key]
        if ahead:
            print(
                f"no stamp: {', '.join(first)} has still to read, and the tree has changed since "
                f"{', '.join(ahead)} read it. Every reviewer reads the one change: --restart"
            )
            return 1
        for vendor in first:
            if reviewers[vendor]["readings"]:
                print(f"   {vendor} reads the diff since it last read this change, as its second reading")
        read(state, first, key, args.timeout, tree)
    if still_open():
        return 1
    for vendor in live:
        readings = reviewers[vendor]["readings"]
        if not read_here(state, vendor) and readings and read_count(state, vendor) >= cap(state, vendor, base, key):
            times = read_count(state, vendor)
            print(f"   {vendor} has read this change {times} time(s), its most, and reads no more (#263)")
    pending = unread_back(state)
    other = [found["n"] for found in pending if found["marked"] != key]
    if other:
        numbers = ", ".join(str(number) for number in other)
        print(f"no stamp: marked fixed on another tree than this one: {numbers}. Mark each again, or dismiss it")
        return 1
    # The last tree anyone read may move only for a fix, and every fix not yet read back is marked on this tree.
    # That holds for the whole tree, whether or not the move gives the reviewers still live anything to read. Once
    # no reviewer would read again, the change goes on the stamp as not read back instead (#263).
    changed = any(last_key(state, vendor) != key for vendor in live) and state["read"] != key and not pending
    if changed and any(owed_from(state, vendor, base, key) for vendor in live):
        print(
            f"no stamp: the tree outside {UNREVIEWED}/ has changed since it was read, and no fix is waiting to "
            "be read back. It is another change: --restart reads what changed since each reviewer read"
        )
        return 1
    # A text change is read once, and so is a short one: its fixes are not read back, and the stamp lists them as
    # such. A short one is measured here, with its fixes in it, and as each reviewer read it.
    few = None if state.get("prose") else spared(state, live, base, key)
    once = state.get("prose") or few is not None
    behind = [] if once else [vendor for vendor in live if stale_for(state, vendor, key)]
    if few is not None:
        for vendor in sorted({found["vendor"] for found in pending} & set(live)):
            print(
                f"   {vendor} does not read again, and the stamp names its fixes as not read back: the change adds "
                f"and removes {few} line(s), fewer than {SIZE}"
            )
    if behind:
        # A reviewer whose findings were all dismissed has nothing of its own to read back.
        raised = {found["vendor"] for found in state["findings"] if found["outcome"] == "fixed"}
        second = {}
        for vendor in behind:
            if vendor in raised and vendor in ONCE and role(reviewers[vendor]) == BUG:
                print(
                    f"   {vendor} does not read again, and the stamp names its fixes as not read back: its "
                    f"{BUG} reads a change once (Tyler, 2026-12-15)"
                )
            elif vendor in raised and read_count(state, vendor) < READINGS:
                start = owed_from(state, vendor, base, key)
                due, why = calls_for(state, vendor, key) if start else (False, "nothing it reads changed since it read")
                if due:
                    print(f"   {vendor} reads the fixes since it read: {why}")
                    second[vendor] = start
                else:
                    print(f"   {vendor} does not read again, and the stamp names its fixes as not read back: {why}")
            elif vendor in raised and read_here(state, vendor):
                print(f"   {vendor} has read this change {READINGS} times and reads no more: there is no third reading")
        if second:
            read(state, second, key, args.timeout, tree)
            if still_open():
                return 1
            if any(last_key(state, vendor) != key for vendor in second):
                print("no stamp: a second reading is still owed. Run this again; --without is the dev's word")
                return 1
    # A fetch while the reviewers read can move where the branch left main with the tree unchanged: a stamp for
    # the base they read from would be stale as soon as it was written. Once no reviewer would read again, the stamp
    # is for where the branch leaves main now, and names the move as not read back (#263).
    now_base = left_main()
    if now_base is None:
        return 1
    # From where the branch leaves main now the change may hold more than text, or touch crates/: the reviewers
    # that owes are asked for, as at the start of the step.
    if now_base != state["base"] and state.get("prose") and not text_alone(now_base, key):
        print(f"no stamp: review {state['id']} began on a text change, and from where the branch now leaves {MAIN}")
        print("   it holds more than text. Both reviewers are owed: --restart reads it with them")
        return 1
    if now_base != state["base"] and housed(now_base, key) and HOUSE not in map(role, reviewers.values()):
        print(f"no stamp: from where the branch now leaves {MAIN} the change touches {HOUSED}/, and review")
        print(f"   {state['id']} has no {HOUSE}. A house review is owed: --restart reads the change with one")
        return 1
    if now_base != state["base"] and any(owed_from(state, vendor, now_base, key) for vendor in live):
        print(
            f"no stamp: where the branch left {MAIN} moved while the change was read, so the readings measured it "
            f"from another base: --restart reads it from where it left {MAIN} now"
        )
        return 1
    return stamp(state, tree, key, now_base)


def capped_move(state: dict, base: str, key: str) -> bool:
    """Whether the open review, on this branch and measured from another place on origin/main than `base`, goes on
    to its stamp in place of asking for --restart: no finding is open, and no live reviewer would read again (#263)."""
    here = branch()
    if not here or state["branch"] != here or state["base"] == base:
        return False
    if any(found["outcome"] == "open" for found in state["findings"]):
        return False
    live = [vendor for vendor, reviewer in state["reviewers"].items() if not reviewer["waived"]]
    return not any(owed_from(state, vendor, base, key) for vendor in live)


def close(args: argparse.Namespace) -> int:
    """Record what became of findings: fixed, or dismissed with the lead's reason."""
    state = load()
    if state is None or state["stamped"]:
        print("review: no review is open, so there is no finding to close")
        return 1
    findings = {found["n"]: found for found in state["findings"]}
    wanted = [(number, "fixed", "") for number in args.fixed]
    for number, reason in args.dismiss:
        if not number.isdigit():
            print(f"review: --dismiss takes a finding's number and then the reason, not `{number}`")
            return 2
        if len(reason.split()) < REASON_WORDS:
            print(f"review: finding {number} is dismissed with a reason the dev can read, not `{reason}`")
            return 1
        wanted.append((int(number), "dismissed", reason.strip()))
    unknown = [number for number, _, _ in wanted if number not in findings]
    if unknown:
        print(f"review: review {state['id']} has no finding {', '.join(str(number) for number in unknown)}")
        return 1
    key = key_of(verify.working_tree())
    base = left_main()
    if base is None or elsewhere(state, base, answering=True):
        return 1
    moved = base != state["base"]
    for number, outcome, _ in wanted:
        found = findings[number]
        if outcome != "fixed":
            continue
        if found["outcome"] == "fixed" and found not in unread_back(state):
            print(f"review: finding {number} is fixed and its reviewer has read the fix: it is not marked again")
            return 1
        # A finding carried from an earlier review is measured from the reading that raised it: its reviewer may have
        # read the fix since, at the open of this review, before the lead could mark it (#263).
        raised_on = (
            (found["key"], found["base"]) if found.get("of") and found.get("key") and found.get("base") else None
        )
        if not fixed_since(state, found["vendor"], key, base, raised_on):
            house = role(state["reviewers"][found["vendor"]]) == HOUSE
            what = f"under {HOUSED}/" if house else f"outside {UNREVIEWED}/"
            since = (
                f"the tree {what} is what the branch's move on {MAIN} makes of the one {found['vendor']} last read"
                if moved and stale_for(state, found["vendor"], key)
                else f"nothing {what} has changed since {found['vendor']} last read"
            )
            print(f"review: {since}, so finding {number} is not fixed: fix it, or dismiss it")
            return 1
    for number, outcome, reason in wanted:
        found = findings[number]
        found["outcome"], found["reason"] = outcome, reason
        # The tree it was marked on, and how often its reviewer had read by then: a fix is unread until that
        # reviewer reads again, and until then it is what lets the tree differ from the one last read.
        found["marked"], found["seen"] = key, len(state["reviewers"][found["vendor"]]["readings"])
        facts = {
            "vendor": found["vendor"],
            "model": found.get("model", ""),
            "brief": role(state["reviewers"][found["vendor"]]),
        }
        # The tree a fix was marked on, and for a finding carried from an earlier review the one it answers, so a later
        # review of the change carries it on as it stands (earlier()).
        facts |= {"marked": key} | ({"of": found["of"]} if found.get("of") else {})
        log("outcome", state, n=number, **facts, outcome=outcome, reason=reason)
    save(state)
    show(state)
    if moved:
        print(
            f"   the branch has moved on {MAIN} since review {state['id']} opened: once every finding is answered, "
            "--restart reads the change from there"
        )
    return 0


def status() -> int:
    """Print the review and how the stamp stands for this tree: 0 if a push would not want for a review."""
    state = load()
    key = key_of(verify.working_tree())
    if state:
        show(state)
    else:
        print("no review has been run here")
    # With nowhere to measure the change from, left_main() has said so, and no stamp stands.
    base = left_main() or ""
    how, held = standing(key, base)
    if how == UNOWED:
        print(f"nothing outside {UNREVIEWED}/ differs from where the branch left {MAIN}: no review is owed")
        return 0
    if how == STAMPED and carried(held, key, base):
        print(f"the stamp carries to this tree from where it left {MAIN}: {key[:12]}, review {held['review']}")
        print(f"   {carried(held, key, base).removeprefix(', ')}")
        return 0
    if how == STAMPED:
        print(f"the stamp is for this tree from where it left {MAIN}: {key[:12]}, review {held['review']}")
        for row in held.get("unread_change") or []:
            paths = named_paths(row.get("paths") or [])
            print(f"   not read back by {row.get('vendor')}, since its last reading: {paths}")
        return 0
    if how == STALE:
        print(f"the stamp is stale: {stale_why(held, key, base)}")
    else:
        print("this tree has no stamp")
    return 1


def scratch() -> int:
    """Make a scratch clone of the tree a review reads, or find the one made before, and print where it is.

    The tree passed focused or full checks. The clone shares this repository's objects
    and checks the tree out over the branch's commit, with the change staged, as tools/dispatch.py makes a
    worker's copy: an edit there leaves this worktree, and so the tree under review, as it was. It takes no lock,
    so it runs while the reviewers read.
    """
    tree = verify.working_tree()
    if tree not in verify.review_trees():
        print("review: verify has not passed this tree, so no review reads it: python tools/verify.py --focused first")
        return 1
    home = scratch_home()
    if home.resolve().is_relative_to(ROOT.resolve()):
        print(f"review: the temporary folder {home} is inside the repository, where a reviewer may read: set TEMP")
        return 1
    # This worktree by its folder and its path, so two checkouts of one name never share a clone.
    named = f"{ROOT.name}-{hashlib.sha1(str(ROOT.resolve()).encode()).hexdigest()[:8]}-{tree[:FOLDER_KEY]}"
    folder = home / named
    there = f"review: the scratch clone of tree {tree[:12]} is there already, as it was left: {folder}"
    if folder.exists():
        print(there)
        return 0
    # Made in a folder of its own beside its place and moved in whole: a clone cut short, or another call's
    # clone still being made, is never found as one.
    home.mkdir(parents=True, exist_ok=True)
    making = Path(tempfile.mkdtemp(prefix=f"{named}.making-", dir=home))
    try:
        # As a worker's copy is made: tools/dispatch.py owns how.
        dispatch.clone_tree(ROOT, tree, making)
        try:
            making.rename(folder)
        except OSError:
            if not folder.exists():
                raise
            print(there)  # another call made it first
            return 0
    finally:
        shutil.rmtree(making, ignore_errors=True)
    print(f"review: a scratch clone of tree {tree[:12]}, the change staged over the branch's commit: {folder}")
    return 0


def scratch_home() -> Path:
    """Where --scratch makes its clones: outside the repository, where no reviewer is pointed or searches."""
    return Path(tempfile.gettempdir()) / SCRATCH


# --- the tally: what each review and each reviewer gave, from the logs


def entries() -> list[dict]:
    """Every record of the review log, oldest file first. It only reads, and passes over a line that is no record."""
    return dispatch.records(sorted(gatelog.log_dir().glob(LOG.format(month="*"))))


def place(path: str) -> str:
    """A finding's path as one file is always spelled: `./tools/a.py` and `tools\\a.py` are `tools/a.py`."""
    return posixpath.normpath(path.replace("\\", "/")).lstrip("/").removeprefix("./")


def pairs_of(record: dict) -> list[frozenset[int]]:
    """The pairs of findings one `same` or `apart` record names: its first number with each of the others."""
    first, *rest = record["numbers"]
    return [frozenset((first, other)) for other in rest]


def joined(numbers: Iterable[int], same: Iterable[frozenset[int]]) -> dict[int, int]:
    """Each finding's defect, as the smallest number in it: the `same` pairs joined, transitively."""
    root = {number: number for number in numbers}

    def find(number: int) -> int:
        while root[number] != number:
            number = root[number]
        return number

    for pair in same:
        low, high = sorted(find(number) for number in pair)
        root[high] = low
    return {number: find(number) for number in root}


def verdicts(numbers: set[int], lead: list[dict]) -> tuple[dict[frozenset[int], str], list[dict]]:
    """The lead's word on each pair, `same` or `apart`, and each record that was not applied.

    The records are taken in order, and a later one on a pair replaces an earlier one. A record that would put
    two findings the lead keeps apart into one defect, whether directly or through others, is not applied: it
    contradicts the records before it. A record that names a finding the review never raised is not applied.
    """
    held: dict[frozenset[int], str] = {}
    refused = []
    for record in lead:
        trial = dict(held)
        for pair in pairs_of(record):
            trial[pair] = record["kind"]
        named = set(record["numbers"])
        if not named <= numbers or contradicted(numbers, trial):
            refused.append(record)
        else:
            held = trial
    return held, refused


def contradicted(numbers: set[int], held: dict[frozenset[int], str]) -> bool:
    """Whether the `same` pairs of `held` join two findings that one of its `apart` pairs keeps apart."""
    defect = joined(numbers, [pair for pair, word in held.items() if word == SAME])
    return any(len({defect[number] for number in pair}) == 1 for pair, word in held.items() if word == APART)


def candidates(findings: list[dict]) -> list[tuple[int, int]]:
    """Each two findings of one round at one path whose lines are at most WINDOW apart: they may be one defect."""
    found = []
    for index, one in enumerate(findings):
        for other in findings[index + 1 :]:
            near = abs(int(one["line"]) - int(other["line"])) <= WINDOW
            if near and int(one["round"]) == int(other["round"]) and place(one["path"]) == place(other["path"]):
                found.append((one["n"], other["n"]))
    return found


def defects(findings: list[dict], lead: list[dict]) -> dict:
    """The defects one review's findings report, as the lead's `same` and `apart` records join and part them.

    `groups` holds each defect's finding numbers, a finding nobody joined being one of its own. `open` holds
    each candidate pair whose two defects the lead's records neither join nor keep apart: ambiguous, taken as two
    in every count, so the count is the most there can be. No fewest is given: which open pairs can be one at
    once, with the lead's `apart` records, is a search the tally does not make. `refused` holds each lead record
    that was not applied.
    """
    numbers = {found["n"] for found in findings}
    held, refused = verdicts(numbers, lead)
    defect = joined(numbers, [pair for pair, word in held.items() if word == SAME])
    apart = [tuple(defect[number] for number in pair) for pair, word in held.items() if word == APART]
    groups: dict[int, list[int]] = {}
    for number in sorted(numbers):
        groups.setdefault(defect[number], []).append(number)
    ambiguous = []
    for one, other in candidates(findings):
        ends = {defect[one], defect[other]}
        if len(ends) == 2 and not any(set(pair) == ends for pair in apart):
            ambiguous.append((one, other))
    return {"groups": list(groups.values()), "open": ambiguous, "refused": refused}


def moment(at: str) -> float:
    """A record's `at`, as seconds since the epoch."""
    return datetime.datetime.strptime(at, "%Y-%m-%dT%H:%M:%S%z").timestamp()


def elapsed(spans: list[tuple[float, float]]) -> float:
    """How long at least one of the spans was running: overlapping spans count once."""
    total, reach = 0.0, None
    for start, end in sorted(spans):
        if reach is None or start > reach:
            total, reach = total + end - start, end
        elif end > reach:
            total, reach = total + end - reach, end
    return total


def reader(record: dict) -> tuple[str, str]:
    """Who a record is from: the vendor and the brief. A record made before there were two briefs names none."""
    return record["vendor"], record.get("brief") or BUG


def attempt_of(run: dict) -> dict:
    """A run of the run log as an attempt of a review's reading: who, which round, how it ended, its span."""
    tags = run.get("tags") or {}
    end = moment(run["at"])
    given = run.get("seconds")
    # A run whose seconds are not given has a span and a time that are unknown, never nothing.
    seconds = float(given) if isinstance(given, (int, float)) else None
    return {
        "id": run.get("dispatch_id") or "",
        "vendor": run["vendor"],
        "brief": tags.get("brief") or BUG,
        "model": run.get("model", ""),
        "round": int(tags.get("round") or 0),
        "status": run.get("status", ""),
        "seconds": seconds or 0.0,
        "timed": seconds is not None,
        "span": (end - (seconds or 0.0), end),
        "prompt": run.get("prompt"),
        "reading": None,
        # A reading's follow-up, after its tries (#102): an attempt of its own, never a retry of the run before it.
        "follow": tags.get("step") == FOLLOW_UP,
    }


def tallied(review: str, mine: list[dict], runs: list[dict]) -> dict:
    """One review's counts, and what each rests on, from its records in the review log and its runs."""
    findings = [record for record in mine if record.get("kind") == "finding"]
    outcome = {record["n"]: record["outcome"] for record in mine if record.get("kind") == "outcome"}
    confirmed = {record["n"]: record["how"] for record in mine if record.get("kind") == CONFIRMED}
    lead = [record for record in mine if record.get("kind") in (SAME, APART)]
    readings = [record for record in mine if record.get("kind") == "reading"]
    counted_by = [record for record in readings if record.get("status") == "ok"]
    # A finding raised in a reading that names its runs was raised once the lead could confirm one.
    newer = {turn(record) for record in counted_by if "runs" in record}
    # Where a reading counted other findings than the log holds for its reader and round, the count is short.
    said: Counter[tuple] = Counter()
    for record in counted_by:
        said[turn(record)] += record["findings"] if isinstance(record.get("findings"), int) else 0
    held_by = Counter(turn(record) for record in findings)
    short = {where for where in set(said) | set(held_by) if said[where] != held_by[where]}
    found = defects(findings, lead)
    by_n = {record["n"]: record for record in findings}
    rows = []
    for group in found["groups"]:
        ends = [outcome.get(number, "open") for number in group]
        state = "fixed" if "fixed" in ends else "dismissed" if all(end == "dismissed" for end in ends) else "open"
        who = sorted({(*reader(by_n[number]), by_n[number].get("model", "")) for number in group})
        sure = any(number in confirmed for number in group)
        known = all(turn(by_n[number]) in newer for number in group)
        rows.append({"findings": group, "state": state, "confirmed": sure, "known": known, "by": who})
    # In the order they ended, so that a run copied into an older file of the log is not taken for the first.
    attempts = sorted((attempt_of(run) for run in dispatch.once(runs)), key=lambda made: made["span"][1])
    by_id = {made["id"]: made for made in attempts if made["id"]}
    missing, unjoined = [], []
    for record in readings:
        follow = record.get("follow")
        if isinstance(follow, str) and follow:
            if follow in by_id:
                by_id[follow]["reading"] = record
            elif record not in missing:
                missing.append(record)
        if "runs" in record:
            named = record["runs"] or []
            if (not named or not all(made and made in by_id for made in named)) and record not in missing:
                missing.append(record)
            for before, made in zip(["", *named], named, strict=False):
                if made in by_id:
                    by_id[made]["reading"] = record
                    # An attempt whose named predecessor the run log lacks cannot be said to repeat its input.
                    by_id[made]["after_missing"] = bool(before) and before not in by_id
            continue
        # An older reading names no run: it is joined to the one attempt of its reader and round that ended as it
        # did and took the seconds it records, and to none another reading was joined to.
        ended = RAN.get(str(record.get("status")), record.get("status"))
        took = record.get("seconds")
        alike = [
            made
            for made in attempts
            if (made["vendor"], made["brief"], made["round"], made["status"])
            == (*reader(record), int(record["round"]), ended)
            and (not isinstance(took, (int, float)) or abs(made["seconds"] - took) < SAME_SECONDS)
        ]
        if not alike:
            missing.append(record)
        elif len(alike) > 1 or alike[0]["reading"] is not None:
            unjoined.append(record)
        else:
            alike[0]["reading"] = record
    # Each attempt after a reader's first in a round is on the same input as the one before it, or on another.
    before_of: dict[tuple, str | None] = {}
    for made in attempts:
        where = (made["vendor"], made["brief"], made["round"])
        if made["follow"]:
            made["input"] = FOLLOW_UP
            continue
        if made.get("after_missing"):
            made["input"] = "unknown"
        elif where not in before_of:
            made["input"] = "first"
        elif made["prompt"] is None or before_of[where] is None:
            made["input"] = "unknown"
        else:
            made["input"] = "same" if before_of[where] == made["prompt"] else "new"
        before_of[where] = made["prompt"]
    issue_of = {record["issue"] for record in mine if "issue" in record}
    counted_all = bool(attempts) and not missing
    # Each try a reviewer asked for (#102) ran while no model did, and its time is the review's too.
    tries = [record for record in mine if record.get("kind") == "try"]
    try_spans = [
        (moment(record["at"]) - float(record["seconds"]), moment(record["at"]))
        for record in tries
        if isinstance(record.get("seconds"), (int, float))
    ]
    # A reading names its tries; one whose `try` records the log lacks, as a write it could not make leaves it, has
    # its review's time unknown, never short.
    # A round can hold two readings of one reviewer, a moved one and the one after it: they are counted together.
    logged_tries = Counter((record.get("vendor"), int(record.get("round") or 0)) for record in tries)
    named_tries: Counter[tuple] = Counter()
    for record in readings:
        if isinstance(record.get("tries"), list):
            named_tries[(record.get("vendor"), int(record.get("round") or 0))] += len(record["tries"])
    tries_lost = any(count > logged_tries[where] for where, count in named_tries.items()) or len(try_spans) < len(tries)
    return {
        "review": review,
        "issue": issue_of.pop() if len(issue_of) == 1 else "?",
        "findings": findings,
        "outcome": outcome,
        "confirmed": confirmed,
        "recorded": all(row["known"] for row in rows),
        "defects": rows,
        "open": found["open"],
        "refused": found["refused"],
        "short": {where[:2] for where in short},
        "lead": lead,
        "readings": readings,
        "attempts": attempts,
        "counted": counted_all,
        "timed": counted_all and all(made["timed"] for made in attempts),
        # The tries' time is the elapsed time's alone: one lost leaves that unknown and the models' time known.
        "tries_lost": tries_lost,
        "missing": missing,
        "unjoined": unjoined,
        "tries": tries,
        "spans": [made["span"] for made in attempts] + try_spans,
    }


def turn(record: dict) -> tuple[str, str, int]:
    """A reading's or a finding's reader and round: one reading of a reader counts in a round."""
    return (*reader(record), int(record.get("round") or 0))


def counted(rows: list[dict]) -> dict[str, int]:
    """The defect counts of `rows`, some of one review's defects."""
    return {
        "defects": len(rows),
        "fixed": sum(row["state"] == "fixed" for row in rows),
        "dismissed": sum(row["state"] == "dismissed" for row in rows),
        "confirmed": sum(row["confirmed"] for row in rows),
        "unresolved": sum(row["state"] == "open" for row in rows),
        "shared": sum(shared(row) for row in rows),
    }


def number(value: float, known: bool) -> str:
    """A count as the tally prints it: with `?` after it when part of it is unknown."""
    text = f"{value:,.0f}"
    return text if known else f"{text}?"


def tally(wanted: str) -> int:
    """Print the tally: a row for each review and for each reviewer and model, or one review in full."""
    records = entries()
    runs = dispatch.entries()
    reviews: dict[str, list[dict]] = {}
    for record in records:
        of = record.get("of")
        # An outcome given in a later review to a finding it carried on is the outcome of the review that raised it.
        if record.get("kind") == "outcome" and isinstance(of, list) and len(of) == 2 and isinstance(of[0], str):
            record = {**record, "review": of[0], "n": of[1]}
        if isinstance(record.get("review"), str):
            reviews.setdefault(record["review"], []).append(record)
    tagged: dict[str, list[dict]] = {}
    other: Counter[str] = Counter()
    for run in dispatch.once(runs):
        named = (run.get("tags") or {}).get("review")
        if run.get("kind") == KIND and isinstance(named, str):
            tagged.setdefault(named, []).append(run)
        else:
            other[str(run.get("kind"))] += 1
    if wanted:
        # By its start, the time, or by its end, the part a review's id has that no other of that minute has.
        found = [review for review in reviews if review.startswith(wanted) or review.endswith(wanted)]
        if len(found) != 1:
            said = f"{len(found)} reviews in the review log have an id that starts or ends {wanted}"
            print(f"review: {said}: --tally lists them")
            return 1
        one(tallied(found[0], reviews[found[0]], tagged.get(found[0], [])))
        return 0
    if not reviews:
        print("no review is in the review log")
        return 0
    rows = [tallied(review, mine, tagged.get(review, [])) for review, mine in reviews.items()]
    head = ("review", "issue", "findings", "defects", "open", "fixed", "dismissed", "confirmed", "unresolved")
    print("{:22} {:>5} {:>8} {:>8} {:>4} {:>5} {:>9} {:>9} {:>10}".format(*head), end="")
    print(" {:>6} {:>8} {:>6} {:>8} {:>8}".format("shared", "attempts", "failed", "worker s", "elapsed s"))
    for row in rows:
        counts = counted(row["defects"])
        timed, tried, whole = row["timed"], row["counted"], not row["short"]
        failed = sum(made["status"] != "ok" for made in row["attempts"])
        worker = sum(made["seconds"] for made in row["attempts"])
        spent = elapsed(row["spans"])
        # A review whose findings are short in the log has every count that rests on them short too.
        shown = {name: number(value, whole) for name, value in counts.items()}
        shown["confirmed"] = number(counts["confirmed"], whole and row["recorded"])
        print(
            f"{row['review']:22} {row['issue'] or '-':>5} {number(len(row['findings']), whole):>8} "
            f"{shown['defects']:>8} {len(row['open']):4} {shown['fixed']:>5} {shown['dismissed']:>9} "
            f"{shown['confirmed']:>9} {shown['unresolved']:>10} {shown['shared']:>6} "
            f"{number(len(row['attempts']), tried):>8} {number(failed, tried):>6} {number(worker, timed):>8} "
            f"{number(spent, timed and not row['tries_lost']):>9}"
        )
    print()
    reviewers(rows)
    changes(records)
    early = sum(not row["recorded"] for row in rows)
    untimed = sum(not row["timed"] for row in rows)
    unjoined = sum(len(row["unjoined"]) for row in rows)
    lost = sum(bool(row["short"]) for row in rows)
    print(TALLY_KEY)
    print(
        f"{early} of {len(rows)} reviews were recorded before the lead could confirm a finding: their confirmed is "
        f"unknown, and a count that adds one has `?`. {untimed} have a reading with no attempt in the run log, an "
        "attempt it names missing from it, or an attempt with no seconds: their seconds are unknown, and their "
        f"attempts too unless only seconds are missing. {lost} hold other findings than their readings counted. "
        f"{unjoined} reading(s) of older "
        "reviews join no one attempt: `--tally ID` shows them as unknown."
    )
    strays = sorted(set(tagged) - set(reviews))
    if strays:
        print(
            f"{sum(len(tagged[name]) for name in strays)} run(s) are tagged with a review the review log does not "
            f"hold ({', '.join(strays)}): in no column."
        )
    if other:
        kinds = ", ".join(f"{kind} {count}" for kind, count in sorted(other.items()))
        print(f"{sum(other.values())} run(s) of the run log are not review work, and are in no column: {kinds}.")
    return 0


def reviewers(rows: list[dict]) -> None:
    """Print a row for each reviewer and model over every review: what it raised, and the defects it is credited."""
    totals: dict[tuple[str, str, str], Counter[str]] = {}
    unknown: dict[tuple[str, str, str], set[str]] = {}
    for row in rows:
        for found in row["findings"]:
            key = (*reader(found), found.get("model", ""))
            totals.setdefault(key, Counter())["findings"] += 1
        for record in row["readings"]:
            key = (*reader(record), record.get("model", ""))
            totals.setdefault(key, Counter())["readings"] += record.get("status") == "ok"
            # The reader whose attempt is missing is the one whose attempts are unknown, and no other.
            if any(record is other for other in row["missing"]):
                unknown.setdefault(key, set()).update(("attempts", "time"))
        # The reader whose findings are short in the log is the one whose findings and defects are unknown.
        for key in list(totals):
            if key[:2] in row["short"]:
                unknown.setdefault(key, set()).add("findings")
        for made in row["attempts"]:
            key = (made["vendor"], made["brief"], made["model"])
            held = totals.setdefault(key, Counter())
            held["attempts"] += 1
            held["failed"] += made["status"] != "ok"
            held["seconds"] += made["seconds"]
            if not made["timed"]:
                unknown.setdefault(key, set()).add("time")
        for defect in row["defects"]:
            for key in defect["by"]:
                held = totals.setdefault(key, Counter())
                credit = counted([defect])
                held.update({name: value for name, value in credit.items() if name != "shared"})
                held["unique" if not credit["shared"] else "shared"] += 1
                if not defect["known"]:
                    unknown.setdefault(key, set()).add("confirmed")
    head = ("vendor", "brief", "model", "readings", "findings", "defects", "fixed", "dismissed", "confirmed")
    print("{:8} {:14} {:20} {:>8} {:>8} {:>7} {:>5} {:>9} {:>9}".format(*head), end="")
    print(
        " {:>10} {:>6} {:>6} {:>8} {:>6} {:>8}".format(
            "unresolved", "unique", "shared", "attempts", "failed", "worker s"
        )
    )
    for key in sorted(totals):
        held, doubt = totals[key], unknown.get(key, set())
        vendor, brief, model = key
        whole = "findings" not in doubt
        shown = {name: number(held[name], whole) for name in ("findings", "defects", "fixed", "dismissed")}
        shown |= {name: number(held[name], whole) for name in ("unresolved", "unique", "shared")}
        shown["confirmed"] = number(held["confirmed"], whole and "confirmed" not in doubt)
        tried = "attempts" not in doubt
        print(
            f"{vendor:8} {brief:14} {model[:20]:20} {held['readings']:8} {shown['findings']:>8} "
            f"{shown['defects']:>7} {shown['fixed']:>5} {shown['dismissed']:>9} {shown['confirmed']:>9} "
            f"{shown['unresolved']:>10} {shown['unique']:>6} {shown['shared']:>6} {number(held['attempts'], tried):>8} "
            f"{number(held['failed'], tried):>6} {number(held['seconds'], 'time' not in doubt):>8}"
        )
    print()


def changes(records: list[dict]) -> None:
    """Print a line for each change in the review log, its branch, with how many times each reviewer, a vendor and
    its brief, read it in every review of it (#263). A record that names no branch is of the issue it names alone,
    or of no change known. A change some reviewer read more than READINGS times is marked."""
    read: dict[str, Counter[tuple[str, str]]] = {}
    issues: dict[str, set] = {}
    for record in records:
        if record.get("kind") != "reading" or record.get("status") != "ok":
            continue
        named = record.get("branch") or (f"issue {record['issue']}" if record.get("issue") else "no change known")
        read.setdefault(named, Counter())[reader(record)] += 1
        if record.get("branch") and record.get("issue"):
            issues.setdefault(named, set()).add(record["issue"])
    if not read:
        return
    print(f"readings of each change, by reviewer: `*` marks one read more than {READINGS} times by a reviewer")
    for named, counts in read.items():
        number = "".join(f" (#{issue})" for issue in sorted(issues.get(named, ()), key=str))
        each = ", ".join(f"{vendor} {brief} {count}" for (vendor, brief), count in sorted(counts.items()))
        mark = "*" if max(counts.values()) > READINGS else " "
        print(f"{mark} {named}{number}: {each}")
    print()


def one(row: dict) -> None:
    """Print one review in full: each count, and the findings, lead records and attempts it rests on."""
    counts = counted(row["defects"])
    print(f"== review {row['review']}, issue {row['issue'] or 'none'}")
    print(
        f"   {number(len(row['findings']), not row['short'])} finding(s), {counts['defects']} defect(s): "
        f"{counts['fixed']} fixed, {counts['dismissed']} dismissed, {number(counts['confirmed'], row['recorded'])} "
        f"confirmed, {counts['unresolved']} unresolved, {counts['shared']} shared"
    )
    if row["open"]:
        print(f"   {len(row['open'])} pair(s) are open, each counted as two defects: there may be fewer")
    for vendor, brief in sorted(row["short"]):
        print(f"   {vendor}'s {brief} readings counted other findings than the log holds: its counts are unknown")
    if not row["recorded"]:
        print("   recorded before the lead could confirm a finding: confirmed is unknown, not none")
    for index, defect in enumerate(row["defects"], 1):
        who = ", ".join(f"{vendor} {brief} {model}" for vendor, brief, model in defect["by"])
        credit = "shared" if shared(defect) else "unique"
        sure = ", confirmed" if defect["confirmed"] else ""
        numbers = ", ".join(map(str, defect["findings"]))
        print(f"   defect {index}: finding(s) {numbers}; {defect['state']}{sure}; {credit}: {who}")
    print("findings")
    for found in row["findings"]:
        ended = row["outcome"].get(found["n"], "open")
        print(f"{found['n']:4}  {found['vendor']}  round {found['round']}  {found['path']}:{found['line']}  {ended}")
        print(f"      {' '.join(str(found.get('claim', '')).split())[:CLAIM_SHOWN]}")
        if found["n"] in row["confirmed"]:
            print(f"      confirmed: {row['confirmed'][found['n']]}")
    if row["open"]:
        print(f"ambiguous: at most {WINDOW} lines apart in one round and file, and neither joined nor kept apart")
        for pair in row["open"]:
            print(f"   {pair[0]} and {pair[1]}: --same {pair[0]} {pair[1]} if one defect, --apart if two")
    for record in row["lead"]:
        refused = any(record is other for other in row["refused"])
        skipped = "  (not applied: it contradicts the records before it)" if refused else ""
        print(f"   lead: {record['kind']} {', '.join(map(str, record['numbers']))}{skipped}")
    print("attempts")
    for made in row["attempts"]:
        seconds = f"{made['seconds']:7.1f} s" if made["timed"] else "      ? s"
        joined_to = made["reading"]
        index = next((at for at, record in enumerate(row["readings"], 1) if record is joined_to), 0)
        read_as = f"reading {index}, {joined_to.get('status')}" if joined_to else "no reading known"
        print(
            f"   {made['id'][:8] or '-':8}  {made['vendor']:8} {made['brief']:14} round {made['round']}  "
            f"{made['status']:8} {seconds}  input: {made['input']}; {read_as}"
        )
    if not row["attempts"]:
        print("   none in the run log: the time is unknown, not nothing")
    if row["tries"]:
        print("tries")
    for record in row["tries"]:
        ended_as = f"{record.get('outcome')}, exit {record.get('exit')}, {record.get('seconds')} s"
        print(f"   {record.get('vendor', '?'):8} round {record.get('round')}  try {record.get('n')}: {ended_as}")
    worker = sum(made["seconds"] for made in row["attempts"])
    spent = elapsed(row["spans"])
    timed = row["timed"]
    print(f"   worker time {number(worker, timed)} s, elapsed {number(spent, timed and not row['tries_lost'])} s")
    for record in row["missing"]:
        print(f"   unknown: {record['vendor']}'s reading in round {record['round']} has an attempt the run log lacks")
    for record in row["unjoined"]:
        print(
            f"   unknown: {record['vendor']}'s reading in round {record['round']} ({record.get('status')}) joins no "
            "one attempt"
        )


def shared(defect: dict) -> bool:
    """Whether two reviewers or more raised a defect."""
    return len({who[:2] for who in defect["by"]}) > 1


def judge(args: argparse.Namespace) -> int:
    """Record the lead's word on findings: one defect, two, or one reproduced. No record decides a stamp."""
    if args.review:
        review = args.review
        state = None
    else:
        state = load()
        if state is None:
            print("review: no review is held here, so name one: --review ID")
            return 1
        review = state["id"]
    mine = [record for record in entries() if record.get("review") == review]
    numbers = {record["n"] for record in mine if record.get("kind") == "finding"}
    # A finding carried from an earlier review has no record of its own here: the review held names it (#263).
    if state is not None:
        numbers |= {found["n"] for found in state["findings"]}
    if not mine:
        print(f"review: review {review} is not in the review log")
        return 1
    if args.same:
        kind, named, how = SAME, list(dict.fromkeys(args.same)), ""
    elif args.apart:
        kind, named, how = APART, list(dict.fromkeys(args.apart)), ""
    else:
        kind, named, how = CONFIRMED, [], args.confirmed[1].strip()
        if not args.confirmed[0].isdigit():
            given = args.confirmed[0]
            print(f"review: --confirmed takes a finding's number and then how it was reproduced, not `{given}`")
            return 2
        named = [int(args.confirmed[0])]
        if len(how.split()) < REASON_WORDS:
            print(f"review: say how finding {named[0]} was reproduced, in words the dev can read, not `{how}`")
            return 1
    if kind != CONFIRMED and len(named) < 2:
        print("review: name two findings or more, and no finding twice")
        return 2
    unknown = [number for number in named if number not in numbers]
    if unknown:
        print(f"review: review {review} has no finding {', '.join(map(str, unknown))}")
        return 1
    if kind == CONFIRMED:
        facts: dict[str, object] = {"n": named[0], "how": how}
    else:
        facts = {"numbers": named}
        lead = [record for record in mine if record.get("kind") in (SAME, APART)]
        new = {"kind": kind, **facts}
        _, refused = verdicts(numbers, [*lead, new])
        if refused and refused[-1] is new:
            print(
                f"review: that would make one defect of two findings the lead keeps apart: --apart or --same the pair "
                f"that joins them first. `--tally {review}` shows the records"
            )
            return 1
    # The record names the review's own issue and branch, never this worktree's when it holds another review.
    held = state or next((record for record in mine if "branch" in record), mine[0])
    owner = {"id": review, "author": held.get("author", "")}
    owner |= {name: held[name] for name in ("issue", "branch") if name in held}
    try:
        append(kind, owner, **facts)
    except OSError as error:
        print(f"review: nothing is recorded, as the review log could not be written: {error}")
        return 1
    said = {SAME: "one defect", APART: "two defects", CONFIRMED: f"reproduced: {how}"}[kind]
    print(f"review: recorded for review {review}: finding(s) {', '.join(map(str, named))}, {said}")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="review.py", description="The landing gate: the reviewers read a change.")
    parser.add_argument("--author", choices=VENDORS)
    parser.add_argument("--issue", type=int, metavar="NN")
    parser.add_argument("--without", choices=VENDORS, metavar="VENDOR")
    parser.add_argument("--restart", action="store_true")
    parser.add_argument("--timeout", type=int, default=TIMEOUT, metavar="SECONDS")
    parser.add_argument("--fixed", type=int, nargs="+", default=[], metavar="N")
    parser.add_argument("--dismiss", nargs=2, action="append", default=[], metavar=("N", "WHY"))
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--scratch", action="store_true")
    parser.add_argument("--tally", nargs="?", const="", metavar="ID")
    parser.add_argument("--same", type=int, nargs="+", default=[], metavar="N")
    parser.add_argument("--apart", type=int, nargs=2, default=[], metavar="N")
    parser.add_argument("--confirmed", nargs=2, default=[], metavar=("N", "HOW"))
    parser.add_argument("--review", metavar="ID")
    args = parser.parse_args(argv)
    if sum(map(bool, (args.same, args.apart, args.confirmed))) > 1:
        parser.error("give one of --same, --apart and --confirmed")
    lead = args.same or args.apart or args.confirmed
    if args.review and not lead:
        parser.error("--review names the review of --same, --apart or --confirmed, and of nothing else")
    others = (args.status, args.scratch, args.tally is not None, args.fixed, args.dismiss, args.restart, args.without)
    if lead and any(others):
        parser.error("a lead record is a command of its own: give --same, --apart or --confirmed alone")
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        if args.status:
            return status()
        if args.scratch:
            return scratch()
        if args.tally is not None:
            return tally(args.tally)
        if args.same or args.apart or args.confirmed:
            return judge(args)
        with alone():
            return close(args) if args.fixed or args.dismiss else stepped(args)
    except (FileExistsError, subprocess.CalledProcessError) as error:
        print(refused(error))
        return 1


def refused(error: FileExistsError | subprocess.CalledProcessError) -> str:
    """Why a command stopped on one of the two errors main() answers."""
    if isinstance(error, FileExistsError):
        return f"review: another review command is running in this worktree. If none is, delete {error.filename}"
    return f"review: git failed: {' '.join(error.cmd)}: {(error.stderr or '').strip()}"


def stepped(args: argparse.Namespace) -> int:
    """Take the review's next step, held: the terminal gets its counts and the state line on a pass, and on a
    failure all it printed, then the state line. The full output file, under verify.OUT, is written once the
    step ends, so none is there while a reviewer reads."""
    again = "what the lines above ask, then python tools/review.py"
    full = ROOT / verify.OUT / "review.txt"
    try:
        full.unlink(missing_ok=True)
    except OSError as error:
        # No reviewer may start while a file in the checkout holds the findings of a step before.
        print(f"review: {full.relative_to(ROOT).as_posix()} could not be removed ({error}): close what holds it open")
        return 1
    with verify.held(ROOT, "review", stream=False) as out:
        tree = ""
        try:
            # The tree the step reads: the state line names it, and the counts are for it.
            tree = verify.working_tree()
            code = step(args, tree)
            if code == 0:
                code = closed(tree)
        except subprocess.CalledProcessError as error:
            print(refused(error))
            code = 1
        except BaseException:
            verify.ending(out, ROOT, out.since(), verify.state_line(ROOT, tree, "the review stopped: run it again"))
            raise
        said = summary(tree) if code == 0 else None
        if said is None:
            said, then, code = out.since(), again, code or 1
        else:
            then = "the docs hand-over and the build report"
        verify.ending(out, ROOT, said, verify.state_line(ROOT, tree, then))
    return code


def closed(tree: str) -> int:
    """After a step that passed: 0 if the tree is still `tree`, which its stamp or its owing no review is for;
    otherwise 1, said, since the tree as it is now has neither."""
    now = verify.working_tree()
    if now == tree:
        return 0
    print(
        f"review: the tree changed while this step ran, from {tree[:12]} to {now[:12]}: what passed is for the "
        "first. Run verify, then this, again"
    )
    return 1


def summary(tree: str) -> str | None:
    """A passing step's one line: no review is owed, or the stamp stands for `tree`, with its counts. None when
    neither can be said, as when where the branch left main could not be read or moved with a fetch: the step
    fails then, and its whole output is printed."""
    try:
        key, base = key_of(tree), key_of(git("merge-base", MAIN, "HEAD").strip())
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"review: the tree or where the branch left {MAIN} could not be read as this step ends: {error}")
        return None
    how, held = standing(key, base) if tree and base else (UNSTAMPED, None)
    if how == UNOWED:
        return f"review: no review is owed: nothing outside {UNREVIEWED}/ differs from where the branch left {MAIN}"
    if how != STAMPED or held is None:
        print(f"review: the stamp does not stand for tree {tree[:12]} as this step ends ({how}): --status says why")
        return None
    readers = [row for row in held.get("reviewers") or [] if isinstance(row, dict)]
    named = (f"{row.get('vendor', '?')} {row.get('model', '?')} ({row.get('brief', BUG)})" for row in readers)
    read_by = ", ".join(named) or "no reviewer"
    readings = [reading for row in readers for reading in row.get("readings") or [] if isinstance(reading, dict)]
    met_by = sum(met(reading.get("fault")) for reading in readings)
    found = held.get("fixed", 0) + held.get("dismissed", 0)
    said = [
        f"review: the stamp stands for tree {key[:12]}, review {held['review']}, read by {read_by}",
        f"{found} finding(s): {held.get('fixed', 0)} fixed, {held.get('dismissed', 0)} dismissed",
    ]
    if held.get("unread_back"):
        said.append(f"{len(held['unread_back'])} fix(es) not read back")
    if held.get("unread_change"):
        said.append(f"{len(held['unread_change'])} reviewer(s) with a change since their last reading not read back")
    if held.get("waived"):
        said.append(f"{WAIVED}: {', '.join(held['waived'])}")
    if met_by:
        said.append(f"{met_by} fault(s) met")
    return "; ".join(said) + "; each dismissal and fault: --status"


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
