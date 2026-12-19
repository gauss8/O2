"""The gate log: every run of a gate and every hit it reports, so rules can be shown to earn their keep.

Usage, from the repo root:
    python tools/gatelog.py              tally: each rule's runs beside its fires, verify per step and per
                                         tool, and how many records name no tool
    python tools/gatelog.py --sessions   tally of the session log: per tool, its sessions by model, skill
                                         loads by skill, subagent runs by type, tool calls by name with
                                         how many failed, and what the guard of tools/hook.py refused, by
                                         rule, or could not place, by the call's name
    python tools/gatelog.py --path       print where this month's log is kept

The log is JSON lines in the git common directory (shared by every worktree, never committed), a new file
each month, `o2-gate-YYYY-MM.jsonl`. Nothing deletes one. A record is one of three kinds:

    verify   a run of tools/verify.py: the tree and the head, each step's result and seconds, and the step
             it stopped at
    check    a run of tools/check: the rules that ran, whether or not one hit
    hit      one place a rule was broken, with the id of the run that found it

Each has the time, the source (the command line, a git hook, another tool) and who ran it: the tool, its
session id, and whether it is a worker tools/dispatch.py started. A run also has the branch and the issue
that branch is for, and `parent`, the id of the verify run that started it, if one did. The branch is the one
checked out in the worktree whose tools/ ran, wherever the command was typed; a branch not named `NN-short-name`,
and a detached HEAD, name no issue (tools/check/commits.py). A hit names no issue of its own: it is the issue of
the run its `run` names, and a hit that names no run, as tools/issue.py logs its hits, is no issue's. A run whose
process is killed outright leaves no record; one stopped from the keyboard leaves a record whose result is
`unfinished`.

The tool is read from what each vendor's CLI puts in the environment of a command it runs; `who()` lists
the names. A run from a person's own terminal carries none of them, so its record says `unnamed`, and the
tally counts those. No CLI gives a command its model: a record has the session id, and the model is in
that session's own record.

A tool's sandbox may refuse a write into the git directory, as Codex's and Antigravity's do. The record
then goes to a spool in this worktree's `local/`, which git ignores, and the next run that can write to the
git directory moves every worktree's spool into the log. A worktree removed before that loses its spool.
Those sandboxes refuse a write into the user's folder too. A hook runs outside its CLI's sandbox, and writes to
the log itself.

The session log is kept beside it the same way, `o2-session-YYYY-MM.jsonl`: what a session did between
gates, as tools/hook.py reads it from each tool's hook events. Its records are a session's start or end, a
tool call's start or end, a skill load, a subagent's start or end, and a message reaching a Claude Code
session, which keeps no text; hook.py's docstring has each, and
the worktrees a record names. A tool call counts as failed when its end says so, or when it has a start and
no end.
A worker's records carry `dispatch_id` when tools/dispatch.py supplied one: the id of its model run in the
run log, which holds even when two workers run at once. A gate's `run` and a CLI's `session` still identify
their own records. A worker runs in a throwaway copy of the checkout, and its hooks write to the logs of the
checkout its run is for, which dispatch.py names in O2_LOG_DIR (`LOGS`); a spool the copy holds is moved in
before the copy is deleted.

Each append is one write that the system puts at the end of the file, so records that several processes
append at once each land whole on a line of their own. A line that is no record, as one cut short before
that was, is passed over by `entries()`, which says on stderr how many it passed over and in which file.

`read()` is the one reader of the harness's JSON lines logs: this module's, the run log, the held runs' stubs,
the review log and land.py's record of what it posted, and the spools doctor.py reads. `parsed()` holds how a
file's bytes become records. The callers choose their files, move or read the spools, and filter the records.
`located()` gives the same records, each with the bytes of its line, for a reader that keeps where a record is
and not the record, as the reads index of tools/dispatch.py does; `sources()` names a log's files as `entries()`
reads them.

The records are joined by their ids, never by their times: `by_run()` groups the session log by the
`dispatch_id` of the model run a worker's record carries, and `links()` joins a hit to the check run its `run`
names and a check to the verify run its `parent` names, naming each link that is missing or ambiguous.

Gates call `Run`, and `record()` for hits alone. Neither raises: a gate's verdict must not depend on
whether it was logged. A rule that has never fired is not proven useless; models may simply be following
it. The tally is a lead for Tyler's ruling on a rule, never a verdict.

The first-pass rate counts attempts. An attempt is the runs of verify by one tool on one branch up to and
including a pass, and it passed first time when it has no failure in it. A run on a tree that has already
passed, as the pre-push hook's is, is a repeat and is left out. Per step of verify the tally gives its runs and
how often a run stopped there; a run that skipped a step does not count it. Focused runs of verify are tallied
apart from full runs, under a heading of their own.
"""

from __future__ import annotations

import functools
import json
import os
import sys
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path
from types import ModuleType

# tools/hook.py loads this module on every hook event, and a tool call waits for it. So what only a gate
# or a tally needs is loaded where it is used: `subprocess` costs a hook 14 ms it would never spend.

ROOT = Path(__file__).resolve().parents[1]
# Read as `o2-gate-*.jsonl`. The file that held hits alone, before a run was recorded, matches it too.
NAME = "o2-gate-{month}.jsonl"
SESSIONS = "o2-session-{month}.jsonl"
# The kinds of record the gate log holds. Every other kind is the session log's.
GATES = ("verify", "check", "hit")
# Set by a caller that is not the command line, a git hook for one, to name itself as the source of a run.
SOURCE = "O2_SOURCE"
# Set by verify for its steps: the id of its run, which a check run under it records as its parent.
PARENT = "O2_RUN"
# Set by tools/dispatch.py in a worker's environment: the id of its model run, which its records carry.
DISPATCH_ID = "O2_DISPATCH_ID"
# Set by tools/dispatch.py in a worker's environment: the log folder of the checkout the run is for. The worker
# runs in a throwaway copy of that checkout, whose own git directory is deleted with it.
LOGS = "O2_LOG_DIR"
UNNAMED = "unnamed"
# Each tool, a name its CLI sets in the environment of a command a session runs, and the name that holds
# the session's id. A lead that starts another tool's CLI by hand leaves its own names in that CLI's
# environment; the lead is Claude Code, so it is asked last.
MARKS = (
    ("chatgpt", "CODEX_THREAD_ID", "CODEX_SESSION_ID"),
    ("gemini", "ANTIGRAVITY_CONVERSATION_ID", "ANTIGRAVITY_CONVERSATION_ID"),
    ("claude", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID"),
)
UNFINISHED = "unfinished"
# Where a record waits when the git directory refuses it, under a worktree's root.
SPOOL = "local/o2-gate-spool.jsonl"


def common_dir(root: Path) -> Path | None:
    """The git common directory of the worktree whose root is `root`, or None when its files do not say.

    Two worktrees are of one repository when theirs is the same.
    """
    # Read from the files git keeps, since a hook pays for every process it starts: `.git` is that
    # directory, or in a linked worktree a file naming the worktree's own, which names the common one.
    dot = root / ".git"
    try:
        if dot.is_dir():
            return dot.resolve()
        own = root / dot.read_text(encoding="utf-8").split("gitdir:", 1)[1].strip()
        try:
            shared = (own / "commondir").read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            # A git directory kept apart from its checkout, a submodule's for one, names no other: it is
            # the common one itself.
            return own.resolve() if own.is_dir() else None
        return (own / shared).resolve()
    except (OSError, IndexError):
        return None


@functools.cache
def log_dir() -> Path:
    """Where the logs live: the git common directory, so worktrees share them; or the folder LOGS names, when set."""
    given = os.environ.get(LOGS)
    if given:
        return Path(given)
    found = common_dir(ROOT)
    if found is not None:
        return found
    # Not a layout `common_dir` reads: ask git.
    done = _launch().run(
        ["git", "rev-parse", "--git-common-dir"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return (ROOT / done.stdout.strip()).resolve()


def log_path() -> Path:
    """This month's log."""
    return log_dir() / NAME.format(month=time.strftime("%Y-%m"))


def entries(name: str = NAME) -> list[dict]:
    """Every record of every month of one log, oldest file first, after the spools are moved in if they can be.

    A line that is no JSON object, a record cut short for one, is passed over, and how many in which file is
    said on stderr: one such line must not stop every reader of the log.
    """
    return read(sources(name), "gatelog")


def sources(name: str = NAME, sweep: bool = True) -> list[Path]:
    """The files of one log, oldest first, after the spools are moved in if they can be: what `entries()` reads.

    A caller that lists a log a second time for one report passes `sweep` false: the spools were moved in once.
    """
    if sweep:
        try:
            _sweep()
        except Exception:  # noqa: BLE001 - the spools wait for a run that can write here
            pass
    return sorted(log_dir().glob(name.format(month="*")))


def _lines(data: bytes) -> Iterator[tuple[int, int, dict | None]]:
    """Each line of one log file's bytes, in order: where it starts, where it stops short of its LF, and the JSON
    object it holds, or None when it is no record. `parsed()` holds which line is none."""
    # Split as bytes, at LF alone: str.splitlines() would also split at a separator such as U+2028 inside a
    # record's string, and bytes.splitlines() at a bare CR, which JSON allows between tokens. The CR of a CRLF
    # end is whitespace to the decoder.
    lines = data.split(b"\n")
    if lines[-1] == b"":
        lines.pop()
    start = 0
    for line in lines:
        try:
            entry = json.loads(line.decode("utf-8"), parse_constant=_no_constant)
        except (ValueError, RecursionError):  # not UTF-8, not JSON, or nested past the decoder's depth
            entry = None
        yield start, start + len(line), entry if isinstance(entry, dict) else None
        start += len(line) + 1


def parsed(data: bytes) -> tuple[list[dict], int]:
    """The JSON objects of one log file's bytes, a line each and in order, and how many lines were no record.

    A line is no record when it is not UTF-8, is not JSON, nests past the decoder's depth, is JSON that is no
    object, or is blank. NaN and Infinity, which Python's decoder takes and JSON has not, make a line no JSON.
    What follows the last LF is a line only when it is not empty.
    """
    found, rejected = located(data)
    return [entry for _, _, entry in found], rejected


def located(data: bytes) -> tuple[list[tuple[int, int, dict]], int]:
    """What `parsed()` gives, each record with where its line is: `(start, stop, record)`, in order.

    `data[start:stop]` is the record's line without its LF, and `parsed()` of those bytes alone gives that record
    and no line that is none. So a reader that keeps the two numbers can open one record of a log and no other.
    """
    found, rejected = [], 0
    for start, stop, entry in _lines(data):
        if entry is None:
            rejected += 1
        else:
            found.append((start, stop, entry))
    return found, rejected


def _no_constant(name: str) -> None:
    """Refuse `NaN`, `Infinity` and `-Infinity`, which are no JSON."""
    raise ValueError(f"{name} is no JSON")


def read(paths: Iterable[Path], reader: str) -> list[dict]:
    """The records of the log files at `paths`, file by file in the order given, each file's in its own order.

    A file that does not exist is passed over; any other failure to read one is raised for the caller to decide.
    For each file with a line that is no record, `reader` says on stderr how many and in which file, and never
    what a line held: a log holds prompts and answers.
    """
    found = []
    for path in paths:
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            continue
        records, rejected = parsed(data)
        found += records
        passed_over(reader, path, rejected)
    return found


def passed_over(reader: str, path: Path, rejected: int) -> None:
    """Say on stderr, as `reader`, how many lines of the log at `path` were no record, when any was."""
    if rejected:
        print(f"{reader}: passed over {rejected} line(s) of {path} that are no record", file=sys.stderr)


def by_run(records: Iterable[dict]) -> tuple[dict[str, list[dict]], list[dict], list[dict]]:
    """Session records grouped by the model run that made them, by `dispatch_id` alone, never by time.

    Gives each run's records under its id, in log order; a worker's records that carry no id, which join no run;
    and every other record. Two workers of one session stay apart by their ids.
    """
    by_id: dict[str, list[dict]] = {}
    orphans, rest = [], []
    for record in records:
        made = record.get("dispatch_id")
        if made and isinstance(made, str):
            by_id.setdefault(made, []).append(record)
        elif record.get("worker"):
            orphans.append(record)
        else:
            rest.append(record)
    return by_id, orphans, rest


# Why a link between two records was not made: the record names no id, no record has the id it names, or two
# records that differ have it.
NO_ID, NO_RECORD, TWO_RECORDS = "names none", "no record", "two records"


class Links:
    """The gate log's records joined by their ids, as `links()` makes them.

    `checks` holds every check run once, in log order, a passing one with no hit among them. For the check at each
    place, `hits_of` holds the hits that name its run and `verify_of` the verify run its `parent` names, or None
    with why in `unparented`. `short` names the place of each check whose record counts more hits, or fewer, than
    link to it. `unlinked` holds each hit whose check was not found, with why.
    """

    # A plain class, not a dataclass: tools/hook.py loads this module on every hook event.
    def __init__(self, checks: list[dict]) -> None:
        self.checks = checks
        self.hits_of: list[list[dict]] = [[] for _ in checks]
        self.verify_of: list[dict | None] = []
        self.unparented: list[str] = []
        self.short: list[int] = []
        self.unlinked: list[tuple[dict, str]] = []


def _once(records: Iterable[dict]) -> list[dict]:
    """The records with each one copied field for field kept once: a run's record that a sweep moved in twice is one
    record (Tyler, 2026-12-18). Records that differ are all kept, whatever id they share."""
    seen: set[str] = set()
    kept = []
    for record in records:
        key = json.dumps(record, sort_keys=True)
        if key not in seen:
            seen.add(key)
            kept.append(record)
    return kept


def _named(table: dict[str, list[dict]], key: object) -> tuple[dict | None, str]:
    """The one record of `table` that `key` names, or None and why there is none."""
    if not key or not isinstance(key, str):
        return None, NO_ID
    found = table.get(key, [])
    if len(found) == 1:
        return found[0], ""
    return None, NO_RECORD if not found else TWO_RECORDS


def links(records: Iterable[dict]) -> Links:
    """The gate log's records joined by their ids alone: each hit to the check run its `run` names, and each check
    to the verify run its `parent` names. Never by time."""
    # Only runs are kept once: two hits of one rule on one line of one run are two hits, whose records match.
    records = list(records)
    runs = _once(entry for entry in records if entry.get("kind") in ("check", "verify"))
    by_kind: dict[str, dict[str, list[dict]]] = {"check": {}, "verify": {}}
    for entry in runs:
        if isinstance(entry.get("run"), str) and entry["run"]:
            by_kind[entry["kind"]].setdefault(entry["run"], []).append(entry)
    joined = Links([entry for entry in runs if entry["kind"] == "check"])
    places = {id(entry): place for place, entry in enumerate(joined.checks)}
    for entry in joined.checks:
        verify, why = _named(by_kind["verify"], entry.get("parent"))
        joined.verify_of.append(verify)
        joined.unparented.append(why)
    # A line with no kind is from the file that held hits alone.
    for hit in (entry for entry in records if entry.get("kind", "hit") == "hit"):
        check, why = _named(by_kind["check"], hit.get("run"))
        if check is None:
            joined.unlinked.append((hit, why))
        else:
            joined.hits_of[places[id(check)]].append(hit)
    # A check whose run id two records share has no hits of its own to count: its hits are unlinked.
    for place, entry in enumerate(joined.checks):
        counted = entry.get("hits")
        alone = len(by_kind["check"].get(entry.get("run"), [])) == 1 if isinstance(entry.get("run"), str) else True
        if alone and type(counted) is int and counted != len(joined.hits_of[place]):
            joined.short.append(place)
    return joined


def _worker() -> dict:
    """Whether tools/dispatch.py started this process as a worker, and the id of its model run when it gave one."""
    worker = bool(os.environ.get("O2_DISPATCHED"))
    identity = {"worker": worker}
    if worker and (dispatch_id := os.environ.get(DISPATCH_ID)):
        identity["dispatch_id"] = dispatch_id
    return identity


def who() -> dict:
    """The tool running this process, its session id, and whether tools/dispatch.py started it.

    dispatch.py names its worker in O2_AGENT, and that name wins over a mark the worker inherited.
    """
    env = os.environ
    named = env.get("O2_AGENT", "")
    for tool, mark, session in MARKS:
        if env.get(mark) and named in ("", tool):
            return {"tool": tool, "session": env.get(session, ""), **_worker()}
    return {"tool": named or UNNAMED, "session": "", **_worker()}


def _stamp(kind: str, source: str, run: str) -> dict:
    """What every record starts with."""
    return {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "kind": kind, "run": run, "source": source, **who()}


def _launch() -> ModuleType:
    """tools/check/launch.py, the one way a tool starts a program, with tools/check on sys.path, so that a gate's
    module beside it can be imported too. Loaded where a program is started, never by a hook event. The folder goes
    first on the path, so that no module of the same name installed elsewhere is taken for it."""
    folder = str(Path(__file__).resolve().parent / "check")
    if sys.path[:1] != [folder]:
        sys.path.insert(0, folder)
    import launch

    return launch


def _checkout() -> dict:
    """The branch checked out and the issue it is for. tools/check/commits.py owns how a branch names one."""
    launch = _launch()
    import commits

    asked = ["git", "symbolic-ref", "-q", "--short", "HEAD"]
    branch = launch.run(asked, cwd=ROOT, capture_output=True, text=True, check=False).stdout.strip()
    return {"branch": branch, "issue": commits.issue_of(branch)}


# Windows' access right to append data and no other, and the sharing and opening of a log `_add` asks for. It
# shares reading and writing, as Python's own open does, and not deletion: a sweep cannot rename a spool while
# a record is being written to it, and so delete it with that record unread.
_APPEND_DATA, _SHARE, _OPEN_ALWAYS, _NORMAL = 0x0004, 0x0003, 4, 0x0080


def _add(path: Path, text: str) -> None:
    """Append `text`, whole lines, to the file at `path` in one write, so that what several processes append
    at once lands whole. Raises when it cannot.

    Python's append mode on Windows moves to the end of the file and then writes: two steps, and a second
    process that moves between them writes at the same place, leaving the tail of the longer record on a line
    of its own. A handle opened to append data alone has Windows put each write at the end in one step. On
    POSIX, O_APPEND does the same.
    """
    data = text.replace("\n", os.linesep).encode("utf-8")
    if os.name == "nt":
        # _winapi is loaded with the interpreter; ctypes would cost each hook event some 10 ms.
        import _winapi

        handle = _winapi.CreateFile(str(path), _APPEND_DATA, _SHARE, 0, _OPEN_ALWAYS, _NORMAL, 0)
        try:
            written, _ = _winapi.WriteFile(handle, data)
        finally:
            _winapi.CloseHandle(handle)
    else:
        held = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o666)
        try:
            written = os.write(held, data)
        finally:
            os.close(held)
    if written != len(data):
        raise OSError(f"{written} of {len(data)} bytes appended to {path}")


def _sweep(roots: list[Path] | None = None) -> None:
    """Move the spools into the logs, each line to its kind's log and the file of its own month.

    `roots` are the worktrees whose spools are moved: every worktree's, unless the caller names them.
    """
    if roots is None:
        listed = _launch().run(
            ["git", "worktree", "list", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True
        )
        roots = [Path(line.split(" ", 1)[1]) for line in listed.stdout.splitlines() if line.startswith("worktree ")]
    folder = log_dir()
    for spool in (root / SPOOL for root in roots):
        if not spool.is_file():
            continue
        # Taken under another name first, so a record spooled meanwhile starts a new spool and is not lost.
        taken = spool.with_name(f"{spool.stem}-{os.urandom(4).hex()}.taken")
        spool.replace(taken)
        try:
            for line in taken.read_text(encoding="utf-8").splitlines():
                entry = json.loads(line)
                name = NAME if entry.get("kind") in GATES else SESSIONS
                _add(folder / name.format(month=entry["at"][:7]), line + "\n")
        except BaseException:
            taken.replace(spool)
            raise
        taken.unlink()


def _append(records: list[dict], name: str = NAME, roots: list[Path] | None = None) -> None:
    """Append records to this month's file of a log, or to the spool if it refuses. Never raises; a loss is said.

    `roots` is `_sweep`'s: a hook names this worktree alone, and so starts no process to find the others.
    """
    try:
        text = "".join(json.dumps(entry) + "\n" for entry in records)
        try:
            _sweep(roots)
            _add(log_dir() / name.format(month=time.strftime("%Y-%m")), text)
        except Exception:  # noqa: BLE001 - whatever refused the log, the spool is tried
            spool = ROOT / SPOOL
            spool.parent.mkdir(exist_ok=True)
            _add(spool, text)
    except Exception as error:  # noqa: BLE001 - logging must never change a gate's verdict
        kinds = ", ".join(sorted({entry.get("kind", "?") for entry in records}))
        print(f"gatelog: not recorded: {kinds} ({type(error).__name__}: {error})", file=sys.stderr)


def record(source: str, hits: list, run: str = "") -> None:
    """Append one line per hit. `hits` are objects with rule, path, line and message. Never raises.

    `run` is the id of the run that found them; a tool that logs hits and no run leaves it empty.
    """
    if not hits:
        return
    try:
        shared = _stamp("hit", source, run)
        lines = [{**shared, "rule": hit.rule, "path": hit.path, "line": hit.line} for hit in hits]
    except Exception as error:  # noqa: BLE001 - see _append
        print(f"gatelog: not recorded: hit ({type(error).__name__}: {error})", file=sys.stderr)
        return
    _append(lines)


def session_records(tool: str, who: dict, made: list[dict]) -> None:
    """Append what tools/hook.py read from one hook event: `who` is common to its records, `made` each one's own."""
    if not made:
        return
    shared = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "t": round(time.time(), 3),
        "source": "hook",
        "tool": tool,
        **_worker(),
        **who,
    }
    _append([{**shared, **one} for one in made], SESSIONS, [ROOT])


class Run:
    """One run of a gate: the id its hits carry, and the record it leaves when it ends."""

    def __init__(self, kind: str, source: str = "") -> None:
        self.kind = kind
        self.source = source or os.environ.get(SOURCE, "") or "cli"
        self.id = os.urandom(6).hex()
        self._started = time.monotonic()

    def hits(self, hits: list) -> None:
        """Append the hits this run found."""
        record(self.source, hits, self.id)

    def end(self, result: str, **facts: object) -> None:
        """Write the run's record: `result` is pass, fail or UNFINISHED, `facts` what its kind adds. Never raises."""
        try:
            entry = {
                **_stamp(self.kind, self.source, self.id),
                "parent": os.environ.get(PARENT, ""),
                **_checkout(),
                "result": result,
                "seconds": round(time.monotonic() - self._started, 2),
                **facts,
            }
        except Exception as error:  # noqa: BLE001 - see _append
            print(f"gatelog: not recorded: {self.kind} ({type(error).__name__}: {error})", file=sys.stderr)
            return
        _append([entry])


def _rules(checks: list[dict], hits: list[dict]) -> None:
    """Print each rule's runs beside its fires."""
    runs: Counter[str] = Counter(rule for entry in checks for rule in entry.get("rules", []))
    fires: Counter[str] = Counter(hit["rule"] for hit in hits)
    fired_in = Counter(rule for rule, run in {(hit["rule"], hit.get("run", "")) for hit in hits} if run)
    last: dict[str, str] = {}
    for hit in hits:
        last[hit["rule"]] = max(last.get(hit["rule"], ""), hit["at"])
    print(f"{'rule':22} {'runs':>5} {'fired in':>8} {'hits':>5}  last hit")
    for rule in sorted(set(runs) | set(fires), key=lambda rule: (-fires[rule], rule)):
        ran = f"{runs[rule]:5}" if runs[rule] else "    -"
        print(f"{rule:22} {ran} {fired_in[rule]:8} {fires[rule]:5}  {last.get(rule, '')[:10] or 'never'}")
    loose = sum(1 for hit in hits if not hit.get("run"))
    if loose:
        print(f"{loose} hit(s) name no run: logged before runs were, or by a tool that logs its hits alone.")


def _links(joined: Links) -> None:
    """Print each kind of link between the gate log's records that could not be made, when there is one."""
    unlinked = Counter(why for _, why in joined.unlinked)
    unparented = Counter(why for why in joined.unparented)
    said = [
        (unlinked[NO_RECORD], "hit(s) name a check run that no record has"),
        (unlinked[TWO_RECORDS], "hit(s) name a check run that two different records have"),
        (len(joined.short), "check run(s) count a number of hits other than the hits that name them"),
        (unparented[NO_RECORD], "check run(s) name a verify run that no record has"),
        (unparented[TWO_RECORDS], "check run(s) name a verify run that two different records have"),
    ]
    for count, what in said:
        if count:
            print(f"{count} {what}.")


def _attempts(verifies: list[dict]) -> dict[str, list[int]]:
    """Per tool, the failures in each attempt, as the docstring counts one; an attempt still open is last."""
    passed: set[str] = set()
    failing: Counter[tuple[str, str]] = Counter()
    closed: dict[str, list[int]] = {}
    for entry in verifies:
        key = (entry["tool"], entry.get("branch", ""))
        if entry["result"] == UNFINISHED or entry.get("tree", "") in passed:
            continue
        if entry["result"] == "pass":
            passed.add(entry["tree"])
            closed.setdefault(entry["tool"], []).append(failing.pop(key, 0))
        else:
            failing[key] += 1
    for (tool, _branch), failures in sorted(failing.items()):
        closed.setdefault(tool, []).append(failures)
    return closed


def _verify(verifies: list[dict]) -> None:
    """Print verify's steps, then its runs and first-pass rate per tool."""
    ran: Counter[str] = Counter(step["name"] for entry in verifies for step in entry.get("steps", []))
    stopped: Counter[str] = Counter(entry["stopped"] for entry in verifies if entry.get("stopped"))
    print(f"\n{'verify step':22} {'runs':>5} {'stopped':>8}")
    for step in ran:
        print(f"{step:22} {ran[step]:5} {stopped[step]:8}")
    attempts = _attempts(verifies)
    print(f"\n{'verify by tool':22} {'runs':>5} {'passed':>8} {'attempts':>9} {'first time':>11}")
    for tool in sorted({entry["tool"] for entry in verifies}):
        mine = [entry for entry in verifies if entry["tool"] == tool]
        passes = sum(entry["result"] == "pass" for entry in mine)
        tried = attempts.get(tool, [])
        first = sum(failures == 0 for failures in tried)
        rate = f"{first} ({first * 100 // len(tried)}%)" if tried else "-"
        print(f"{tool:22} {len(mine):5} {passes:8} {len(tried):9} {rate:>11}")


def _counts(title: str, counts: Counter[str], failed: Counter[str] | None = None) -> None:
    """Print one tool's counts under a title, the largest first."""
    for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        bad = f"  failed {failed[name]}" if failed is not None and failed[name] else ""
        print(f"  {title:9} {name or '(no name)':34} {count:5}{bad}")


def sessions() -> int:
    records = entries(SESSIONS)
    if not records:
        print("no session has been recorded yet")
        return 0
    for tool in sorted({entry["tool"] for entry in records}):
        mine = [entry for entry in records if entry["tool"] == tool]
        started = [entry for entry in mine if entry["kind"] == "session" and entry.get("phase") == "start"]
        print(f"{tool}: {len(started)} session(s)")
        _counts("model", Counter(entry.get("model") or "not given" for entry in started))
        _counts("skill", Counter(entry["name"] for entry in mine if entry["kind"] == "skill"))
        spawned = [entry for entry in mine if entry["kind"] == "subagent" and entry.get("phase") == "start"]
        _counts("subagent", Counter(entry.get("agent_type") or "not given" for entry in spawned))
        calls = [entry for entry in mine if entry["kind"] == "tool"]
        ended = {(entry["session"], entry["call"]): entry for entry in calls if entry["phase"] == "end"}
        # A tool that sends a start for every call shows a call that never ended; one that sends ends alone
        # shows its failures in the end.
        open_ended = {(e["session"], e["call"]): e for e in calls if e["phase"] == "start"}
        every = {**open_ended, **ended}
        failed = Counter(e["name"] for e in every.values() if e["phase"] == "start" or e.get("result") == "failed")
        _counts("call", Counter(entry["name"] for entry in every.values()), failed)
        # What tools/hook.py's guard said of a call before it ran: `gate` is its word, and a refusal names its rule.
        said = [entry for entry in calls if entry.get("gate")]
        _counts("guard", Counter(f"{entry['gate']}: {entry.get('rule') or entry.get('name', '')}" for entry in said))
    return 0


def tally() -> int:
    records = entries()
    if not records:
        print("no gate has run yet")
        return 0
    # A line with no kind is from the file that held hits alone, and names its tool under `agent`.
    hits = [entry for entry in records if entry.get("kind", "hit") == "hit"]
    # A run's record copied field for field is one run in the rules' and verify's counts (Tyler, 2026-12-18).
    kept = _once(entry for entry in records if entry.get("kind") in ("check", "verify"))
    _rules([entry for entry in kept if entry["kind"] == "check"], hits)
    _links(links(records))
    verifies = [entry for entry in kept if entry["kind"] == "verify"]
    for focused in (False, True):
        runs = [entry for entry in verifies if bool(entry.get("focused")) == focused]
        if runs:
            if focused:
                print("\nFocused checks only (excluded from full verification above)")
            _verify(runs)
    unnamed = sum(1 for entry in records if entry.get("tool", entry.get("agent") or UNNAMED) == UNNAMED)
    print(f"\n{unnamed} of {len(records)} records name no tool.")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--path"]:
        print(log_path())
        sys.exit(0)
    sys.exit(sessions() if sys.argv[1:] == ["--sessions"] else tally())
