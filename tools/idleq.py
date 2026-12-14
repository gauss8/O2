"""idleq: the idle queue. Read-only workers look into the issues the dev named, inside two limits he set.

Usage, from the repo root:
    python tools/idleq.py PLAN            preview the batch: nothing runs, and no model run is spent
    python tools/idleq.py PLAN --start    start the batch, one issue at a time
    python tools/idleq.py --stop          end the run that is active and start no more
    python tools/idleq.py --resume        go on with the batch that was stopped, cut short or ran out
    python tools/idleq.py --summary       hold each result to the tree and its issue as they stand, and print it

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

A trial passes stand-ins through `Means`: a clock it moves, model runs it fakes and a gh it answers for.

Exit codes: 0 the command did what it was asked; 1 it was refused; 2 usage.
"""

from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import shutil
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import dispatch  # noqa: E402
import issue  # noqa: E402
import review  # noqa: E402
import verify  # noqa: E402
from briefs import SLOT as FAULT  # noqa: E402
from core import instruction_files  # noqa: E402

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
# The most issues the ready view is asked for. An answer this long may be cut, and is not relied on.
MOST = 1000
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
    """What a batch works with. A trial puts a stand-in in place of any of them."""

    clock: Callable[[], float] = time.monotonic
    run: Callable[..., dispatch.Run] = dispatch.run
    asked: Callable[..., str] = asked
    tree: Callable[[], str] = verify.working_tree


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
        ready = {row["number"] for row in json.loads(asked(*issue.READY, "--json", "number", "--limit", str(MOST)))}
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
    if number not in ready and len(ready) >= MOST:
        return found, f"{unsure}: the ready view was cut at {MOST:,} issues", False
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


def refused(faults: list[str]) -> int:
    for fault in faults:
        print(f"!! {fault}")
    print("refused: nothing was started")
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


def stop() -> int:
    held = holder()
    if held is None or held[0] != BATCH:
        return refused(["no batch is running here"])
    (home() / f"{STOP}-{held[1]}").write_text(review.now() + "\n", encoding="utf-8")
    print("idle queue: a stop is asked for. The active run is ended within a second or two, and no more start.")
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


def main(argv: list[str], means: Means | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if argv == ["--stop"]:
        return stop()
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
