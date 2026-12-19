"""idleq: the idle queue. Read-only workers look into the issues the dev named, inside two limits he set; and
the idle period, in which the main agent lands what waits only on its push and leads build small issues.

Usage, from the repo root:
    python tools/idleq.py PLAN            preview the batch: nothing runs, and no model run is spent
    python tools/idleq.py PLAN --start    start the batch, one issue at a time
    python tools/idleq.py --stop          end the run that is active and start no more; it stops a period too
    python tools/idleq.py --resume        go on with the batch that was stopped, cut short or ran out
    python tools/idleq.py --summary       hold each result to the tree and its issue as they stand, and print it

The idle period, each command run by the main agent, in Claude Code (see "The idle period" below):
    python tools/idleq.py --period PLAN          begin one on the dev's request, with PLAN's limits
    python tools/idleq.py --period --unasked     begin one unasked, when --wait has found it due
    python tools/idleq.py --period --resume      take up the period that was stopped, keeping what it spent
    python tools/idleq.py --period               what the period has done and spent; whether this machine is on
    python tools/idleq.py --pending              each worktree's change: does it wait only on its push?
    python tools/idleq.py --land NN FILE         commit that change, FILE its message, and push it
    python tools/idleq.py --candidates           the ready issues, held to the script's part of the test
    python tools/idleq.py --next NN WHY          make NN the active issue, and print its lead's prompt
    python tools/idleq.py --watch                in the background: ends when the active lead must stop
    python tools/idleq.py --done NN OUTCOME [WORDS]   built, question, failed or stopped
    python tools/idleq.py --end [WHY]            end the period, and print what it did
    python tools/idleq.py --wait                 in the background: ends when an unasked start is due
    python tools/idleq.py --turn-on PLAN         the dev's, from his own terminal: allow unasked starts here
    python tools/idleq.py --turn-off             allow none

It is for the time the dev is away. He names a batch; `--start` is the only thing that runs one, and nothing
here watches for an idle machine. Each row gives one issue to one `tracer` (harness/agents/tracer.md), a
read-only worker that reports what the tree shows, each fact with its file and line. No worker builds,
commits, pushes or calls gh, and this script writes nowhere but under local/idleq/ and tools/dispatch.py's run
log. It reads GitHub and never writes to it.

A plan is a text file, kept under local/: two limits, then a row for each issue.

    Minutes: 90
    Runs: 6

    #54 callers chatgpt
    #53 boundary gemini

`Minutes` is the elapsed time the batch may take, counted while it runs: a stop holds the count and a resume
takes it up again. `Runs` is the model runs it may spend, and every attempt takes one whatever became of it,
a failed one and a second try among them. A row is an issue's number, an assignment and a vendor. The brief
owns the assignments, a `### ` heading each under its "Your assignment", and the model is the one
harness/models.toml gives the vendor for the brief's tier.

Before each launch:
    the limits     nothing is launched once the runs are spent, or with under LEAST seconds of the time left;
                   a run is given what time is left, RUN_TIMEOUT seconds at most, and is killed at its end
    a stop         asked about first, and again once the issue is read, so a stop spends no slot
    the issue      it is read again and held to the ready view (tools/issue.py's READY): an issue that is
                   closed, blocked, labelled `needs-dev`, a pull request, or not filed by the account gh runs
                   as is skipped, with the reason. So is every issue when that account cannot write to the
                   repository, since it is then not the dev's. When GitHub does not answer in GH_TIMEOUT
                   seconds, or the ready view comes back cut, nothing is launched for it. A skip spends no run
    the tree       the working tree is hashed, and every path of it is written as the worker's file list,
                   so that a worker opens any file by its path, whatever its CLI reads with

What a worker is given: the brief, its assignment, the reads its CLI has (dispatch.READS), the tree's hash,
the file list, the instruction files by path, and this one issue's title and body. An issue too long for the
prompt is cut there and written whole beside the file list, and the prompt names that file. Nothing of
another issue goes in: no conversation, no summary, no report. Each run is a new session of its CLI, which
dispatch.py starts with nothing kept from the last, and that holds after a stop and a resume, because the
batch is kept in a file and not in a conversation.

What it returns is its brief's block: `Assignment`, `Evidence` rows as `path:line` and what the line shows,
`Decision` rows for the dev, `Unread`, and `Fault`: what its environment did to it, a tool call that was
refused or failed, a command that printed nothing, a file its brief names that is not there
(tools/check/briefs.py holds that slot's one line). A report that is not that block, closed and last in the
answer, does not count, nor does one read while the tree moved. One without a `Fault:` line does count, and
its fault reads `not given`, as tools/review.py has it for a reviewer. A report that does not count is read
for its `Fault:` lines all the same, and its attempt keeps what they say. A block closes on a fence of the
character that opened it, alone on its line. Each evidence row is looked up in the tree: a path that is not
in it, or a line past the file's end, is set apart as not found and is never listed as usable.

Stopping: `--stop` leaves a mark for the batch that holds the lock, which reads it every second. The active
run's CLI is killed, its row reads `stopped`, and nothing more starts. The mark is a file named by that one
batch's lock, so a mark left behind stops no later one. Ctrl-C in the batch's own terminal does the same.

The lock: one command holds the queue at a time, a batch or a summary being written, and the lock says
which. A batch touches its lock every second of a run and each time it saves. A lock nobody has touched for
DEAD seconds is a dead command's: the next command takes it over, and nothing is deleted by hand.

Resuming: `--resume` keeps the time and the runs already spent. A row whose report was accepted is run again
only when its inputs changed, the tree or the issue's text: the old result is then marked stale and kept. Every
other row is tried again, and a skipped one is asked about again. A run that was active when the batch was cut
short, as by a restart of the machine, has spent its run and is charged all the time it was given.

Stale: an accepted result is held to its inputs when a batch starts work, when it ends, and at `--summary`.
A result is marked stale, listed apart, and its row waits for a resume, when its tree changed, when its
issue's text changed, or when GitHub confirms that its issue is no longer ready work. An issue that could not
be asked about leaves its result standing, with a note; after one such answer the rest are not asked.

Where things are kept, none of it committed:
    local/idleq/state.json            the batch: its limits, what is spent, each row and each attempt
    local/idleq/ID/                   the batch's files: each attempt's report as the worker wrote it, named by
                                      issue, assignment and run, so a second try never replaces the first;
                                      and summary.md
    local/idleq/given/                what a worker is handed by path: the file lists, each named by its tree,
                                      and an issue too long for its prompt. The folder holds no report
    local/idleq/lock                  who holds the queue: a batch, or a summary being written
    local/idleq/stop-WORD             a stop was asked of the batch whose lock holds that word
    each run                          tools/dispatch.py's log, kind `idleq`, tagged with the batch and the row

The summary lists the usable evidence with paths and lines, the decisions for the dev, each fault a worker
met, what was skipped, failed or never launched and why, what is stale, and the time and the runs spent. A
fault is listed whatever became of its report: it is about the run, so one read while the tree moved, or
gone stale since, leaves it true. While a batch runs, `--summary` prints what was last saved and changes nothing.

What is refused, each with a line that says why:
    a plan without both limits, with a limit that is not a whole number above zero, with under two minutes,
        with no row, with a row that is not `NN assignment vendor`, an assignment the brief does not have, a
        vendor that has no model for the brief's tier, or one row given twice
    a start or a resume while a batch is running here or a summary is being written, or from inside a
        dispatched worker
    a resume or a summary with no batch, a stop with no batch running, and a summary while another is written

The idle period (the dev's rulings of 2026-12-13, issue #67). While the dev is away the main agent works the
backlog by itself, one issue at a time, each in a lead that starts fresh, and lands what is done:

    Minutes: 240
    Runs: 40
    Names: tools/idleq.py
    Engine: yes

`Minutes` and `Runs` are limits over the whole period, builds included: the time is the wall clock's while the
period runs, and the runs are every model run tools/dispatch.py logs and every native subagent the session log
shows starting inside it, whoever made them, so the count never runs low. `Names` lists the gate files the dev's
word for the period named, a folder ending in `/`; with none, no lead may change one. A name may hold `*` or `?`,
matched one path segment at a time: `crates/*/Cargo.toml` gives each crate's manifest and no other file under
`crates/`. `Engine: yes` lets the period take issues labelled `engine`; with `no`, or no such line, it takes none (the
dev's ruling of 2026-12-16, issue #227). A plan has no rows.

    begin       from a Claude Code session: on the dev's request; or unasked on a machine he turned on himself
                with --turn-on, which no session of a CLI can run. Nothing starts --wait but the main agent, in
                the background when a turn of its ends with no work; it ends once the session has made no record
                for IDLE_AFTER seconds with no native subagent at work. --period --unasked must follow inside
                GRACE, with no record of the session since. A message that reaches the session leaves a record,
                even one answered with no tool call, so it ends the quiet; the end of a background task, --wait's
                own among them, leaves none (tools/hook.py, issue #115)
    land first  --pending holds each worktree's change of an issue's to what its push needs: it holds the commit
                origin's `main` is at, asked of origin; focused checks passed on it and its review stamp stands,
                each read by the worktree's own tools; its issue is ready work, `engine` or not; its newest build
                report leaves nothing open and names every changed path; and one a period built changes no gate
                file that period was not given (BUILT keeps them across periods). --land commits those paths alone and
                pushes them, and --next refuses while such a change waits that this period has not tried. Before
                it commits, --land holds the subject to `Issue #NN: what changed` and to the push's `issue-open`
                rule: each `#NN` in it an open issue (unopened(), issue #180). --land refuses with under LEAST
                seconds of the time left, or with no run left
    pick        --candidates holds each ready issue to the script's test: `harness`, or `engine` when the plan says
                `Engine: yes`, and never `engine` when it does not; no sub-issue,
                one to MOST_BOXES open boxes under "Done when", no gate file its body says it changes that the period
                was not given (changed_gates), no branch yet, not tried in this period. The lead then holds it to the
                tests JUDGED
                prints, and --next takes the issue only with the lead's reason, with BUILD_LEAST and BUILD_RUNS left
    build       --next prints the lead's prompt: the issue, the work-issue skill, and how a period changes it: a
                point that is the dev's stops the build, its question posted and the issue labelled `needs-dev`; a
                Done-when box only the dev can check in person (a desktop check, a screenshot, a timing on the
                target card) holds nothing back and is never ticked, but moved to CHECKS, the dev's checks issue,
                with the command to run and what to look for. For an `engine` issue the prompt says its code under
                `crates/` is a builder's, started as "A builder" in the work-issue skill's build.md says, and
                --next asks ENGINE_RUNS to be left. The main agent starts the lead as a fresh native subagent,
                and --watch in the background
    end         --watch ends on a stop or a spent limit, and says to stop the lead. --done records the outcome:
                `built` only with a build report that leaves nothing open, `question` only once the issue is
                labelled `needs-dev`

Kept in the main worktree's local/idleq/, none of it committed: period.json, turned-on.txt (the dev's switch,
holding his plan), due, period-stop (a stop asked of the period), built.json (each issue a period started, with
the gate files it was given) and period.lock (held by a command that changes the period). Codex and Antigravity
have no fresh lead of their own yet, so a period is run from Claude Code, and the commands that begin one refuse
in another CLI.

A trial passes stand-ins through `Means`: a clock it moves, model runs it fakes and a gh it answers for.

Exit codes: 0 the command did what it was asked; 1 it was refused; 2 usage. --watch and --wait exit 0 when
they end for their reason.
"""

from __future__ import annotations

import contextlib
import fnmatch
import functools
import hashlib
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import commits  # noqa: E402
import dispatch  # noqa: E402
import gatelog  # noqa: E402
import issue  # noqa: E402
import launch  # noqa: E402
import report as reports  # noqa: E402
import review  # noqa: E402
import verify  # noqa: E402
from briefs import SLOT as FAULT  # noqa: E402
from core import RULES, Hit, instruction_files  # noqa: E402

ROOT = TOOLS.parent
BRIEF = "tracer"
KIND = "idleq"
HOME = "local/idleq"
STATE, LOCK, STOP = "state.json", "lock", "stop"
# What a lock says holds the queue: a batch, which a stop can end, or a summary being written, which it cannot.
BATCH, SUMMARY = "batch", "summary"
# The seconds after which a lock nobody has touched is a dead command's, and is taken over.
DEAD = 300
# The folder of what a worker is handed by path, apart from every batch's reports: what stands beside such a
# path is another tree's list or another long issue, and no report.
GIVEN = "given"
# The most seconds one run is given, as a reviewer is: a tracer reads on its vendor's large model.
RUN_TIMEOUT = 1800
# The least seconds worth a launch: a run given less would spend its slot and report nothing.
LEAST = 60
# The most seconds gh is given to answer one read. Past it the issue is not confirmed, and nothing is launched.
GH_TIMEOUT = 30
# What git counts as white space in a commit message, and so as a blank line: these four alone.
BLANK = " \t\n\r"
# One call: the account gh runs as, and what it may do to the repository. gh fills in the two names.
WHO = [
    "api",
    "graphql",
    "-F",
    "owner={owner}",
    "-F",
    "name={repo}",
    "-f",
    "query=query($owner:String!,$name:String!){viewer{login} repository(owner:$owner,name:$name){viewerPermission}}",
]
# What a row reads. WAITING: not yet tried, or to be tried again. The rest say how its last attempt ended.
WAITING, DONE, FAILED, SKIPPED, STOPPED = "waiting", "done", "failed", "skipped", "stopped"
# An attempt that was active when the batch was last saved.
RUNNING = "running"
# What `ended` reads for a batch that a stop ended.
HALTED = "it was stopped"
HEADERS = ("Minutes", "Runs")
HEADER = re.compile(r"^(\w+)\s*:\s*(.*)$")
ROW = re.compile(r"^#?(\d+)\s+(\S+)\s+(\S+)$")
SECTION = "## Your assignment"
ASSIGNMENT = re.compile(r"^### +(\S+)\s*$", re.MULTILINE)
# A fence: up to three spaces, three or more of one character, then what the line goes on with.
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
FIELD = re.compile(rf"^(?:[-*]\s+)?\**(Assignment|Evidence|Decision|Unread|{FAULT})\**\s*:\**\s*(.*)$")
# A row of evidence: the path, the whole of the line's number, then what the line shows. A range of lines is
# written with no space in it, so a number that opens the claim after ` - ` stays in the claim.
PLACE = re.compile(
    r"^`?(?P<path>[^\s:`][^:`]*?):(?P<line>\d+)(?!\d)(?:[-–]\d+)?`?\s*(?:[—–:-]+\s*)?(?P<claim>\S.*)$"
)
# What a claim must hold to say anything: a letter.
WORD = re.compile(r"[^\W\d_]")
UNFILLED = re.compile(r"<[^<>]*>")


def asked(*args: str) -> str:
    """What a read-only gh call printed, inside GH_TIMEOUT seconds; an issue.GhError if it failed or hung."""
    done = issue.gh(*args, timeout=GH_TIMEOUT)
    if done.returncode != 0:
        raise issue.GhError(f"`gh {' '.join(args[:3])}` failed: {done.stderr.strip()}")
    return done.stdout


@dataclass(frozen=True)
class Means:
    """What a batch or a period works with. A trial puts a stand-in in place of any of them."""

    clock: Callable[[], float] = time.monotonic
    run: Callable[..., dispatch.Run] = dispatch.run
    asked: Callable[..., str] = asked
    tree: Callable[[], str] = verify.working_tree
    # A period outlives the command that reads it, so its time is the wall clock's.
    wall: Callable[[], float] = time.time
    sleep: Callable[[float], None] = time.sleep


def home() -> Path:
    return ROOT / HOME


def load() -> dict | None:
    """The batch that is kept, or None if there is none."""
    path = home() / STATE
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def save(state: dict) -> None:
    """Put the batch in place whole, so that a reader never finds half of one."""
    path = home() / STATE
    scratch = path.with_name(f"{path.name}.new")
    scratch.write_text(json.dumps(state, indent=1) + "\n", encoding="utf-8")
    scratch.replace(path)


def hold(kind: str) -> str:
    """Take the queue for one command, a BATCH or a SUMMARY, and return the word its lock holds.

    Two commands at once would each save over the other. Raises FileExistsError while another holds it. A
    lock that nothing has touched for DEAD seconds was left by a command that died, and is taken over.
    """
    home().mkdir(parents=True, exist_ok=True)
    path = home() / LOCK
    token = os.urandom(8).hex()
    for _ in range(2):
        try:
            with path.open("x", encoding="utf-8") as lock:
                lock.write(f"{kind} {token}")
            return token
        except FileExistsError:
            try:
                age = time.time() - path.stat().st_mtime
            except FileNotFoundError:
                continue  # let go of meanwhile
            if age <= DEAD:
                raise
            path.unlink(missing_ok=True)
    raise FileExistsError(str(path))


def holder() -> tuple[str, str] | None:
    """What holds the queue now, its kind and its word. None when nothing does, or when its lock is a dead one."""
    path = home() / LOCK
    try:
        kind, _, token = path.read_text(encoding="utf-8").partition(" ")
        if time.time() - path.stat().st_mtime > DEAD:
            return None
    except OSError:
        return None
    return (kind, token) if token else None


def beat() -> None:
    """Touch the lock, so that it reads as held by a command that is alive."""
    try:
        os.utime(home() / LOCK)
    except OSError:
        pass


def release(token: str) -> None:
    """Let go of the queue, and of the stop mark left for this command. A lock another has taken over stays."""
    (home() / f"{STOP}-{token}").unlink(missing_ok=True)
    held = holder()
    if held is not None and held[1] == token:
        (home() / LOCK).unlink(missing_ok=True)


def stopped(token: str) -> bool:
    """Whether a stop was asked of the batch whose lock holds `token`. A mark left for another batch is not one.

    The batch asks before each launch, and dispatch.py every second of a run.
    """
    return (home() / f"{STOP}-{token}").exists()


# --- the plan


def assignments(body: str) -> list[str]:
    """The assignments the brief has: each `### ` heading under its "Your assignment"."""
    if SECTION not in body:
        return []
    return ASSIGNMENT.findall(body.split(SECTION, 1)[1].split("\n## ", 1)[0])


def model_for(tier: str, vendor: str) -> tuple[str, str] | None:
    """The row of harness/models.toml that `tier` means for `vendor`, and the model it names; None if none."""
    table = dispatch.models()
    name = table.get("tier", {}).get(tier, {}).get(vendor)
    return (name, table[vendor][name]) if name and name in table.get(vendor, {}) else None


def read_plan(text: str, tier: str, body: str) -> tuple[dict, list[str]]:
    """The plan a text gives, and every fault in it. A plan with a fault starts nothing."""
    plan: dict = {"rows": []}
    faults: list[str] = []
    known = assignments(body)
    if not known:
        faults.append(f"the {BRIEF} brief has no assignment under `{SECTION}`")
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        header = HEADER.match(line)
        if header and not ROW.match(line):
            name, value = header[1], header[2].strip()
            if name not in HEADERS:
                faults.append(f"line {number}: `{name}:` is not one of {' and '.join(HEADERS)}")
            elif name.lower() in plan:
                faults.append(f"line {number}: `{name}:` is given twice")
            elif not value.isdecimal() or int(value) < 1:
                faults.append(f"line {number}: `{name}:` takes a whole number above zero")
            else:
                plan[name.lower()] = int(value)
            continue
        row = ROW.match(line)
        if row is None:
            faults.append(f"line {number}: not a row, which is an issue's number, an assignment and a vendor")
            continue
        entry = {"issue": int(row[1]), "assignment": row[2], "vendor": row[3]}
        if entry["assignment"] not in known:
            faults.append(f"line {number}: `{entry['assignment']}` is no assignment; the brief has {', '.join(known)}")
        if entry["vendor"] not in dispatch.CLI:
            faults.append(f"line {number}: `{entry['vendor']}` is no vendor; they are {', '.join(dispatch.CLI)}")
        elif model_for(tier, entry["vendor"]) is None:
            faults.append(f"line {number}: harness/models.toml gives {entry['vendor']} no model for the {tier} tier")
        if entry in plan["rows"]:
            faults.append(f"line {number}: the same row is given twice")
        plan["rows"].append(entry)
    faults += [f"no `{name}:` line" for name in HEADERS if name.lower() not in plan]
    if "minutes" in plan and plan["minutes"] * 60 < 2 * LEAST:
        faults.append(f"`Minutes:` is under {2 * LEAST // 60}: with less than {LEAST} s left nothing is launched")
    if not plan["rows"]:
        faults.append("no row: a batch is at least one issue")
    return plan, faults


# --- the issue, before a launch


def asked_about(number: int, asked: Callable[..., str]) -> tuple[dict | None, str, bool]:
    """The issue as GitHub holds it now, why nothing is launched for it, and whether that answer is sure.

    No reason means it is ready work. It is held to the ready view, which is the dev's ready work; the
    issue's own record gives the reason. The answer is not sure when GitHub did not answer, answered in a
    shape that cannot be read, or was asked by an account that is not the dev's: nothing is launched then,
    and nothing is concluded either. The record is None only when the issue itself could not be read; when it
    was, its text is what a kept result is held to, whatever else failed.
    """
    unsure = "it could not be confirmed as ready work"
    faults = (issue.GhError, ValueError, KeyError, TypeError, AttributeError)
    try:
        held = json.loads(asked("issue", "view", str(number), "--json", "state,author,labels,title,body,url"))
        state = held["state"].upper()
        author = (held["author"] or {}).get("login", "")
        labels = [label["name"] for label in held["labels"]]
        pull = "/pull/" in held["url"]
        body = held["body"].replace("\r\n", "\n").strip()
        text = f"#{number}: {held['title']}\n\n{body}"
    except faults as error:
        return None, f"{unsure} ({type(error).__name__}: {str(error)[:200]})", False
    found = {"title": held["title"], "text": text, "digest": hashlib.sha256(text.encode()).hexdigest()[:16]}
    try:
        who = json.loads(asked(*WHO))["data"]
        listed = asked(*issue.READY, "--json", "number", "--limit", str(issue.MOST_READY))
        ready = {row["number"] for row in json.loads(listed)}
        dev, writes = who["viewer"]["login"], who["repository"]["viewerPermission"] in issue.WRITERS
    except faults as error:
        return found, f"{unsure} ({type(error).__name__}: {str(error)[:200]})", False
    if not writes:
        return found, "gh runs as an account that cannot write to this repository, so it is not the dev's", False
    if pull:
        return found, "it is a pull request, not an issue", True
    if state != "OPEN":
        return found, "it is closed", True
    if not dev or author.lower() != dev.lower():
        return found, "it was not filed by the dev's account", True
    if "needs-dev" in labels:
        return found, "it waits on the dev: it is labelled `needs-dev`", True
    # An answer as long as was asked for may have been cut, and is not relied on.
    if number not in ready and len(ready) >= issue.MOST_READY:
        return found, f"{unsure}: the ready view was cut at {issue.MOST_READY:,} issues", False
    if number not in ready:
        return found, "it is not in the ready view: something blocks it", True
    return found, "", True


# --- what a worker is given


def file_list(tree: str) -> tuple[str, list[str]]:
    """The file list for a tree, and its paths: every file of the tree, with the tree first and the count last."""
    paths = review.paths_of(tree)
    return "\n".join([f"every path of tree {tree}", *paths, f"{len(paths):,} paths"]) + "\n", paths


def prompt_for(body: str, row: dict, tree: str, listing: str, count: int, found: dict) -> str:
    """The brief, then this one issue and the tree. Nothing of another row goes in.

    An issue too long for the prompt is cut, and written whole beside the file list for the worker to read.
    """
    folders = ", ".join(f"`{path}`" for path in instruction_files())
    text = (
        f"{body}\n\n## The work\n\n"
        f"Assignment: {row['assignment']}\n"
        f"Your reads: {dispatch.READS[row['vendor']]}\n"
        f"The tree: {tree}, the working tree of this checkout as it stood when you were started\n"
        f"The file list: `{listing}`, {count:,} paths\n"
        f"Repository instructions: {folders}\n"
    )
    head = "\nThe issue, written by the dev's account:\n\n"
    room = max(dispatch.MAX_PROMPT - len(text) - len(head) - 400, 0)
    given = found["text"]
    cut = ""
    if len(given) > room:
        whole = home() / GIVEN / f"issue-{row['issue']}-{found['digest']}.txt"
        whole.parent.mkdir(parents=True, exist_ok=True)
        whole.write_text(given + "\n", encoding="utf-8")
        cut = f"\n(the issue is cut here. The whole of it is in `{whole.relative_to(ROOT).as_posix()}`: read that file)"
    return text + head + given[:room] + cut + "\n"


# --- what a worker returns


def last_block(lines: list[str]) -> list[str] | str:
    """The lines inside the fenced block an answer ends on, or why it does not end on one.

    Read as Markdown reads it: a block is closed by a fence of the character that opened it, at least as long
    and alone on its line, and any other fence inside it is the block's own text.
    """
    opened: tuple[str, int] | None = None
    start = end = -1
    for index, line in enumerate(lines):
        fence = FENCE.match(line)
        if fence is None:
            continue
        mark, rest = fence[1], fence[2].strip()
        if opened is None:
            if mark[0] == "`" and "`" in rest:
                continue  # code inside a line of prose, and no fence
            opened, start = (mark[0], len(mark)), index
        elif mark[0] == opened[0] and len(mark) >= opened[1] and not rest:
            opened, end = None, index
    if opened is not None:
        return "its last fenced block is left open"
    if end < 0:
        return "it has no fenced report block"
    if end != len(lines) - 1:
        return "it goes on after its report block, and the brief ends on the block"
    return lines[start + 1 : end]


def parsed(answer: str, assignment: str) -> tuple[list[dict], list[str], str, str] | str:
    """The evidence, the decisions, the unread line and the fault of a report, or why it does not count.

    The fault is what review.fault_in() reads in the block: a report never fails on that slot.
    """
    block = last_block(answer.strip().splitlines())
    if isinstance(block, str):
        return block
    held: dict[str, list[str]] = {"assignment": [], "evidence": [], "decision": [], "unread": []}
    # review.fault_in() reads the `Fault:` lines; here they only end the slot above them.
    apart: list[str] = []
    last: list[str] | None = None
    for line in (line.strip() for line in block):
        field = FIELD.match(line)
        if field is not None:
            last = held.get(field[1].lower(), apart)
            last.append(field[2].strip())
        elif not line:
            last = None
        elif last is not None:
            last[-1] = f"{last[-1]} {line}".strip()
    for name, values in held.items():
        if not values:
            return f"it has no `{name.capitalize()}:` line"
        if any(not value or UNFILLED.fullmatch(value) for value in values):
            return f"a `{name.capitalize()}:` line is empty or the brief's own text: it gives a value, or `none`"
    if len(held["assignment"]) != 1 or held["assignment"][0].strip("`'\" .").lower() != assignment:
        return f"its `Assignment:` line does not give `{assignment}`, the one it was given"
    if len(held["unread"]) != 1:
        return "it has two `Unread:` lines, and the block has one"
    evidence = []
    for value in held["evidence"]:
        if value.lower().rstrip(".") == "none":
            if len(held["evidence"]) > 1:
                return "its `Evidence: none` stands beside other evidence"
            continue
        place = PLACE.match(value)
        if place is None or not WORD.search(place["claim"]):
            return f"`Evidence: {value[:80]}` is not `path:line`, then what the line shows"
        path = place["path"].strip().replace("\\", "/").removeprefix("./")
        evidence.append({"path": path, "line": int(place["line"]), "claim": place["claim"].strip()})
    decisions = [value for value in held["decision"] if value.lower().rstrip(".") != "none"]
    if len(decisions) not in (0, len(held["decision"])):
        return "its `Decision: none` stands beside other decisions"
    return evidence, decisions, held["unread"][0], review.fault_in(block, FIELD)


def located(evidence: list[dict], tree: str, paths: list[str]) -> list[dict]:
    """Each row of evidence with `missing`: empty when the tree has that line, else why it does not."""
    known = set(paths)
    sizes: dict[str, int] = {}
    for entry in evidence:
        path = entry["path"]
        if path not in known:
            entry["missing"] = "no such path in the tree"
            continue
        if path not in sizes:
            content = review.raw("cat-file", "blob", f"{tree}:{path}")
            sizes[path] = content.count(b"\n") + (1 if content and not content.endswith(b"\n") else 0)
        entry["missing"] = "" if 1 <= entry["line"] <= sizes[path] else f"the file has {sizes[path]:,} lines"
    return evidence


# --- the batch


def label(row: dict) -> str:
    return f"#{row['issue']} {row['assignment']} {row['vendor']}"


def result_of(row: dict) -> dict | None:
    """The attempt whose report stands for a row that is done."""
    return row["attempts"][-1] if row["status"] == DONE and row["attempts"] else None


def refresh(state: dict, means: Means, halted: Callable[[], bool] | None = None) -> None:
    """Hold each accepted result to its inputs, and mark stale the one that no longer stands: its row waits.

    A result goes stale when its tree changed, when its issue's text changed, or when GitHub confirms that
    its issue is no longer ready work. An answer that is not sure leaves the result standing, with a note,
    and ends the asking: GitHub is not answering, and each further issue would wait as long. So does a stop,
    when `halted` is given.
    """
    tree = means.tree()
    asking = True
    for row in state["rows"]:
        result = result_of(row)
        if result is None:
            continue
        why = ""
        if result["tree"] != tree:
            why = f"the tree it read, {result['tree'][:8]}, is now {tree[:8]}"
        elif asking and not (halted is not None and halted()):
            found, said, sure = asked_about(row["issue"], means.asked)
            asking = sure
            if found is not None and found["digest"] != result["issue"]:
                why = "its issue's text changed since it was read"
            elif said and sure:
                why = f"its issue is no longer ready work: {said}"
            else:
                row["why"] = f"kept as it was read; asked again, {said}" if said else ""
        else:
            row["why"] = "kept as it was read; its issue was not asked about again"
        if why:
            result["stale"] = why
            row["status"], row["why"] = WAITING, f"stale: {why}"


def work(state: dict, token: str, means: Means | None = None) -> None:
    """Take the batch as far as its limits, its issues and a stop allow, a row at a time, and save as it goes.

    `token` is the word of the lock this batch holds. However it ends, an interrupt from the keyboard among
    the ways, the time it took is kept.
    """
    means = means or Means()
    began, base = means.clock(), state["spent"]["seconds"]
    limit = state["minutes"] * 60
    tier, body = review.brief(BRIEF)
    folder = home() / state["id"]
    folder.mkdir(parents=True, exist_ok=True)
    asked_to_stop = functools.partial(stopped, token)

    def halted() -> bool:
        beat()
        return asked_to_stop()

    def spent() -> float:
        return base + means.clock() - began

    def keep() -> None:
        beat()
        state["spent"]["seconds"] = round(spent(), 1)
        save(state)

    def barred() -> str:
        """Why nothing more is launched, or nothing."""
        if halted():
            return HALTED
        if state["spent"]["runs"] >= state["runs"]:
            return "the run limit was reached"
        return "the time limit was reached" if limit - spent() < LEAST else ""

    state["ended"] = ""
    try:
        refresh(state, means, halted)
        keep()
        for row in state["rows"]:
            if row["status"] == DONE:
                continue
            state["ended"] = barred()
            if state["ended"]:
                break
            found, why, _ = asked_about(row["issue"], means.asked)
            picked = model_for(tier, row["vendor"])
            if found is not None and not why and picked is None:
                why = f"harness/models.toml gives {row['vendor']} no model for the {tier} tier"
            if found is None or picked is None or why:
                row["status"], row["why"] = SKIPPED, why
                print(f"   {label(row)}: skipped, {why}", flush=True)
                keep()
                continue
            name, model = picked
            tree = means.tree()
            text, paths = file_list(tree)
            listing = home() / GIVEN / f"{tree}.txt"
            listing.parent.mkdir(exist_ok=True)
            listing.write_text(text, encoding="utf-8")
            prompt = prompt_for(body, row, tree, listing.relative_to(ROOT).as_posix(), len(paths), found)
            # Asked again, and last: reading the issue and hashing the tree took time. A stop that came
            # meanwhile spends no slot, and a run gets what time is left now.
            state["ended"] = barred()
            if state["ended"]:
                break
            number = state["spent"]["runs"] + 1
            granted = int(min(RUN_TIMEOUT, limit - spent()))
            attempt = {"n": number, "at": review.now(), "model": model, "tree": tree, "issue": found["digest"]}
            attempt |= {"title": found["title"], "granted": granted, "status": RUNNING, "seconds": 0.0, "why": ""}
            row["attempts"].append(attempt)
            row["status"], row["why"] = WAITING, ""
            # The slot is spent before the launch, and kept: a batch cut short here has still spent it.
            state["spent"]["runs"] = number
            keep()
            # Asked once more, with the slot kept: keeping it took a moment. A stop that came in it, or the
            # last of the time going in it, launches nothing, and the slot comes back.
            timeout = int(min(granted, limit - spent()))
            late = HALTED if halted() else "the time limit was reached" if timeout < LEAST else ""
            if late:
                row["attempts"].pop()
                state["spent"]["runs"] = number - 1
                state["ended"] = late
                break
            print(f"   {label(row)}: run {number} of {state['runs']}, {model}, {timeout} s at most", flush=True)
            tags = {"batch": state["id"], "issue": str(row["issue"]), "assignment": row["assignment"], "brief": BRIEF}
            try:
                done = means.run(row["vendor"], name, prompt, kind=KIND, tags=tags, timeout=timeout, stop=halted)
                judge(row, attempt, done, folder, tree, paths, means)
            except KeyboardInterrupt:
                # While it ran or while its report was read: either way the attempt is over, and says so.
                attempt["status"] = row["status"] = STOPPED
                attempt["why"] = row["why"] = "stopped from the keyboard"
                raise
            except Exception as error:  # noqa: BLE001 - a run that raised is a failed attempt, and the batch goes on
                attempt["status"] = row["status"] = FAILED
                attempt["why"] = row["why"] = f"it raised {type(error).__name__}: {str(error)[:200]}"
            print(f"      {row['status']}{': ' + row['why'] if row['why'] else ''}", flush=True)
            keep()
            if row["status"] == STOPPED:
                state["ended"] = HALTED
                break
        # An issue may have changed while the batch ran: the summary lists no result past its inputs.
        refresh(state, means)
    except KeyboardInterrupt:
        state["ended"] = HALTED
    finally:
        keep()


def judge(
    row: dict, attempt: dict, done: dispatch.Run, folder: Path, tree: str, paths: list[str], means: Means
) -> None:
    """Record how a run ended, keep its report as the worker wrote it, and say whether the row is done."""
    attempt["seconds"], attempt["model"] = done.seconds, done.model or attempt["model"]
    if done.output:
        kept = folder / f"{row['issue']}-{row['assignment']}-{attempt['n']}.md"
        kept.write_text(done.output + "\n", encoding="utf-8")
        attempt["report"] = kept.relative_to(ROOT).as_posix()
    if done.status == "stopped":
        status, why = STOPPED, "its run was ended by a stop"
    elif done.status != "ok":
        status, why = FAILED, f"its run was {done.status}: {done.error[:300]}"
    else:
        report = parsed(done.output, row["assignment"])
        # What a worker says of its environment is true of the run, whether or not its report counts: one
        # that does not parse is read for its `Fault:` lines all the same.
        refused = isinstance(report, str)
        attempt["fault"] = review.fault_in(done.output.splitlines(), FIELD) if refused else report[3]
        if isinstance(report, str):
            status, why = FAILED, f"its report does not count: {report}"
        elif means.tree() != tree:
            # A worker opens the files as they stand, so a tree that moved was read by nobody.
            status, why = FAILED, "the tree changed while it read, so its lines are of no one tree"
        else:
            status, why = DONE, ""
            attempt["evidence"] = located(report[0], tree, paths)
            attempt["decisions"], attempt["unread"] = report[1], report[2]
    attempt["status"], attempt["why"] = status, why
    row["status"], row["why"] = status, why


# --- the summary


def clock_time(seconds: float) -> str:
    return f"{int(seconds) // 60} min {int(seconds) % 60} s"


def summary(state: dict, tree: str, running: bool = False) -> str:
    """The batch for the lead to read on the dev's return: what is usable, what is not, and what it spent.

    `running` says a batch holds the lock now, so what is read here is what it last saved.
    """
    spent = state["spent"]
    active = any(attempt["status"] == RUNNING for row in state["rows"] for attempt in row["attempts"])
    ended = state.get("ended") or "every row was tried"
    if running:
        ended = "it has not: the batch is running, and this is what it last saved"
    elif active:
        ended = "it was cut short while a run was active; --resume goes on with it"
    lines = [
        f"# Idle queue: batch {state['id']}",
        "",
        f"Started {state['started']}, from the plan `{state['plan']}`. The tree is now {tree}.",
        f"Spent: {clock_time(spent['seconds'])} of {state['minutes']} min, and {spent['runs']} of {state['runs']} "
        "model runs.",
        f"Ended: {ended}.",
    ]
    usable, decisions, met, apart, stale = [], [], [], [], []
    for row in state["rows"]:
        result = result_of(row)
        for attempt in row["attempts"]:
            if "stale" in attempt:
                kept = f"Its report: `{attempt['report']}`"
                stale.append(f"- {label(row)}, run {attempt['n']}: {attempt['stale']}. {kept}")
            # An attempt made before the slot was read has no fault on record.
            if review.met(attempt.get("fault")):
                met.append(f"- {label(row)}, run {attempt['n']}: {attempt['fault']}")
        if result is None:
            tried = f", after {len(row['attempts'])} run(s)" if row["attempts"] else ""
            why = row["why"] or "never launched"
            if row["attempts"] and row["attempts"][-1]["status"] == RUNNING:
                why = "a run is active" if running else "the batch was cut short while its run was active"
            apart.append(f"- {label(row)}: {row['status']}{tried}. {why}")
            continue
        if result["tree"] != tree:
            moved = f"the tree it read, {result['tree'][:8]}, is now {tree[:8]}"
            stale.append(f"- {label(row)}, run {result['n']}: {moved}. Its report: `{result['report']}`")
            continue
        head = f"### {label(row)}: {result['title']}"
        ran = f"Run {result['n']}, {result['model']}, {result['seconds']} s. `{result['report']}`"
        usable += ["", head, "", ran, ""]
        found = [entry for entry in result["evidence"] if not entry["missing"]]
        usable += [f"- `{entry['path']}:{entry['line']}` — {entry['claim']}" for entry in found] or ["- no evidence"]
        for entry in result["evidence"]:
            if entry["missing"]:
                usable.append(f"- not found, {entry['missing']}: `{entry['path']}:{entry['line']}` — {entry['claim']}")
        usable.append(f"- unread: {result['unread']}")
        usable.append(f"- fault: {result.get('fault', review.NOT_GIVEN)}")
        if row["why"]:
            usable.append(f"- {row['why']}")
        decisions += [f"- {label(row)}: {question}" for question in result["decisions"]]
    lines += ["", "## Usable evidence", *(usable or ["", "none"])]
    lines += ["", "## Decisions for the dev", "", *(decisions or ["none"])]
    lines += ["", "## Faults the workers met", "", *(met or ["none"])]
    lines += ["", "## Skipped, failed or not launched", "", *(apart or ["none"])]
    lines += ["", "## Stale", "", *(stale or ["none"])]
    return "\n".join(lines) + "\n"


def report(state: dict, means: Means | None = None, running: bool = False) -> None:
    """Print the summary, and write it beside the batch's reports unless a batch that is running will."""
    text = summary(state, (means or Means()).tree(), running)
    path = home() / state["id"] / "summary.md"
    where = "not written while the batch runs"
    if not running:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        where = path.relative_to(ROOT).as_posix()
    print(f"\n{text}\nthe summary: {where}")


# --- the commands


def plan_of(path: str) -> tuple[dict, list[str], str]:
    """The plan in a file, its faults, and the brief's tier."""
    tier, body = review.brief(BRIEF)
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        return {"rows": []}, [f"the plan could not be read ({error})"], tier
    plan, faults = read_plan(text, tier, body)
    return plan, faults, tier


def refused(faults: list[str], what: str = "nothing was started") -> int:
    for fault in faults:
        print(f"!! {fault}")
    print(f"refused: {what}")
    return 1


def preview(path: str, means: Means | None = None) -> int:
    """Print what the batch would run. No model run is spent: GitHub is read, and nothing else is asked."""
    means = means or Means()
    plan, faults, tier = plan_of(path)
    if faults:
        return refused(faults)
    print(f"idle queue: a preview of `{path}`. Nothing runs, and no model run is spent.")
    print(f"   elapsed-time limit   {plan['minutes']} min, counted while the batch runs")
    print(f"   model-run limit      {plan['runs']} runs, every attempt counted, for {len(plan['rows'])} row(s)")
    print(f"   one run              {RUN_TIMEOUT} s at most, and never more than the time left")
    print(f"   the tree             {means.tree()}, the working tree; a run reads it as it stands at its start")
    for row in plan["rows"]:
        _, model = model_for(tier, row["vendor"]) or ("", "")
        found, why, _ = asked_about(row["issue"], means.asked)
        said = f"would be skipped now: {why}" if found is None or why else f"ready: {found['title']}"
        missing = "" if shutil.which(dispatch.CLI[row["vendor"]]) else f"; {dispatch.CLI[row['vendor']]} is not on PATH"
        print(f"   #{row['issue']:<5} {row['assignment']:<9} {row['vendor']:<8} {model} ({tier})  {said}{missing}")
    print("Each issue is asked about again before its launch, and each run is a new session.")
    print(f"To start it: python tools/idleq.py {path} --start")
    return 0


def run_batch(begin: Callable[[], dict | None], means: Means | None) -> int:
    """Take the lock, take the batch from `begin`, work it and write its summary.

    The batch is read or made under the lock, so that two commands never start from one saved count.
    """
    if os.environ.get(dispatch.INSIDE):
        return refused(["a dispatched worker starts no batch"])
    try:
        token = hold(BATCH)
    except FileExistsError:
        return refused(["a batch is running here, or a summary is being written"])
    try:
        # A mark left for an earlier batch names a lock that is gone.
        for mark in home().glob(f"{STOP}-*"):
            if mark.name != f"{STOP}-{token}":
                mark.unlink(missing_ok=True)
        state = begin()
        if state is None:
            return refused(["no batch is kept here: a plan and --start begin one"])
        work(state, token, means)
        report(state, means)
    finally:
        release(token)
    return 0


def start(path: str, means: Means | None = None) -> int:
    plan, faults, _ = plan_of(path)
    if faults:
        return refused(faults)

    def begin() -> dict:
        earlier = load()
        if earlier and any(row["status"] != DONE for row in earlier["rows"]):
            print(f"   the batch {earlier['id']} had rows left; its files stay under {HOME}/{earlier['id']}/")
        rows = [{**row, "status": WAITING, "why": "", "attempts": []} for row in plan["rows"]]
        # A second and a few random letters, drawn again while a batch of that name has files: two batches
        # begun in one second still keep their files apart.
        name = f"{time.strftime('%Y%m%d-%H%M%S')}-{os.urandom(2).hex()}"
        while (home() / name).exists():
            name = f"{time.strftime('%Y%m%d-%H%M%S')}-{os.urandom(2).hex()}"
        state = {"id": name, "plan": path}
        state |= {"started": review.now(), "minutes": plan["minutes"], "runs": plan["runs"]}
        state |= {"spent": {"seconds": 0.0, "runs": 0}, "ended": "", "rows": rows}
        limits = f"{plan['minutes']} min and {plan['runs']} runs at most"
        print(f"idle queue: batch {state['id']}, {len(rows)} row(s), {limits}")
        return state

    return run_batch(begin, means)


def resume(means: Means | None = None) -> int:
    def begin() -> dict | None:
        state = load()
        if state is None:
            return None
        for row in state["rows"]:
            for attempt in row["attempts"]:
                if attempt["status"] == RUNNING:
                    # Nothing says how long it ran, so it is charged all it was given: the count never runs low.
                    state["spent"]["seconds"] += attempt["granted"]
                    attempt["status"] = row["status"] = FAILED
                    attempt["why"] = row["why"] = "the batch was cut short while it ran"
        so_far = f"{clock_time(state['spent']['seconds'])} and {state['spent']['runs']} runs"
        print(f"idle queue: batch {state['id']} again; spent so far {so_far}")
        return state

    return run_batch(begin, means)


def stop(means: Means | None = None) -> int:
    """End the batch that runs here and the idle period that runs, whichever there are."""
    means = means or Means()
    held = holder()
    period = load_period()
    if (held is None or held[0] != BATCH) and not running(period):
        return refused(["no batch is running here, and no idle period runs"])
    if held is not None and held[0] == BATCH:
        (home() / f"{STOP}-{held[1]}").write_text(review.now() + "\n", encoding="utf-8")
        print("idle queue: a stop is asked for. The active run is ended within a second or two, and no more start.")
    if running(period) and halted(period):
        print("idle period: a stop was asked already")
    elif running(period):
        period_home().mkdir(parents=True, exist_ok=True)
        (period_home() / HALT).write_text(f"{means.wall()}\n", encoding="utf-8")
        print(
            "idle period: a stop is asked for. `--watch` ends within a few seconds, and the main agent then stops "
            "the active lead and records it with `--done NN stopped`. Nothing more is started or landed."
        )
    return 0


def again(means: Means | None = None) -> int:
    """`--summary`: hold each result to its inputs as they stand, and write the summary.

    While a batch runs it prints what that batch last saved, and changes nothing.
    """
    means = means or Means()
    try:
        token = hold(SUMMARY)
    except FileExistsError:
        held = holder()
        state = load()
        if held is None or held[0] != BATCH:
            return refused(["a summary is being written here: ask again"])
        if state is None:
            return refused(["no batch is kept here"])
        report(state, means, running=True)
        return 0
    try:
        state = load()
        if state is None:
            return refused(["no batch is kept here"])
        refresh(state, means)
        save(state)
        report(state, means)
    finally:
        release(token)
    return 0


# --- the idle period

# The period's files, in the main worktree's local/idleq/: one period for the repository, whichever worktree runs
# this. PERIOD the period; SWITCH the dev's switch, which holds his plan for an unasked start; DUE an unasked start
# that --wait found due; HALT a stop asked of the period; BUILT each issue a period started, with the gate files it
# was given, kept across periods; GUARD the lock of a command that changes the period.
PERIOD, SWITCH, DUE, HALT, BUILT, GUARD = (
    "period.json",
    "turned-on.txt",
    "due",
    "period-stop",
    "built.json",
    "period.lock",
)
# The quiet, in seconds with no record of the session, after which an unasked start is due: before the prompt
# cache's hour is out.
IDLE_AFTER = 50 * 60
# How long a due start stands for --period --unasked to follow it.
GRACE = 300
# The seconds after which the period's lock is a dead command's: more than any one command holds it.
GUARD_DEAD = 3600
# A native subagent's start with no end, older than this, is no longer counted as active work.
LOST = 4 * 3600
# How often --watch looks at the stop and the clock, how often --wait looks at the session, and how often --watch
# counts the runs, which reads the whole run log.
WATCH_POLL, WAIT_POLL, RUNS_POLL = 2, 30, 15
# The least time and runs left worth starting a build: the lead, two reviewers, the doc-keeper, the pr-writer.
BUILD_LEAST, BUILD_RUNS = 15 * 60, 5
# The least runs left worth starting an engine build: those of any build, and the builder, the house reviewer and the
# design reviewer, which an engine design that settles an architecture, `unsafe` or a barrier always gets.
ENGINE_RUNS = BUILD_RUNS + 3
# The open issue, labelled `needs-dev`, that holds each Done-when box only the dev can check in person: a period's lead
# moves such a box there and builds on (the dev's ruling of 2026-12-16).
CHECKS = 228
# The most open boxes under "Done when" that a small issue has.
MOST_BOXES = 5
PERIOD_HEADERS = ("Minutes", "Runs", "Names", "Engine")
# What an `Engine:` line may say: whether the period takes issues labelled `engine`.
ENGINE = {"yes": True, "no": False}
MAIN = commits.MAIN
OUTCOMES = ("built", "question", "failed", "stopped")
ACTIVE = "active"
# The files whose change waits on the dev's word, besides every file under tools/: the lint and pin files and the
# instruction files, by name, in any folder. npm's manifest, lock and settings are the editor UI's, as the cargo
# ones are a crate's: its packages, their versions and the seven days a release waits (#170).
GUARDED = {
    "Cargo.toml", "Cargo.lock", "clippy.toml", "deny.toml", "ruff.toml", "rustfmt.toml", "rust-toolchain.toml",
    "sgconfig.yml", "AGENTS.md", "CLAUDE.md", "package.json", "package-lock.json", ".npmrc",
}  # fmt: skip
# Such a file named in an issue's text.
GATE = re.compile(
    r"(?<![\w./-])((?:[\w.-]+/)*(?:AGENTS|CLAUDE)\.md|(?:[\w.-]+/)*(?:Cargo|clippy|deny|ruff|rustfmt|rust-toolchain)"
    r"\.toml|(?:[\w.-]+/)*Cargo\.lock|(?:[\w.-]+/)*\.cargo/[\w./-]*|tools/[\w./-]*|sgconfig\.yml"
    r"|(?:[\w.-]+/)*(?:package(?:-lock)?\.json|\.npmrc)(?![\w-]|\.\w))"
)
# The "Done when" slot of an issue's body, and its "Out of scope" slot.
DONE_WHEN = re.compile(r"^## +Done when\s*$(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
OUT_OF_SCOPE = re.compile(r"^## +Out of scope\s*$.*?(?=^## |\Z)", re.MULTILINE | re.DOTALL)
# A command an issue runs, in backticks: running a tool is no change to it, as in the template's last box, which
# every issue has.
RUN = re.compile(r"`python3? [^`\n]*`")
# A box of an issue's own, which states what is true once the change is made; any item of a list or row of a
# table; and the colon, emphasis aside, that ends a line leading in to one.
OWN_BOX = re.compile(r"^\s*[-*] \[[ xX]\] ")
LIST_ITEM = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)]) |\|)")
LEAD_IN = re.compile(r":[\s*_]*$")
# The words by which a sentence of an issue says the issue changes a file, "gate files" among them: an issue lists
# the gate files it changes (2026-12-09).
CHANGES = re.compile(
    r"\b(?:gate files?|new|chang(?:e|es|ed|ing)|edit(?:s|ed|ing)?|add(?:s|ed|ing)?|remov(?:e|es|ed|ing)"
    r"|delet(?:e|es|ed|ing)|renam(?:e|es|ed|ing)|rewrit(?:e|es|ten|ing)|replac(?:e|es|ed|ing)|updat(?:e|es|ed|ing)"
    r"|creat(?:e|es|ed|ing)|modif(?:y|ies|ied|ying))\b",
    re.IGNORECASE,
)
# A line break that wraps a sentence or a box: one not before a blank line, a list item, a heading or a table row.
WRAP = re.compile(r"\n(?![ \t]*(?:[-*+] |\d+[.)] |#|\||\n|$))")
# Where one sentence ends and the next begins, in a line whose wrapped breaks are joined: not after a common
# abbreviation, so that one never parts a change word from its path.
SENTENCE = re.compile(r"(?<=[.!?])(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bvs\.)(?<!\bcf\.)(?<!\betc\.)\s+", re.IGNORECASE)
# What the lead holds a candidate to before --next, since no script can.
JUDGED = """\
Each issue above that reads `passes` passed the script's test. Read it whole, with `gh issue view NN --comments`,
and start it only if it also passes each of these, which no script holds:
   - its scope is clear: one change, whose files the issue names or plainly implies
   - each box is shown by a file, a command or a run, never by the dev's own judgement; a box only he can check in
     person does not bar it, since its lead moves that box to #{checks}
   - it leaves no choice to the dev, in its body or in a comment of his: no question, no point "to rule on"
   - it needs no model run that is the dev's alone to ask for: a council, a read trial, a trial on his word
   - it can be built without a gate file the period was not given
Then: python tools/idleq.py --next NN "why it passes each\"""".format(checks=CHECKS)
# Where the lead's prompt begins and ends in what --next prints.
PROMPT_OPEN, PROMPT_CLOSE = "----- the lead's prompt -----", "----- end of the lead's prompt -----"


def main_root() -> Path:
    """The main worktree: the folder that holds the git common directory."""
    return gatelog.log_dir().parent


def period_home() -> Path:
    return main_root() / HOME


def kept_json(name: str) -> dict | None:
    path = period_home() / name
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def keep_json(name: str, value: dict) -> None:
    """Put a file in place whole. The scratch copy is this process's own, so two writers never share one."""
    path = period_home() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_name(f"{path.name}.{os.getpid()}.new")
    scratch.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")
    scratch.replace(path)


def load_period() -> dict | None:
    return kept_json(PERIOD)


def save_period(period: dict) -> None:
    keep_json(PERIOD, period)


@contextlib.contextmanager
def guarded(seconds: float = 10) -> Iterator[None]:
    """Hold the period for one command that reads it, decides and saves, so that two such commands never interleave.

    A lock nobody has touched for GUARD_DEAD seconds was left by a command that died, and is taken over: longer
    than any one command holds it, worktrees and GitHub read. Raises FileExistsError while another command holds
    it past `seconds`.
    """
    period_home().mkdir(parents=True, exist_ok=True)
    path = period_home() / GUARD
    for _ in range(max(int(seconds / 0.2), 1)):
        try:
            with path.open("x", encoding="utf-8") as lock:
                lock.write(str(os.getpid()))
            break
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime > GUARD_DEAD:
                    path.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            time.sleep(0.2)
    else:
        raise FileExistsError(str(path))
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


def running(period: dict | None) -> bool:
    return bool(period) and not period["ended"] and not period["stopped"]


def halted(period: dict | None) -> bool:
    """Whether a stop was asked of the period, taken in or not yet."""
    return bool(period) and (period["stopped"] or (period_home() / HALT).exists())


def close(period: dict, at: float) -> None:
    """End the span that is open, at `at`."""
    if period["spans"] and period["spans"][-1][1] is None:
        period["spans"][-1][1] = max(at, period["spans"][-1][0])


def fresh(means: Means, keep: bool = False) -> dict | None:
    """The period, with a stop asked of it since it was saved taken in.

    A stop is a mark, so that no save is lost. With `keep`, which a command holding the guard gives, the stop is
    saved into the period and its mark removed; without it the mark stays for --watch to see.
    """
    period = load_period()
    mark = period_home() / HALT
    if period is not None and mark.exists():
        if running(period):
            try:
                at = float(mark.read_text(encoding="utf-8").split()[0])
            except (OSError, ValueError, IndexError):
                at = means.wall()
            period["stopped"] = True
            close(period, at)
            if keep:
                save_period(period)
        if keep:
            mark.unlink(missing_ok=True)
    return period


def elapsed(period: dict, now: float) -> float:
    return sum((end if end is not None else now) - start for start, end in period["spans"])


def stamp_of(at: str) -> float | None:
    try:
        return datetime.strptime(at, "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except (TypeError, ValueError):
        return None


def runs_spent(period: dict, now: float) -> int:
    """The model runs of the period: each run in dispatch.py's log that ran during a span, and each native subagent
    the session log shows starting in one.

    Every session's are counted, so a run another session made in the same hour counts too: the count never runs
    low. A run is counted as it ends, with its seconds, so one still running is not yet counted; one that began in a
    span and ended after it is. A run whose record its caller holds, as a review holds a reader's until the other
    has ended, is counted from its stub until the record is written (dispatch.ended()). The log's time is to the
    second, so a span is widened by one second each way.
    """
    spans = [(start - 1, (end if end is not None else now) + 1) for start, end in period["spans"]]

    def during(begun: float, ended: float) -> bool:
        return any(begun <= high and ended >= low for low, high in spans)

    count = 0
    for entry in dispatch.ended():
        ended = stamp_of(entry.get("at", ""))
        if ended is not None and during(ended - float(entry.get("seconds") or 0), ended):
            count += 1
    for record in gatelog.entries(gatelog.SESSIONS):
        if record.get("kind") == "subagent" and record.get("phase") == "start" and record.get("t"):
            count += during(record["t"], record["t"])
    return count


def barred_period(period: dict | None, now: float, seconds: float, runs: int) -> str:
    """Why nothing more may start in the period, or nothing: it is not running, or too little is left."""
    if period is None:
        return "no idle period is kept: `--period PLAN` begins one"
    if period["ended"]:
        return f"the idle period has ended: {period['ended']}"
    if halted(period):
        return "the idle period was stopped: `--period --resume` takes it up again"
    left = period["minutes"] * 60 - elapsed(period, now)
    if left < seconds:
        return f"the time limit leaves {clock_time(max(left, 0))}, and this needs {clock_time(seconds)}"
    spent = runs_spent(period, now)
    if period["runs"] - spent < runs:
        return f"the run limit leaves {max(period['runs'] - spent, 0)} of {period['runs']} runs, and this needs {runs}"
    return ""


def active_issue(period: dict | None) -> dict | None:
    return next((one for one in (period or {}).get("issues", []) if one["outcome"] == ACTIVE), None)


def read_limits(text: str) -> tuple[dict, list[str]]:
    """A period's plan, `Minutes:`, `Runs:`, `Names:` and `Engine:`, and every fault in it. A plan with a fault starts
    nothing.

    `Names:` lists the gate files the dev's message for the period named, a folder ending in `/`; none if absent.
    `Engine: yes` takes issues labelled `engine`; with `no`, or no such line, the period takes none.
    """
    plan: dict = {"names": [], "engine": False}
    faults: list[str] = []
    named = engined = False
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        header = HEADER.match(line)
        if not line:
            continue
        if header is None or header[1] not in PERIOD_HEADERS:
            faults.append(
                f"line {number}: a period's plan holds `Minutes:`, `Runs:`, `Names:` and `Engine:`; the lead picks "
                "the issues"
            )
            continue
        name, value = header[1], header[2].strip()
        given = {"Names": named, "Engine": engined}.get(name, name.lower() in plan)
        if given:
            faults.append(f"line {number}: `{name}:` is given twice")
        elif name == "Engine":
            engined = True
            if value in ENGINE:
                plan["engine"] = ENGINE[value]
            else:
                faults.append(f"line {number}: `Engine:` takes `yes` or `no`")
        elif name == "Names":
            named = True
            plan["names"] = [path.removeprefix("./") for path in re.split(r"[\s,]+", value) if path]
            if any(mark in value for mark in "[]"):
                faults.append(f"line {number}: a `Names:` pattern takes `*` and `?`, and no `[...]`")
        elif not value.isdecimal() or int(value) < 1:
            faults.append(f"line {number}: `{name}:` takes a whole number above zero")
        else:
            plan[name.lower()] = int(value)
    faults += [f"no `{name}:` line" for name in ("Minutes", "Runs") if name.lower() not in plan]
    if "minutes" in plan and plan["minutes"] * 60 < BUILD_LEAST:
        faults.append(f"`Minutes:` is under {BUILD_LEAST // 60}, the least a build is started with")
    if "runs" in plan and plan["runs"] < BUILD_RUNS:
        faults.append(f"`Runs:` is under {BUILD_RUNS}, the least a build is started with")
    return plan, faults


def plan_text(path: str) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def switched_on() -> str | None:
    """The plan the dev turned this machine on with, or None when he has not."""
    path = period_home() / SWITCH
    return path.read_text(encoding="utf-8") if path.is_file() else None


def covered(path: str, names: list[str]) -> bool:
    """Whether a gate path is one the names give: the file itself, or a folder, named with its `/`, that holds it.

    A name may hold `*` or `?`, read by fnmatch one segment at a time, so that `*` never crosses a `/`:
    `crates/*/Cargo.toml` gives each crate's manifest and nothing else under `crates/`, and `crates/*/` what is under
    each crate's folder, and no file beside those folders, such as `crates/AGENTS.md`.
    """
    parts = path.rstrip("/").split("/")
    for name in names:
        folder = name.endswith("/")
        wanted = name.rstrip("/").split("/")
        # A folder's name gives what is under it, and the folder itself: a path at its depth only when the path
        # names a folder, or the name is no pattern and so names that one folder alone.
        itself = path.endswith("/") or not any(mark in name for mark in "*?[")
        if not folder and len(parts) != len(wanted):
            continue
        if folder and (len(parts) < len(wanted) or (len(parts) == len(wanted) and not itself)):
            continue
        if all(fnmatch.fnmatchcase(part, want) for part, want in zip(parts, wanted, strict=False)):
            return True
    return False


def ungiven(paths: list[str], names: list[str]) -> list[str]:
    """The gate files among a change's paths that the names do not give, as a landing holds a period's build to."""
    return [path for path in paths if gate_file(path) and not covered(path, names)]


def gate_file(path: str) -> bool:
    """Whether a changed path is a gate file: under tools/, under a .cargo folder, or a guarded file by name."""
    parts = path.split("/")
    return parts[0] == "tools" or ".cargo" in parts[:-1] or parts[-1] in GUARDED


def changed_gates(body: str) -> list[str]:
    """The gate paths an issue's body says the issue changes, sorted.

    Naming a gate file is no change to it: an issue may quote the root AGENTS.md or read a crate's manifest. So a
    path counts only where the body says a change: in a sentence that holds a word of CHANGES; anywhere in a box
    of the issue's own, which states what the change leaves true; and anywhere in the list or table under a line
    whose last sentence holds such a word and ends in a colon. In a box or such a list, a command it runs (RUN)
    counts only in a sentence that holds such a word. Nothing counts under "Out of scope", which says what the
    issue leaves alone, nor in fenced code, an example. A sentence that changes one gate file and only reads
    another counts both, as does one that says it changes none, or a box that reads one: the rule errs toward
    refusing. A change it misses is still the lead's to find, by the last test JUDGED prints.
    """
    text = OUT_OF_SCOPE.sub("", "\n".join(reports.unfenced(body.replace("\r\n", "\n"))))
    found: set[str] = set()
    listed = False
    for line in WRAP.sub(" ", text).splitlines():
        if not line.strip():
            continue  # a list may stand a blank line below its lead-in
        sentences = SENTENCE.split(line)
        said = [one for one in sentences if CHANGES.search(one)]
        boxed = OWN_BOX.match(line)
        if boxed or (listed and LIST_ITEM.match(line)):
            said += [RUN.sub("", one) for one in sentences if not CHANGES.search(one)]
        if boxed or not (listed and LIST_ITEM.match(line)):
            listed = bool(LEAD_IN.search(line) and CHANGES.search(sentences[-1]))
        # A sentence's full stop is no part of a path.
        found |= {path.rstrip(".") for sentence in said for path in GATE.findall(sentence)}
    return sorted(found)


def branch_of(number: int) -> str:
    """A local branch named for the issue, or its worktree's folder, or empty when it has neither."""
    named = review.git("branch", "--list", "--format=%(refname:short)", f"{number}-*").split()
    if named:
        return named[0]
    folder = main_root() / "local" / "wt" / str(number)
    return f"local/wt/{number}" if folder.exists() else ""


def unworthy(held: dict, period: dict | None) -> str:
    """Why an issue fails the script's part of the idle-worthy test, or nothing. `held` is gh's JSON of it."""
    number, names = held["number"], (period or {}).get("names", [])
    labels = {label["name"] for label in held.get("labels") or []}
    body = (held.get("body") or "").replace("\r\n", "\n")
    if (held.get("state") or "OPEN").upper() != "OPEN":
        return "it is closed"
    if "needs-dev" in labels:
        return "it waits on the dev: it is labelled `needs-dev`"
    if "engine" in labels and not (period or {}).get("engine"):
        return "an engine build: an idle period builds harness issues alone"
    if "harness" not in labels and "engine" not in labels:
        return "it is not labelled `harness`" + (" or `engine`" if (period or {}).get("engine") else "")
    if (held.get("subIssuesSummary") or {}).get("total"):
        return "a parent issue: its sub-issues are the work"
    # Fenced code is an example, and no heading or box of the issue's own.
    slot = DONE_WHEN.search("\n".join(reports.unfenced(body)))
    boxes = len(issue.BOX.findall(slot[1] if slot else ""))
    if not boxes:
        return 'it has no open box under "Done when" to show it'
    if boxes > MOST_BOXES:
        return f"not small: {boxes} open boxes, where a small issue has {MOST_BOXES} at most"
    named = [path for path in changed_gates(body) if not covered(path, names)]
    if named:
        shown = ", ".join(f"`{path}`" for path in named[:3]) + (f" and {len(named) - 3} more" if len(named) > 3 else "")
        return f"it says it changes {shown}, which the period was not given: a gate file waits on the dev's word"
    tried = [one for one in (period or {}).get("issues", []) if one["issue"] == number]
    if tried:
        return f"tried in this period already: {tried[-1]['outcome']}"
    branch = branch_of(number)
    if branch:
        return f"it has a branch already, `{branch}`: another lead's work, or a change that waits"
    return ""


def in_tree(folder: Path, *args: str, timeout: float = 600) -> subprocess.CompletedProcess[str]:
    """A command run in another worktree, its output kept."""
    try:
        return launch.run(
            list(args), cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(list(args), 1, "", f"{type(error).__name__}: {error}")


# Run in a worktree on that worktree's own tools/verify.py: the checked tree and the tree now.
VERIFIED = (
    "import sys; sys.path.insert(0, 'tools'); import verify; tree = verify.working_tree(); "
    # Worktrees opened before focused checks have only the full record.
    "held = verify.review_trees() if hasattr(verify, 'review_trees') else (verify.recorded() or ())[:1]; "
    "print(tree if tree in held else '-'); print(tree)"
)


def worktrees() -> list[dict]:
    """Every worktree but the main one, with its folder and its branch."""
    found, current = [], {}
    for line in [*review.git("worktree", "list", "--porcelain").splitlines(), ""]:
        if not line.strip():
            if current:
                found.append(current)
            current = {}
            continue
        key, _, value = line.partition(" ")
        current[key] = value
    return [entry for entry in found[1:] if "bare" not in entry]


def origin_main() -> str:
    """The commit origin's `main` is at now, asked of origin as the push checks ask it; empty if it cannot be."""
    done = in_tree(ROOT, "git", "ls-remote", "origin", "refs/heads/main", timeout=GH_TIMEOUT)
    return done.stdout.split()[0] if done.returncode == 0 and done.stdout.strip() else ""


def newest_body(comments: list[dict]) -> str:
    """The text of the newest build report among an issue's comments, or empty."""
    for comment in reversed(comments):
        body = str(comment.get("body", ""))
        if comment.get("viewerDidAuthor") and reports.read(body)[0]:
            return body
    return ""


def named_in(path: str, text: str) -> bool:
    """Whether a text names a path as a whole: `README.md` is not named by `docs/README.md`, nor `a.py` by `a.py.bak`.

    A full stop after the path ends a sentence, and is no part of it.
    """
    return re.search(rf"(?<![\w./-]){re.escape(path)}(?!\.?[\w/-])", text) is not None


def pull_of(branch: str, means: Means) -> tuple[str, str]:
    """What GitHub says of the branch's pull request, MERGED, OPEN or CLOSED or why it is not known, and its head."""
    try:
        held = json.loads(means.asked("pr", "view", branch, "--json", "state,headRefOid"))
        return str(held["state"]), str(held.get("headRefOid") or "")
    except (issue.GhError, ValueError, KeyError, TypeError) as error:
        return f"not known ({type(error).__name__})", ""


def listed_paths(*outputs: str) -> list[str]:
    return sorted({path for output in outputs for path in output.split("\0") if path})


def judged(entry: dict, head: str, means: Means) -> dict | None:
    """A worktree's change and whether it waits only on its push; None when it holds no change of an issue's.

    `head` is the commit origin's `main` is at, asked of origin as the push checks ask it. Each test is the
    worktree's own as far as it can be: its verify record and its review stamp are read by its own tools, as its
    pre-push hook would read them. `paths` is what the change holds against main, which the build report must
    name; `commit` is what the working tree holds against the branch's own head, which a landing commits.
    """
    branch = entry.get("branch", "").removeprefix("refs/heads/")
    number = commits.issue_of(branch)
    if number is None:
        return None
    folder = Path(entry["worktree"])
    git = functools.partial(in_tree, folder, "git")
    loose = git("ls-files", "--others", "--exclude-standard", "-z").stdout
    commit = listed_paths(git("diff", "--name-only", "--no-renames", "-z", "HEAD").stdout, loose)
    gone = git("for-each-ref", "--format=%(upstream:track)", f"refs/heads/{branch}").stdout.strip() == "[gone]"
    if gone and not commit:
        state, merged = pull_of(branch, means)
        if state == "MERGED" and merged == entry.get("HEAD"):
            return None  # pushed, merged at this head, and its branch on GitHub deleted since: it landed
    known = bool(head) and git("cat-file", "-e", f"{head}^{{commit}}").returncode == 0
    base = git("merge-base", head if known else MAIN, "HEAD")
    changed = git("diff", "--name-only", "--no-renames", "-z", base.stdout.strip()) if base.returncode == 0 else base
    paths = listed_paths(changed.stdout, loose)
    pushed = git("rev-parse", "--verify", "-q", f"origin/{branch}").stdout.strip()
    if base.returncode == 0 and (not paths or (not commit and pushed == entry.get("HEAD"))):
        return None  # nothing to land, or pushed already: what follows a push is the push agent's
    found = {"issue": number, "branch": branch, "worktree": folder.as_posix(), "paths": paths, "commit": commit}

    def why() -> str:
        if not head:
            return "origin could not be asked where its `main` is"
        if not known:
            return "origin's `main` has moved since the last fetch: fetch, then merge main in"
        if base.returncode != 0:
            return f"where it left {MAIN} is not known here"
        if git("merge-base", "--is-ancestor", head, "HEAD").returncode != 0:
            return "it does not hold origin's `main`: main is merged in, then focused checks and the review run again"
        trees = in_tree(folder, sys.executable, "-c", VERIFIED).stdout.split()
        if len(trees) != 2 or trees[0] != trees[1]:
            return "run python tools/verify.py --focused on this tree"
        if in_tree(folder, sys.executable, "tools/review.py", "--status").returncode != 0:
            return "the review stamp does not stand for this tree: `python tools/review.py --status` there says why"
        held, said, _ = asked_about(number, means.asked)
        if held is None or said:
            return f"its issue: {said}"
        try:
            comments = json.loads(means.asked("issue", "view", str(number), "--json", "comments"))["comments"]
        except (issue.GhError, ValueError, KeyError, TypeError) as error:
            return f"its issue's comments could not be read ({type(error).__name__}: {str(error)[:200]})"
        faults = list(reports.faults(number, comments))
        if faults:
            return faults[0]
        body = newest_body(comments)
        missing = [path for path in paths if not named_in(path, body)]
        if missing:
            more = f" and {len(missing) - 1} more" if len(missing) > 1 else ""
            return f"its build report does not name `{missing[0]}`{more}, and a commit holds what the report names"
        built = kept_json(BUILT) or {}
        if str(number) in built:
            gates = ungiven(paths, built[str(number)])
            if gates:
                return f"an idle period built it, and it changes `{gates[0]}`, which that period was not given"
        return ""

    found["why"] = why()
    found["landable"] = not found["why"]
    return found


def attempted(period: dict | None, found: dict) -> dict | None:
    """The period's last landing of this change, whatever became of it: a change is tried once a period."""
    landings = (period or {}).get("landings", [])
    return next(
        (one for one in reversed(landings) if (one["issue"], one["branch"]) == (found["issue"], found["branch"])), None
    )


def changes(means: Means) -> list[dict]:
    """Every worktree's change, judged against where origin's `main` is now, asked of origin once."""
    head = origin_main()
    return [one for one in (judged(entry, head, means) for entry in worktrees()) if one]


def pending(means: Means | None = None) -> int:
    """`--pending`: each worktree's change, and whether it waits only on its push."""
    means = means or Means()
    period = fresh(means)
    found = changes(means)
    if not found:
        print("idle period: no worktree holds a change of an issue's that is not pushed")
        return 0
    root = main_root()
    for one in found:
        folder = Path(one["worktree"])
        where = folder.relative_to(root).as_posix() if folder.is_relative_to(root) else one["worktree"]
        said = "waits only on its push" if one["landable"] else f"left alone: {one['why']}"
        tried = attempted(period, one)
        note = f"; tried in this period: {tried['status']}" if tried else ""
        print(f"   #{one['issue']} `{one['branch']}` ({where}), {len(one['paths'])} path(s): {said}{note}")
    for one in found:
        if one["landable"] and not attempted(period, one):
            print(f"next: python tools/idleq.py --land {one['issue']} FILE, FILE holding its commit message")
    return 0


def unopened(subject: str) -> list[Hit]:
    """A hit for each `#NN` in a commit subject that is not an open issue here, as the push would find it.

    The rule is `issue-open`'s, in tools/check/commits.py: its NUMBER finds the numbers and issue.not_open asks
    GitHub of each, so that a landing refuses before `git commit` the subject the pre-push hook refuses after it.
    A number GitHub could not be asked about, or did not answer about inside GH_TIMEOUT seconds, is a hit as well:
    a commit is made only with a subject known to push.
    """
    hits, numbers = [], set()
    # One lookup a number, read as the push reads it, by int(): `#0501` and a fullwidth `#５０１` are #501.
    for digits in dict.fromkeys(commits.NUMBER.findall(subject)):
        try:
            numbers.add(int(digits))
        except ValueError as error:  # past int()'s digit limit, where the push's own int() raises too
            hits.append(Hit("issue-open", "", 0, f"the subject names #{digits[:20]}: no number int() reads ({error})"))
    for number in sorted(numbers):
        try:
            fault = issue.not_open(number, timeout=GH_TIMEOUT)
        except issue.GhError as error:
            fault = str(error)[:300]
        except (ValueError, KeyError, TypeError) as error:
            fault = f"#{number} could not be asked about ({type(error).__name__})"
        if fault:
            hits.append(Hit("issue-open", "", 0, f"the subject names #{number}: {fault}"))
    return hits


def kept_subject(text: str) -> str:
    """The subject git keeps from a commit message read with its line ends as they are: what the push reads as %s.

    git splits the message at `\\n` alone, passes over the blank lines that open it, and joins the lines of the first
    paragraph with a space. A blank line holds BLANK's characters alone: a form feed or a no-break space is
    text to git, and a `\\r` before a line's end is white space it strips.
    """
    lines = itertools.dropwhile(lambda line: not line.strip(BLANK), text.split("\n"))
    return " ".join(line.strip(BLANK) for line in itertools.takewhile(lambda line: line.strip(BLANK), lines))


def land(number: int, message: str, means: Means | None = None) -> int:
    """`--land NN FILE`: commit a change that waits only on its push, with FILE as its message, and push it.

    It commits what the working tree holds against the branch's head, and no other path, and only while the tree
    is still the one verify passed. A stop or a spent limit is asked about before each step; a push that has
    begun runs to its end, since one cut short could leave origin half told. The landing is kept in the period
    that was running when it began. Exit 0 only when the pull request was merged at the commit pushed.
    """
    means = means or Means()
    began = fresh(means)
    bar = barred_period(began, means.wall(), LEAST, 1)
    if bar:
        return refused([bar], "nothing was landed")
    found = [one for one in changes(means) if one["issue"] == number]
    if not found:
        return refused([f"no worktree holds a change of #{number}'s that is not pushed"], "nothing was landed")
    ready = [one for one in found if one["landable"]]
    if not ready:
        return refused([f"#{number} does not wait only on its push: {found[0]['why']}"], "nothing was landed")
    one = next((one for one in ready if not attempted(began, one)), ready[0])
    try:
        with open(message, encoding="utf-8", newline="") as file:  # line ends as git reads them
            text = file.read()
    except (OSError, UnicodeDecodeError):
        text = None
    if text is None or not text.strip():
        return refused([f"the commit message could not be read from `{message}`"], "nothing was landed")
    subject = text.strip().splitlines()[0]
    if not subject.startswith(f"Issue #{number}: ") or commits.subject_fault(subject):
        return refused(
            [f"the subject is `Issue #{number}: what changed`, and `{subject[:80]}` is not"], "nothing was landed"
        )
    # With nothing to commit, the push sends a commit made already, and not this message.
    hits = unopened(kept_subject(text)) if one["commit"] else []
    if hits:
        gatelog.record(KIND, hits)
        rule = f"[issue-open] {RULES['issue-open']}"
        return refused([*(hit.message for hit in hits), rule], "nothing was landed")
    folder, branch = Path(one["worktree"]), one["branch"]
    landing = {"issue": number, "branch": branch, "at": review.now(), "paths": one["paths"]}
    listed = [f":(literal){path}" for path in one["commit"]]
    steps = [
        ("git", "add", "--all", "--", *listed),
        ("git", "commit", "--file", str(Path(message).resolve()), "--", *listed),
        ("git", "push", "-u", "origin", branch),
    ]
    if not one["commit"]:
        steps = steps[2:]  # committed already, by a landing whose push was refused
    for step in steps:
        bar = barred_period(fresh(means), means.wall(), LEAST, 1)
        if not bar and step[1] == "commit":
            trees = in_tree(folder, sys.executable, "-c", VERIFIED).stdout.split()
            bar = "" if len(trees) == 2 and trees[0] == trees[1] else "the tree changed since verify passed on it"
        if bar:
            landing |= {"status": "refused", "why": f"before `{' '.join(step[:2])}`: {bar}"}
            break
        print(f"   {' '.join(step[:3])}", flush=True)
        done = in_tree(folder, *step, timeout=3600)
        said = (done.stdout + done.stderr).strip().splitlines()
        for line in said[-30:]:
            print(f"      {line}")
        if done.returncode != 0:
            landing |= {
                "status": "refused",
                "why": f"`{' '.join(step[:3])}` exited {done.returncode}: {(said or [''])[-1][:300]}",
            }
            break
    else:
        state, merged = pull_of(branch, means)
        tip = in_tree(folder, "git", "rev-parse", "HEAD").stdout.strip()
        ok = state == "MERGED" and merged == tip
        why = f"its pull request is {state}" + ("" if merged == tip else f", at {merged[:12] or 'no known commit'}")
        landing |= {"status": "landed" if ok else "pushed", "why": "" if ok else why}
    print(f"idle period: #{number} {landing['status']}{': ' + landing['why'] if landing['why'] else ''}")
    try:
        with guarded(120):
            period = fresh(means, keep=True)
            if period is None or period["id"] != began["id"]:
                print(f"!! the period {began['id']} is no longer kept, so this landing is recorded in none")
            else:
                period["landings"].append(landing)
                save_period(period)
    except FileExistsError:
        print("!! another command held the idle period for two minutes, so this landing is recorded in none")
    return 0 if landing["status"] == "landed" else 1


def the_dev(means: Means) -> str:
    """Why the account gh runs as is not the dev's, or nothing: it can write to the repository."""
    try:
        who = json.loads(means.asked(*WHO))["data"]
        writes = who["repository"]["viewerPermission"] in issue.WRITERS
    except (issue.GhError, ValueError, KeyError, TypeError) as error:
        return f"the account gh runs as could not be asked about ({type(error).__name__})"
    return (
        "" if writes else "gh runs as an account that cannot write to this repository, so its issues are not the dev's"
    )


def candidates(means: Means | None = None) -> int:
    """`--candidates`: the ready issues, each held to the script's part of the idle-worthy test."""
    means = means or Means()
    period = fresh(means)
    unfit = the_dev(means)
    if unfit:
        return refused([unfit], "nothing was listed")
    try:
        listed = json.loads(
            means.asked(
                *issue.READY, "--json", "number,title,labels,body,subIssuesSummary", "--limit", str(issue.MOST_READY)
            )
        )
    except (issue.GhError, ValueError) as error:
        return refused(
            [f"the ready view could not be read ({type(error).__name__}: {str(error)[:200]})"], "nothing was listed"
        )
    names = (period or {}).get("names", [])
    taken = "taken" if (period or {}).get("engine") else "skipped: the plan has no `Engine: yes`"
    print(f"idle period: {len(listed)} ready issue(s); gate files given: {', '.join(names) or 'none'}")
    print(f"engine issues: {taken}")
    for held in sorted(listed, key=lambda one: one["number"]):
        why = unworthy(held, period)
        print(f"   #{held['number']:<5} {'passes' if not why else 'no: ' + why}  {held['title'][:80]}")
    print(JUDGED)
    return 0


def lead_prompt(number: int, title: str, period: dict, engine: bool = False) -> str:
    """What the lead of one issue starts with: this issue and how an idle period changes the skill, and nothing else.

    `engine` is whether the issue is labelled `engine`, whose code under `crates/` a builder writes.
    """
    names = ", ".join(f"`{name}`" for name in period["names"]) or "none"
    where = main_root().as_posix()
    builder = (
        "- This is an `engine` issue: its code under `crates/` is a `builder`'s, never yours. Start one and read its "
        'report back as "A builder" in `.agents/skills/work-issue/build.md` says: a native subagent of type '
        "`general-purpose`, never a fork, with neither `model` nor `effort` and no `isolation`, writing in this "
        "worktree, its brief `harness/agents/builder.md`. A gate file the build needs is yours, and only if given "
        "above.\n"
        if engine
        else ""
    )
    signed = os.environ.get("GH_CONFIG_DIR")
    gh = f" Run gh with `GH_CONFIG_DIR` set to `{signed}`, and check the account before a write." if signed else ""
    return f"""\
You are the lead for GitHub issue #{number}, "{title}", in the O2 repository at {where}. The main agent started you \
in an idle period: the dev is away, and no message of his names this issue.

Follow the skill `.agents/skills/work-issue/SKILL.md`, steps 1 to 8: read it in full, from your worktree once step 3 \
has made it. Step 9 is not yours: commit and push nothing. Work only in `local/wt/{number}`; never stash, switch a \
branch or edit in another worktree, since another lead may share the checkout.{gh}

What an idle period changes:
- The gate files the dev's word gave this period: {names}. No other file under `tools/`, no lint or pin file and \
no `AGENTS.md` or `CLAUDE.md` is yours to change.
- The dev cannot be asked. A point that is his to rule on stops the build there, and nothing is built past it: a \
gate file not given above, a line for an `AGENTS.md`, a choice the issue leaves to him, a model run that only he \
may ask for, a review that would need `--without`. Post the question on the issue as choices, your recommendation \
first and "pass for now" among them; add the label `needs-dev` to the issue; run \
`python tools/notify.py question {number} "..."`; then return "stopped on a question", with the comment's link.
- A Done-when box only the dev can check in person, a desktop check, a screenshot or a timing on the target card, \
does not hold the build back: no agent drives a live desktop app. Never tick it. Move it to #{CHECKS}, the dev's \
checks issue: read that issue's body just before you edit it, add the box unticked, naming #{number}, the exact \
command to run and what to look for, then read the body back and see your box there, since another lead may edit it \
too. The build report names the box as moved to #{CHECKS}. If #{CHECKS} is not open, such a box is a point for the dev.
{builder}- A command that runs long, as `verify` and the review do, may be moved to the background: wait for it to end.
- Otherwise, once step 8 is done, return: the build report's link, the branch and its worktree, each path to \
commit, whether `python tools/verify.py --focused` passes, and whether the review stamp stands. Each path is named \
in the build report: a change is landed only when it is."""


def next_issue(number: int, why: str, means: Means | None = None) -> int:
    """`--next NN WHY`: make NN the period's active issue, and print the prompt its lead starts with."""
    means = means or Means()
    period = fresh(means, keep=True)
    bar = barred_period(period, means.wall(), BUILD_LEAST, BUILD_RUNS)
    if bar:
        return refused([bar])
    active = active_issue(period)
    if active is not None:
        return refused([f"#{active['issue']} is active: `--done {active['issue']} OUTCOME` first"])
    if len(why.split()) < 3:
        return refused(["say why it passes the tests that no script holds, in words"])
    waiting = [one for one in changes(means) if one["landable"] and not attempted(period, one)]
    if waiting:
        listed = ", ".join(f"#{one['issue']}" for one in waiting)
        return refused([f"a change that waits only on its push goes first: {listed}. `--pending` lists them"])
    found, said, _ = asked_about(number, means.asked)
    if found is None or said:
        return refused([f"#{number} is not idle-worthy: {said}"])
    # Read whole after the ready test, and held to the test as it reads now: a label, a gate file or a sub-issue added
    # since is held to, and what the lead is told is what was tested.
    try:
        held = json.loads(
            means.asked("issue", "view", str(number), "--json", "number,state,title,labels,body,subIssuesSummary")
        )
    except (issue.GhError, ValueError) as error:
        return refused([f"#{number} could not be read ({type(error).__name__}: {str(error)[:200]})"])
    unfit = unworthy(held, period)
    if unfit:
        return refused([f"#{number} is not idle-worthy: {unfit}"])
    engine = "engine" in {label["name"] for label in held.get("labels") or []}
    # Asked again, and last: the reads above took time, and a stop or the end of a limit may have come meanwhile.
    period = fresh(means, keep=True)
    now = means.wall()
    bar = barred_period(period, now, BUILD_LEAST, ENGINE_RUNS if engine else BUILD_RUNS)
    if bar:
        return refused([bar])
    period["issues"].append(
        {
            "issue": number,
            "title": held["title"],
            "why": why,
            "at": review.now(),
            "began": now,
            "outcome": ACTIVE,
            "words": "",
        }
    )
    save_period(period)
    built = kept_json(BUILT) or {}
    built[str(number)] = period["names"]
    keep_json(BUILT, built)
    print(f"idle period: #{number} is the active issue")
    print(PROMPT_OPEN)
    print(lead_prompt(number, held["title"], period, engine))
    print(PROMPT_CLOSE)
    print(
        "next: start its lead with the Agent tool, type lead, no fork, neither model nor effort, the prompt "
        "above as its prompt; then run `python tools/idleq.py --watch` in the background"
    )
    return 0


def iso(at: str) -> float | None:
    try:
        return datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def done(number: int, outcome: str, words: str, means: Means | None = None) -> int:
    """`--done NN OUTCOME [WORDS]`: how the active issue ended. `built` and `question` are held to GitHub."""
    means = means or Means()
    period = fresh(means, keep=True)
    active = active_issue(period)
    if active is None or active["issue"] != number:
        return refused([f"#{number} is not the period's active issue"], "nothing was recorded")
    try:
        if outcome == "built":
            comments = json.loads(means.asked("issue", "view", str(number), "--json", "comments"))["comments"]
            faults = list(reports.faults(number, comments))
            if faults:
                return refused([*faults, "a build that left a question open is `question`"], "nothing was recorded")
        if outcome == "question":
            held = json.loads(means.asked("issue", "view", str(number), "--json", "labels,comments"))
            if "needs-dev" not in {label["name"] for label in held["labels"]}:
                return refused(
                    [f"#{number} is not labelled `needs-dev`: its question is filed first"], "nothing was recorded"
                )
            asked_since = [
                comment
                for comment in held["comments"]
                if comment.get("viewerDidAuthor") and (iso(comment.get("createdAt", "")) or 0) >= active["began"]
            ]
            if not asked_since:
                return refused(
                    [f"#{number} has no comment of this account's since its lead began: post the question"],
                    "nothing was recorded",
                )
    except (issue.GhError, ValueError, KeyError, TypeError) as error:
        return refused(
            [f"#{number} could not be read ({type(error).__name__}: {str(error)[:200]})"], "nothing was recorded"
        )
    active |= {"outcome": outcome, "words": words, "ended": review.now()}
    save_period(period)
    if outcome != "built":
        # Nothing of the period's was built to land: a later build of the issue is held to its own word.
        built = kept_json(BUILT) or {}
        built.pop(str(number), None)
        keep_json(BUILT, built)
    print(f"idle period: #{number} {outcome}")
    print("next: python tools/idleq.py --pending" if outcome == "built" else "next: python tools/idleq.py --candidates")
    return 0


def watch(means: Means | None = None) -> int:
    """`--watch`: wait while the active issue may go on, and say why it must end once it must."""
    means = means or Means()
    period = fresh(means)
    active = active_issue(period)
    if period is None or period["ended"] or active is None:
        return refused(["no issue is active in an idle period"], "nothing to watch")
    number, counted, runs = active["issue"], -RUNS_POLL, 0
    while True:
        period = fresh(means)
        active = active_issue(period)
        if active is None or active["issue"] != number:
            print(f"the lead of #{number} is no longer the active one: nothing more to watch")
            return 0
        if halted(period) or period["ended"]:
            print(f"stop: the period was stopped. Stop the lead of #{number} now, then `--done {number} stopped`")
            return 0
        now = means.wall()
        if now - counted >= RUNS_POLL:
            runs, counted = runs_spent(period, now), now
        if elapsed(period, now) >= period["minutes"] * 60:
            print(
                f"time limit: the period's {period['minutes']} min are spent. Stop the lead of #{number} now, then "
                f"`--done {number} stopped` and `--end`"
            )
            return 0
        if runs >= period["runs"]:
            print(
                f"run limit: {runs} of {period['runs']} runs are spent. Stop the lead of #{number} now, then "
                f"`--done {number} stopped` and `--end`"
            )
            return 0
        means.sleep(WATCH_POLL)


def end(words: str, means: Means | None = None) -> int:
    """`--end [WHY]`: end the period and print what it did."""
    means = means or Means()
    period = fresh(means, keep=True)
    if period is None or period["ended"]:
        return refused(["no idle period is kept that has not ended"], "nothing was ended")
    active = active_issue(period)
    if active is not None:
        return refused([f"#{active['issue']} is active: `--done {active['issue']} OUTCOME` first"], "nothing was ended")
    close(period, means.wall())
    period["ended"] = words or "the lead ended it"
    save_period(period)
    print(period_summary(period, means.wall()))
    return 0


def quiet(session: str, now: float) -> tuple[float, int]:
    """Seconds since the newest record the session made at or before `now`, and its native subagents still active."""
    records = [record for record in gatelog.entries(gatelog.SESSIONS) if record.get("session") == session]
    records = sorted((record for record in records if record.get("t")), key=lambda record: record["t"])
    newest = max((record["t"] for record in records if record["t"] <= now), default=0.0)
    started: dict[str, float] = {}
    for record in records:
        if record.get("kind") == "subagent" and record["t"] <= now:
            if record.get("phase") == "start":
                started[record.get("agent", "")] = record["t"]
            else:
                started.pop(record.get("agent", ""), None)
    return now - newest, sum(1 for at in started.values() if now - at <= LOST)


def unasked_route() -> str:
    """Why this session cannot run a period, or nothing: Claude Code alone starts each lead as a fresh subagent."""
    who = gatelog.who()
    if who["tool"] != "claude" or not who["session"]:
        return "an idle period is run from a Claude Code session, which starts each lead as a fresh native subagent"
    return ""


def wait(means: Means | None = None) -> int:
    """`--wait`: wait until an unasked start is due on this machine, and say so."""
    means = means or Means()
    if switched_on() is None:
        return refused(["this machine is not turned on for unasked starts: the dev runs `--turn-on PLAN` himself"])
    route = unasked_route()
    if route:
        return refused([route])
    session, began = gatelog.who()["session"], means.wall()
    print(f"idle period: waiting for {IDLE_AFTER // 60} minutes with no record of this session and no lead at work")
    while True:
        kept = fresh(means)
        if kept is not None and not kept["ended"]:
            print("an idle period is kept that has not ended: nothing to wait for. `--period` says what it is")
            return 1
        if switched_on() is None:
            print("this machine was turned off for unasked starts")
            return 1
        now = means.wall()
        since, active = quiet(session, now)
        if not active and min(since, now - began) >= IDLE_AFTER:
            period_home().mkdir(parents=True, exist_ok=True)
            (period_home() / DUE).write_text(f"{now} {session}\n", encoding="utf-8")
            print(
                "due: run `python tools/idleq.py --period --unasked` now, as your first call, unless the dev has "
                "written since this wait began"
            )
            return 0
        means.sleep(WAIT_POLL)


def begin_period(path: str, asked_for: bool, means: Means | None = None) -> int:
    """`--period PLAN` on the dev's request, or `--period --unasked` when --wait found a start due."""
    means = means or Means()
    now = means.wall()
    kept = fresh(means, keep=True)
    if kept is not None and not kept["ended"]:
        return refused(["an idle period is kept that has not ended: `--period --resume`, or `--end` it first"])
    if asked_for:
        text = plan_text(path)
        if text is None:
            return refused([f"the plan `{path}` could not be read"])
    else:
        text, path = switched_on(), SWITCH
        if text is None:
            return refused(["this machine is not turned on for unasked starts: the dev runs `--turn-on PLAN` himself"])
    route = unasked_route()
    if route:
        return refused([route])
    if not asked_for:
        session = gatelog.who()["session"]
        try:
            at, by = (period_home() / DUE).read_text(encoding="utf-8").split()
            due = float(at)
        except (OSError, ValueError):
            return refused(["no unasked start is due: `--wait` says when one is"])
        (period_home() / DUE).unlink(missing_ok=True)
        if by != session or not 0 <= now - due <= GRACE:
            return refused(["the due start was for another session, or is not inside its grace: `--wait` again"])
        since, active = quiet(session, now)
        quiet_then, _ = quiet(session, due)
        # No record of the session since the start came due, which would be the dev back or a call made first; and
        # the full quiet before it, held again here from the session log.
        if now - since > due or quiet_then < IDLE_AFTER or active:
            return refused(["the session was not quiet for the whole wait, or a lead is at work: `--wait` again"])
    plan, faults = read_limits(text)
    if faults:
        return refused(faults)
    (period_home() / HALT).unlink(missing_ok=True)
    name = f"{time.strftime('%Y%m%d-%H%M%S')}-{os.urandom(2).hex()}"
    period = {"id": name, "plan": path, "asked": asked_for, "started": review.now(), "minutes": plan["minutes"]}
    period |= {"runs": plan["runs"], "names": plan["names"], "engine": plan["engine"], "spans": [[now, None]]}
    period |= {"stopped": False, "ended": ""}
    period |= {"session": gatelog.who()["session"], "landings": [], "issues": []}
    save_period(period)
    print(period_summary(period, now))
    print("next: python tools/idleq.py --pending, and land each change that waits only on its push")
    return 0


def resume_period(means: Means | None = None) -> int:
    means = means or Means()
    period = fresh(means, keep=True)
    if period is None or period["ended"] or not period["stopped"]:
        return refused(["no stopped idle period is kept: `--period` says what is"])
    active = active_issue(period)
    if active is not None:
        return refused([f"#{active['issue']} is still active: stop its lead, then `--done {active['issue']} stopped`"])
    route = unasked_route()
    if route:
        return refused([route])
    period["stopped"] = False
    period["spans"].append([means.wall(), None])
    save_period(period)
    print(period_summary(period, means.wall()))
    print("next: python tools/idleq.py --pending")
    return 0


def period_summary(period: dict, now: float) -> str:
    how = "on the dev's request" if period["asked"] else f"unasked, after {IDLE_AFTER // 60} quiet minutes"
    state = "running"
    if period["ended"]:
        state = f"ended: {period['ended']}"
    elif halted(period):
        state = "stopped: `--period --resume` takes it up again"
    lines = [
        f"# Idle period {period['id']}",
        "",
        f"Begun {period['started']}, {how}. Gate files given: {', '.join(period['names']) or 'none'}. Engine issues: "
        f"{'taken' if period.get('engine') else 'not taken'}.",
        f"Spent: {clock_time(elapsed(period, now))} of {period['minutes']} min, and {runs_spent(period, now)} of "
        f"{period['runs']} model runs.",
        f"State: {state}.",
        "",
        "## Landings",
        "",
    ]
    lines += [
        f"- #{one['issue']} `{one['branch']}`: {one['status']}{': ' + one['why'] if one['why'] else ''}"
        for one in period["landings"]
    ] or ["none"]
    lines += ["", "## Issues", ""]
    lines += [
        f"- #{one['issue']} {one['title']}: {one['outcome']}{'. ' + one['words'] if one['words'] else ''}. "
        f"Picked: {one['why']}"
        for one in period["issues"]
    ] or ["none"]
    return "\n".join(lines) + "\n"


def show_period(means: Means | None = None) -> int:
    """`--period`: what the period has done and spent, and whether this machine is turned on."""
    means = means or Means()
    period = fresh(means)
    print(period_summary(period, means.wall()) if period else "no idle period is kept here")
    switch = switched_on()
    if switch is None:
        print("This machine is not turned on for unasked starts.")
    else:
        plan, _ = read_limits(switch)
        engine = "taking engine issues" if plan.get("engine") else "taking no engine issue"
        print(
            f"This machine is turned on for unasked starts: {plan.get('minutes')} min and {plan.get('runs')} runs, "
            f"{engine}."
        )
    return 0


def turn_on(path: str) -> int:
    """`--turn-on PLAN`: the dev's switch for unasked starts on this machine, from his own terminal alone."""
    if gatelog.who()["tool"] != gatelog.UNNAMED:
        return refused(
            ["the dev turns this on himself, from his own terminal: no session of a CLI may"], "nothing was changed"
        )
    text = plan_text(path)
    if text is None:
        return refused([f"the plan `{path}` could not be read"], "nothing was changed")
    plan, faults = read_limits(text)
    if faults:
        return refused(faults, "nothing was changed")
    period_home().mkdir(parents=True, exist_ok=True)
    (period_home() / SWITCH).write_text(text, encoding="utf-8")
    print(f"idle period: this machine is turned on for unasked starts, {plan['minutes']} min and {plan['runs']} runs")
    return 0


def turn_off() -> int:
    (period_home() / SWITCH).unlink(missing_ok=True)
    print("idle period: this machine is not turned on for unasked starts")
    return 0


def period_command(argv: list[str], means: Means | None) -> int | None:
    """Run a period's command, or None when `argv` is none. A command that decides and saves holds the guard."""
    head, rest = argv[0], argv[1:]
    number = int(rest[0].lstrip("#")) if rest and rest[0].lstrip("#").isdecimal() else None
    reading = {"--pending": pending, "--candidates": candidates, "--watch": watch, "--wait": wait}
    if head in reading:
        return reading[head](means) if not rest else 2
    if head == "--turn-off":
        return turn_off() if not rest else 2
    if head == "--turn-on":
        return turn_on(rest[0]) if len(rest) == 1 else 2
    if head == "--period" and not rest:
        return show_period(means)
    if head == "--land":
        return land(number, rest[1], means) if number and len(rest) == 2 else 2
    run: Callable[[], int] | None = None
    if head == "--period" and rest == ["--resume"]:
        run = functools.partial(resume_period, means)
    elif head == "--period" and rest == ["--unasked"]:
        run = functools.partial(begin_period, "", False, means)
    elif head == "--period":
        run = (
            functools.partial(begin_period, rest[0], True, means)
            if len(rest) == 1 and not rest[0].startswith("-")
            else None
        )
    elif head == "--end":
        run = functools.partial(end, " ".join(rest), means)
    elif head == "--next":
        run = functools.partial(next_issue, number, " ".join(rest[1:]), means) if number and len(rest) > 1 else None
    elif head == "--done":
        ok = number and len(rest) > 1 and rest[1] in OUTCOMES
        run = functools.partial(done, number, rest[1], " ".join(rest[2:]), means) if ok else None
    else:
        return None
    if run is None:
        return 2
    try:
        with guarded():
            return run()
    except FileExistsError:
        return refused(["another command is changing the idle period: ask again"], "nothing was changed")


def main(argv: list[str], means: Means | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    ran = period_command(argv, means) if argv else None
    if ran == 2:
        print(__doc__)
    if ran is not None:
        return ran
    if argv == ["--stop"]:
        return stop(means)
    if argv == ["--resume"]:
        return resume(means)
    if argv == ["--summary"]:
        return again(means)
    paths = [argument for argument in argv if not argument.startswith("-")]
    flags = [argument for argument in argv if argument.startswith("-")]
    if len(paths) != 1 or flags not in ([], ["--start"]):
        print(__doc__)
        return 2
    return start(paths[0], means) if flags else preview(paths[0], means)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
