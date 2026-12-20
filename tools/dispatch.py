"""dispatch: run one vendor's CLI headless on a prompt, read-only, and record the run.

Usage, from the repo root:
    python tools/dispatch.py            tally: runs per vendor, model and kind, how many failed, mean seconds
    python tools/dispatch.py --path     print where the run log is kept
    python tools/dispatch.py --reads    a row per run: what its worker was given beside the reads its hooks
                                        reported. Counts alone
    python tools/dispatch.py --reads ID [--expect FILE] [--scan]
                                        one run in full, ID being the start of its `dispatch_id`: the files
                                        its prompt names, each tool call and how it ended, and the files its
                                        answer names. FILE is a person's list to hold them against. The run's
                                        records are found through the reads index; `--scan` reads every log
    python tools/dispatch.py --index [--rebuild]
                                        build the reads index, or bring it up to the four logs, and print what
                                        it holds, in counts; `--rebuild` empties it first
    python tools/dispatch.py --passages [--rebuild]
                                        build the lookup's passages index for this checkout, or bring it up to
                                        its files, and print what it holds, in counts; `--rebuild` empties it
                                        first
    python tools/dispatch.py --issue NN [--scan]
                                        what issue NN's work used, from its first record through its landing:
                                        model runs and their tokens, and the work no hook counts tokens for,
                                        by stage, role, vendor and model. Counts alone. Its records are found
                                        through the reads index; `--scan` reads every log
    python tools/dispatch.py --checks   from the gate log: slow checks, repeated failures, possibly flaky
                                        checks, and for a failure that recurs, an earlier fix and its evidence

Every run of a vendor's model by a harness tool goes through `run()`, so one log shows what each vendor and
model did. tools/council.py is its first caller.

Every worker may do one set of things, whatever its CLI: read a file, list a folder, search what files hold,
and run tools/look.py's six verbs (`list`, `find`, `name`, `about`, `cite`, `crate`), which do the same for a
CLI that has no tool of its own for one, print what the harness's owners and the docs say about a word, and read
the source of a crate that Cargo.lock pins. Each CLI, unmodified and signed in with its own plan, holds that set
with its own rules:
    claude    claude -p     the prompt on stdin. Its Read, Glob and Grep tools, and the Bash tool, are the
                            only tools it has (`--tools`); allow rules (`--allowedTools`) let through
                            the lookup's six verbs and no other command; with `--permission-prompts
                            none` a call no rule allows is refused, the worker is told not to retry, and
                            the run goes on. Claude Code runs its own short list of commands that only
                            read, inside the working folder, without a rule; no flag takes that away.
                            No Read rule is given, since a bare one reads outside the working folder too.
                            No MCP server
    chatgpt   codex exec    the prompt on stdin; a permission profile that reads, writes nothing and has
                            no network, and refuses the folders the CLIs keep their own files in and the
                            temporary folder (`_unread()`), where the run's copy is not; the user's config.toml
                            ignored, so on Windows the sandbox is named here, or codex refuses every
                            read; and its hooks given here as flags, with the flag that runs a hook
                            nobody has reviewed in codex: CODEX_HOOKS has why, and what that flag reaches.
                            Any command that only reads runs, the lookup among them, and `rg`, which
                            tools/pins.toml pins. Codex cuts one command's output in its middle once it is
                            longer than CODEX_CUT bytes, keeping about half of that from each end and,
                            between them, a line that says how many tokens it left out. Measured once, on
                            gpt-6.2-astra at high effort, codex-cli 0.177.4, 2026-12-15, by printing
                            numbered lines 9 and 121 bytes wide: about 20,000 bytes were kept from the
                            start and 19,700 from the end, the same at both widths. Codex sets its cut for
                            each model, and gpt-6.2-sol, tools/readtrial.py's tier, was not measured
    gemini    agy -p        the prompt as an argument, which is what caps a prompt's length; default
                            mode, which asks before an edit or a command, and in a headless run a call
                            that asks is refused and the run goes on (not plan mode, which is for
                            planning, and whose refused call ended a run with no answer; and not no mode,
                            which a headless run takes as auto, which approves edits). For this run alone,
                            a deny rule on every file write, and on Windows one allow rule, which lets
                            through the one command LOOKUP matches: the lookup of the run's copy, by its
                            whole path
The source of a crate (#238): a worker reads it through the lookup's `crate` verb, and only of a crate that the
copy's Cargo.lock pins from a registry, at the version it pins. tools/look.py finds it where cargo unpacked it,
under cargo's home, which is outside the copy, and its docstring has what it reads and what it refuses. No CLI's
own rules were widened for it: Claude has no Read rule and no folder added to its own, Codex's profile and agy's
rules are as they were, and each rule that lets the lookup through takes the one verb more. So a read outside the
copy that a CLI refused before, it refuses still. What each CLI's own reads reach of those sources was tried once,
on one file of a pinned crate named by its whole path, at the medium tier and low effort (2026-12-19; Claude Code
2.1.352, codex-cli 0.179.0, agy 1.6.1): a Claude worker's Read, Grep and Glob were each refused, as outside its
working folder; a Codex worker printed the file with a shell command, since its profile reads every folder but
`_unread()`'s; and an Antigravity worker's `read_file` opened it, a file under the user's home and outside its
copy, where it has no call that lists or searches. The verb gives all three the same list, search and read:
tried once on each CLI the same day, as a `house-reviewer` on a planted change under crates/ whose comments made
claims about winit, on that brief's tier at each vendor's default effort, each worker ran the verb's `find` and
`read`, none of those calls was refused, and each reported the planted false claim against winit's pinned source.
A worker changes nothing it is not given. Each run starts in a throwaway copy of this checkout's working tree,
as it stands when the run starts (`_copy()`), and the copy is deleted when the run ends: a write that a CLI's
rules let through lands in the copy, and `Run.changed`, with the record's `changed`, names each file the run
added, changed or removed there. That holds a write to a path inside the tree; a write that names a path outside
it by its whole path is held by the CLI's rules alone. The copy shares this repository's objects and holds
each file under `local/` that the prompt names, the files a caller writes for its worker, unless the caller runs it
with `carry` false, as tools/land.py does for the pr-writer. A caller names no tree: Tyler chose the copy made at
the run's start over a copy of a tree hash that each caller names, which would have changed idleq, review, land
and council and given review's reviewers no docs/ (2026-12-14, #159). In the prompt as sent,
this checkout's whole path is the copy's, so the lookup READS names is the copy's; in the answer and the
error, the copy's whole path is this checkout's again. The record keeps the prompt as its caller gave it. The
worker's hooks run the copy's tools/hook.py and write to this checkout's logs (gatelog.LOGS), so `--reads` and
tools/review.py's tally read them as before; a worker's records name no worktree, since the copy is none.
A worker is signed out of gh as well: GH_CONFIG_DIR names an empty folder for it, and no token variable of gh's
reaches it, so a worker that has a shell still cannot write to GitHub as the dev; nor do git's variables that
name a repository, so its git reads the copy. `worker_env()` makes that environment. READS says what each CLI
reads with under those flags, for a prompt to tell its worker, and tools/readtrial.py tries each line of it on
the CLIs themselves, but the lookup's `cite` and `crate`, for which it has no task. harness/models.toml names
the models and each vendor's default effort; a caller may ask for another of EFFORTS. It also says which model a
brief's tier means for a vendor: `tier()`.

A reviewer's try (#102) is code a model wrote and no model run: `sandboxed()` runs it in a clone of its own under
Codex's sandbox, which may write that clone alone, and is not logged here. Its docstring has how.

How a run and a try are started: each CLI, and each program this module starts, goes through
tools/check/launch.py, which on Windows gives it a console of its own with no window, so a run started by a tool
that has no console, as the after-push run of tools/land.py has none, opens no window on the dev's screen. A CLI's
three streams are files and a try's output a temporary file, so nothing it prints is lost to that console. What
the CLI starts in its turn is its own: a window one of those opens is the CLI's. A run or a try that ends early is
killed with each program it started (`launch.stop()`). A Ctrl+C in the caller's console does not reach a CLI in
a console of its own: tools/check/launch.py ends it, and each program it started, as the key once did, so a run
waiting on any thread ends then.

The log is JSON lines beside the gate log, in the git common directory (shared by every worktree, never
committed), a new file each month, `o2-runs-YYYY-MM.jsonl`; nothing deletes one. It holds one object per run
with the time, kind, vendor, model, effort, CLI version, the worktree whose tools/ started it, status, seconds,
the caller's tags, the token counts the CLI reported, what the worker was told of its limit (`told`), the prompt,
the output and the error. A status is `ok`, `failed`, `timeout`, `missing` (the CLI is not installed), `refused`
or `stopped` (the caller's `stop` said to end the run, and its CLI was killed).
Each run also has a `dispatch_id` of its own, put in its worker's environment, and tools/gatelog.py writes
it on that worker's hook and gate records. The id is 32 hex characters, made when the run starts.

A worker is told the time its run is held to: `told()` makes one paragraph from the `timeout` that ends the run,
and every prompt is sent with it first, then a blank line, then the caller's prompt. It names the seconds, says
that an answer not given by then is lost, that the worker may have no clock, and to answer with what it has, naming
what it did not reach under `Unread` where its answer has that slot, else on a last line, unless the shape its
caller asks for fixes how the answer ends: a caller that reads a fixed last line, as tools/readtrial.py's `ANSWER:`
and the pr-writer's closing fence, reads it as before. The
record keeps that paragraph apart, as `told`, beside the caller's prompt, so a prompt compares as its caller gave
it whatever its limit. The cap on what is sent stays SENT_MOST; a caller's prompt is held to MAX_PROMPT, which
leaves TOLD_MOST of it for the paragraph. A native subagent is not started here, nothing here ends it, and its
prompt names no limit.

A run is logged as it ends, unless its caller holds it (`held`): a run whose answer another worker, still
running, must not reach, as one reviewer's is from another's while they read side by side. A held run's record
is made as it ends, with the end's time, and written only when its caller calls `release()`; the record is the
same, and an agy run's has `forgotten` besides, which says whether the conversation agy saved for it was
deleted. As the run ends, a stub of it (its time, id, kind, vendor, model, status, seconds and tags, and
never its prompt or its answer) goes to a file of its own beside the log, `o2-held-YYYY-MM.jsonl`, which a
worker may read; a `blind` run's stub keeps its time, id, kind and seconds alone, as a council's does, so that
no seat learns another's vendor from it (#341). `ended()` is the log and each stub whose record is not in it
yet, so a count of the runs spent is never short while one is held, as the idle period's run limit counts them.
A held record a killed caller never released is lost, its stub left alone in the count; and a record released
late sits in the file after the records of runs that ended later.

`--reads` lays a run's record beside the hook records that carry its id, and judges nothing. It starts no
model, reads no vendor's transcript, and never prints a prompt or an answer. One run's view does print
paths, search patterns and the starts of commands, so it is for the terminal and not for a tracked file or
an issue. What it measures:

    given      the prompt's size, and each file it names by its path, as the checkout this runs from
               holds that file now
    observed   each tool call, a start and an end with one session, agent and call id making one call:
               its name, its target, a search's pattern when the hook kept one beside a folder, and how
               it ended. A file read is a call of FILE_READS; its attempts are counted by file, with the
               bounds each asked for and the size its end reported
    cited      each file the answer names by its path, with the line numbers given after it
    time       the run's seconds, and the tokens as its CLI reported them

What it leaves unknown, and says so in place of a count: the reads of a run whose record has no id,
since two workers of one vendor can run at once and the time alone does not say whose a read was; the
reads of a run none of whose hooks reported; what a shell command read, which is every read of a Codex
worker; the end of a call whose hook sent none; and whether a session lost context to compaction, which no hook
reports. One run's view also counts, each on a line of its own, the targets and the search patterns the hook
shortened. `--expect FILE` adds a person's judgement in a part of its own. FILE is TOML with two lists of
paths, `required` and `unrelated`, and each path is shown with the calls aimed at it. Whether a file
mattered is the reader's to say: a read is no proof it was used, and no read observed is no proof it was
not known.

The reads index (#270) says where one run's records are, so that `--reads ID` opens those and not every month of
both logs. It gives the report `--reads ID --scan` gives, with the same lines on stderr and the same exit;
docs/research/2026-12-19-reads-index.md has what each costs. `--reads` alone and `--checks` read no index. The
index is a SQLite file beside the logs, `o2-reads.sqlite`, one for every worktree, made by the first `--reads ID`
or `--issue NN`, or by `--index`. It is a cache and no history: the logs stay the record, and the file may be
deleted at any time. It holds, for each file of the run log, the session log, the review log and the gate log, a
checkpoint: how far the file is indexed, how many lines up to there were no record, and a digest of its first
bytes and of its last bytes before that point. For each record of the run log and the session log with a
`dispatch_id` it holds the id, the file and the two offsets `gatelog.located()` gave its line. The issue index
(#313), in the same file, holds every record of the four logs by its file and offsets, with a digest of its line,
its time, the issues it names on its own, and the keys `--issue NN` follows from one record to another: a run's
id, a review's id, a session's tool and id, and a native subagent's. It holds no prompt, answer, target, pattern,
path or any other field of a record. No hook reads or writes the index: only the commands above that use it.

Each use brings the index up to the logs first, in one transaction: a file's new bytes are read from its
checkpoint and each whole line is indexed; a file shorter than its checkpoint, or whose digest no longer matches,
is read again from its start; a file that is gone is forgotten. A last line with no LF yet is put in no table, and
is read each time as a scan reads it, until its end is written. Each place the index then gives is held to the
logs before it is used: its file is one this report reads, its bytes are one whole line, and that line is a
record with the id asked for, or for the issue index, a line whose digest is the one kept. An index with a place
that fails is built again from nothing, once, where it is, and
a file that is no database is deleted and built again, once. The index also keeps a digest of the code that
decides its rows (`_decides()`), and one made by a worktree whose tools differ there is built again. When another
process holds the index for longer than INDEX_WAIT, or this one may not write the file, as in a sandbox that
refuses the git directory, the file is left as it is, and a copy of what it last held is brought up to the logs
in memory. When no index can give the report the logs are scanned, and nothing is said of it: the report is the
scan's either way, and `--index` says what is wrong with an index.

What the digest does not see: bytes changed in place in a file whose size, first GUARD_HEAD bytes and last
GUARD_TAIL bytes before its checkpoint all stay as they were. The session log's and the gate log's writer only
ever adds at the end. The run log's is Python's append mode, and the review log's a move to the end and then a
write, so a second process's record can land on one just written: those two logs' digests reach back further for
that, and `--index --rebuild` builds the index from nothing.

`--issue NN` reads the run log with the held runs' stubs, the session log, the review log and the gate log, and
starts no model. Through the issue index it reads only the records that can change its report, and gives the
report `--issue NN --scan` gives, with the same lines on stderr: `_issue_indexed()` has the three steps that find
them. The report over them is the scan's because every record a rule below ties to NN names NN on its own, or is
reached from one that does by a run's id, a review's id or a native subagent; every group a rule reads whole (a
run's copies and its worker's records, a review's runs and records, a subagent's records, a session's start and
models) is taken whole; every count of records tied to no one issue is limited to the window, whose every record
is taken; each held stub and each last line with no LF is taken, the stubs read where a scan reads them, after the
run log and before the session log; and each log keeps its order. It falls back to
the scan as `--reads ID` does. It prints counts, kinds, briefs, vendors and models, never a prompt, an answer, a
path or a search pattern. Which records are the issue's follows the rules below: each rule gives a record a set of
issues, and a record is NN's when that set is NN alone.

    a model run    its tags (`idleq`: `issue`; `pr-text`: `branch`; `review`: the issue the review log gives
                   its review id, or for an older review that names none, the issues its runs' worktrees
                   name), the worktree its record names, and the worktrees its worker's hook records name. A
                   worktree is issue NN's when it is `local/wt/NN`
    a native       all its records, when they name one issue's worktree and no other's. When they name two,
    subagent       each record goes by its own two worktree fields, and one that names none is unassigned
    a session's    each by its own two fields. They are a lead's when the session began in the issue's worktree
    own records    or wrote a file there, as a lead in another CLI does; else the main agent's, at `coordination`
    verify, check  its `issue`; a review's records, the issue of their review

Stages: a model run's kind gives `review`, `pull request` (`pr-text`), `trace` (`idleq`) or `other`. A native
subagent whose records give its type as `lead`, the agent .claude/agents/lead.md defines, is a `lead`. Any other's role
is read from what it wrote and read, a write or read that failed not counted: a file outside docs/, a `lead`; else
the first brief under harness/agents/ of a worktree of this repository it read, by its name, as a `design-reviewer`
(a target the hook cut names none); else files under docs/ alone, or none after loading `keep-docs`, the
`doc-keeper`, at `docs`; none, a `reader`. A lead's write under docs/ is at `docs`, and no other
role's is. The rest of its records, a lead session's own and verify are `build` before the issue's first review began
and `repairs` from then on; a tool call's start and end are one call, at its start's stage. A run's role is its brief,
else its kind; a review run with no brief is the `bug-reviewer`'s, as review.py reads it.
A call's time and model are those of its first record that gives one. A session's model is the last its records
gave by the call's time, none before the first; a native subagent's, the call's own, else the one it gives most.

Counts: each model run once, whatever number of records carry its id (`once()`); `failed` is a run whose status is
not `ok`; a retry is a run with the kind, vendor, model, tags and prompt of a run of the issue that had ended before
it began, failed or not, so an answer review.py could not read and asked for again is one; so is each attempt after
a review reading's first. An attempt a review's reading names that the run log lacks, or an older reading's that no
run of its review, round and reader stands for, is an attempt whose count is unknown: each but a reading's last
failed, since review.py tries again only after a failure. A reading's follow-up (#102), the run after its tries that
the reading names apart from its attempts, is neither a retry nor a sign that the run before it failed; one the run
log lacks is an attempt whose count is unknown, and no failure. Tokens are the one total all three CLIs give
(ONE_TOTAL): never a cache read, and a cache write once, inside it. A run that did not report each field of it is
unknown: it adds nothing, and the row and every total over it say `partial`. Beside it, each field each vendor gives
apart (APART), `not given` for one it does not, and the total with cache reads (WITH_READS), which is never added to
the first. What each field holds: Claude's `input_tokens` holds no token read from or written to a cache, and its
`output_tokens` holds the reasoning, not given apart. Gemini's `input_tokens` holds no token read from a cache, its
`thinking_tokens` is a part of its `output_tokens`, and its `total_tokens` is those two added. Codex's
`total_tokens`, read from the line `tokens used` it prints on stderr, is its input not read from a cache plus its
output over the whole run, the reasoning and the cache writes inside it: Codex's blended total, not the field Codex
itself calls `total_tokens`, which also holds the cache reads. A part is never added to the count that holds it:
Gemini's `thinking_tokens` to its `output_tokens`, or either to its `total_tokens`. Not checked: whether `claude -p`
and `agy -p` report a whole run's tokens or its last call's alone; Codex's count is the whole run's.
Native subagents and sessions carry no tokens, so they are counted as agents and tool calls, and verify
as runs, a focused run apart from a full one, and the issue's total says `partial` while any did work. Each row of
that work gives its agents, its tool calls and how many of them failed. Verify is given per stage as runs and
passes, on a line `verify:` for full runs and a line `focused checks: N run(s), M passed` for focused ones, each
printed only when it has a run. Within the
window, from the issue's first record to the later of its last and its landing, every record that no rule ties to
one issue is counted and not added, since it may be this issue's: a model run that ran at any time inside it, a
native subagent's or a session's record, a worker's hook record joined to no run in the log, and a verify run on no
issue's branch. A count it could add to says `partial`, the token total among them. The landing is the first commit
on origin/main whose subject starts `Issue #NN:`; a record a rule ties to the issue after it is still the issue's.

`--checks` reads the whole gate log by a scan: it reads every record, so an index could only add its own cost. It
starts no model, judges nothing and claims no cause, and like `--reads ID` it is for the terminal: it prints step
names, rule ids, ids and short hashes of trees, seconds, issues and the paths hits name. A step or a check run
counts only when it ran to its end, `pass` or `fail`; a check run says whether a rule hit only when it has an id
of its own, counts its hits, and as many hit records name it as it counts (`gatelog.links()`), and the verify run
that started it names its tree.

    slow checks       each verify step, focused runs apart: its runs, median, p90 and longest seconds; and the
                      check runs'
    repeated failures each step and each rule that failed on two or more trees, with its failures, trees and
                      issues
    possibly flaky    each step, focused runs apart, and each rule, with both a pass and a failure on one tree. A
                      check that reads more than the tree, as the commits or the advisory database, is listed the
                      same: mixed results are no cause (Tyler, 2026-12-20)
    earlier fixes     for each rule that hit one path on two or more issues' branches: going back from its latest
                      hit, the first earlier hit on another issue's branch that a later check on that branch, on
                      another tree, ran the rule after with no hit at that path, where `git diff` says the file
                      differs between the two trees. Later is by the records' times, and by their places in the
                      log only where a time does not read or two are the same, since a swept spool's record lands
                      after later ones. That is the fix, with its issue and the two checks and trees.
                      A later pass where the file did not change, or whose trees git no longer has, is said to show
                      no cause: a later pass alone establishes none (Tyler, 2026-12-20)

A dispatched worker cannot dispatch: `run()` refuses inside one, so a council seat cannot convene a council.
"""

from __future__ import annotations

import contextlib
import datetime
import functools
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, BinaryIO

if TYPE_CHECKING:
    import sqlite3

sys.path[:0] = [str(Path(__file__).resolve().parent / "check")]

import gatelog  # noqa: E402
import launch  # noqa: E402
import look as lookup_module  # noqa: E402
import pins  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "harness" / "models.toml"
NAME = "o2-runs-{month}.jsonl"
# The one file the log was before it had a file each month. It is still read, first.
FIRST = "o2-runs.jsonl"
# Beside the run log: a stub for each held run, written as it ends, with no prompt and no answer. A stub whose
# run is not yet in the run log is a run that ended and is still held: `ended()` counts it.
STUBS = "o2-held-{month}.jsonl"
# What a stub keeps of its run's record.
STUB_KEYS = ("at", "dispatch_id", "kind", "vendor", "model", "status", "seconds", "tags")
# The permission profile a Codex worker runs under, and the folders it refuses: `_unread()` has why.
PROFILE = "o2-worker"
# The profile a reviewer's try runs under (#102): read as a worker reads, write its own copy alone, no network.
TRY_PROFILE = "o2-try"
# How much of what a sandboxed command printed is kept, from its end: a try is read by its last lines.
TRY_TAIL = 64 * 1024
# A conversation id as agy gives one. `agy conversations clean` is never run with anything else: with no id it
# could match every saved conversation.
CONVERSATION = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
# How long `agy conversations clean` may take, as `_version()` allows its own call.
CLEAN_TIMEOUT = 60
# The folder, in the system's temporary folder, that holds each run's own folder while it runs: its prompt, and
# the CLI's output and answer as it ends.
RUNS = "o2-dispatch"
# Where agy keeps its own files: a conversation's working folder is `brain/<id>` there, which its clean leaves.
AGY_HOME = (".gemini", "antigravity-cli")
CLI = {"claude": "claude", "chatgpt": "codex", "gemini": "agy"}
# Windows caps a command line at 32,767 characters and agy takes its prompt as an argument. The cap holds
# for every vendor, so the same prompt can always go to all three. SENT_MOST is what is sent, the paragraph
# `told()` puts first included; MAX_PROMPT, what is left of it for a caller's prompt.
SENT_MOST = 30_000
# The most characters `told()` gives, the blank line after it included, for any timeout up to TOLD_SECONDS.
TOLD_MOST = 450
TOLD_SECONDS = 10**9
MAX_PROMPT = SENT_MOST - TOLD_MOST
# One argument of the lookup, as a regular expression: a path or a word with nothing in it that a shell reads
# as more than text. No space, no quote, no `$`, `;`, `|`, `&`, `<`, `>`, backtick or bracket.
PLAIN = r"[A-Za-z0-9_./:-]+"
# The folder, in the user's home, that holds each run's copy of the tree while it runs. Not in the system's
# temporary folder, which a Codex worker is refused (`_unread()`): codex reads the AGENTS.md of the folder it runs in
# before it grants its sandbox a read of that folder, and its sandbox is refused what the temporary folder holds
# (tried 2026-12-14). Apart from RUNS too, whose run folders hold answers a held run's worker must not reach.
COPIES = ".o2-copies"
# A copy older than this many seconds was left by a run that never ended its own (a killed caller, or a folder
# Windows held open): the next run deletes it.
STALE = 86_400
# How long a copy is left after its CLI exits before what changed in it is read and it is deleted, for a hook or
# another child still running; and how long its deletion is tried again while something holds a file of it.
SETTLE, LET_GO = 2.0, 10.0
# The most bytes a file, or the whole of a folder, the prompt names under `local/` may hold to be carried.
CARRY_MOST = 64 * 1024 * 1024
# A path under `local/` as a prompt names one, from the repo root: a file or a folder a caller wrote for its
# worker, which the copy is given.
CARRIED = re.compile(r"(?<![\w./\\-])local/[\w./-]*[\w-]")
# The lookup, by its whole path: a rule then names the run's own script and no other, whatever folder the worker
# runs the command in. READS names this checkout's; in the prompt as sent it is the copy's.
LOOK = (ROOT / "tools" / "look.py").as_posix()


def lookup(look: str) -> str:
    """The one shell command a worker's rule allows, as a regular expression: the lookup at `look` with one of its
    six verbs, each of which only reads, and arguments that are plain words: for `cite`, as many as the lookup
    takes, and for `crate`, the crate's name and then one of its three forms."""
    more = lookup_module.CITE_WORDS - 1
    crate = rf"crate {PLAIN} (list( {PLAIN})?|(find|read) {PLAIN}( {PLAIN})?)"
    return (
        rf"python {re.escape(look)} "
        rf"(list( {PLAIN})?|(find|name) {PLAIN}( {PLAIN})?|about {PLAIN}|cite {PLAIN}( {PLAIN}){{0,{more}}}|{crate})"
    )


# agy's allow rule, for this checkout's lookup. On a Windows shell agy holds a rule against the whole command
# line, so nothing can be chained to a line this matches or put in place of an argument.
LOOKUP = lookup(LOOK)
# Whether a rule that allows the lookup is given. A copy's path that is not plain, one with a space or a short
# name's `~` in it, would have to be quoted, which the rule refuses. This checkout's path need not be plain: the
# prompt as sent names the copy's. agy's rule is given on Windows alone: on another shell agy's docs say it
# matches a rule by its leading words, and what may follow them was not tried. Without it, the worker reads as
# READS then says.
PLAIN_PATHS = re.fullmatch(PLAIN, (Path.home().resolve() / COPIES / "x" / "tools" / "look.py").as_posix()) is not None
WHOLE_LINE = sys.platform == "win32" and PLAIN_PATHS
# The hook events a Codex worker reports, each to tools/hook.py by the call .codex/hooks.json makes for a
# session. They are given to codex as flags because it loads that file for no worker: with the user's
# config ignored, codex holds the project untrusted and reads none of its .codex/ folder, and the review of
# each hook that codex asks for is kept in the user's config too. So the hooks are named here, and
# `--dangerously-bypass-hook-trust` runs them unreviewed. What that flag reaches in a worker's run is these
# calls and no other hook: the user's config is not loaded, and the project's stays unread.
CODEX_HOOKS = ("SessionStart", "PreToolUse", "PostToolUse", "SubagentStart", "SubagentStop", "SessionEnd")
# The lookup's six verbs, as READS gives them to a worker that runs them by a rule.
LOOK_VERBS = (
    f"`python {LOOK} list FOLDER` prints the files under a folder of this repository, `python {LOOK} find WORD "
    f"FOLDER` prints `path:line: text` for each line that holds WORD, `python {LOOK} name NAME FOLDER` prints "
    f"where a Python file defines NAME, with its signature, and each place one uses it, and `python {LOOK} about "
    "WORD` prints each passage that holds WORD of what owns a rule of the harness: the tools' docstrings, the check "
    f"rules, the skills, the briefs, the AGENTS.md files, the glossary and the rulings, and `python {LOOK} cite "
    f"WORD WORD` prints the passages of those and of every Markdown file under docs/ that hold each of one to "
    f"{lookup_module.CITE_WORDS} WORDs, the best first, each with its kind, its heading and, for research, what "
    "its file says of how far it was checked. FOLDER is a path from the repository root and optional in the "
    "first three; `about` takes WORD alone. The source of a crate that this repository's Cargo.lock pins is "
    "outside the repository, where cargo unpacked it; read it with the lookup's `crate`: "
    f"`python {LOOK} crate NAME list FOLDER` prints the crate's files, `python {LOOK} crate NAME find WORD FOLDER` "
    f"each line of them that holds WORD, and `python {LOOK} crate NAME read FILE LINE` the lines of FILE from LINE, "
    f"each with its number, at most {lookup_module.LIMIT} a call, its last line saying where to read on. There "
    "NAME is the crate's name, or `NAME:VERSION` where the lock pins it more than once, FOLDER and FILE are paths "
    "from the crate's root, as `src/lib.rs`, and FOLDER and LINE are optional. FOLDER, FILE, WORD and NAME are "
    "letters, digits and `_ . / : -` alone."
)
# How many bytes of one command's output a Codex worker is shown before the middle is cut: about 10,000 tokens,
# Codex counting a token as about 4 bytes. The module's docstring has how it was measured, and on which model.
CODEX_CUT = 40_000
# What a worker reads with under the flags `_command()` gives its CLI: a prompt tells its worker, so that it
# makes no other call. One set for all three, each line saying how its CLI does it. A flag that moves in
# `_command()` moves its line here.
READS = {
    "claude": (
        "the Read, Glob and Grep tools: open a file, find files by a pattern, search what files hold. And the "
        "Bash tool for one command alone, typed exactly as here, with no quotes, no pipe and nothing before or "
        f"after it: {LOOK_VERBS} Run no other command. A write, and any command that needs a permission, is "
        "refused."
        if PLAIN_PATHS
        else "the Read, Glob and Grep tools: open a file, find files by a pattern, search what files hold. "
        "No shell command."
    ),
    "chatgpt": (
        "shell commands that only read, in a sandbox that refuses a write: print a file, list a folder, "
        f"search the repository. Among them the lookup: {LOOK_VERBS} Search with `rg`, as in `rg -n WORD FOLDER`, "
        "which prints `path:line:text` for each line that holds WORD. The folders the three CLIs keep their own "
        "files in, and the system's temporary folder, are refused to a read as well. One command's output longer "
        f"than about {CODEX_CUT:,} bytes is cut in its middle: you are shown its start and its end, and a line "
        "saying how many tokens were left out between them. So read a long file in parts, each shorter than that: "
        "`rg -n WORD FILE` for the lines you want, or `Get-Content FILE | Select-Object -Skip N -First M` for M "
        "lines after the first N."
    ),
    "gemini": (
        "`read_file`: open a file by its path. And `run_command` for one command alone, typed exactly as "
        f"here, with no quotes, no pipe and nothing before or after it: {LOOK_VERBS} Every other command, and "
        "every write, is refused."
        if WHOLE_LINE
        else "`read_file` alone: open a file by its path. `run_command` is refused here, and nothing lists a "
        "folder or searches, so take each path from the file list."
    ),
}
TIMEOUT = 900
# What a worker is told of its limit, first in every prompt: `told()` fills in the seconds.
TOLD = (
    "Your time: this run is ended {seconds} seconds after its CLI starts, and an answer not given by then is "
    "lost. You may have no clock, so pace your reading to answer well inside that. If you cannot finish, "
    "stop reading and answer with what you have, in the shape asked for below. Name what you did not reach "
    "under `Unread` where that shape has the slot, else on a last line, unless the shape fixes how you end."
)
# How often, in seconds, a run asks its caller's `stop` whether to end.
POLL = 1.0
# The reasoning efforts all three CLIs take.
EFFORTS = ("low", "medium", "high")
# Set in a worker's environment; `run()` refuses when it finds it.
INSIDE = "O2_DISPATCHED"
# What `_wait()` answers for a run its caller ended, where an exit code would stand.
STOPPED = "stopped"
# What a Claude Code session (2.1.337) exports into its shell. A worker started from one must not inherit
# the lead's session, effort or messaging channel. Tyler's own CLAUDE_* settings are not listed and stay.
LEAD_SESSION = (
    "CLAUDECODE",
    "CLAUDE_CODE_BRIDGE_SESSION_ID",
    "CLAUDE_CODE_CHILD_NOTES_DIR",
    "CLAUDE_CODE_CHILD_SESSION",
    "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_CODE_EXECPATH",
    "CLAUDE_CODE_MESSAGING_SOCKET",
    "CLAUDE_CODE_MESSAGING_TOKEN",
    "CLAUDE_CODE_SESSION_ATTENDED",
    "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CODE_STARTER_READS_FOLDER_SETTINGS",
    "CLAUDE_EFFORT",
    "CLAUDE_PID",
)
# Where gh takes a token from before it reads its config folder. None reaches a worker.
GH_TOKENS = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")
_WRITING = threading.Lock()
# The tool calls that open one file by its path, in any of the three CLIs. `--reads` counts these by file.
# Every other call is listed under its own name: a search, a listing or a shell command is aimed at a
# pattern, a folder or a command's start, which names no one file. A read whose target the hook shortened,
# or was given none for, is counted as an attempt and under no file.
FILE_READS = ("Read", "read_file")
# The `name` of .claude/agents/lead.md, which Claude Code's hooks give as a native subagent's `agent_type`.
LEAD = "lead"
# How `--reads` words a call that has a start record and no end record.
NO_END = "no end"
# A run of path characters, with a drive before it and a line number after it when they are given.
REFERENCE = re.compile(r"((?:[A-Za-z]:)?[\\/]?[\w.\-]+(?:[\\/][\w.\-]+)*)(?::(\d+))?")
# What the last lines of one run's view always say.
NEVER_KNOWN = (
    "whether the session lost context to compaction: no hook reports one",
    "what the worker read through a shell command, and what it took in from a file it did read",
    "a call its CLI refused before running it, where the CLI sends no start: nothing is recorded",
)


@dataclass(frozen=True)
class Run:
    """One finished run. `output` is empty unless `status` is ok. `dispatch_id` is the id its record carries.

    `record` is the record of a held run, which `release()` writes; a run not held was logged as it ended.
    `changed` names, from the repo root, each file the worker added, changed or removed in its copy of the tree.
    """

    vendor: str
    model: str
    effort: str
    status: str
    output: str
    error: str
    seconds: float
    dispatch_id: str = ""
    record: dict | None = field(default=None, compare=False, repr=False)
    changed: tuple[str, ...] = ()


@functools.cache
def models() -> dict:
    """harness/models.toml: each vendor's default effort, and its table of short name to model name."""
    return tomllib.loads(MODELS.read_text(encoding="utf-8"))


def tier(name: str, vendor: str) -> str:
    """The row of `vendor`'s table that harness/models.toml gives the tier `name`, for `run()`."""
    return models()["tier"][name][vendor]


def told(timeout: int) -> str:
    """The paragraph every prompt is sent with first: the seconds `timeout` gives, the very number `_wait()` ends
    the run on."""
    return TOLD.format(seconds=timeout)


def sent(prompt: str, timeout: int) -> str:
    """The prompt as its worker is given it, before the copy's path replaces this checkout's: the paragraph on its
    limit, a blank line, then the caller's prompt."""
    return f"{told(timeout)}\n\n{prompt}"


def delivered(record: dict) -> str:
    """The prompt a recorded run's worker was given, as `sent()` made it: a record from before `told` was kept is
    its prompt alone."""
    prompt = record.get("prompt", "")
    return f"{record['told']}\n\n{prompt}" if record.get("told") else prompt


def log_path() -> Path:
    """This month's run log: beside the gate log."""
    return gatelog.log_dir() / NAME.format(month=time.strftime("%Y-%m"))


def entries() -> list[dict]:
    """Every recorded run, oldest first. It only reads: a line that is no JSON object is passed over, said on stderr."""
    return records(sources())


def sources() -> list[Path]:
    """The run log's files, oldest first: what `entries()` reads."""
    folder = gatelog.log_dir()
    return [folder / FIRST, *sorted(folder.glob(NAME.format(month="*")))]


def ended(paths: list[Path] | None = None) -> list[dict]:
    """Every run that has ended: each recorded run, then the stub of each held run whose record is not written yet.
    `paths` are the run log's files when the caller has listed them.

    A stub has no prompt and no answer. This is the count of runs spent, which a held run must not leave short.
    """
    logged = records(sources() if paths is None else paths)
    written = {entry.get("dispatch_id") for entry in logged}
    return logged + [stub for stub in records(stub_sources()) if stub.get("dispatch_id") not in written]


def stub_sources() -> list[Path]:
    """The held runs' stubs' files, oldest first."""
    return sorted(gatelog.log_dir().glob(STUBS.format(month="*")))


def records(paths: list[Path]) -> list[dict]:
    """The JSON objects of the files at `paths` that exist, a line each, in order, read by `gatelog.read()`.

    A line that is no JSON object, a record cut short for one, is passed over, and how many in which file is
    said on stderr: one such line must not stop every reader of a log. tools/review.py reads its log so too.
    """
    return gatelog.read(paths, "dispatch")


def run(
    vendor: str,
    name: str,
    prompt: str,
    *,
    kind: str,
    effort: str = "",
    tags: dict[str, str] | None = None,
    timeout: int = TIMEOUT,
    stop: Callable[[], bool] | None = None,
    held: bool = False,
    blind: bool = False,
    carry: bool = True,
) -> Run:
    """Run `vendor`'s model `name`, a row of harness/models.toml, on the prompt; record the run and return it.

    `effort` is one of EFFORTS, or empty for the vendor's default. `kind` names the caller's task and `tags`
    are the caller's own labels; both go into the record unread. `stop` is asked before the CLI is started
    and every POLL seconds while it runs, and the run ends `stopped` once it answers true.
    With `carry` false the copy holds nothing from `local/`, whatever the prompt names: for a prompt whose data a
    caller did not write, as the pr-writer's diff, which may name a file there that is not for a worker (#133).
    A `held` run is one whose answer another worker still running must not reach. Its record is made as it
    ends, its time the end's, and is not written: it rides on the Run, and the caller writes it with
    `release()` once the workers it is held from have ended. A stub of it, with no prompt and no answer, is
    written at once, so that `ended()` counts it. A `blind` held run's stub keeps its time, id, kind and seconds
    alone, its vendor, model, status and tags empty, for a caller whose labels would tie a vendor to a place a
    worker still running reads, as a council's seat; its record is whole. An agy run's saved conversation is
    deleted as it ends, and its record's `forgotten` says whether it was.
    Never raises for a run that went wrong: the status says how it ended. What does pass through is an
    interrupt from the keyboard, and the CLI is killed before it does.
    """
    table = models()
    model = table[vendor][name]
    effort = effort or table["effort"][vendor]
    dispatch_id = os.urandom(16).hex()
    started = time.monotonic()
    # What the run's copy showed, which `_attempt` fills in: the files the worker changed there.
    seen: dict[str, tuple[str, ...]] = {}
    with tempfile.TemporaryDirectory(prefix="o2-dispatch-", dir=_runs_home(), ignore_cleanup_errors=True) as folder:
        status, output, error, usage, saved = _attempt(
            vendor, model, effort, prompt, Path(folder), timeout, stop, dispatch_id, seen, carry
        )
    output = output.strip() if status == "ok" else ""
    changed = seen.get("changed", ())
    done = Run(vendor, model, effort, status, output, error, _since(started), dispatch_id, changed=changed)
    entry = _entry(done, kind, tags or {}, prompt, usage, told(timeout))
    if not held:
        _append(NAME, entry)
        return done
    # The stub first: the run has ended, and a count of the runs spent must not wait on agy's clean.
    stub = {key: entry[key] for key in STUB_KEYS}
    if blind:
        stub |= {"vendor": "", "model": "", "status": "", "tags": {}}
    _append(STUBS, stub)
    if vendor == "gemini":
        entry["forgotten"] = _forget(saved)
    return Run(vendor, model, effort, status, output, error, done.seconds, dispatch_id, entry, changed)


def release(runs: list[Run]) -> None:
    """Write the record of each held run, in the order given. Never raises, as a run's own record never does."""
    for done in runs:
        if done.record is not None:
            _append(NAME, done.record)


def _runs_home() -> Path | None:
    """The folder each run's own folder is made in: RUNS in the system's temporary folder, or that folder itself
    when RUNS cannot be made. `_unread()` refuses RUNS to a Codex worker even where it leaves the rest readable."""
    home = Path(tempfile.gettempdir()) / RUNS
    try:
        home.mkdir(exist_ok=True)
    except OSError:
        return None
    # One made by another user, or a file of that name, would refuse the run's folder: the run is never lost to it.
    return home if home.is_dir() and os.access(home, os.W_OK | os.X_OK) else None


def _since(started: float) -> float:
    return round(time.monotonic() - started, 1)


def _attempt(
    vendor: str,
    model: str,
    effort: str,
    prompt: str,
    folder: Path,
    timeout: int,
    stop: Callable[[], bool] | None,
    dispatch_id: str,
    seen: dict | None = None,
    carry: bool = True,
) -> tuple[str, str, str, dict, str]:
    """Start the CLI in a copy of the tree and wait for it. Returns the status, the output, the error, the token
    counts, and the id of the conversation agy saved for the run, or nothing when there is none or its output gave
    none. `seen` is given `changed`: each file the worker changed in its copy, from the repo root. `carry` is
    run()'s."""
    if os.environ.get(INSIDE):
        return "refused", "", "a dispatched worker cannot dispatch", {}, ""
    program = shutil.which(CLI[vendor])
    if program is None:
        return "missing", "", f"{CLI[vendor]} is not on PATH", {}, ""
    # The prompt its caller sized, and not the one sent: the copy's longer path fits in what the cap leaves of
    # Windows' 32,767 characters.
    if len(prompt) > MAX_PROMPT:
        return "failed", "", f"the prompt is {len(prompt):,} characters; the cap is {MAX_PROMPT:,}", {}, ""
    if stop is not None and stop():
        return "stopped", "", "its caller ended the run before its CLI was started", {}, ""
    try:
        copy = _copy(prompt if carry else "")
    except (OSError, subprocess.CalledProcessError) as error:
        return "failed", "", f"the copy of the tree could not be made ({type(error).__name__}: {error})", {}, ""
    try:
        before = _snapshot(copy)
        answer = folder / "answer.txt"
        arguments, piped = _command(vendor, model, effort, _rebased(sent(prompt, timeout), ROOT, copy), answer, copy)
        env = worker_env(vendor, folder, dispatch_id)
        # Files, not pipes: a killed CLI's children can hold a pipe open and hang the read.
        (folder / "in.txt").write_text(piped, encoding="utf-8")
        with (
            (folder / "in.txt").open("rb") as source,
            (folder / "out.txt").open("wb") as out,
            (folder / "err.txt").open("wb") as err,
        ):
            try:
                process = launch.start(
                    [program, *arguments], cwd=copy, env=env, stdin=source, stdout=out, stderr=err
                )
            except OSError as error:
                # Windows refuses a command line past 32,767 characters, and the copy's path is longer than this
                # checkout's in what was sent.
                return "failed", "", f"its CLI could not be started ({type(error).__name__}: {error})", {}, ""
            try:
                code = _wait(process, timeout, stop)
            except BaseException:
                _stop(process)
                raise
        # A hook the CLI started may still be writing: what it leaves is seen, and moved into the logs, after it.
        time.sleep(SETTLE)
        if seen is not None:
            seen["changed"] = _changed(before, _snapshot(copy))
    finally:
        _discard(copy)
    if code is None:
        return "timeout", "", f"no answer in {timeout} s", {}, ""
    if code == STOPPED:
        return "stopped", "", "its caller ended the run", {}, ""
    stdout = (folder / "out.txt").read_text(encoding="utf-8", errors="replace")
    stderr = (folder / "err.txt").read_text(encoding="utf-8", errors="replace")
    saved = _conversation(stdout) if vendor == "gemini" else ""
    try:
        output, usage, fault = READERS[vendor](stdout, stderr, answer)
    except (ValueError, OSError) as error:
        output, usage, fault = "", {}, f"its output could not be read ({type(error).__name__})"
    output, stderr = _rebased(output, copy, ROOT), _rebased(stderr, copy, ROOT)
    counts = {key: value for key, value in usage.items() if isinstance(value, int)}
    if code != 0 or fault or not output.strip():
        return "failed", "", f"exit {code}; {fault or 'no answer'}; {stderr.strip()[-600:]}", counts, saved
    return "ok", output, "", counts, saved


def _copies_home() -> Path:
    """The folder each run's copy is made in, COPIES in the user's home, by its whole path."""
    home = Path.home().resolve() / COPIES
    home.mkdir(exist_ok=True)
    return home


def clone_tree(source: Path, tree: str, folder: Path) -> None:
    """Make `folder`, empty or not there, a clone of the repository at `source` that shares its objects, with the
    tree `tree` checked out over the commit `source` is on and staged. Raises CalledProcessError when git does.

    Its git commands are run without the caller's variables that name a repository's parts, so an index one
    names is never `source`'s. tools/review.py's `--scratch` makes its clone here too.
    """
    env = {name: value for name, value in os.environ.items() if name not in git_locals()}
    for args, where in (
        (("clone", "-q", "--shared", "--no-checkout", str(source), str(folder)), source),
        (("read-tree", "-u", "--reset", tree), folder),
    ):
        launch.run(["git", *args], cwd=where, env=env, capture_output=True, check=True)


@functools.cache
def git_locals() -> frozenset[str]:
    """The environment variables git reads as naming a repository's parts: GIT_DIR, GIT_INDEX_FILE and the rest.
    tools/verify.py runs the tools' tests without them."""
    done = launch.run(["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, check=True)
    return frozenset(done.stdout.split())


def _copy(prompt: str) -> Path:
    """A throwaway copy of this checkout's working tree as it stands, with each path under `local/` the prompt
    names; made in a folder of its own under COPIES, after copies left behind there are deleted.

    The working tree is what git tracks and would track, so nothing git ignores is in it but what is carried."""
    import verify  # here: dispatch is loaded by tools/look.py's `name` verb, which needs none of verify

    home = _copies_home()
    for left in home.iterdir():
        try:
            old = time.time() - left.stat().st_mtime > STALE
        except OSError:
            continue
        if old:
            # Deleted with what its spool holds: the copy may have been another checkout's, whose logs these are not.
            shutil.rmtree(left, onexc=_writable)
    # Made by mkdir and not by tempfile.mkdtemp, which on Windows gives a folder an access list of its own that
    # inherits nothing: Codex's sandbox could then read nothing in it. A name taken is drawn again.
    while True:
        copy = (home / os.urandom(8).hex()).resolve()
        try:
            copy.mkdir()
            break
        except FileExistsError:
            continue
    try:
        clone_tree(ROOT, verify.working_tree(), copy)
        _carry(prompt, copy)
    except BaseException:
        _discard(copy)
        raise
    return copy


def _carry(prompt: str, copy: Path) -> None:
    """Copy into `copy` each file or folder under this checkout's `local/` that the prompt names, by a path from the
    repo root or by its whole path, as `_carried()` allows it. One that is not there is left out: the worker finds
    it missing, and says so under its fault.

    The prompt holds the issue's text as well as what its caller wrote, and either may name a path under `local/`.
    A worker in the checkout could read all of `local/`; its copy holds what the prompt names, within those bounds.
    """
    local = (ROOT / "local").resolve()
    text = re.sub(_root_pattern(ROOT) + r"[\\/]+", " ", prompt, flags=_CASE)
    for named in sorted(set(CARRIED.findall(text))):
        source = ROOT / named
        try:
            if not _carried(source, local):
                continue
            target = copy / named
            if source.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
            else:
                shutil.copytree(source, target, dirs_exist_ok=True)
        except OSError:
            continue


def _carried(source: Path, local: Path) -> bool:
    """Whether a path the prompt names under `local` goes into the copy. A file does, up to CARRY_MOST bytes. A
    folder does when it is two levels or more below `local`, as a caller's folder for one worker is (`local/names/
    <tree>`, never all of `local/review`); when it holds no checkout, as a worktree or a clone is; and when the whole
    of it is no more than CARRY_MOST bytes. Neither does when a link or a junction takes it, or anything in it,
    outside where it is named: what that points at may lie outside the repository."""
    if not source.exists() or source.resolve() != source.absolute() or not source.resolve().is_relative_to(local):
        return False
    if source.is_file():
        return source.stat().st_size <= CARRY_MOST
    if len(source.resolve().relative_to(local).parts) < 2:
        return False
    total = 0
    for path in source.rglob("*"):
        if path.name == ".git" or path.resolve() != path.absolute():
            return False
        total += path.stat().st_size if path.is_file() else 0
        if total > CARRY_MOST:
            return False
    return True


# Whether a path is matched by case: Windows' file system is not.
_CASE = re.IGNORECASE if os.name == "nt" else 0


def _root_pattern(root: Path) -> str:
    """A regular expression for the whole path of `root`, with either slash between its parts."""
    return r"[\\/]+".join(re.escape(part) for part in root.as_posix().split("/"))


def _rebased(text: str, source: Path, to: Path) -> str:
    """`text` with each whole path that starts at the folder `source` made to start at `to`."""
    return re.sub(_root_pattern(source) + r"(?![\w.-])", lambda _: to.as_posix(), text, flags=_CASE)


def _snapshot(root: Path) -> dict[str, tuple[int, int]]:
    """Each file under `root`, its git directory aside, by its path from there: its size and its time of change."""
    found: dict[str, tuple[int, int]] = {}
    for folder, folders, files in os.walk(root):
        if Path(folder) == root:
            folders[:] = [name for name in folders if name != ".git"]
        for name in files:
            path = Path(folder, name)
            try:
                stat = path.lstat()
            except OSError:
                continue
            found[path.relative_to(root).as_posix()] = (stat.st_size, stat.st_mtime_ns)
    return found


def _changed(before: dict[str, tuple[int, int]], after: dict[str, tuple[int, int]]) -> tuple[str, ...]:
    """Each path added, removed or changed between two snapshots. A folder made empty is no file, and is not seen."""
    moved = {path for path in before.keys() & after.keys() if before[path] != after[path]}
    return tuple(sorted(set(before) ^ set(after) | moved))


def _discard(copy: Path) -> None:
    """Delete a run's copy: first move any spool its hooks left there into the logs, and again before each try. A
    copy whose spool could not be moved is left, its records in it.

    It tries again for LET_GO seconds while something holds a file of it, as a running process holds its working
    folder on Windows. A copy still there after that is left, and a later run deletes it once it is STALE, with what
    its spool holds: as gatelog's docstring says of a worktree removed before its spool was moved, that is lost.
    """
    ends = time.monotonic() + LET_GO
    while True:
        if not _unspool(copy):
            return
        shutil.rmtree(copy, onexc=_writable)
        if not copy.exists() or time.monotonic() >= ends:
            return
        time.sleep(0.5)


def _unspool(copy: Path) -> bool:
    """Move the spool a copy's hooks left into this checkout's logs. Whether nothing is left to move; never raises.

    A spool the logs refuse, or that is no spool gatelog can read, stays where it is, whole, as gatelog's sweep
    leaves one."""
    try:
        gatelog._sweep([copy])
    except Exception as error:  # noqa: BLE001 - whatever refused it, the spool is left as it was
        print(f"dispatch: a worker's spooled hook records were not moved, so its copy {copy} is left with them "
              f"({type(error).__name__})", file=sys.stderr)  # fmt: skip
        return False
    return True


def _writable(_function: object, path: str, _error: BaseException) -> None:
    """For a deletion that failed: a file git made read-only is made writable and deleted; any other is passed over."""
    try:
        os.chmod(path, 0o700)
        if os.path.isdir(path):
            os.rmdir(path)
        else:
            os.unlink(path)
    except OSError:
        pass


def _conversation(stdout: str) -> str:
    """The id of the conversation agy's JSON output names, or nothing when it names none or is not JSON."""
    try:
        data = json.loads(stdout)
    except ValueError:
        return ""
    found = data.get("conversation_id") if isinstance(data, dict) else None
    return found if isinstance(found, str) else ""


def _forget(conversation: str) -> str:
    """Delete the conversation agy saved for a run, by its id alone. `yes`, or why it was not deleted.

    agy saves every run, a headless one too, with no flag to keep it from doing so, and the saved conversation
    holds the answer. A run that gave no id (it ran out of time, was stopped, or its output was not JSON) leaves
    its conversation where agy put it.
    """
    if not CONVERSATION.fullmatch(conversation):
        return "no: its output gave no conversation id"
    program = shutil.which(CLI["gemini"])
    if program is None:
        return f"no: {CLI['gemini']} is not on PATH"
    try:
        done = launch.run(
            [program, "conversations", "clean", "--yes", conversation],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CLEAN_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"no: `agy conversations clean` did not finish ({type(error).__name__})"
    if done.returncode != 0:
        return f"no: `agy conversations clean` exited {done.returncode}: {(done.stderr or done.stdout).strip()[-200:]}"
    # The clean deletes the conversation and leaves its working folder, whose logs hold the whole transcript, the
    # answer included (seen 2026-12-14, agy 1.5.30). That folder goes too, by the same id.
    left = Path.home().joinpath(*AGY_HOME, "brain", conversation)
    shutil.rmtree(left, ignore_errors=True)
    if left.exists():
        return f"no: the conversation was deleted and its folder brain/{conversation} was not"
    return "yes"


def worker_env(vendor: str, folder: Path, dispatch_id: str) -> dict[str, str]:
    """The environment a worker's CLI is started in: this one's, less the lead's session, every gh token and git's
    variables that name a repository's parts, so that its git reads the copy it runs in and no other. Its PATH is
    `pins.environment()`'s, so a tool tools/pins.toml pins, `rg` among them, is found as verify finds it, even from
    a shell opened before it was installed.

    `folder` is the run's own, and gh's config folder for the worker is made empty inside it. The worker's hooks
    write to this checkout's logs, and no Python it starts leaves a compiled file in its copy. A CARGO_HOME that
    is a relative path is given as this checkout's folder, by its whole path.
    """
    dropped = {*LEAD_SESSION, *GH_TOKENS, *git_locals()}
    env = {key: value for key, value in pins.environment().items() if key not in dropped}
    # An empty folder, and not the variable dropped: with none set, gh reads the user's own folder, and whatever
    # account is signed in there.
    signed_out = folder / "gh"
    signed_out.mkdir(exist_ok=True)
    env |= {INSIDE: "1", "O2_AGENT": vendor, "GH_CONFIG_DIR": str(signed_out), "PYTHONDONTWRITEBYTECODE": "1"}
    env |= {gatelog.DISPATCH_ID: dispatch_id, gatelog.LOGS: str(gatelog.log_dir())}
    # A relative CARGO_HOME is a folder of this checkout, where tools/verify.py runs cargo: the worker runs in its
    # copy, where that path names nothing, and the lookup's `crate` would find no crate unpacked.
    home = env.get("CARGO_HOME")
    if home and not Path(home).is_absolute():
        env["CARGO_HOME"] = str((ROOT / home).resolve())
    return env


def _wait(process: subprocess.Popen, timeout: int, stop: Callable[[], bool] | None) -> int | str | None:
    """The CLI's exit code. None once it ran out of time and STOPPED once `stop` ended it, the CLI killed in both."""
    ends = time.monotonic() + timeout
    while True:
        left = ends - time.monotonic()
        if left <= 0:
            _stop(process)
            return None
        if stop is not None and stop():
            _stop(process)
            return STOPPED
        try:
            return process.wait(timeout=left if stop is None else min(left, POLL))
        except subprocess.TimeoutExpired:
            continue


def _command(
    vendor: str, model: str, effort: str, prompt: str, answer: Path, root: Path = ROOT
) -> tuple[list[str], str]:
    """The CLI's arguments for a headless run that only reads, in the folder `root`, and the text for its stdin.

    `root` is the run's copy of the tree: a rule that allows the lookup names its tools/look.py.
    """
    look = (root / "tools" / "look.py").as_posix()
    if vendor == "claude":
        tools = ["--tools", "Read,Glob,Grep", "--disable-slash-commands", "--strict-mcp-config"]
        if PLAIN_PATHS and re.fullmatch(PLAIN, look):
            # A trailing ` *` matches the bare verb too. Claude Code holds a rule to each command of a chain, and a
            # redirect to where it may write: a write outside the working folder asks, and here nobody can answer.
            verbs = [f"Bash(python {look} {verb} *)" for verb in ("list", "find", "name", "about", "cite", "crate")]
            tools = ["--tools", "Read,Glob,Grep,Bash", "--allowedTools", *verbs, *tools[2:]]
        ask = ["-p", "--model", model, "--effort", effort, "--output-format", "json", "--no-session-persistence"]
        return [*ask, *tools, "--permission-prompts", "none"], prompt
    if vendor == "chatgpt":
        quiet = ["--ephemeral", "--ignore-user-config", "-c", "approval_policy=never"]
        if sys.platform == "win32":
            # Ignoring the user's config drops its Windows sandbox, and with no sandbox named codex
            # refuses every command, file reads included.
            quiet += ["-c", 'windows.sandbox="elevated"']
        for event in CODEX_HOOKS:
            # In the background, so that a call waits for nothing; but a session's end, which codex runs to
            # its end before it exits and gives three seconds at most.
            wait = '"timeout" = 3' if event == "SessionEnd" else '"async" = true'
            call = f'{{type = "command", command = "python tools/hook.py chatgpt {event}", {wait}}}'
            quiet += ["-c", f"hooks.{event}=[{{hooks = [{call}]}}]"]
        quiet += ["--dangerously-bypass-hook-trust"]
        ask = ["exec", *_profile(), "-m", model, "-c", f"model_reasoning_effort={effort}"]
        return [*ask, *quiet, "-o", str(answer), "-"], prompt
    # agy has no effort setting of its own for a model: the effort is the end of the model's name. Default mode
    # asks before an edit or a command; in a headless run what asks is refused, and the run goes on.
    ask = ["--model", f"{model}-{effort}", "--output-format", "json", "--mode", "default"]
    # agy's docs: a deny rule holds in every mode, and an edit is a `write_file`.
    rules: dict[str, list[str]] = {"deny": ["write_file(*)"]}
    if WHOLE_LINE and re.fullmatch(PLAIN, look):
        rules["allow"] = [f"command(regex:{lookup(look)})"]
    # agy's help says of `--settings`: for this session only, never saved.
    ask += ["--settings", json.dumps({"permissions": rules})]
    return [*ask, f"-p={prompt}"], ""


def _unread() -> list[Path]:
    """The folders a Codex worker's reads are refused: where the three CLIs keep their own files, and the system's
    temporary folder.

    Codex's read-only sandbox reads the whole disk (its core README: on Windows, legacy read-only means full read;
    tried with `codex sandbox -P :read-only`, 2026-12-14). Agy keeps each run's conversation, answer and all, under
    ~/.gemini; Claude Code keeps a session's transcript, what a lead's commands printed included, under its config
    folder; Codex keeps its sessions under its home; and the temporary folder holds each run's own folder while it
    runs, Claude Code's saved outputs and review.py's scratch clones. The whole user folder is not refused: under
    that, the sandboxed command never ended. The worker's copy of the tree is in neither (COPIES). A folder that
    holds this checkout is left readable, so a clone made under the temporary folder still reads itself; the runs'
    own folder, RUNS, and Claude Code's are refused all the same. What another CLI keeps in the temporary folder is
    then readable to that clone's worker.
    """
    home = Path.home()
    temporary = Path(tempfile.gettempdir())
    folders = [
        home / AGY_HOME[0],
        Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude"),
        Path(os.environ.get("CODEX_HOME") or home / ".codex"),
        temporary,
        temporary / RUNS,
        # Claude Code's own temporary folder, where it keeps a command's saved output: a lead's previews among it.
        temporary / "claude",
    ]
    kept: list[Path] = []
    for folder in folders:
        folder = folder.resolve()
        if not ROOT.is_relative_to(folder) and not any(folder.is_relative_to(above) for above in kept):
            kept.append(folder)
    return kept


def _profile() -> list[str]:
    """Codex's flags for PROFILE: read anything but the folders `_unread()` names, write nothing, no network.

    Given in place of `-s read-only`, whose reads reach every folder. A folder mapped to `none` was refused on the
    elevated Windows sandbox when tried; a profile of exact readable roots without `:root` is refused there.
    """
    refused = "".join(f', {json.dumps(folder.as_posix())} = "none"' for folder in _unread())
    return [
        "-c",
        f'default_permissions="{PROFILE}"',
        "-c",
        f'permissions.{PROFILE}.filesystem={{":root" = "read"{refused}}}',
        "-c",
        f"permissions.{PROFILE}.network.enabled=false",
    ]


@dataclass(frozen=True)
class Sandboxed:
    """How a command run by `sandboxed()` ended. `code` is its exit code, None when it ran out of time; `refused`
    says why it never ran, and is empty when it ran. `output` is the end of what it printed, TRY_TAIL bytes at most.
    `left` is true when its clone could not be deleted: a later command could open what it left.
    """

    code: int | None
    output: str
    seconds: float
    refused: str = ""
    left: bool = False


def sandboxed(tree: str, files: dict[str, str], argv: list[str], timeout: int) -> Sandboxed:
    """Run `argv` in a throwaway clone of the tree `tree`, under Codex's own sandbox, and delete the clone.

    It is how a reviewer's try runs (tools/review.py, #102): code a model wrote, so it never runs outside the
    sandbox. The clone is made as a worker's copy is, under COPIES, by clone_tree(), and `files` is written into it,
    each a path from its root and its text. The profile TRY_PROFILE reads what a Codex worker reads, every folder
    `_unread()` refuses refused, writes the clone alone, and has no network; on Windows it is the elevated sandbox,
    as `_command()` names it for a worker. Tried on Windows with codex-cli 0.177.4 (2026-12-15): a write in the
    folder worked, one in the user's home was refused, the network was refused, the exit code came back as the
    command gave it, and an endless loop killed by `_stop()` left no process. The command runs in the clone's
    root with a worker's environment and gh signed out, PYTHONPATH the clone's tools/, and the temporary folder
    and the logs inside the clone, so nothing it writes reaches this checkout. Past `timeout` seconds it is killed
    with every child it started. Codex missing, or a clone that could not be made, is a run that never started,
    and never raises: `refused` says why. An interrupt from the keyboard passes, the command killed first.
    """
    program = shutil.which(CLI["chatgpt"])
    if program is None:
        return Sandboxed(None, "", 0.0, "codex is not installed, and a try never runs outside its sandbox")
    started = time.monotonic()
    try:
        home = _copies_home()
    except OSError as error:
        return Sandboxed(None, "", _since(started), f"its clone could not be made ({type(error).__name__})")
    # Made by mkdir, as a worker's copy is (`_copy()` says why); a name taken is drawn again.
    while True:
        try:
            copy = (home / f"try-{os.urandom(8).hex()}").resolve()
            copy.mkdir()
            break
        except FileExistsError:
            continue
        except OSError as error:
            return Sandboxed(None, "", _since(started), f"its clone could not be made ({type(error).__name__})")
    try:
        clone_tree(ROOT, tree, copy)
        for path, text in files.items():
            (copy / path).parent.mkdir(parents=True, exist_ok=True)
            (copy / path).write_text(text, encoding="utf-8", newline="\n")
        local = copy / "local"
        for folder in ("tmp", "logs", "gh"):
            (local / folder).mkdir(parents=True, exist_ok=True)
    except (OSError, subprocess.CalledProcessError) as error:
        why = f"its clone could not be made ({type(error).__name__})"
        return Sandboxed(None, "", _since(started), why, left=not _gone(copy))
    dropped = {*LEAD_SESSION, *GH_TOKENS, *git_locals()}
    env = {key: value for key, value in pins.environment().items() if key not in dropped}
    env |= {INSIDE: "1", "GH_CONFIG_DIR": str(local / "gh"), "PYTHONDONTWRITEBYTECODE": "1"}
    env |= {"PYTHONPATH": str(copy / "tools"), "PYTHONIOENCODING": "utf-8", gatelog.LOGS: str(local / "logs")}
    env |= {"TEMP": str(local / "tmp"), "TMP": str(local / "tmp"), "TMPDIR": str(local / "tmp")}
    refused = "".join(f', {json.dumps(folder.as_posix())} = "none"' for folder in _unread())
    written = f'{json.dumps(copy.as_posix())} = "write"'
    flags = ["-c", 'windows.sandbox="elevated"'] if sys.platform == "win32" else []
    flags += ["-c", f'permissions.{TRY_PROFILE}.filesystem={{":root" = "read"{refused}, {written}}}']
    flags += ["-c", f"permissions.{TRY_PROFILE}.network.enabled=false", "-P", TRY_PROFILE]
    # The clone is deleted however this ends, an interrupt among them; `gone` says whether it went.
    gone = False
    try:
        with tempfile.TemporaryFile() as printed:
            # Off Windows, a session of its own, so that its whole group is killed with it (`_ended()`).
            process = launch.start(
                [program, "sandbox", *flags, "--", *argv],
                cwd=copy,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=printed,
                stderr=subprocess.STDOUT,
                start_new_session=sys.platform != "win32",
            )
            try:
                code = _wait(process, timeout, None)
            except BaseException:
                _ended(process)
                raise
            if code is None:
                _ended(process)
            seconds = _since(started)
            size = printed.seek(0, os.SEEK_END)
            printed.seek(max(0, size - TRY_TAIL))
            output = printed.read().decode("utf-8", errors="replace").replace("\r\n", "\n")
    except OSError as error:
        gone, why = _gone(copy), f"codex could not be started ({type(error).__name__})"
        return Sandboxed(None, "", _since(started), why, left=not gone)
    finally:
        gone = gone or _gone(copy)
    return Sandboxed(code if isinstance(code, int) else None, output, seconds, left=not gone)


def _ended(process: subprocess.Popen) -> None:
    """Kill a sandboxed command with every child it started: on Windows by its tree (`_stop()`), elsewhere by the
    session it was started in, so that a child which starts a session of its own is not killed there. Never raises
    for a process that has already gone."""
    if sys.platform != "win32":
        import signal

        with contextlib.suppress(OSError):
            os.killpg(process.pid, signal.SIGKILL)
    _stop(process)


def _gone(copy: Path) -> bool:
    """Delete a try's clone, trying again for LET_GO seconds while something holds a file of it; whether it went."""
    ends = time.monotonic() + LET_GO
    while True:
        shutil.rmtree(copy, onexc=_writable)
        if not copy.exists() or time.monotonic() >= ends:
            return not copy.exists()
        time.sleep(0.5)


def _read_claude(stdout: str, _stderr: str, _answer: Path) -> tuple[str, dict, str]:
    data = json.loads(stdout)
    return str(data.get("result", "")), data.get("usage", {}), "claude reported an error" if data["is_error"] else ""


def _read_codex(_stdout: str, stderr: str, answer: Path) -> tuple[str, dict, str]:
    used = re.search(r"tokens used\s+([\d,]+)", stderr)
    usage = {"total_tokens": int(used[1].replace(",", ""))} if used else {}
    return answer.read_text(encoding="utf-8") if answer.exists() else "", usage, ""


def _read_agy(stdout: str, _stderr: str, _answer: Path) -> tuple[str, dict, str]:
    # agy exits 0 on a soft-denied tool call: its `status` is the verdict, not the exit code.
    data = json.loads(stdout)
    status = data.get("status")
    return str(data.get("response", "")), data.get("usage", {}), "" if status == "SUCCESS" else f"agy status {status}"


READERS = {"claude": _read_claude, "chatgpt": _read_codex, "gemini": _read_agy}


def _stop(process: subprocess.Popen) -> None:
    """Kill a CLI that ran out of time or was told to end, and on Windows the children it started."""
    launch.stop(process)


@functools.cache
def _version(vendor: str) -> str:
    """The first line of the CLI's `--version`, or nothing if it cannot be asked."""
    program = shutil.which(CLI[vendor])
    if program is None:
        return ""
    try:
        done = launch.run(
            [program, "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (done.stdout.strip().splitlines() or [""])[0]


def _entry(done: Run, kind: str, tags: dict[str, str], prompt: str, usage: dict, limit: str) -> dict:
    """The run's record, made as it ends: its time is the end's, whenever the record is written. `limit` is what
    `told()` gave the run, kept apart from the caller's prompt."""
    return {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "dispatch_id": done.dispatch_id,
        "kind": kind,
        "vendor": done.vendor,
        "model": done.model,
        "effort": done.effort,
        "cli": _version(done.vendor),
        # The worktree whose tools/ started the run: a worker's own records name none, since its copy is none.
        "worktree": ROOT.as_posix(),
        "status": done.status,
        "seconds": done.seconds,
        "tags": tags,
        "usage": usage,
        "told": limit,
        "prompt": prompt,
        "output": done.output,
        "error": done.error,
        "changed": list(done.changed),
    }


def _append(name: str, entry: dict) -> None:
    """Append one record to the file `name` gives for the month the record's run ended in, NAME or STUBS.

    Never raises: a run's result must not depend on whether it was logged, nor on where the log is.
    """
    try:
        path = gatelog.log_dir() / name.format(month=entry["at"][:7])
        with _WRITING, path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry) + "\n")
    except Exception as error:  # noqa: BLE001 - see the docstring
        print(f"dispatch: the run was not recorded ({type(error).__name__}: {error})", file=sys.stderr)


def tally() -> int:
    runs: Counter[tuple[str, ...]] = Counter()
    failed: Counter[tuple[str, ...]] = Counter()
    seconds: Counter[tuple[str, ...]] = Counter()
    for entry in entries():
        key = (entry["vendor"], entry["model"], entry["effort"], entry["kind"])
        runs[key] += 1
        seconds[key] += entry["seconds"]
        failed[key] += entry["status"] != "ok"
    if not runs:
        print("no run has been dispatched yet")
    for key in sorted(runs):
        vendor, model, effort, kind = key
        mean = seconds[key] / runs[key]
        counts = f"runs {runs[key]:4}  failed {failed[key]:3}  mean {mean:6.1f} s"
        print(f"{vendor:8} {model:18} {effort:7} {kind:10} {counts}")
    return 0


@functools.cache
def _tracked() -> frozenset[str]:
    """Every path git tracks here."""
    done = launch.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=False)
    return frozenset(done.stdout.splitlines())


@functools.cache
def _is_file(path: str) -> bool:
    """Whether a path from the repo root is a file of this repository now, tracked or not."""
    if path in _tracked():
        return True
    try:
        return "/" in path and (ROOT / path).is_file()
    except OSError:
        return False


def _named(text: str, seen: set[str]) -> dict[str, list[int]]:
    """Each file of this repository that the text names by its path, with the line numbers given after it.

    A path counts when it is a file in the checkout this runs from, as that checkout stands now, or one of
    `seen`, the files a read opened. So a file since removed, or one that only another worktree holds, is
    found only if it was read. A file named by its bare name, a folder, a symbol and a path with a space in
    it are not found.
    """
    root = ROOT.as_posix().lower() + "/"
    found: dict[str, set[int]] = {}
    text = re.sub(r"file://(?=/)", "", re.sub(r"file:///?(?=[A-Za-z]:)", "", text))
    for token, line in REFERENCE.findall(text):
        path = token.replace("\\", "/").rstrip(".")
        if path.lower().startswith(root):
            path = path[len(root) :]
        path = path.removeprefix("./")
        if not path or path.startswith("/") or ":" in path or ".." in path.split("/"):
            continue
        if path in seen or _is_file(path):
            found.setdefault(path, set()).update([int(line)] if line else [])
    return {path: sorted(lines) for path, lines in sorted(found.items())}


def _calls(records: list[dict]) -> list[dict]:
    """The tool calls among one run's hook records, one for each call.

    A CLI that reports a call's start and its end sends two records with one call id, and the two make one
    call here: the session, the agent in it and the call id are its key. Records with no call id are paired
    in order: an end closes the oldest open start of the same agent, name and target, and is a call of its
    own when there is none.
    """
    calls: list[dict] = []
    known: dict[tuple, dict] = {}
    waiting: dict[tuple, list[dict]] = {}
    for record in records:
        if record.get("kind") != "tool":
            continue
        ended = record.get("phase") == "end"
        who = (record.get("session", ""), record.get("agent", ""))
        if record.get("call"):
            call = known.setdefault((*who, record["call"]), {})
        else:
            queue = waiting.setdefault((*who, record.get("name", ""), record.get("target", "")), [])
            call = queue.pop(0) if ended and queue else {}
            if not ended:
                queue.append(call)
        if not call:
            call |= {"name": "", "agent": "", "target": "", "cut": False, "requested": {}, "returned": {}}
            call |= {"pattern": None, "pattern_cut": False, "outcome": NO_END}
            calls.append(call)
        call |= {key: record[key] for key in ("name", "agent", "requested") if record.get(key)}
        if record.get("target"):
            call |= {"target": record["target"], "cut": bool(record.get("target_cut"))}
        if isinstance(record.get("pattern"), str):
            call |= {"pattern": record["pattern"], "pattern_cut": bool(record.get("pattern_cut"))}
        if ended:
            call |= {"outcome": record.get("result") or "ended", "returned": record.get("returned") or {}}
            call["seconds"] = record.get("seconds")
    return calls


def _unseen(run: dict, records: list[dict]) -> str:
    """Why a run's reads cannot be counted, or nothing when a hook of its worker reported."""
    if records:
        return ""
    if "dispatch_id" not in run:
        return "unknown: its record has no id"
    if run["status"] in ("missing", "refused"):
        return "none: its CLI never started"
    return "unknown: no hook record has its id"


def _by_file(call: dict) -> bool:
    """Whether a call is a file read that can be counted by its file: it has a target, and one not shortened."""
    return call["name"] in FILE_READS and bool(call["target"]) and not call["cut"]


def _study(run: dict, records: list[dict]) -> dict:
    """One run beside the hook records that carry its id: what was given, observed and cited. Nothing is judged."""
    calls = _calls(records)
    reads: dict[str, list[dict]] = {}
    for call in calls:
        if _by_file(call):
            reads.setdefault(call["target"], []).append(call)
    # A bare word that no read opened may be a folder or a slip, and prose would match it by chance.
    seen = {path for path, made in reads.items() if "/" in path or any(call["outcome"] == "ok" for call in made)}
    return {
        "unseen": _unseen(run, records),
        "calls": calls,
        "reads": reads,
        "unfiled": [call for call in calls if call["name"] in FILE_READS and not _by_file(call)],
        "named": _named(run.get("prompt", ""), seen),
        "cited": _named(run.get("output", ""), seen),
    }


def _tokens(usage: dict, full: bool) -> str:
    """The token counts as the CLI reported them: every one, or the total alone when it gave one."""
    if full:
        return ", ".join(f"{key} {value:,}" for key, value in usage.items()) or "none reported, so unknown"
    return f"{usage['total_tokens']:,}" if "total_tokens" in usage else "-"


def _summary(runs: list[dict], by_id: dict[str, list[dict]], loose_sessions: int) -> int:
    """Print a row of counts for each run, then what the rows could not hold."""
    if not runs:
        print("no run has been dispatched yet")
        return 0
    head = ("run", "ended", "vendor", "kind", "status", "seconds", "tokens", "given", "named", "cited")
    print("{:8} {:16} {:8} {:14} {:8} {:>7} {:>9} {:>6} {:>5} {:>5}  reads  files  again  other".format(*head))
    unknown = 0
    for run in runs:
        study = _study(run, by_id.get(run.get("dispatch_id", ""), []))
        filed = sum(len(made) for made in study["reads"].values())
        attempts = filed + len(study["unfiled"])
        files = len(study["reads"])
        other = len(study["calls"]) - attempts
        unknown += study["unseen"].startswith("unknown")
        observed = study["unseen"] or f"{attempts:5}  {files:5}  {filed - files:5}  {other:5}"
        print(
            f"{run.get('dispatch_id', '-')[:8]:8} {run['at'][:16].replace('T', ' ')} {run['vendor']:8} "
            f"{run['kind'][:14]:14} {run['status']:8} {run['seconds']:7.1f} {_tokens(run['usage'], False):>9} "
            f"{len(delivered(run)):6} {len(study['named']):5} {len(study['cited']):5}  {observed}"
        )
    print(
        "\ngiven: the prompt's characters, the line on its limit included. named, cited: the files of this "
        "repository that the prompt and the answer name by path.\nreads: the attempts to open a file that a hook "
        "reported; files: how many files they were aimed at; again: attempts after a file's first. An attempt "
        "whose target was shortened or missing is in reads alone.\nother: every other tool call a hook reported, "
        "a search or a shell command among them. What those read is not counted.\ntokens: the total where the "
        "CLI gave one; a run's own view has every count."
    )
    print(f"{unknown} of {len(runs)} runs have reads that are unknown, which is not none.")
    if loose_sessions:
        print(f"{loose_sessions} worker session(s) left hook records with no run's id: they are counted under no run.")
    return 0


def _attempt_said(call: dict) -> str:
    """One attempt at a file: how it ended, the bounds it asked for and the size its end reported."""
    asked = ", ".join(f"{key} {value}" for key, value in call["requested"].items()) or "no bounds"
    got = call["returned"]
    if "numLines" in got and "totalLines" in got:
        size = f"{got['numLines']} of {got['totalLines']} lines"
    elif "chars" in got:
        size = f"{got['chars']:,} characters"
    else:
        size = ", ".join(f"{key} {value}" for key, value in got.items() if key != "truncated") or "size not reported"
    return f"{call['outcome']} ({asked}; {size}{', truncated' if got.get('truncated') else ''})"


def _shown(call: dict) -> str:
    """A call's target on one line, and a search's pattern after it, each marked when the hook shortened it."""
    shown = (" ".join(call["target"].split()) or "(no target)") + (" [cut]" if call["cut"] else "")
    if call["pattern"] is not None:
        # Quoted as JSON, so that two patterns that sought different text are never shown alike.
        sought = json.dumps(call["pattern"])  # in ASCII, so that no character in it can break the line
        shown += f", pattern {sought}" + (" [cut]" if call["pattern_cut"] else "")
    return shown


def _read_said(study: dict, path: str) -> str:
    """What was observed of one file: its read attempts, or why none can be counted."""
    if study["unseen"]:
        return "reads " + study["unseen"].split(":")[0]
    made = study["reads"].get(path, [])
    ok = sum(1 for call in made if call["outcome"] == "ok")
    return f"read attempts x{len(made)}, ok x{ok}" if made else "no read observed"


def _one(run: dict, records: list[dict]) -> dict:
    """Print one run in full, and return its study."""
    study = _study(run, records)
    calls, reads = study["calls"], study["reads"]
    print(f"run {run['dispatch_id']}")
    print(f"  {run['vendor']} {run['model']} {run['effort']}, {run['kind']}, {run['status']}, CLI {run['cli'] or '?'}")
    print(f"  ended {run['at']} after {run['seconds']} s")
    print(f"  tags: {', '.join(f'{key}={value}' for key, value in run['tags'].items()) or 'none'}")
    print(f"  tokens, as the CLI reported them: {_tokens(run['usage'], True)}")

    print(f"\ngiven: a prompt of {len(delivered(run)):,} characters, {len(delivered(run).split()):,} words")
    print(f"  files it names by path: {len(study['named'])}")
    for path in study["named"]:
        print(f"    {_read_said(study, path):28} {path}")

    if study["unseen"]:
        print(f"\nobserved: {study['unseen']}")
    else:
        sessions = len({record.get("session", "") for record in records})
        print(f"\nobserved: {len(records)} hook record(s) carry this run's id, from {sessions} session(s)")
        ended = Counter(call["outcome"] for call in calls)
        print(f"  tool calls: {len(calls)}" + "".join(f", {count} {how}" for how, count in sorted(ended.items())))
        nested = sum(1 for call in calls if call["agent"])
        if nested:
            print(f"  {nested} of them were made by a native subagent of the worker")
        filed = sum(len(made) for made in reads.values())
        print(f"  file reads: {filed + len(study['unfiled'])} attempt(s)")
        print(f"    {filed} on {len(reads)} file(s), {filed - len(reads)} of them after a file's first")
        for path, made in sorted(reads.items(), key=lambda item: (-len(item[1]), item[0])):
            ranges = len({tuple(sorted(call["requested"].items())) for call in made})
            where = ("named" if path in study["named"] else "not named") + ", "
            where += "cited" if path in study["cited"] else "not cited"
            print(f"    {_shown(made[0])}: {len(made)} attempt(s), {ranges} range(s); {where}")
            for call in made:
                print(f"      {_attempt_said(call)}")
        if study["unfiled"]:
            print(f"    {len(study['unfiled'])} at a target that was shortened or missing, so at no file that is known")
        for call in study["unfiled"]:
            print(f"    {_shown(call)}: {_attempt_said(call)}")
        # Whether a pattern was kept is part of the key, as a search given no folder can seek text that reads
        # like a folder and its pattern.
        others = Counter(
            (call["name"], _shown(call), call["pattern"] is not None, call["outcome"])
            for call in calls
            if call["name"] not in FILE_READS
        )
        print(f"  other calls: {sum(others.values())}" + (", and what each read is not known" if others else ""))
        for (name, target, _, how), count in sorted(others.items()):
            print(f"    {name} x{count}, {how}: {target}")
        loaded = [record for record in records if record.get("kind") == "skill"]
        skills = sorted({f"{record.get('name', '')} ({record.get('how', '')})" for record in loaded})
        if skills:
            print(f"  skills loaded: {', '.join(skills)}")
        times = [record["t"] for record in records if "t" in record]
        given = [call["seconds"] for call in calls if isinstance(call.get("seconds"), (int, float))]
        if times:
            print(f"  first record to last: {max(times) - min(times):.1f} s")
        if given:
            print(f"  seconds its CLI gave for {len(given)} of {len(calls)} call(s): {sum(given):.1f}")
        else:
            print("  its CLI gave no seconds for a call")

    print(f"\ncited: an answer of {len(run['output']):,} characters")
    print(f"  files it names by path: {len(study['cited'])}")
    for path, lines in study["cited"].items():
        at = f" at line {', '.join(map(str, lines))}" if lines else ""
        print(f"    {_read_said(study, path):28} {path}{at}")

    print("\nnot known")
    cut = sum(1 for call in calls if call["cut"])
    sought = sum(1 for call in calls if call["pattern_cut"])
    for line in (
        f"the rest of {cut} target(s) that the hook shortened, and which file a read of one opened" if cut else "",
        f"the rest of {sought} search pattern(s) that the hook shortened" if sought else "",
        *NEVER_KNOWN,
    ):
        if line:
            print(f"  - {line}")
    return study


def _expected(source: str) -> dict[str, list[str]] | str:
    """The two lists of paths an `--expect` file holds, or why it could not be read as them."""
    lists: dict[str, list[str]] = {}
    try:
        table = tomllib.loads(Path(source).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return f"{type(error).__name__}: {error}"
    stray = sorted(set(table) - {"required", "unrelated"})
    if stray:
        return f"it holds {', '.join(stray)}, and only `required` and `unrelated` are read"
    for key in ("required", "unrelated"):
        paths = table.get(key, [])
        if not isinstance(paths, list) or not all(isinstance(path, str) for path in paths):
            return f"`{key}` is not a list of paths"
        lists[key] = [posixpath.normpath(path.replace("\\", "/")) for path in paths]
    return lists


def _against(study: dict, lists: dict[str, list[str]], source: str) -> None:
    """Print what was observed of each path on a person's lists: the one part of the report that holds a judgement."""
    print(f"\nagainst {source}: a person's judgement of what the task needed. Nothing below measures relevance.")
    unseen = study["unseen"].split(":")[0]
    targeted: dict[str, Counter[str]] = {}
    for call in study["calls"]:
        if not _by_file(call) and not call["cut"]:
            targeted.setdefault(call["target"], Counter())[f"{call['name']} {call['outcome']}"] += 1
    other = sum(1 for call in study["calls"] if not _by_file(call))
    none = "no read observed" + (f", and what {other} other call(s) read is not known" if other else "")
    for key, lead in (
        ("required", "a file with no read observed may be a missed dependency, or one the worker knew another way"),
        ("unrelated", "a file with a read observed may be wasted range, or a check worth making"),
    ):
        print(f"  {key}: {lead}")
        for path in lists[key]:
            ends = Counter(call["outcome"] for call in study["reads"].get(path, []))
            said = ", ".join(f"{how} x{count}" for how, count in sorted(ends.items()))
            seen = [f"read attempts: {said}"] if ends else []
            if path in targeted:
                calls = ", ".join(f"{what} x{count}" for what, count in sorted(targeted[path].items()))
                seen.append(f"the target of {calls}, which for a search may be the text it sought")
            observed = f"reads {unseen}" if unseen else "; ".join(seen) or none
            named = "named in the prompt" if path in study["named"] else "not named in the prompt"
            cited = "cited in the answer" if path in study["cited"] else "not cited in the answer"
            print(f"    {path}: {observed}; {named}; {cited}")
    if unseen:
        print(f"  on neither list: reads {unseen}")
        return
    neither = sorted(set(study["reads"]) - {path for paths in lists.values() for path in paths})
    print(f"  on neither list, and so not judged: {len(neither)} file(s) with a read attempt")
    for path in neither:
        print(f"    {path}")


def _one_run(start: str, scan: bool) -> tuple[list[dict], list[dict]]:
    """The runs whose id starts `start`, and when that is one run, the session records that carry its id.

    From the reads index when it can give them, else from a scan of the logs, as `scan` asks for outright; the
    same runs and records either way, in log order, with the same lines said on stderr. A scan that follows an
    index's failure reads the files `_Logs` lists for it, and moves no spool in a second time.
    """
    logs = _Logs()
    looked = None if scan else _through_index(start, logs)
    if looked is not None:
        found, carried, said = looked
        for reader, path, rejected in said:
            gatelog.passed_over(reader, path, rejected)
        return found, carried
    found = [run for run in records(logs.runs()) if run.get("dispatch_id", "").startswith(start)]
    by_id, _, _ = gatelog.by_run(gatelog.read(logs.sessions(), "gatelog"))
    return found, by_id.get(found[0]["dispatch_id"], []) if len(found) == 1 else []


def reads(argv: list[str]) -> int:
    """The `--reads` report: every run in a row of counts, or the one run `argv` names in full."""
    expect = None
    scan = len(argv) in (2, 4) and argv[-1] == "--scan"
    if scan:
        argv = argv[:-1]
    if len(argv) == 3 and argv[1] == "--expect":
        argv, expect = argv[:1], argv[2]
    if len(argv) > 1 or expect == "" or any(not word or word.startswith("-") for word in argv):
        print(__doc__, file=sys.stderr)
        return 2
    lists = _expected(expect) if expect is not None else {}
    if isinstance(lists, str):
        print(f"dispatch: {expect} could not be read as two lists of paths ({lists})")
        return 2
    if not argv:
        runs = entries()
        by_id, orphans, _ = gatelog.by_run(gatelog.entries(gatelog.SESSIONS))
        loose = {(record.get("tool", ""), record.get("session", "")) for record in orphans}
        return _summary(runs, by_id, len(loose))
    found, records = _one_run(argv[0], scan)
    if len(found) != 1:
        print(f"dispatch: {len(found)} runs have an id that starts {argv[0]}; `--reads` alone lists the ids")
        return 1
    study = _one(found[0], records)
    if expect is not None:
        _against(study, lists, expect)
    return 0


# --- the reads index: where each run's records are, so that `--reads ID` opens those alone

# The index's file, beside the logs. It may be deleted at any time: the logs are the history.
INDEX = "o2-reads.sqlite"
# The seconds a process waits for another's refresh. A refresh of a few new lines holds the index for some
# milliseconds and a build from nothing for seconds: past this, a copy in memory answers sooner than the wait.
INDEX_WAIT = 0.25
# How much of a log a refresh reads at once, so that a build from nothing never holds a whole log.
INDEX_CHUNK = 4 * 1024 * 1024
# The four logs the index holds, in the order a report lists them, and the reader that says a log's passed-over
# lines. The run log and the session log each have a table of their records' ids, named for the log, for `--reads`.
RUN_LOG, SESSION_LOG, REVIEW_LOG, GATE_LOG = "runs", "sessions", "reviews", "gates"
LOGS_INDEXED = (RUN_LOG, SESSION_LOG, REVIEW_LOG, GATE_LOG)
READER = {RUN_LOG: "dispatch", SESSION_LOG: "gatelog", REVIEW_LOG: "dispatch", GATE_LOG: "gatelog"}
# How many bytes at a log's start the guard is the digest of, and how many before its checkpoint. The run log's
# reach and the review log's are the longer: `_append()` writes the one in Python's append mode, and tools/review.py
# the other by a move to the end and then a write, so a second process's record can land on the start of a record
# just indexed. tools/gatelog.py appends in one step.
GUARD_HEAD = 4096
GUARD_TAIL = {RUN_LOG: 1024 * 1024, SESSION_LOG: 4096, REVIEW_LOG: 1024 * 1024, GATE_LOG: 4096}
# The bytes of a record's line the index keeps a digest of, to hold the place to the line before it is used.
LINE_DIGEST = 8
# How many keys one query of the issue index asks for at once: SQLite caps a statement's parameters.
KEYS_AT_ONCE = 500


class Stale(Exception):
    """The index names a place that does not hold the record it indexed there."""


class Unindexed(Exception):
    """A log holds a record that only a scan reports as `--reads ID` always has."""


class Held(Exception):
    """Another process is writing the index's file, and what it last held cannot be read."""


def index_path() -> Path:
    """The reads index: beside the logs it indexes, shared by every worktree."""
    return gatelog.log_dir() / INDEX


class _Logs:
    """The files one report reads, by whichever way it comes to read them, the index or a scan.

    Each is listed as it is asked for, and the session log's are asked for once the run log is read: a worker's
    records are written before its run's, so a run that was read has its records in a file listed after. The
    spools are moved in before the session log is first listed, and once for the command: a sweep that fails
    part-way puts its spool back, and a second sweep would move the same lines in again. `--issue NN`'s scan
    moves them in a second time as it lists the gate log, and `gates_swept` says so: its index does the same.
    """

    def __init__(self, gates_swept: bool = False) -> None:
        self._swept = False
        self._gates_swept = not gates_swept
        # What is read once the run log is and before the session log is listed, as a scan reads the stubs.
        self.before_sessions: Callable[[], None] | None = None

    def listed(self, log: str) -> list[Path]:
        """The files of one of the four logs, oldest first."""
        if log == RUN_LOG:
            return sources()
        if log == SESSION_LOG:
            if self.before_sessions is not None:
                self.before_sessions()
            swept, self._swept = self._swept, True
            return gatelog.sources(gatelog.SESSIONS, sweep=not swept)
        if log == REVIEW_LOG:
            import review

            return sorted(gatelog.log_dir().glob(review.LOG.format(month="*")))
        swept, self._gates_swept = self._gates_swept, True
        return gatelog.sources(gatelog.NAME, sweep=not swept)

    def runs(self) -> list[Path]:
        return self.listed(RUN_LOG)

    def sessions(self) -> list[Path]:
        return self.listed(SESSION_LOG)


def _database(path: Path | None = None) -> sqlite3.Connection:
    """An index's file, opened to read and to write, and made when it is not there: the reads index's, or the one
    at `path`."""
    import sqlite3

    address = f"{(path or index_path()).resolve().as_uri()}?mode=rwc"
    return sqlite3.connect(address, uri=True, timeout=INDEX_WAIT, isolation_level=None)


def _drop_index(path: Path | None = None) -> None:
    """Delete an index's file that is no database, the reads index's or the one at `path`, the journal a killed
    process left beside it first.

    Only for a file SQLite cannot open as one: an index it can open is emptied where it is, inside a
    transaction, so that no process that has the file open is left writing a file no one will read.
    """
    file = path or index_path()
    for each in (file.with_name(file.name + "-journal"), file):
        each.unlink(missing_ok=True)


def _damaged(error: BaseException) -> bool:
    """Whether a failure says the index's file is no database, or one whose pages do not hold together."""
    import sqlite3

    return getattr(error, "sqlite_errorcode", 0) & 0xFF in (sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_CORRUPT)


def _source(function: Callable) -> bytes:
    """The lines of a function as its file holds them now."""
    code = function.__code__
    last = max(line for _, _, line in code.co_lines() if line)
    return b"\n".join(Path(code.co_filename).read_bytes().split(b"\n")[code.co_firstlineno - 1 : last])


def _decides() -> str:
    """A digest of what decides an index's rows: the decoder, the id a record is indexed under, the refresh and
    the tables, as this worktree's tools hold them, and the Python that runs them, with the two limits of it
    that change which line the decoder takes for a record: an integer's digits and the depth of a nesting.

    The index is one file for every worktree, and a worktree whose tools read a line another way must not
    answer from rows another's made: an index with another digest is emptied and built again.
    """
    import hashlib

    commits = _commits()
    deciding = (gatelog.located, gatelog._lines, gatelog._no_constant, _indexed_id, _refresh, _tables)
    # And what decides a row of the issue index: the keys of a record, and the rules that read an issue from it.
    deciding += (_keyed, _norm, _interned, _line_digest, _run_issues, _issues_named, _moment, _span, commits.issue_of)
    patterns = f"{ISSUE_WORKTREE.pattern} {NUMBER.pattern} {commits.BRANCH.pattern} {LINE_DIGEST}"
    python = f"{sys.version} {sys.get_int_max_str_digits()} {sys.getrecursionlimit()}"
    return hashlib.sha256(b"\0".join([python.encode(), patterns.encode(), *map(_source, deciding)])).hexdigest()


def _commits() -> ModuleType:
    """tools/check/commits.py, which owns how a branch names an issue; on the path from this module's start."""
    import commits

    return commits


def _tables(db: sqlite3.Connection, stamp: str) -> None:
    """Make the index's tables, unless the file holds them as made under the digest `stamp`.

    `files` holds each log file's checkpoint. RUN_LOG and SESSION_LOG hold each record with a `dispatch_id` by that
    id, for `--reads ID`. The issue index: `places` holds every record of the four logs, its line's digest, its
    time, and the keys `--issue NN` follows from one record to the others it needs (`_keyed()`), each key as a
    number that `keys` holds the text of; `named` holds each issue a record names on its own.
    """
    if db.execute("SELECT count(*) FROM sqlite_master WHERE name = 'made'").fetchone()[0]:
        if db.execute("SELECT stamp FROM made").fetchall() == [(stamp,)]:
            return
    for table in ("made", "files", RUN_LOG, SESSION_LOG, "places", "named", "keys"):
        db.execute(f"DROP TABLE IF EXISTS {table}")
    db.execute("CREATE TABLE made (stamp TEXT)")
    db.execute("INSERT INTO made VALUES (?)", (stamp,))
    db.execute(
        "CREATE TABLE files (file INTEGER PRIMARY KEY, name TEXT UNIQUE, log TEXT, done INTEGER, guard BLOB,"
        " rejected INTEGER)"
    )
    for table in (RUN_LOG, SESSION_LOG):
        db.execute(
            f"CREATE TABLE {table} (id TEXT, file INTEGER, start INTEGER, stop INTEGER,"
            " PRIMARY KEY (id, file, start)) WITHOUT ROWID"
        )
    db.execute("CREATE TABLE keys (key INTEGER PRIMARY KEY, text TEXT UNIQUE)")
    db.execute(
        "CREATE TABLE places (file INTEGER, start INTEGER, stop INTEGER, line BLOB, at REAL, began REAL,"
        " made INTEGER, review INTEGER, session INTEGER, agent INTEGER, of_session INTEGER, PRIMARY KEY (file, start))"
        " WITHOUT ROWID"
    )
    db.execute("CREATE TABLE named (issue, file INTEGER, start INTEGER)")
    db.execute("CREATE INDEX named_issue ON named (issue)")
    db.execute("CREATE INDEX named_place ON named (file)")
    db.execute("CREATE INDEX places_at ON places (at)")
    for key in ("made", "review", "agent"):
        db.execute(f"CREATE INDEX places_{key} ON places ({key}) WHERE {key} IS NOT NULL")
    db.execute("CREATE INDEX places_session ON places (session) WHERE of_session")


def _guarded(log: str, opened: BinaryIO, done: int) -> tuple[bytes, bytes]:
    """The bytes a guard is the digest of: a log's first, and its last before `done`."""
    opened.seek(0)
    head = opened.read(min(done, GUARD_HEAD))
    reach = min(done, GUARD_TAIL[log])
    opened.seek(done - reach)
    return head, opened.read(reach)


def _guard(head: bytes, tail: bytes) -> bytes:
    """The digest of a log's first bytes and of its last bytes before its checkpoint: a file only added to keeps it."""
    import hashlib

    return hashlib.sha256(head).digest() + hashlib.sha256(tail).digest()


def _indexed_id(log: str, entry: dict) -> str:
    """The id a record is indexed under, or "" when no `--reads ID` finds it by one."""
    made = entry.get("dispatch_id", "")
    if log == RUN_LOG and not isinstance(made, str):
        # The scan asks every run's id whether it starts with ID, and fails on this one: so the scan must run.
        raise Unindexed("a run's dispatch_id is no string")
    if not made or not isinstance(made, str):
        return ""
    try:
        made.encode()
    except UnicodeEncodeError:
        # JSON's escapes can spell half a surrogate pair, which is a string to the scan and no text to SQLite.
        raise Unindexed("a dispatch_id is no text the index can hold") from None
    return made


def _line_digest(line: bytes) -> bytes:
    """The digest a place keeps of its record's line, without its LF."""
    import hashlib

    return hashlib.blake2b(line, digest_size=LINE_DIGEST).digest()


def _norm(value: object) -> str:
    """A field of a key as text, the same for any two values Python takes as equal: a string as itself, every
    number in one group, and null. A list or an object, which no dict of `--issue NN` can be keyed by, is Unindexed:
    the scan meets it as it does."""
    if isinstance(value, str):
        return "s" + value
    if value is None:
        return "n"
    if isinstance(value, (int, float)):
        return "#"
    raise Unindexed("a key of a record is a list or an object")


@dataclass
class _Keys:
    """What `--issue NN` follows from one record to the others it needs, and where in time the record is.

    `at` is its time, and for a run `began` the start of its span, as `_moment()` and `_span()` read them. `made` is
    a run's `dispatch_id` as its record gives it, or a worker's when it carries one. `review` groups a review's runs
    with the review log's records of it. `session` and `agent` group a session's records and a native subagent's.
    `of_session` says a record is a session's start or model. `issues` are the issues the record names on its own.
    """

    at: float | None = None
    began: float | None = None
    made: str | None = None
    review: str | None = None
    session: str | None = None
    agent: str | None = None
    of_session: bool = False
    issues: tuple = ()


def _keyed(log: str, entry: dict) -> _Keys:
    """The keys of one record of `log`, read by the very rules `--issue NN` reads it by. Raises Unindexed where
    those rules fail on the record: the scan then meets the failure as it always has."""
    try:
        keys = _Keys(at=_moment(entry.get("at")))
        if log == RUN_LOG:
            made = entry.get("dispatch_id")
            keys.made = made if isinstance(made, str) else None
            keys.began = span[0] if (span := _span(entry)) else None
            if entry.get("kind") == "review":
                # A run looks its review up by this text, and a review's lead by `str(record["review"])`: "" and
                # "None" are one group here, so that a run with no review named meets the records of either.
                keys.review = str((entry.get("tags") or {}).get("review", "")) or "None"
            keys.issues = tuple(sorted(_run_issues(entry, [], {}, _commits().issue_of)))
        elif log == SESSION_LOG:
            made = entry.get("dispatch_id")
            keys.made = made if made and isinstance(made, str) else None
            keys.session = _norm(entry.get("tool")) + "\0" + _norm(entry.get("session"))
            if entry.get("agent"):
                keys.agent = keys.session + "\0" + _norm(entry.get("agent"))
            keys.of_session = entry.get("kind") == "session"
            keys.issues = tuple(sorted(_issues_named(entry)))
        elif log == REVIEW_LOG:
            keys.review = str(entry.get("review")) or "None"
            keys.issues = (entry["issue"],) if type(entry.get("issue")) is int else ()
        else:
            # A gate record is the issue its `issue` equals, as a number: true is 1 to Python, and 7.0 is 7.
            issue = entry.get("issue")
            keys.issues = (int(issue) if isinstance(issue, bool) else issue,) if isinstance(issue, (int, float)) else ()
        for text in (keys.made, keys.review, keys.session, keys.agent):
            if text is not None:
                text.encode()
        for issue in keys.issues:
            if isinstance(issue, int) and not -(2**63) <= issue < 2**63:
                raise Unindexed("an issue is a number SQLite cannot hold")
    except Unindexed:
        raise
    except Exception as error:  # noqa: BLE001 - what fails here fails the scan too, which meets it as it always has
        raise Unindexed(f"a record's keys cannot be read ({type(error).__name__})") from None
    return keys


def _interned(db: sqlite3.Connection, known: dict[str, int], text: str | None) -> int | None:
    """The number of a key's text in `keys`, given it the first time it is asked for."""
    if text is None:
        return None
    if text not in known:
        found = db.execute("SELECT key FROM keys WHERE text = ?", (text,)).fetchone()
        known[text] = found[0] if found else db.execute("INSERT INTO keys (text) VALUES (?)", (text,)).lastrowid
    return known[text]


def _unindex(db: sqlite3.Connection, file: int) -> None:
    """Take one file's rows out of the index, and each key's text that no row holds any longer."""
    for table in (RUN_LOG, SESSION_LOG, "places", "named"):
        db.execute(f"DELETE FROM {table} WHERE file = ?", (file,))
    db.execute("DELETE FROM files WHERE file = ?", (file,))
    held = " UNION ".join(f"SELECT {key} FROM places WHERE {key} IS NOT NULL" for key in FOLLOWED)
    db.execute(f"DELETE FROM keys WHERE key NOT IN ({held})")


def _refresh(db: sqlite3.Connection, log: str, paths: list[Path]) -> dict[str, tuple[int, list[tuple]]]:
    """Bring the index up to one log's files, inside the caller's transaction.

    Gives, for each of the files that is there, by its name: how many of its lines are no record, and the record
    of its last line when no LF ends that line yet, as `(start, stop, record)`. That line is in no table: it is
    read again, whole, once its LF is written.

    A file's guard is the digest of the very bytes its rows were made from, as they were read, and never of a
    second reading: a record written over between the two would leave rows for one and a guard for the other.
    """
    asked = db.execute("SELECT file, name, done, guard, rejected FROM files WHERE log = ?", (log,))
    known = {row[1]: row for row in asked}
    for name in set(known) - {path.name for path in paths}:
        _unindex(db, known[name][0])
    ends: dict[str, tuple[int, list[tuple]]] = {}
    interned: dict[str, int] = {}
    for path in paths:
        row = known.get(path.name)
        try:
            opened = path.open("rb")
        except FileNotFoundError:
            if row:
                _unindex(db, row[0])
            continue
        with opened:
            file, _, done, guard, rejected = row or (None, "", 0, b"", 0)
            head, tail = _guarded(log, opened, done)
            if row and (os.fstat(opened.fileno()).st_size < done or _guard(head, tail) != guard):
                # Cut short, written over, or another file under the name: nothing indexed of it holds.
                _unindex(db, file)
                file, done, rejected, head, tail = None, 0, 0, b"", b""
            began = None if file is None else done
            if file is None:
                made = db.execute("INSERT INTO files (name, log, done, rejected) VALUES (?, ?, 0, 0)", (path.name, log))
                file = made.lastrowid
            opened.seek(done)
            rest = b""
            # A line is whole once its LF is read, wherever a chunk ends: what is left of one waits in `rest`.
            while chunk := opened.read(INDEX_CHUNK):
                rest += chunk
                whole = rest.rfind(b"\n") + 1
                if not whole:
                    continue
                lines, rest = rest[:whole], rest[whole:]
                found, bad = gatelog.located(lines)
                if log in (RUN_LOG, SESSION_LOG):
                    rows = [(_indexed_id(log, entry), file, done + start, done + stop) for start, stop, entry in found]
                    db.executemany(f"INSERT INTO {log} VALUES (?, ?, ?, ?)", [one for one in rows if one[0]])
                places, named = [], []
                for start, stop, entry in found:
                    keys = _keyed(log, entry)
                    numbered = [_interned(db, interned, text) for text in (keys.made, keys.review, keys.session)]
                    numbered.append(_interned(db, interned, keys.agent))
                    line = _line_digest(lines[start:stop])
                    place = (file, done + start, done + stop, line, keys.at, keys.began)
                    places.append((*place, *numbered, keys.of_session))
                    named += [(issue, file, done + start) for issue in keys.issues]
                db.executemany("INSERT INTO places VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", places)
                db.executemany("INSERT INTO named VALUES (?, ?, ?)", named)
                rejected += bad
                done += whole
                head = head if len(head) == GUARD_HEAD else (head + lines[:GUARD_HEAD])[:GUARD_HEAD]
                tail = (tail + lines)[-GUARD_TAIL[log] :]
            if done != began:
                update = "UPDATE files SET done = ?, guard = ?, rejected = ? WHERE file = ?"
                db.execute(update, (done, _guard(head, tail), rejected, file))
            # What follows the last LF is a line to every reader of the log, and may yet be added to.
            last, bad = gatelog.located(rest)
            for _, _, entry in last:
                _indexed_id(log, entry)
                _keyed(log, entry)
            ends[path.name] = (rejected + bad, [(done + start, done + stop, entry) for start, stop, entry in last])
    return ends


def _with_index(work: Callable, logs: _Logs, must_write: bool = False, empty: bool = False) -> object:
    """Bring the index up to the logs, and give what `work(db, files, ends)` gives of it: `files`, each log's
    files as they were listed, by the log, and `ends`, what `_refresh()` gave for each file.

    The refresh and `work` are one transaction on the index's file. `BEGIN IMMEDIATE` lets one process refresh
    at a time: a second waits INDEX_WAIT for it, and then finds the checkpoints the first left. `empty` drops
    what the index holds first, in the same transaction, so the index is built from nothing.

    When another process holds the index for longer, or this one may not write the file, as in a sandbox that
    refuses the git directory, the file is left as it is: what it last held is copied into memory and brought up
    to the logs there. `work` is given the same rows either way, and only the refresh's work is not kept.
    `must_write` raises in place of that, and Held is raised when the file cannot be read either.
    """
    import sqlite3

    stamp = _decides()

    def worked(db: sqlite3.Connection) -> object:
        _tables(db, stamp)
        # The run log first, and the session log listed only then: `_Logs` has why. Each log is listed as it is
        # refreshed, in the order a scan lists them.
        files: dict[str, list[Path]] = {}
        ends: dict[str, tuple[int, list[tuple]]] = {}
        for log in LOGS_INDEXED:
            files[log] = logs.listed(log)
            ends |= _refresh(db, log, files[log])
        return work(db, files, ends)

    with contextlib.closing(_database()) as db:
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                if empty:
                    db.execute("DROP TABLE IF EXISTS made")
                result = worked(db)
                db.execute("COMMIT")
                return result
            except BaseException:
                with contextlib.suppress(sqlite3.Error):
                    db.execute("ROLLBACK")
                raise
        except sqlite3.OperationalError:
            # Held by another process, read-only, or in a folder that takes no journal: SQLite says each its own
            # way, and a file it cannot read as a database is no OperationalError.
            if must_write:
                raise
        db.execute("PRAGMA busy_timeout = 0")
        try:
            last = db.serialize()
        except sqlite3.Error as error:
            raise Held(str(error)) from error
    with contextlib.closing(sqlite3.connect(":memory:", isolation_level=None)) as copy:
        if not empty:
            copy.deserialize(last)
        return worked(copy)


def _fetched(paths: list[Path], wanted: list[tuple]) -> list[dict]:
    """The records of one log at the places `wanted` names, in log order; a place is `(name, start, stop, id,
    record)`.

    A place with no record yet is read from its file and held to what the index said of it: the file is one
    of `paths`, that log's own as this report listed them, the bytes are one whole line, and the line is one
    record with that id. Else the index is Stale.
    """
    order = {path.name: (at, path) for at, path in enumerate(paths)}
    found = []
    with contextlib.ExitStack() as held:
        logs: dict[str, BinaryIO] = {}
        for name, start, stop, made, entry in sorted(wanted, key=lambda one: (order.get(one[0], (-1,))[0], one[1])):
            if entry is None:
                if name not in order:
                    raise Stale(f"{name} is no file of the log read")
                if name not in logs:
                    logs[name] = held.enter_context(order[name][1].open("rb"))
                # Read with the byte before the line, when there is one, and the LF after it.
                before = 1 if start else 0
                logs[name].seek(start - before)
                framed = logs[name].read(before + stop - start + 1)
                whole = len(framed) == before + stop - start + 1 and framed.endswith(b"\n")
                whole = whole and (not before or framed.startswith(b"\n"))
                records, rejected = gatelog.parsed(framed[before:-1]) if whole else ([], 1)
                if len(records) != 1 or rejected or records[0].get("dispatch_id") != made:
                    raise Stale(f"a place in {name} does not hold the record indexed there")
                entry = records[0]
            found.append(entry)
    return found


def _looked_up(
    start: str, logs: _Logs, empty: bool = False
) -> tuple[list[dict], list[dict], list[tuple[str, Path, int]]]:
    """What a scan gives `--reads ID`, from the index: the runs whose id starts `start`, in log order; when that
    is one run, the session records that carry its id, in log order; and each file's count of lines that are no
    record, as `(reader, path, count)` in the order a scan says them. Raises when it cannot give all three.
    `empty` builds the index from nothing first."""

    def places(db: sqlite3.Connection, files: dict[str, list[Path]], ends: dict) -> tuple:
        runs, sessions = files[RUN_LOG], files[SESSION_LOG]

        def last(paths: list[Path]) -> list[tuple]:
            """The record of each of these files' last line that has no end yet, with its place."""
            return [(path.name, *one) for path in paths for one in ends.get(path.name, (0, []))[1]]

        # Every row that matches is given, whatever file it names, another log's or none: `_fetched()` holds
        # each to its own log's files, and a row it refuses is a stale index, never a record quietly left out.
        asked = "SELECT id, name, start, stop FROM {0} LEFT JOIN files USING (file) WHERE "
        found = []
        for made, name, at, stop in db.execute(asked.format(RUN_LOG) + "id >= ? ORDER BY id", (start,)):
            # Ids that start alike are together in the order, so the first that does not ends them.
            if not made.startswith(start):
                break
            found.append((name, at, stop, made, None))
        for name, at, stop, entry in last(runs):
            if _indexed_id(RUN_LOG, entry).startswith(start):
                found.append((name, at, stop, entry["dispatch_id"], entry))
        carried = []
        if len(found) == 1:
            one = found[0][3]
            for made, name, at, stop in db.execute(asked.format(SESSION_LOG) + "id = ?", (one,)):
                carried.append((name, at, stop, made, None))
            for name, at, stop, entry in last(sessions):
                if _indexed_id(SESSION_LOG, entry) == one:
                    carried.append((name, at, stop, one, entry))
        said = [(READER[RUN_LOG], path, ends[path.name][0]) for path in runs if path.name in ends]
        said += [(READER[SESSION_LOG], path, ends[path.name][0]) for path in sessions if path.name in ends]
        return runs, sessions, found, carried, said

    runs, sessions, found, carried, said = _with_index(places, logs, empty=empty)
    return _fetched(runs, found), _fetched(sessions, carried), said


def _through_index(
    start: str, logs: _Logs
) -> tuple[list[dict], list[dict], list[tuple[str, Path, int]]] | None:
    """What the index gives `--reads ID`, or None when the logs are to be scanned.

    An index that is stale is built again from nothing, once, where it is; a file that is no database is deleted
    and built again, once. One that still cannot give the report, or that cannot be reached at all, as when
    another process is writing it (Held) or this Python has no SQLite, gives None, and nothing is said: the
    scan's report is the report, and `--index` says what is wrong with an index.
    """
    try:
        import sqlite3

        try:
            return _looked_up(start, logs)
        except Stale:
            return _looked_up(start, logs, empty=True)
        except sqlite3.DatabaseError as error:
            if not _damaged(error):
                raise
            _drop_index()
            return _looked_up(start, logs)
    except Exception:  # noqa: BLE001 - whatever the index could not do, the scan gives the report
        return None


def index(argv: list[str]) -> int:
    """The `--index` command: build the reads index or bring it up to the logs, and print what it holds."""
    if argv not in ([], ["--rebuild"]):
        print(__doc__, file=sys.stderr)
        return 2
    try:
        import sqlite3
    except ImportError as error:
        print(f"dispatch: the reads index was not written ({type(error).__name__}: {error})")
        return 1

    def held(db: sqlite3.Connection, _files: dict, _ends: dict) -> list[tuple]:
        counts = []
        for log in LOGS_INDEXED:
            asked = "SELECT count(*), coalesce(sum(done), 0), coalesce(sum(rejected), 0) FROM files WHERE log = ?"
            rows = db.execute("SELECT count(*) FROM places JOIN files USING (file) WHERE log = ?", (log,)).fetchone()[0]
            counts.append((*db.execute(asked, (log,)).fetchone(), rows))
        return counts

    logs = _Logs()
    try:
        try:
            counts = _with_index(held, logs, must_write=True, empty=bool(argv))
        except sqlite3.DatabaseError as error:
            if not argv or not _damaged(error):
                raise
            _drop_index()
            counts = _with_index(held, logs, must_write=True)
    except (sqlite3.Error, OSError, Unindexed) as error:
        print(f"dispatch: the reads index was not written ({type(error).__name__}: {error})")
        return 1
    print(f"the reads index: {index_path()}, {index_path().stat().st_size:,} bytes")
    titles = ("run log", "session log", "review log", "gate log")
    for title, (files, read, rejected, rows) in zip(titles, counts, strict=True):
        print(
            f"  {title:12} {files:3} file(s), {read:14,} bytes indexed, {rows:9,} record(s), "
            f"{rejected:5,} line(s) passed over"
        )
    return 0


# --- the lookup's passages index: `--passages`


def passages(argv: list[str]) -> int:
    """The `--passages` command: build the lookup's passages index for this checkout or bring it up to its
    files, and print what it holds.

    tools/look.py has what the index is, and fills it: the lookup opens the file to read alone, so this command
    is the one place the file is written. It is opened, held and dropped as the reads index is, and a file that
    is no database is deleted and built again, since no query of the lookup would mend it.
    """
    if argv not in ([], ["--rebuild"]):
        print(__doc__, file=sys.stderr)
        return 2
    try:
        import sqlite3
    except ImportError as error:
        print(f"dispatch: the passages index was not written ({type(error).__name__}: {error})")
        return 1
    path = lookup_module.index_path()

    def brought() -> tuple[int, int, int, bool]:
        with contextlib.closing(_database(path)) as db:
            # The lookup reads only an index that keeps a rollback journal: beside one with a write-ahead log a
            # reader makes files. A file found keeping that log is put back; one that keeps none is not written.
            if db.execute("PRAGMA journal_mode").fetchone() != ("delete",):
                db.execute("PRAGMA journal_mode = DELETE")
            db.execute("BEGIN IMMEDIATE")
            try:
                held = lookup_module.kept(db, empty=bool(argv))
                db.execute("COMMIT")
                return held
            except BaseException:
                with contextlib.suppress(sqlite3.Error):
                    db.execute("ROLLBACK")
                raise

    try:
        try:
            count, sources, snapshots, built = brought()
        except sqlite3.DatabaseError as error:
            if not _damaged(error):
                raise
            _drop_index(path)
            count, sources, snapshots, built = brought()
    except (sqlite3.Error, OSError, lookup_module.Unbuilt) as error:
        print(f"dispatch: the passages index was not written ({type(error).__name__}: {error})")
        return 1
    print(f"the passages index: {path}, {path.stat().st_size:,} bytes")
    print(f"  this checkout   {count:6,} passage(s) of {sources:4,} source(s), {'built' if built else 'as it was'}")
    print(f"  in all          {snapshots:6,} checkout(s) held")
    return 0


# --- what one issue's work used: `--issue NN`

# The worktree of issue NN, as the `work-issue` skill makes it: `local/wt/NN` under the repository's root.
ISSUE_WORKTREE = re.compile(r"/local/wt/([0-9]+)$")
# The part of a path that leads into a worktree under local/wt/, to read the rest as a path of the tree.
IN_WORKTREE = re.compile(r"^(?:.*/)?local/wt/[^/]+/")
# An issue's number as it is typed, and as a tag holds it.
NUMBER = re.compile(r"#?([0-9]+)")
# What each CLI's usage gives apart, under the report's names. A name missing from a vendor's row is one it does
# not give apart: Codex keeps its blended total alone, and Gemini no cache writes.
FIELDS = ("input", "output", "reasoning", "cache reads", "cache writes")
APART = {
    "claude": {
        "input": "input_tokens",
        "output": "output_tokens",
        "cache reads": "cache_read_input_tokens",
        "cache writes": "cache_creation_input_tokens",
    },
    "chatgpt": {},
    "gemini": {
        "input": "input_tokens",
        "output": "output_tokens",
        "reasoning": "thinking_tokens",
        "cache reads": "cache_read_tokens",
    },
}
# The one total all three CLIs give, tokens not read from a cache plus output, as the fields each sums.
ONE_TOTAL = {
    "claude": ("input_tokens", "cache_creation_input_tokens", "output_tokens"),
    "chatgpt": ("total_tokens",),
    "gemini": ("total_tokens",),
}
# The total with cache reads, which Codex's record cannot make: it is never added to the one above.
WITH_READS = {
    "claude": ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"),
    "gemini": ("total_tokens", "cache_read_tokens"),
}
# A model run's stage by its kind; any other kind is `other`.
RUN_STAGE = {"review": "review", "pr-text": "pull request", "idleq": "trace"}
STAGES = ("coordination", "trace", "build", "review", "repairs", "docs", "pull request", "other")
# The tool calls that write a file, each CLI's: what tells a native subagent's role.
WRITES = ("Edit", "Write", "MultiEdit", "NotebookEdit", "write_file", "edit_file", "replace", "apply_patch")
NOT_GIVEN = "not given"


def once(runs: list[dict]) -> list[dict]:
    """The runs, each dispatch id kept once: a record copied into two files of the log is one run.

    A record with no id is a run of its own, since nothing tells it from another run.
    """
    seen: set[str] = set()
    kept_once = []
    for run in runs:
        made = run.get("dispatch_id")
        if made and made in seen:
            continue
        seen.add(made or "")
        kept_once.append(run)
    return kept_once


def _summed(run: dict, keys: tuple[str, ...]) -> int | None:
    """The sum of the usage fields `keys` of a run, or None unless its CLI reported each of them."""
    usage = run.get("usage") or {}
    parts = [usage.get(key) for key in keys]
    if not parts or not all(type(part) is int for part in parts):
        return None
    return sum(parts)


def one_total(run: dict) -> int | None:
    """The run's tokens not read from a cache, plus its output; None unless its CLI reported each part."""
    return _summed(run, ONE_TOTAL.get(run.get("vendor", ""), ()))


def _issues_named(*records: dict) -> set[int]:
    """The issues whose worktrees the records' worktree fields name."""
    found = set()
    for record in records:
        for key in ("worktree", "target_worktree"):
            place = str(record.get(key) or "").replace("\\", "/").rstrip("/")
            if named := ISSUE_WORKTREE.search(place):
                found.add(int(named.group(1)))
    return found


def _moment(at: object) -> float | None:
    """A record's `at` as seconds since the epoch, or None when it has none that reads."""
    try:
        return datetime.datetime.strptime(str(at), "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except ValueError:
        return None


def _span(run: dict) -> tuple[float, float] | None:
    """When a run started and ended: its record is made as it ends, and its seconds say how long it took."""
    end = _moment(run.get("at"))
    if end is None:
        return None
    took = run.get("seconds")
    return (end - took if isinstance(took, (int, float)) else end), end


def _run_issues(run: dict, hooks: list[dict], reviews: dict[str, set[int]], of_branch: Callable) -> set[int]:
    """Each issue a rule ties one model run to: its tags, the worktree it started in, its worker's hooks."""
    tags = run.get("tags") or {}
    found = _issues_named(run, *hooks)
    if run.get("kind") == "idleq" and (named := NUMBER.fullmatch(str(tags.get("issue", "")))):
        found.add(int(named.group(1)))
    if run.get("kind") == "pr-text" and (branch := of_branch(str(tags.get("branch", "")))) is not None:
        found.add(branch)
    if run.get("kind") == "review":
        found |= reviews.get(str(tags.get("review", "")), set())
    return found


def _tree_path(record: dict) -> str:
    """A tool call's target as a path of the tree: a target inside the repository is kept from its root."""
    target = str(record.get("target") or "").replace("\\", "/")
    return IN_WORKTREE.sub("", target).removeprefix("./")


def _in_its_worktree(record: dict) -> str:
    """A tool call's target as a path of the worktree the hook found it in (`target_worktree`), or "" when the hook
    found it in none of this repository's. The hook keeps a target inside its own checkout relative to that
    checkout's root, so a relative target in an issue's worktree may start with `local/wt/NN/`; any other it keeps
    whole."""
    root = posixpath.normpath(str(record.get("target_worktree") or "").replace("\\", "/"))
    target = posixpath.normpath(str(record.get("target") or "").replace("\\", "/"))
    if root == "." or target == ".":
        return ""
    if re.match(r"(?:[A-Za-z]:)?/", target):
        return target[len(root) + 1 :] if target.casefold().startswith(root.casefold() + "/") else ""
    if (lead := re.search(r"(?:^|/)(local/wt/[^/]+)$", root)) and target.startswith(lead.group(1) + "/"):
        return target[len(lead.group(1)) + 1 :]
    return "" if target.startswith("../") else target


def _wrote(record: dict) -> bool:
    """Whether the record is a write that ended and did not fail."""
    ended_well = record.get("phase") != "start" and record.get("result") != "failed"
    return record.get("kind") == "tool" and record.get("name") in WRITES and ended_well


def _role(records: list[dict], briefs: str) -> str:
    """A native subagent's role: a `lead` when its records give its type as `LEAD`, whatever it did. Else from what
    it wrote and read: a write outside docs/, a `lead`; else the first brief it read, a file under `briefs` in a
    worktree of this repository, by its name; else writes under docs/ alone, or none after loading `keep-docs`, the
    `doc-keeper`; nothing, a `reader`."""
    if any(record.get("agent_type") == LEAD for record in records):
        return "lead"
    written = [_tree_path(record) for record in records if _wrote(record)]
    if any(not path.startswith("docs/") for path in written):
        return "lead"
    # A read counts at its end, when it did not fail and its target is whole; the records in the order their calls
    # ended, by the hook's own time when it gave one, else by `at`. Both are seconds since the epoch, and JSON reads
    # a whole second as an int.
    def finished(made: dict) -> float:
        own = made.get("t")
        if type(own) in (int, float) and own:
            return own  # an int is compared as it is: a float of one too large for it would raise
        return _moment(made.get("at")) or 0.0

    for record in sorted(records, key=finished):
        path = _in_its_worktree(record)
        ended_well = record.get("phase") != "start" and record.get("result") != "failed"
        read = record.get("kind") == "tool" and record.get("name") in FILE_READS and ended_well
        read = read and not record.get("target_cut")
        path = path.casefold()  # a path on Windows names its file in any case
        if read and path.startswith(briefs.casefold()) and path.endswith(".md") and "/" not in path[len(briefs) :]:
            return path[len(briefs) : -len(".md")]
    loaded = any(record.get("kind") == "skill" and record.get("name") == "keep-docs" for record in records)
    return "doc-keeper" if written or loaded else "reader"


def _said(known: int, unknown: int, runs: int) -> str:
    """Tokens over `runs` runs, `unknown` of which reported no count: a count no run reported is never 0."""
    if runs and unknown == runs:
        return "unknown"
    return f"{known:,}" + (f", partial: {unknown} run(s) with no count" if unknown else "")


def _landing(number: int) -> tuple[str, float | None]:
    """The first commit on origin's main whose subject starts `Issue #NN:`: its short hash and time."""
    done = launch.run(
        ["git", "log", "origin/main", "--reverse", "--fixed-strings", f"--grep=Issue #{number}:", "--format=%h %cI %s"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if done.returncode != 0:
        return "not known: git could not read origin/main", None
    for line in done.stdout.splitlines():
        short, when, subject = (line.split(" ", 2) + ["", ""])[:3]
        if subject.startswith(f"Issue #{number}:"):
            at = datetime.datetime.fromisoformat(when).astimezone()
            return f"{short}, {at:%Y-%m-%d %H:%M}", at.timestamp()
    return "not on origin/main", None


def _sorted(rows: dict[tuple, object]) -> list[tuple]:
    return sorted(rows, key=lambda key: (STAGES.index(key[0]), key[1:]))


@dataclass
class _IssueLogs:
    """The records `--issue NN` reads, each log's in log order: every record by a scan, or through the issue index
    those that can change the report (`_issue_indexed()`). `runs` is `ended()`: the run log's records, then the stub
    of each held run not written yet. `known` is the `dispatch_id` of every run `ended()` gives, whichever records
    are here."""

    runs: list[dict]
    sessions: list[dict]
    reviews: list[dict]
    gates: list[dict]
    known: set


def _issue_through_index(
    number: int, landing: tuple[str, float | None], logs: _Logs
) -> _IssueLogs | None:
    """What the issue index gives `--issue NN`, its passed-over lines said, or None when the logs are to be scanned.
    Built again and fallen back from as `_through_index()` is, and silent the same way."""
    try:
        import sqlite3

        try:
            given, said = _issue_indexed(number, landing, logs)
        except Stale:
            given, said = _issue_indexed(number, landing, logs, empty=True)
        except sqlite3.DatabaseError as error:
            if not _damaged(error):
                raise
            _drop_index()
            given, said = _issue_indexed(number, landing, logs)
    except Exception:  # noqa: BLE001 - whatever the index could not do, the scan gives the report
        return None
    for reader, path, rejected in said:
        gatelog.passed_over(reader, path, rejected)
    return given


# The columns of a place `_issue_indexed()` reads, and the keys it follows, each by the column that holds it.
PLACE = "p.file, p.start, p.stop, p.line, p.made, p.review, p.session, p.agent"
FOLLOWED = ("made", "review", "session", "agent")


def _issue_indexed(
    number: int, landing: tuple[str, float | None], logs: _Logs, empty: bool = False
) -> tuple[_IssueLogs, list[tuple[str, Path, int]]]:
    """The records that can change issue `number`'s report, from the issue index, with each file's count of lines
    that are no record, as `(reader, path, count)` in the order a scan says them. Raises when it cannot give both.

    The records are a closed set, built in three steps; the docstring of this module has why the report over it is
    the scan's:
        seed      each record that names the issue on its own (`named`); each last line no LF ends yet, of any log;
                  and each held run's stub not written yet, which the stubs' files give whole
        closure   repeated until it adds nothing: for each record taken, every record of the four logs with its run's
                  id, its review, or its native subagent, and every start or model of its session
        window    the window `_issue_parts()` gives over those; then each run whose span meets it, and each session
                  record and gate record inside it, and the closure again
    """

    # The stubs, read where a scan reads them: after the run log, before the session log is listed, so that a stub
    # read has its worker's records in the session log read after it.
    stubs: list[dict] = []
    stubs_said: list[tuple[str, Path, int]] = []

    def read_stubs() -> None:
        stubs.clear()
        stubs_said.clear()
        for path in stub_sources():
            try:
                found, rejected = gatelog.parsed(path.read_bytes())
            except FileNotFoundError:
                continue
            stubs.extend(found)
            stubs_said.append((READER[RUN_LOG], path, rejected))

    logs.before_sessions = read_stubs

    def work(db: sqlite3.Connection, files: dict[str, list[Path]], ends: dict) -> tuple:
        log_of = {path.name: log for log in LOGS_INDEXED for path in files[log]}
        name_of = {file: name for file, name in db.execute("SELECT file, name FROM files")}
        asked = "SELECT k.text FROM places p JOIN files f USING (file) LEFT JOIN keys k ON k.key = p.made"
        asked += " WHERE f.log = ?"
        written = {text for (text,) in db.execute(asked, (RUN_LOG,))}
        last = {name: [entry for _, _, entry in held[1]] for name, held in ends.items()}
        written |= {entry.get("dispatch_id") for path in files[RUN_LOG] for entry in last.get(path.name, [])}
        said = [(READER[RUN_LOG], path, ends[path.name][0]) for path in files[RUN_LOG] if path.name in ends]
        said += stubs_said
        for log in (SESSION_LOG, REVIEW_LOG, GATE_LOG):
            said += [(READER[log], path, ends[path.name][0]) for path in files[log] if path.name in ends]
        held = [stub for stub in stubs if stub.get("dispatch_id") not in written]
        known = written | {stub.get("dispatch_id") for stub in held}

        # Every record that is no row: each held stub as a run, and each last line, each with its keys.
        loose = [(RUN_LOG, stub) for stub in held]
        loose += [(log_of[name], entry) for name, entries in last.items() for entry in entries]
        number_of = {}
        for log, entry in loose:
            keys = _keyed(log, entry)
            for column in FOLLOWED:
                if (text := getattr(keys, column)) is not None:
                    found = db.execute("SELECT key FROM keys WHERE text = ?", (text,)).fetchone()
                    number_of.setdefault(column, set()).update([found[0]] if found else [])
        nothing = db.execute("SELECT key FROM keys WHERE text = ''").fetchone()
        taken: dict[tuple[int, int], tuple[int, bytes]] = {}
        followed: dict[str, set[int]] = {column: set() for column in FOLLOWED}

        def close(rows: list[tuple], more: dict[str, set[int]]) -> None:
            """Take `rows` and the keys `more`, and every row their keys lead to, until none leads further."""
            while True:
                fresh = {column: set(more.get(column, ())) for column in FOLLOWED}
                more = {}
                for file, start, stop, line, *row in rows:
                    if (file, start) in taken:
                        continue
                    taken[(file, start)] = (stop, line)
                    for column, key in zip(FOLLOWED, row, strict=True):
                        if key is not None:
                            fresh[column].add(key)
                if nothing:
                    fresh["made"].discard(nothing[0])  # "" is no run's id: by_run() groups no record by it
                fresh = {column: keys - followed[column] for column, keys in fresh.items()}
                if not any(fresh.values()):
                    return
                rows = []
                for column, keys in fresh.items():
                    followed[column] |= keys
                    where = f"p.{column} IN ({{}})" + (" AND p.of_session" if column == "session" else "")
                    ordered = sorted(keys)
                    for at in range(0, len(ordered), KEYS_AT_ONCE):
                        chunk = ordered[at : at + KEYS_AT_ONCE]
                        query = f"SELECT {PLACE} FROM places p WHERE " + where.format(", ".join("?" * len(chunk)))
                        rows += db.execute(query, chunk).fetchall()

        def given() -> _IssueLogs:
            """The records taken and the loose ones, each log's in log order: by file as listed, then by place."""
            by_log: dict[str, list[dict]] = {log: [] for log in LOGS_INDEXED}
            wanted: dict[str, list[tuple]] = {}
            for (file, start), (stop, line) in taken.items():
                name = name_of.get(file)
                if name not in log_of:
                    raise Stale(f"a place names {name}, no file of the logs read")
                wanted.setdefault(name, []).append((start, stop, line))
            for log in LOGS_INDEXED:
                for path in files[log]:
                    at_place = _lines_at(path, sorted(wanted.get(path.name, [])))
                    for start, entry in at_place:
                        # A place the issue table gave must hold a record that names the issue.
                        if (path.name, start) in seeded and number not in _keyed(log, entry).issues:
                            raise Stale(f"a place in {path.name} the index ties to #{number} does not name it")
                    at_place += [(start, entry) for start, _, entry in ends.get(path.name, (0, []))[1]]
                    by_log[log] += [entry for _, entry in sorted(at_place, key=lambda one: one[0])]
            return _IssueLogs(by_log[RUN_LOG] + held, *(by_log[log] for log in LOGS_INDEXED[1:]), known)

        asked = f"SELECT {PLACE} FROM named n LEFT JOIN places p USING (file, start) WHERE n.issue = ?"
        seed = db.execute(asked, (number,)).fetchall()
        if any(row[0] is None for row in seed):
            raise Stale("an issue names a place the index does not hold")
        seeded = {(name_of.get(row[0]), row[1]) for row in seed}
        close(seed, number_of)
        first = given()
        parts = _issue_parts(number, first, landing)
        if parts is None:
            return first, said
        span = {"start": parts["start"], "end": parts["end"]}
        inside = (
            f"SELECT {PLACE} FROM places p JOIN files f USING (file) WHERE f.log = '{RUN_LOG}'"
            " AND p.at >= :start AND p.began <= :end",
            f"SELECT {PLACE} FROM places p JOIN files f USING (file) WHERE f.log IN ('{SESSION_LOG}', '{GATE_LOG}')"
            " AND p.at >= :start AND p.at <= :end",
        )
        close([row for query in inside for row in db.execute(query, span)], {})
        return given(), said

    try:
        return _with_index(work, logs, empty=empty)
    finally:
        logs.before_sessions = None


def _lines_at(path: Path, wanted: list[tuple[int, int, bytes]]) -> list[tuple[int, dict]]:
    """The records of one log file at the places `wanted`, each `(start, stop, digest)`, as `(start, record)`.

    Each place is held to what the index said of it: its bytes are one whole line, whose digest is the one kept,
    and the line is one record. Else the index is Stale.
    """
    found = []
    if not wanted:
        return found
    with path.open("rb") as opened:
        for start, stop, line in wanted:
            # Read with the byte before the line, when there is one, and the LF after it.
            before = 1 if start else 0
            opened.seek(start - before)
            framed = opened.read(before + stop - start + 1)
            whole = len(framed) == before + stop - start + 1 and framed.endswith(b"\n")
            whole = whole and (not before or framed.startswith(b"\n"))
            bare = framed[before:-1]
            records, rejected = gatelog.parsed(bare) if whole and _line_digest(bare) == line else ([], 1)
            if len(records) != 1 or rejected:
                raise Stale(f"a place in {path.name} does not hold the record indexed there")
            found.append((start, records[0]))
    return found


def issue_usage(argv: list[str]) -> int:
    """The `--issue NN [--scan]` report: what issue NN's work used, by stage, role, vendor and model."""
    scan = argv[1:] == ["--scan"]
    typed = NUMBER.fullmatch(argv[0]) if len(argv) == 1 + scan else None
    if typed is None:
        print(__doc__, file=sys.stderr)
        return 2
    number = int(typed.group(1))
    # review.py imports this module, so it is imported here. tools/check/commits.py owns how a branch names an issue.
    folder = str(ROOT / "tools" / "check")
    if folder not in sys.path:
        sys.path.append(folder)

    landing = _landing(number)
    logs = _Logs(gates_swept=True)
    given = None if scan else _issue_through_index(number, landing, logs)
    if given is None:
        # Each log as `ended()`, `gatelog.entries()` and `review.entries()` read it, listed by `logs`: after an index
        # that failed, the spools are not moved in again.
        logged = ended(logs.listed(RUN_LOG))
        sessions = gatelog.read(logs.listed(SESSION_LOG), READER[SESSION_LOG])
        reviewed = records(logs.listed(REVIEW_LOG))
        gate_log = gatelog.read(logs.listed(GATE_LOG), READER[GATE_LOG])
        given = _IssueLogs(logged, sessions, reviewed, gate_log, {run.get("dispatch_id") for run in logged})
    parts = _issue_parts(number, given, landing)
    if parts is None:
        print(f"issue #{number}: no record is this issue's by the rules of --issue in this tool's docstring")
        return 0
    return _issue_report(number, parts)


def _issue_parts(number: int, given: _IssueLogs, landing: tuple[str, float | None]) -> dict | None:
    """What the report of issue `number` is made of, from the records `given`: the issue's records, each tied to it by
    the rules in this module's docstring, their rows, and the window. None when no record is the issue's."""
    import commits
    import review

    logged = given.runs
    copies = Counter(run["dispatch_id"] for run in logged if run.get("dispatch_id"))
    # A worker's record with no run's id, among the orphans, is joined to no run.
    hooks, orphans, rest = gatelog.by_run(given.sessions)
    agents: dict[tuple, list[dict]] = {}
    own: list[dict] = []
    # Each session's model as its records give it over time, and the worktree each session began in.
    switched: dict[tuple, list[tuple[float, str]]] = {}
    began_in: dict[tuple, str] = {}
    for record in rest:
        session = (record.get("tool"), record.get("session"))
        if record.get("agent"):
            agents.setdefault((*session, record["agent"]), []).append(record)
        else:
            own.append(record)
            if record.get("kind") == "session" and record.get("model"):
                when = record.get("t") if isinstance(record.get("t"), float) else _moment(record.get("at"))
                switched.setdefault(session, []).append((when or 0.0, record["model"]))
            if record.get("kind") == "session" and record.get("phase") == "start":
                began_in[session] = record.get("worktree") or ""

    # A review is the issue its records name; an older review's records name none, and it is the issue its runs
    # are tied to by their worktrees.
    reviewed = given.reviews
    reviews: dict[str, set[int]] = {}
    older: dict[str, set[int]] = {}
    for record in reviewed:
        if type(record.get("issue")) is int:
            reviews.setdefault(str(record.get("review")), set()).add(record["issue"])
    distinct = once(logged)
    for run in distinct:
        named = str((run.get("tags") or {}).get("review") or "")
        if run.get("kind") == "review" and named and named not in reviews:
            places = _issues_named(run, *hooks.get(run.get("dispatch_id") or "", []))
            older.setdefault(named, set()).update(places)
    reviews |= older
    mine_reviews = {made for made, issues in reviews.items() if issues == {number}}

    # Each rule gives a record a set of issues: it is this issue's when the set is this issue alone, and it is
    # unassigned when the set is empty or holds two.
    runs, loose_runs = [], []
    for run in distinct:
        issues = _run_issues(run, hooks.get(run.get("dispatch_id") or "", []), reviews, commits.issue_of)
        if issues == {number}:
            runs.append(run)
        elif len(issues) != 1:
            loose_runs.append(run)
    mine: list[tuple[tuple, dict]] = []
    loose: list[tuple[tuple, dict]] = []
    for key, records in agents.items():
        if len(named := _issues_named(*records)) == 1:
            if named == {number}:
                mine += [(key, record) for record in records]
            continue
        for record in records:
            alone = _issues_named(record)
            if alone == {number}:
                mine.append((key, record))
            elif len(alone) != 1:
                loose.append((key, record))
    for record in own:
        alone = _issues_named(record)
        key = (record.get("tool"), record.get("session"), "")
        if alone == {number}:
            mine.append((key, record))
        elif len(alone) != 1:
            loose.append((key, record))
    gate_log = given.gates
    verifies = [record for record in gate_log if record.get("kind") == "verify"]
    gates = [record for record in verifies if record.get("issue") == number]
    checks = [record for record in gate_log if record.get("kind") == "check" and record.get("issue") == number]
    readings = [record for record in reviewed if str(record.get("review")) in mine_reviews]

    # The first review began at the earliest of the issue's review records and its reviewers' runs.
    began = [_moment(record.get("at")) for record in readings]
    began += [made[0] for run in runs if run.get("kind") == "review" and (made := _span(run))]
    began = [moment for moment in began if moment is not None]
    first_review = min(began) if began else None

    def built(moment: float | None) -> str:
        return "repairs" if first_review is not None and moment is not None and moment >= first_review else "build"

    # The model runs, a row each by stage, role, vendor and model. A retry is a run with the kind, vendor, model,
    # tags and prompt of a run of the issue that had ended before it began: a record's time is to the second, and
    # its run's seconds are not, so a second's slack.
    rows: dict[tuple, Counter] = {}
    done_before: list[tuple[tuple, float]] = []
    # Each attempt after a review reading's first is a retry, whether or not the log holds the ones before it.
    named_runs = [record["runs"] for record in readings if isinstance(record.get("runs"), list)]
    again = {made for named in named_runs for made in named[1:]}
    for run in sorted(runs, key=lambda made: (_span(made) or (0.0, 0.0))[1]):
        tags = run.get("tags") or {}
        stage = RUN_STAGE.get(run.get("kind", ""), "other")
        role = str(tags.get("brief") or (review.BUG if run.get("kind") == "review" else run.get("kind")) or "")
        row = rows.setdefault((stage, role, run.get("vendor", ""), run.get("model") or NOT_GIVEN), Counter())
        same = (run.get("kind"), run.get("vendor"), run.get("model"), json.dumps(tags, sort_keys=True))
        same += (run.get("prompt"),)
        started, finished = _span(run) or (0.0, 0.0)
        row["attempts"] += 1
        repeated = any(earlier == same and end <= started + 1 for earlier, end in done_before)
        row["retries"] += repeated or run.get("dispatch_id") in again
        row["failed"] += run.get("status") != "ok"
        done_before.append((same, finished))
        total = one_total(run)
        row["unknown"] += total is None
        row["tokens"] += total or 0
        row["copies"] += copies.get(run.get("dispatch_id") or "", 1) - 1
    # An attempt a review's reading names that the run log lacks is an attempt whose count is unknown. review.py
    # tries a reading again only after a failed attempt, so each attempt but a reading's last failed, and each but
    # its first is a retry. An older reading names no attempt: it lacks one when no run of its review, round and
    # reader is in the log.
    known_ids = set(given.known)  # added to below: each call starts from the set it was given
    tried = {
        (str(tags.get("review")), str(tags.get("round")), run.get("vendor"))
        for run in distinct
        if run.get("kind") == "review" and (tags := run.get("tags") or {})
    }
    lost_by: Counter = Counter()

    def reading_row(record: dict) -> tuple:
        """The row of a review reading's runs: the review stage, its brief, its vendor and model."""
        brief = str(record.get("brief") or review.BUG)
        return ("review", brief, record.get("vendor", ""), record.get("model") or NOT_GIVEN)

    for record in readings:
        if record.get("kind") != "reading":
            continue
        named = record.get("runs")
        # A reading's follow-up (#102) is a run of its own after its tries, never a retry nor a sign of a failure.
        follow = record.get("follow")
        if isinstance(follow, str) and follow and follow not in known_ids:
            known_ids.add(follow)
            row = rows.setdefault(reading_row(record), Counter())
            row.update({"attempts": 1, "unknown": 1, "lost": 1})
            lost_by[(record.get("vendor", ""), record.get("model") or NOT_GIVEN)] += 1
        if isinstance(named, list):
            lost = [(place, made) for place, made in enumerate(named) if made not in known_ids]
            last = len(named) - 1
        else:
            seen = (str(record.get("review")), str(record.get("round")), record.get("vendor"))
            lost, last = ([] if seen in tried else [(0, "")]), 0
        if not lost:
            continue
        known_ids.update(made for _, made in lost if made)
        vendor, model = record.get("vendor", ""), record.get("model") or NOT_GIVEN
        row = rows.setdefault(reading_row(record), Counter())
        failed = sum(place < last or record.get("status") not in (None, "ok") for place, _ in lost)
        row.update(
            {"attempts": len(lost), "unknown": len(lost), "lost": len(lost), "failed": failed}
            | {"retries": sum(place > 0 for place, _ in lost)}
        )
        lost_by[(vendor, model)] += len(lost)

    # The work no hook counts tokens for: native subagents and a session's own records, a row each. A tool call's
    # start and end are one call, at the stage of its first record.
    # A record with no call id is paired as `_calls()` pairs it: an end closes the oldest open start of its agent,
    # name and target. Each record then takes its call's first time and first model given.
    of_call: dict[int, tuple] = {}
    waiting: dict[tuple, list[tuple]] = {}
    for place, (key, record) in enumerate(mine):
        if record.get("kind") != "tool":
            continue
        if record.get("call"):
            of_call[place] = (*key, record["call"])
            continue
        queue = waiting.setdefault((*key, record.get("name"), record.get("target")), [])
        if record.get("phase") == "start":
            queue.append((*key, "", place))
        of_call[place] = queue.pop(0) if record.get("phase") != "start" and queue else (*key, "", place)
    first_at: dict[tuple, float] = {}
    call_model: dict[tuple, str] = {}
    for place, (_, record) in enumerate(mine):
        call = of_call.get(place)
        if call is None:
            continue
        if (moment := _moment(record.get("at"))) is not None:
            first_at[call] = min(first_at.get(call, moment), moment)
        if record.get("model"):
            call_model.setdefault(call, record["model"])
    briefs = review.BRIEFS.relative_to(review.ROOT).as_posix() + "/"
    roles = {key: _role(agents[key], briefs) for key in {key for key, _ in mine if key[2]}}
    leads = {key[:2] for key, record in mine if not key[2] and _wrote(record)}
    leads |= {session for session, place in began_in.items() if _issues_named({"worktree": place}) == {number}}
    common = {key: Counter(r.get("model") for r in agents[key] if r.get("model")).most_common(1) for key in roles}

    def session_model(key: tuple, moment: float | None) -> str:
        """The session's model at that moment: the last its records gave by then; none given yet is not given."""
        given = sorted(switched.get(key[:2], []), key=lambda made: made[0])
        before = [model for at, model in given if moment is not None and at <= moment]
        return before[-1] if before else NOT_GIVEN

    work: dict[tuple, dict] = {}
    for place, (key, record) in enumerate(mine):
        call = of_call.get(place)
        moment = first_at.get(call) if call else _moment(record.get("at"))
        given = call_model.get(call) if call else record.get("model")
        docs_write = record.get("name") in WRITES and _tree_path(record).startswith("docs/")
        if key[2]:
            role = roles[key]
            model = given or (common[key][0][0] if common[key] else NOT_GIVEN)
            stage = "docs" if role == "doc-keeper" or (role == "lead" and docs_write) else built(moment)
        else:
            role = "session"
            model = given or session_model(key, moment)
            lead = key[:2] in leads
            stage = ("docs" if docs_write else built(moment)) if lead else "coordination"
        row = work.setdefault((stage, role, key[0] or "", model), {"agents": set(), "records": []})
        row["agents"].add(key)
        row["records"].append(record)

    # The window: from the issue's first record to the later of its last and its landing.
    landed, landed_at = landing
    times = [moment for run in runs for moment in (_span(run) or ())]
    times += [_moment(record.get("at")) for _, record in mine]
    times += [_moment(record.get("at")) for record in (*gates, *checks, *readings)]
    times = [moment for moment in times if moment is not None]
    if not times:
        return None
    start, end = min(times), max([*times, *([landed_at] if landed_at is not None else [])])
    return {
        "start": start, "end": end, "times": times, "landed": landed, "runs": runs, "loose_runs": loose_runs,
        "loose": loose, "hooks": hooks, "known_ids": known_ids, "orphans": orphans, "verifies": verifies,
        "rows": rows, "lost_by": lost_by, "work": work, "gates": gates, "built": built, "agents": agents,
    }


def _issue_report(number: int, parts: dict) -> int:
    """Print the report of issue `number` from what `_issue_parts()` gave."""
    start, end, times, landed, runs = parts["start"], parts["end"], parts["times"], parts["landed"], parts["runs"]
    loose_runs, loose, hooks, known_ids = parts["loose_runs"], parts["loose"], parts["hooks"], parts["known_ids"]
    orphans, verifies, rows, lost_by = parts["orphans"], parts["verifies"], parts["rows"], parts["lost_by"]
    work = parts["work"]
    gates, built, agents = parts["gates"], parts["built"], parts["agents"]

    def inside(at: object) -> bool:
        moment = _moment(at)
        return moment is not None and start <= moment <= end

    def when(moment: float) -> str:
        return datetime.datetime.fromtimestamp(moment).astimezone().strftime("%Y-%m-%d %H:%M")

    # A loose run counts when it ran at any time inside the window, a run that spans the whole of it included.
    stray_runs = [run for run in loose_runs if (made := _span(run)) and made[0] <= end and made[1] >= start]
    stray = [(key, record) for key, record in loose if inside(record.get("at"))]
    # A worker's hook record whose run the log lacks, or with no run's id, is joined to no run.
    unrun = [record for made, records in hooks.items() if made not in known_ids for record in records]
    stray_workers = [record for record in (*orphans, *unrun) if inside(record.get("at"))]
    stray_verifies = [record for record in verifies if record.get("issue") is None and inside(record.get("at"))]

    print(f"issue #{number}: its first record {when(start)}, its last {when(max(times))}; landed: {landed}")
    print("\nmodel runs. tokens: those not read from a cache, plus output, the one total all three CLIs give")
    head = ("stage", "role", "vendor", "model", "attempts", "failed", "retries")
    print("{:13} {:16} {:8} {:22} {:>8} {:>6} {:>7}  tokens".format(*head))
    sums: Counter = Counter()
    for key in _sorted(rows):
        row = rows[key]
        sums.update(row)
        stage, role, vendor, model = key
        print(
            f"{stage:13} {role[:16]:16} {vendor[:8]:8} {model[:22]:22} {row['attempts']:8} {row['failed']:6} "
            f"{row['retries']:7}  {_said(row['tokens'], row['unknown'], row['attempts'])}"
        )
    print(
        f"{'all':62} {sums['attempts']:8} {sums['failed']:6} {sums['retries']:7}  "
        f"{_said(sums['tokens'], sums['unknown'], sums['attempts'])}"
    )
    if sums["copies"]:
        print(f"{sums['copies']} more record(s) carry the id of a run counted above: each run is counted once")
    if sums["lost"]:
        print(f"{sums['lost']} attempt(s) a review's reading names are not in the run log: counted, tokens unknown")

    print(
        f"\ntokens by field, each apart: reasoning is a part of output; `{NOT_GIVEN}`, the CLI gives none apart; "
        "`+?`, a run gave none.\nwith reads: the total with cache reads, never added to the one above"
    )
    print(f"{'vendor':8} {'model':22} " + " ".join(f"{name:>13}" for name in (*FIELDS, "with reads")))
    pairs = {(run.get("vendor", ""), run.get("model") or NOT_GIVEN) for run in runs} | set(lost_by)
    for vendor, model in sorted(pairs):
        these = [run for run in runs if (run.get("vendor", ""), run.get("model") or NOT_GIVEN) == (vendor, model)]
        these += [{} for _ in range(lost_by[(vendor, model)])]
        cells = []
        for name in (*FIELDS, "with reads"):
            keys = WITH_READS.get(vendor) if name == "with reads" else (APART.get(vendor, {}).get(name),)
            if not keys or None in keys:
                cells.append(NOT_GIVEN)
                continue
            counts = [_summed(run, tuple(keys)) for run in these]
            known = [count for count in counts if count is not None]
            if not known:
                cells.append("unknown")
            else:
                cells.append(f"{sum(known):,}" + ("+?" if len(known) < len(counts) else ""))
        print(f"{vendor[:8]:8} {model[:22]:22} " + " ".join(f"{cell:>13}" for cell in cells))

    print("\nwork no hook counts tokens for: native subagents and a session's own records")
    head = ("stage", "role", "vendor", "model", "agents", "calls", "failed")
    print("{:13} {:16} {:8} {:22} {:>8} {:>6} {:>7}".format(*head))
    for key in _sorted(work):
        stage, role, vendor, model = key
        calls = _calls(work[key]["records"])
        failed = sum(call["outcome"] in (NO_END, "failed") for call in calls)
        agents_in = len(work[key]["agents"])
        print(f"{stage:13} {role:16} {vendor[:8]:8} {model[:22]:22} {agents_in:8} {len(calls):6} {failed:7}")
    for stage in ("build", "repairs"):
        held = [record for record in gates if built(_moment(record.get("at"))) == stage]
        # A focused pass is not the full check, so it is counted apart, as tools/gatelog.py's tally counts it.
        for label, focused in (("verify", False), ("focused checks", True)):
            these = [record for record in held if bool(record.get("focused")) == focused]
            if these:
                passed = sum(record.get("result") == "pass" for record in these)
                print(f"{stage:13} {label}: {len(these)} run(s), {passed} passed")

    print("\nin that window, tied by no rule to one issue: counted, not added, and any of it may be this issue's")
    kinds = Counter(run.get("kind", "") for run in stray_runs)
    totals = [one_total(run) for run in stray_runs]
    listed = ", ".join(f"{kind} {count}" for kind, count in sorted(kinds.items()))
    known_sum = sum(total or 0 for total in totals)
    said = f" ({listed}), tokens {_said(known_sum, totals.count(None), len(totals))}" if totals else ""
    print(f"  model runs: {len(stray_runs)}{said}")
    shared = {key for key, _ in stray if key[2] and len(_issues_named(*agents[key])) > 1}
    print(
        f"  native subagents' records: {sum(bool(key[2]) for key, _ in stray)}, of {len({k for k, _ in stray if k[2]})}"
        f" subagent(s), {len(shared)} of which name two or more issues' worktrees"
    )
    print(f"  a session's own records: {sum(not key[2] for key, _ in stray)}")
    print(f"  workers' hook records joined to no run in the log: {len(stray_workers)}")
    print(f"  verify runs on no issue's branch: {len(stray_verifies)}")

    counted = len({key for row in work.values() for key in row["agents"]})
    partial = []
    if sums["unknown"]:
        partial.append(f"{sums['unknown']} of its model runs reported no count")
    if stray_runs:
        partial.append(f"{len(stray_runs)} model run(s) in its window are tied to no one issue")
    if counted:
        partial.append(f"{counted} native subagent(s) and session(s) carry no count")
    if stray or stray_workers:
        partial.append(f"{len(stray) + len(stray_workers)} hook record(s) in its window are tied to no one issue")
    print("\ncoverage")
    print(f"  model runs with a count: {sums['attempts'] - sums['unknown']} of {sums['attempts']}")
    print(f"  native subagents and sessions: {counted}, none with a count of tokens")
    if stray or stray_workers or stray_verifies:
        loose_count = len(stray) + len(stray_workers) + len(stray_verifies)
        print(f"  their calls and verify runs are partial: {loose_count} record(s) above")
    if not sums["attempts"]:
        said = "none counted: no model run is this issue's"
    else:
        said = f"{sums['tokens']:,}" if sums["attempts"] > sums["unknown"] else "unknown"
    print(f"tokens: {said}" + (f", partial: {'; '.join(partial)}" if partial else ""))
    return 0

# --- slow, repeated and possibly flaky checks, and earlier fixes: `--checks`

# The results of a run or a step that ran to its end. `unfinished` is neither, and says nothing of either.
ENDED = ("pass", "fail")


def _tail(seconds: list[float], share: float) -> float:
    """The `share` point of the seconds, by nearest rank: at least that share of them is no longer."""
    ordered = sorted(seconds)
    return ordered[max(0, -(-len(ordered) * int(share * 100) // 100) - 1)]


def _changed_between(first: str, then: str, path: str) -> bool | None:
    """Whether git says the file at `path` differs between two trees; None when it cannot say, as when a tree is
    no longer in the repository."""
    # Literal: a hit's path is a file's name, and a name such as `docs/[ab].md` is no pattern of other files.
    asked = ["git", "--literal-pathspecs", "diff", "--quiet", first, then, "--", path]
    done = launch.run(asked, cwd=ROOT, capture_output=True, check=False)
    return {0: False, 1: True}.get(done.returncode)


def checks(argv: list[str]) -> int:
    """The `--checks` report, from the gate log: slow checks, repeated failures, possibly flaky checks, and for each
    failure that recurs, an earlier fix and its evidence. Counts, ids, seconds, step names, rule ids and the paths
    that hits name; it judges nothing."""
    import statistics

    if argv:
        print(__doc__, file=sys.stderr)
        return 2
    records = gatelog.entries()
    joined = gatelog.links(records)
    verifies = gatelog._once(record for record in records if record.get("kind") == "verify")

    def text(value: object) -> str:
        return value if isinstance(value, str) else ""

    print("slow checks: seconds of each step that ran to its end, the focused checks apart from the full")
    print(f"{'step':24} {'runs':>6} {'median':>8} {'p90':>8} {'longest':>8}")
    timed: dict[str, list[float]] = {}
    for record in verifies:
        label = "focused " if record.get("focused") else ""
        for step in record.get("steps") or []:
            took = step.get("seconds") if isinstance(step, dict) else None
            if isinstance(step, dict) and step.get("result") in ENDED and type(took) in (int, float):
                timed.setdefault(label + text(step.get("name")), []).append(float(took))
    checked = [entry.get("seconds") for entry in joined.checks if entry.get("result") in ENDED]
    timed["check run"] = [float(took) for took in checked if type(took) in (int, float)]
    for name, seconds in sorted(timed.items(), key=lambda one: -statistics.median(one[1]) if one[1] else 0.0):
        if seconds:
            middle, tail = statistics.median(seconds), _tail(seconds, 0.9)
            print(f"{name[:24]:24} {len(seconds):6} {middle:8.2f} {tail:8.2f} {max(seconds):8.2f}")

    # Each check run that says whether a rule hit: it ran to its end, its hits are its own, and it has a tree. Its
    # hits are its own when it has an id no other check has, and counts as many hits as name it.
    told: list[tuple[dict, str, list[dict]]] = []
    alone = Counter(text(entry.get("run")) for entry in joined.checks)

    def its_own(place: int, entry: dict) -> bool:
        made = text(entry.get("run"))
        return bool(made) and alone[made] == 1 and type(entry.get("hits")) is int and place not in joined.short

    for place, entry in enumerate(joined.checks):
        verify = joined.verify_of[place]
        tree = text(verify.get("tree")) if verify else ""
        if entry.get("result") in ENDED and its_own(place, entry) and tree:
            told.append((entry, tree, joined.hits_of[place]))

    print("\nrepeated failures: a step or a rule that failed on two or more trees")
    failed: dict[str, list[tuple[str, object]]] = {}
    for record in verifies:
        for step in record.get("steps") or []:
            if isinstance(step, dict) and step.get("result") == "fail" and text(record.get("tree")):
                failed.setdefault("step " + text(step.get("name")), []).append((record["tree"], record.get("issue")))
    for entry, tree, hits in told:
        for hit in hits:
            failed.setdefault("rule " + text(hit.get("rule")), []).append((tree, entry.get("issue")))
    for name, seen in sorted(failed.items()):
        trees, issues = {tree for tree, _ in seen}, {issue for _, issue in seen if type(issue) is int}
        if len(trees) > 1:
            print(f"  {name}: {len(seen)} failure(s), {len(trees)} tree(s), {len(issues)} issue(s)")
    # A check that did not run to its end counts no hits, and says nothing either way: it is not counted here.
    ended_checks = [(place, entry) for place, entry in enumerate(joined.checks) if entry.get("result") in ENDED]
    partial = sum(not its_own(place, entry) for place, entry in ended_checks)
    if partial or joined.unlinked:
        print(
            f"  {partial} check run(s) whose hits are not each in the log once, and {len(joined.unlinked)} hit(s)"
            " joined to no check run: counted in no tree"
        )

    print("\npossibly flaky checks: mixed results on one tree, no cause claimed")
    mixed: dict[tuple[str, str], list[tuple[bool, object]]] = {}
    for record in verifies:
        tree = text(record.get("tree"))
        for step in record.get("steps") or []:
            if tree and isinstance(step, dict) and step.get("result") in ENDED:
                label = ("focused " if record.get("focused") else "") + "step " + text(step.get("name"))
                mixed.setdefault((tree, label), []).append((step["result"] == "pass", record.get("issue")))
    for entry, tree, hits in told:
        ran = [rule for rule in entry.get("rules") or [] if isinstance(rule, str)]
        for rule in dict.fromkeys([*ran, *(text(hit.get("rule")) for hit in hits)]):
            hit = any(text(one.get("rule")) == rule for one in hits)
            mixed.setdefault((tree, "rule " + rule), []).append((not hit, entry.get("issue")))
    flaky = 0
    for (tree, name), seen in sorted(mixed.items()):
        passed = sum(ok for ok, _ in seen)
        if 0 < passed < len(seen):
            flaky += 1
            issues = sorted({issue for _, issue in seen if type(issue) is int})
            on = ", ".join(f"#{issue}" for issue in issues) or "no issue"
            print(f"  {name} on tree {tree[:12]}: {passed} passed, {len(seen) - passed} failed ({on})")
    if not flaky:
        print("  none")

    print("\nearlier fixes: for a rule that hit one path on two or more issues, the latest earlier hit on another")
    print("issue's branch whose later check ran the rule with no hit there, and the file changed between the two")
    by_place: dict[tuple[str, str], list[int]] = {}
    for at, (entry, _, hits) in enumerate(told):
        for hit in hits:
            if text(hit.get("path")) and type(entry.get("issue")) is int:
                by_place.setdefault((text(hit.get("rule")), text(hit.get("path"))), []).append(at)

    # When each check in `told` ran, as one order: by its time, a check whose time does not read taking the time of
    # the last one before it in the log that has one; then by its place in the log. A swept spool's record lands
    # after later ones, so the time comes first.
    order: list[tuple[float, int]] = []
    for place, (entry, _, _) in enumerate(told):
        moment = _moment(entry.get("at"))
        order.append((moment if moment is not None else order[-1][0] if order else float("-inf"), place))

    def ran_after(one: int, other: int) -> bool:
        """Whether the check at `other` in `told` ran after the one at `one`."""
        return order[other] > order[one]

    shown = 0
    for (rule, path), places in sorted(by_place.items()):
        issues = {told[at][0]["issue"] for at in places}
        if len(issues) < 2:
            continue
        shown += 1
        latest = max(places, key=order.__getitem__)
        print(f"  rule {rule} at {path}: hit on {len(issues)} issues, latest on #{told[latest][0]['issue']}")
        said = "    no earlier hit on another issue's branch was followed by a run with no hit there"
        no_cause = False
        for at in sorted(places, key=order.__getitem__, reverse=True):
            entry, tree, _ = told[at]
            if entry["issue"] == told[latest][0]["issue"]:
                continue
            later = [
                (other, then)
                for place, (other, then, hits) in enumerate(told)
                if ran_after(at, place)
                and text(other.get("branch")) == text(entry.get("branch")) and text(other.get("branch"))
                and isinstance(other.get("rules"), list) and rule in other["rules"]
                and not any(text(one.get("rule")) == rule and text(one.get("path")) == path for one in hits)
            ]
            if not later:
                continue
            changed = ((other, then) for other, then in later if then != tree and _changed_between(tree, then, path))
            fixed = next(changed, None)
            if fixed is None:
                # The latest such hit is the one said, unless an older one shows a fix.
                if not no_cause:
                    said = (
                        f"    no cause shown: a later run on #{entry['issue']} had no hit there, and the file did not"
                        " change between the trees, or git no longer has them"
                    )
                no_cause = True
                continue
            other, then = fixed
            said = (
                f"    earlier fix on #{entry['issue']}: check {text(entry.get('run'))} on tree {tree[:12]} hit; check "
                f"{text(other.get('run'))} on tree {then[:12]} ran the rule with no hit there; the file changed "
                "between them"
            )
            break
        print(said)
    if not shown:
        print("  none")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--path"]:
        print(log_path())
        sys.exit(0)
    if sys.argv[1:2] == ["--reads"]:
        sys.stdout.reconfigure(errors="backslashreplace")  # a target can hold a character the console cannot print
        sys.exit(reads(sys.argv[2:]))
    if sys.argv[1:2] == ["--index"]:
        sys.exit(index(sys.argv[2:]))
    if sys.argv[1:2] == ["--passages"]:
        sys.exit(passages(sys.argv[2:]))
    if sys.argv[1:2] == ["--issue"]:
        sys.exit(issue_usage(sys.argv[2:]))
    if sys.argv[1:2] == ["--checks"]:
        sys.stdout.reconfigure(errors="backslashreplace")  # a path can hold a character the console cannot print
        sys.exit(checks(sys.argv[2:]))
    sys.exit(tally())
