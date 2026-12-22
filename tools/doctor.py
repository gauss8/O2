"""doctor: the state of this checkout and this machine, and what needs doing before work starts.

Usage, from the repo root:
    python tools/doctor.py              fetch from origin, then report
    python tools/doctor.py --no-fetch   report from what is already here; nothing touches the network
    python tools/doctor.py --parallel   the parallel view, on demand, for the main agent that coordinates leads:
                                        each worktree's issue, branch, agents, blockers, claims and touched paths,
                                        and each path two worktrees touch. It fetches first and asks GitHub
    python tools/doctor.py --parallel --no-fetch
                                        the same from what is already here: no fetch and no GitHub. The two
                                        flags are taken in this order alone: tools/hook.py lets a `reader` run
                                        doctor when its first argument is `--no-fetch`, and the view writes a cache

Each line starts with a mark:
    !!   needs action before work goes on; any one makes the exit code 1
    --   a lead: clutter, or something worth knowing; it never changes the exit code
         (no mark) a fact

What it looks at:
    checkout   the branch, what is not committed, how far it is from origin/main and from its upstream, and
               any tracked file that .gitignore names
    hooks      git is pointed at tools/hooks, and each hook there can run on any clone
    branches   local branches and worktrees that origin/main already holds, or whose upstream is gone. The main
               worktree is never listed. A branch origin/main holds that a worktree has checked out is not
               listed apart: that worktree's line speaks for it. A worktree origin/main holds that has
               uncommitted changes is a `--` line, since they may be another lead's work; a clean one reads
               that it is locked, or else that it can go, unless a lead has just started
    sessions   each other session, a worker aside, whose hooks reported in the last ten minutes: its CLI, its
               model, each worktree its records of those minutes name, the newest first, and how long ago.
               The session log (tools/gatelog.py) is one for every worktree, so a session shows wherever
               doctor runs. A record names the worktree its session runs in and the one its call was
               aimed at (tools/hook.py); which worktree a shell command changed is not known, so the line
               is a lead everywhere. A session that has ended and not started again is not named, and
               a worktree it named only before that end is left out. Antigravity has no hook for an end,
               and a session that was killed reports none: each shows until its ten minutes are up. So
               does a Codex session until Tyler has reviewed the `SessionEnd` entry of `.codex/hooks.json`
               in Codex's `/hooks` screen. A worktree is named "this worktree", "the main worktree", or by
               its path under the main worktree; a session whose records name none is live "in this
               repository". With no other live session, a fact line says that none is live. Run from a
               terminal that names no CLI, doctor leaves no session out
    tools      every pinned tool (tools/pins.py); with the network, that gh is signed in; each vendor's CLI
    verify     whether the tree as it stands is the one verify last passed
    review     whether the tree as it stands is the one the review last stamped, or needs no review

doctor reports and removes nothing: a branch or worktree it calls clutter is Tyler's to delete. Apart from
the fetch and the parallel view's cache it changes nothing. It is a report, not a gate: verify and the review
stamp decide whether a tree is fit to push.

The parallel view (#318; Tyler, 2026-12-21) shows what parallel leads are doing, for the main agent to decide
from: it schedules, enforces and resolves nothing, which is #106's and #277's. Its exit code is 0 whatever it
shows, and none of its lines is `!!`: a missing observation grants nothing and blocks nothing. It prints a block
for each worktree git lists, the main one among them, and then the shared paths:

    issue      NN for a worktree at `local/wt/NN`, else the NN of a branch named `NN-short-name`, else none.
               Each `local/wt/NN` worktree is issue NN's assignment while git lists it
    branch     the branch it has checked out, and where it left origin/main. A worktree whose folder is gone
               is said to be, and nothing else of it is observed
    agents     each agent of the session log, a worker aside, that a record names the worktree for since the
               worktree was made (the time of a linked worktree's `.git` file): by a call aimed at a path
               there (`target_worktree`), or, for a worktree other than the main one, by a session that runs
               there (`worktree`). Every agent's working folder is the main worktree, so that one is named by
               aimed calls alone (Tyler, 2026-12-21). Its CLI, its type (`lead`, `builder`, `doc-keeper`,
               `reader`, `session` for a session's own records, or none known: a type is taken from any record
               of the agent that gives one), its model, and its state, from its last record of any worktree:
               live within LIVE, else quiet since then, or ended: its own end is recorded, nothing of it came
               more than LATE after, and it has not started again; or, for a native subagent, its session ended
               so, which Claude Code reports with no end for the subagent (Tyler, 2026-12-21). The live ones are
               listed, and the newest QUIET_SHOWN of the rest; the others are counted by type. A quiet or ended
               agent is a `--` line, and neither state frees the worktree's issue or its paths
    blocked by GitHub's `blockedBy` for the issue, with each blocker's state, and the issue's own state when it
               is closed, kept in the cache with when it was fetched and shown with that time. Asked again
               when older than LIVE, outside the cache's lock, each `gh` held to GH_WAIT. An answer older than
               LIVE is shown stale; with none, `unknown`; never `none` unless GitHub said so
    claims     `none recorded` until #106 keeps claims (Tyler, 2026-12-21)
    touched    each path that differs in the worktree from where its HEAD left origin/main: committed, staged,
               not staged or not tracked (and not ignored); a rename is both its paths. Read from git on every
               run, at the time the view's first line gives. `unknown` when git cannot say, never none

A shared path is one touched in two worktrees. A pair's edits are disjoint only when both left origin/main at
one commit, both modified the file (not added, deleted or binary), and the line ranges `git diff -U0` gives on
the side of that commit, for the working tree and for the index, neither overlap nor touch: a range that changes
no line is a point between two lines, and touches both. Any other pair is `overlapping, or not known to be
disjoint`, a `--` line.

The cache, `o2-parallel.sqlite` beside the logs, may be deleted at any time: git, the session log and GitHub are
the record. It holds, for each session log file, how far it was read and a digest of its first bytes and its
last bytes before that point, as the reads index of tools/dispatch.py holds one; what those lines say of each
agent and of each worktree it named, by file; and each issue's last answer from GitHub. A file cut short or
written over is read again from its start; a file gone is forgotten; a last line with no LF and the spools are
read on each run and never kept, the spools before the log, so that a record a sweep moves meanwhile is read in
the log. What was recorded, before git listed the worktrees, of a worktree it no longer lists, and the answers,
fetched before it, for an issue no listed worktree has, are deleted: when git cannot list the worktrees, nothing
is. A session log file that cannot be read keeps what the cache held of it, and a `--` line says so; a kept answer
that does not read is no answer. Of two answers for
one issue, the cache keeps the one that came later, whichever run writes last. A cache made by code
that decides its rows another way (`_parallel_stamp()`) is emptied and made again, so worktrees whose tools differ
can share the file. One process refreshes it at a time: another waits dispatch.INDEX_WAIT, then reads directly
from the logs, starting from a copy of what the file last held, and says so on the last line. So does a run
that cannot write the file; a file that is no database is deleted and made again, once. No run retries, loops
or waits on another past that.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent / "check")]

import commits  # noqa: E402
import dispatch  # noqa: E402
import gatelog  # noqa: E402
import launch  # noqa: E402
import pins  # noqa: E402
import review  # noqa: E402
import verify  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HOOKS = "tools/hooks"
REQUIRED_HOOKS = ("commit-msg", "pre-push", "reference-transaction")
MAIN = "origin/main"
# A session is live when its hooks last reported within this many seconds: a lead reading a long answer, or
# waiting on Tyler, is quiet for minutes at a time.
LIVE = 600
# A record this many seconds or fewer after a session's end is that session's own, written late: a hook
# that ran in the background as the session closed.
LATE = 5
ACT, LEAD, FACT = "!!", "--", "  "
Line = tuple[str, str]
# The parallel view's cache, beside the logs.
PARALLEL = "o2-parallel.sqlite"
# The seconds one `gh` call may take before the view counts it as no answer.
GH_WAIT = 30
# How many agents of a worktree that are neither live nor counted alone the view lists, the newest first.
QUIET_SHOWN = 3
# How much of a session log a refresh reads at once.
CHUNK = 4 * 1024 * 1024
# A worktree for issue NN, by its path under the main worktree.
ISSUE_FOLDER = re.compile(r"local/wt/(\d+)")
# A hunk's header in `git diff -U0`: where it starts on the old side, and how many lines it spans there.
HUNK = re.compile(rb"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@", re.MULTILINE)


def git(*args: str, cwd: Path | None = None) -> str | None:
    """What a git command printed, less the newline that ends it, or None if git refused it. It runs in `cwd`, or
    in ROOT, read at the call, so that a test can point it elsewhere."""
    try:
        done = launch.run(
            ["git", *args], cwd=cwd or ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
    except OSError:  # the folder it is to run in is gone, as a worktree removed while doctor runs
        return None
    return done.stdout.rstrip("\r\n") if done.returncode == 0 else None


def plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def minute(stamp: str) -> str:
    """A recorded time to the minute, as a line prints it."""
    return str(stamp)[:16].replace("T", " ")


def holds(ancestor: str, descendant: str) -> bool:
    """Whether `descendant` already contains the commit `ancestor`."""
    return git("merge-base", "--is-ancestor", ancestor, descendant) is not None


def checkout() -> Iterable[Line]:
    branch = git("symbolic-ref", "-q", "--short", "HEAD")
    if branch is None:
        yield ACT, f"HEAD is detached at {git('rev-parse', '--short', 'HEAD')}: no branch holds a commit made here"
    else:
        yield FACT, f"on {branch}"

    staged = changed = untracked = 0
    fields = (git("status", "--porcelain", "-z") or "").split("\0")
    skip = False
    for field in fields:
        if skip or len(field) < 3:
            skip = False
            continue
        index, tree = field[0], field[1]
        skip = index in "RC"  # a rename or copy is followed by the path it came from
        if index == "?":
            untracked += 1
            continue
        staged += index != " "
        changed += tree != " "
    if staged or changed or untracked:
        yield FACT, f"not committed: {staged} staged, {changed} changed, {untracked} untracked"
    else:
        yield FACT, "nothing uncommitted"

    counts = git("rev-list", "--left-right", "--count", f"{MAIN}...HEAD")
    if counts is None:
        yield LEAD, f"{MAIN} is not known here, so nothing below is measured against it: fetch first"
    else:
        behind, ahead = (int(part) for part in counts.split())
        yield FACT, f"{plural(ahead, 'commit')} ahead of {MAIN}, {behind} behind"
        if behind and branch == "main":
            yield ACT, f"main is {behind} behind {MAIN}: bring it up to date before starting work"
        elif behind:
            yield ACT, (
                f"this branch does not hold {MAIN}'s head: a squash from it would put a tree on main that verify "
                "never saw. Bringing main in is Tyler's word"
            )

    if branch is not None:
        upstream = git("rev-parse", "--abbrev-ref", f"{branch}@{{upstream}}")
        if upstream is None:
            yield FACT, "no upstream: this branch has not been pushed"
        else:
            unpushed = git("rev-list", "--count", f"{upstream}..HEAD")
            if unpushed and unpushed != "0":
                yield FACT, f"{plural(int(unpushed), 'commit')} not pushed to {upstream}"

    for path in (git("ls-files", "-ci", "--exclude-standard") or "").splitlines():
        yield ACT, f"{path} is tracked, and .gitignore names it: the repository is public"


def hooks() -> Iterable[Line]:
    wired = git("config", "--get", "core.hooksPath")
    if wired != HOOKS:
        yield ACT, f"git runs hooks from {wired or 'its default folder'}: run `git config core.hooksPath {HOOKS}`"
    modes = {}
    for row in (git("ls-files", "-s", HOOKS) or "").splitlines():
        meta, _, path = row.partition("\t")
        modes[path] = meta.split()[0]
    for name in REQUIRED_HOOKS:
        if not (ROOT / HOOKS / name).is_file():
            yield ACT, f"{HOOKS}/{name} is missing"
    faults = 0
    for path in sorted({*modes, *(f"{HOOKS}/{name}" for name in REQUIRED_HOOKS)}):
        file = ROOT / path
        if not file.is_file():
            continue
        if b"\r" in file.read_bytes():
            faults += 1
            yield ACT, f"{path} has CR line endings: sh cannot run it"
        if path not in modes:
            faults += 1
            yield LEAD, f"{path} is not tracked yet: add it as executable, `git add --chmod=+x {path}`"
        elif modes[path] != "100755":
            faults += 1
            yield ACT, f"{path} is not executable in the index: `git update-index --chmod=+x {path}`"
    if wired == HOOKS and not faults:
        yield FACT, f"git runs {', '.join(REQUIRED_HOOKS)} from {HOOKS}"


def worktrees(listing: str | None = None) -> list[dict[str, str]]:
    """Each worktree git lists, the main one first: its folder under `worktree`, then what else git says of it.
    From `listing`, what `git worktree list --porcelain` printed, when the caller has it."""
    blocks = (listing if listing is not None else git("worktree", "list", "--porcelain") or "").split("\n\n")
    found = [dict(line.partition(" ")[::2] for line in block.splitlines()) for block in blocks]
    return [entry for entry in found if "worktree" in entry]


def branches() -> Iterable[Line]:
    known = git("rev-parse", "--verify", "-q", MAIN) is not None
    current = git("symbolic-ref", "-q", "--short", "HEAD")
    listed = worktrees()
    # A branch a worktree has checked out is that worktree's, and its line below speaks for both: a lead's
    # branch holds nothing origin/main lacks until the commit at the end of its build.
    held = {entry.get("branch", "").removeprefix("refs/heads/") for entry in listed}
    clutter = 0
    rows = git("for-each-ref", "refs/heads", "--format=%(refname:short)%00%(upstream:track)") or ""
    for row in rows.splitlines():
        name, _, track = row.partition("\0")
        if name in ("main", current):
            continue
        if known and holds(name, MAIN):
            if name in held:
                continue
            clutter += 1
            yield LEAD, f"branch {name} is in {MAIN}: it can go"
        elif track == "[gone]":
            clutter += 1
            yield LEAD, f"branch {name}: its upstream is gone, so it was squashed into main or deleted. Check first"

    here = ROOT.resolve()
    for entry in listed[1:]:  # the first is the main worktree, which is never clutter
        folder = Path(entry["worktree"])
        if folder.resolve() == here:
            continue
        if "prunable" in entry:
            clutter += 1
            yield LEAD, f"worktree {folder} is gone from disk: `git worktree prune` forgets it"
        elif known and "HEAD" in entry and holds(entry["HEAD"], MAIN):
            clutter += 1
            status = git("status", "--porcelain", cwd=folder)
            if status is None:
                yield LEAD, f"worktree {folder} is in {MAIN}, and git could not say what is uncommitted there"
            elif status:
                # A lead builds each issue in a worktree of its own and commits at the end, so this is what
                # another lead's build looks like from here: a lead, and never this session's to act on.
                yield LEAD, (
                    f"worktree {folder} is in {MAIN} and has changes that are not committed: another lead's "
                    "work, if one is building there. Leave it as it is"
                )
            elif "locked" in entry:
                yield LEAD, f"worktree {folder} is in {MAIN} and locked"
            else:
                yield LEAD, (
                    f"worktree {folder} is in {MAIN} with nothing uncommitted: it can go, unless a lead has "
                    "just started in it"
                )
    if not clutter:
        yield FACT, "no branch or worktree to clear"


def recent(now: float) -> dict[tuple[str, str], tuple[float, str, list[str]]]:
    """Each session that is not a worker, reported within LIVE and has not ended since.

    Its CLI and id, to its last time, its model, and the worktrees its records within LIVE name, newest first.
    A session has ended when its end is recorded, it has not started again since, and no record of it is
    more than LATE newer than that end.
    """
    # The log of each month those seconds fall in, read whole: other sessions and workers write to it too,
    # so no tail of a fixed size is sure to hold a quiet session's last record.
    months = sorted({time.strftime("%Y-%m", time.localtime(at)) for at in (now - LIVE, now)})
    logs = [gatelog.log_dir() / gatelog.SESSIONS.format(month=month) for month in months]
    # A record the git directory refused waits in its worktree's spool, among that worktree's gate records.
    # The spools are read first: a record that a sweep moves meanwhile is then in the log when it is read.
    spools = [Path(entry["worktree"]) / gatelog.SPOOL for entry in worktrees()]
    last: dict[tuple[str, str], float] = {}
    ended: dict[tuple[str, str], float] = {}
    starts: dict[tuple[str, str], list[float]] = {}
    where: dict[tuple[str, str], dict[str, float]] = {}
    models: dict[tuple[str, str], tuple[float, str]] = {}
    for path in spools + logs:
        # A file that is not there is passed over by the reader: no spool waits, or this month has no log yet.
        try:
            read = gatelog.read([path], "doctor")
        except OSError:
            if path in logs:
                raise
            continue  # a spool that cannot be read hides what waits in it, and nothing the log holds
        for entry in read:
            try:
                at, key = float(entry["t"]), (str(entry["tool"]), str(entry["session"]))
                worker, own = entry.get("worker"), not entry.get("agent")
                model = str(entry.get("model") or "")
                phase = entry.get("phase") if entry.get("kind") == "session" and own else None
                folders = [entry.get(name) for name in ("worktree", "target_worktree")]
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                continue  # a gate's record in a spool, or a time that is no number
            if worker or not math.isfinite(at):
                continue
            # A CLI may name its model at a session's start alone, so the newest record that has one
            # gives it: a record of the session itself, since a native subagent's names its own model.
            if model and own and at >= models.get(key, (at, ""))[0]:
                models[key] = (at, model)
            if phase == "end":
                ended[key] = max(ended.get(key, at), at)
            elif phase == "start":
                starts.setdefault(key, []).append(at)
            if now - at <= LIVE:
                last[key] = max(last.get(key, at), at)
                named = where.setdefault(key, {})
                for folder in folders:
                    if folder and isinstance(folder, str):
                        named[folder] = max(named.get(folder, at), at)
    found = {}
    for key, at in last.items():
        since = -math.inf
        if key in ended:
            end = ended[key]
            # A session that was resumed reports its start again. Were that record lost, its later ones
            # still show it: naming a session that has gone is the safe side to err on.
            again = [start for start in starts.get(key, []) if start > end]
            if at <= end + LATE and not again:
                continue
            # What it named before it ended, or in a record written late, is not where it is since.
            since = min(again) if again else end + LATE
        named = {folder: seen for folder, seen in where[key].items() if seen >= since}
        found[key] = (at, models.get(key, (at, ""))[1], sorted(named, key=lambda folder: -named[folder]))
    return found


def placed(folders: list[str]) -> str:
    """The worktrees a session's records name, as a line says them: each by its path under the main worktree."""
    listed = worktrees()
    main = Path(listed[0]["worktree"]).resolve() if listed else None
    here = ROOT.resolve()
    names = []
    for folder in folders:
        path = Path(folder)
        if path == here:
            names.append("this worktree")
        elif path == main:
            names.append("the main worktree")
        elif main is not None and path.is_relative_to(main):
            names.append(path.relative_to(main).as_posix())
        else:
            names.append(path.as_posix())
    if not names:
        return "this repository"
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def sessions() -> Iterable[Line]:
    try:
        now = time.time()
        found = recent(now)
    except OSError as error:
        yield LEAD, f"could not read the session log, so another live session would not show here ({error})"
        return
    me = gatelog.who()
    found.pop((me["tool"], me["session"]), None)
    for (tool, _session), (at, model, folders) in sorted(found.items(), key=lambda item: -item[1][0]):
        ago = max(0, int(now - at) // 60)
        yield LEAD, (
            f"a {tool} session{f' ({model})' if model else ''} is live in {placed(folders)}: it last reported "
            f"{plural(ago, 'minute')} ago. A change you did not make, in any worktree, may be its: do not edit "
            "it, stash it or switch its branch"
        )
    if not found:
        yield FACT, f"no other session is live: none has reported in the last {LIVE // 60} minutes and not ended since"


def tools(network: bool) -> Iterable[Line]:
    with contextlib.redirect_stdout(io.StringIO()):
        problems = pins.faults()
    for problem in problems:
        yield ACT, problem
    if not problems:
        yield FACT, "every pinned tool is at its pin"

    env = pins.environment()
    gh = shutil.which("gh", path=env["PATH"])
    if gh is None:
        yield ACT, "gh is not installed: the to-dos are GitHub issues"
    elif network:
        try:
            signed_in = launch.run([gh, "auth", "status"], capture_output=True, timeout=60).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            signed_in = False
        if not signed_in:
            yield ACT, "gh is not signed in: run `gh auth login`"
        else:
            yield FACT, "gh is signed in"

    for vendor, program in dispatch.CLI.items():
        if shutil.which(program, path=env["PATH"]) is None:
            yield LEAD, f"{program} is not installed: no {vendor} model can be dispatched"


def verified() -> Iterable[Line]:
    try:
        record = verify.recorded()
        tree = verify.working_tree()
    except (OSError, subprocess.CalledProcessError) as error:
        yield LEAD, f"could not tell whether this tree has passed verify ({error})"
        return
    if (not record or record[0] != tree) and tree in verify.review_trees():
        yield FACT, "focused checks passed on this tree. Full verification pending at pre-push."
    elif record is None:
        yield LEAD, "no pass here yet: run `python tools/verify.py --focused` before review"
    elif record[0] == tree:
        yield FACT, f"this tree passed verify at {minute(record[2])}"
    else:
        yield LEAD, f"the tree has changed since verify last passed, at {minute(record[2])}"


def reviewed() -> Iterable[Line]:
    fork = git("merge-base", MAIN, "HEAD")
    try:
        # With no fork to measure from, no stamp stands: a stamp names the base its review measured from.
        key, base = review.key_of(verify.working_tree()), review.key_of(fork) if fork else ""
        how, held = review.standing(key, base)
    except (OSError, subprocess.CalledProcessError) as error:
        yield LEAD, f"could not tell whether this tree has its review stamp ({error})"
        return
    outside = f"outside {review.UNREVIEWED}/"
    if fork is None:
        has = "has no review stamp"
        if how == review.STALE:
            has = "has a stamp for another tree"
            if held["key"] == key:
                has = "has a stamp for this tree, which stands only from the base its review measured from"
        yield LEAD, (
            f"could not tell whether this tree needs a review: where HEAD left {MAIN} is not known here. It {has}"
        )
    elif how == review.UNOWED:
        yield FACT, f"nothing {outside} differs from where this branch left {MAIN}: a push needs no review"
    elif how == review.STAMPED:
        yield FACT, f"this tree has its review stamp, written at {minute(held['at'])}"
    elif how == review.STALE:
        yield LEAD, (
            f"{review.stale_why(held, key, base)}. It was stamped at {minute(held['at'])}: a push needs "
            "`python tools/review.py`"
        )
    else:
        yield LEAD, "a push needs a review stamp: `python tools/review.py`, after verify --focused"


def clock(at: float) -> str:
    """A time in seconds since the epoch, to the minute, as a line prints it; one no calendar holds, as seconds."""
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(at))
    except (OverflowError, OSError, ValueError):
        return f"{at:.0f} s after the epoch"


def folder_key(folder: str) -> str:
    """A worktree's folder as the view compares it: records and git spell one folder in more than one way."""
    return os.path.normcase(os.path.normpath(folder))


class Worktree:
    """One worktree as the parallel view observes it from git."""

    def __init__(self, entry: dict[str, str], main: Path | None) -> None:
        self.folder = Path(entry["worktree"])
        self.key = folder_key(entry["worktree"])
        self.main = main is not None and self.folder.resolve() == main
        self.gone = "prunable" in entry or not self.folder.is_dir()
        self.branch = entry.get("branch", "").removeprefix("refs/heads/")
        self.head = entry.get("HEAD", "")
        under = None
        if main is not None and not self.main:
            with contextlib.suppress(ValueError):
                under = self.folder.resolve().relative_to(main).as_posix()
        self.name = "the main worktree" if self.main else (under or self.folder.as_posix())
        named = ISSUE_FOLDER.fullmatch(under or "")
        self.issue = int(named[1]) if named else commits.issue_of(self.branch)
        # Records before a linked worktree was made are of another worktree that had its folder. The main
        # worktree's `.git` is the git directory, whose time every write moves, so it gives no such time.
        self.made = -math.inf
        if not self.main:
            with contextlib.suppress(OSError):
                self.made = (self.folder / ".git").stat().st_mtime
        self.fork: str | None = None
        # Each touched path, by its status against the fork: M, A, D, T, or ? for a file git does not track.
        self.touched: dict[str, str] | None = None
        if not self.gone:
            self.fork = git("merge-base", MAIN, "HEAD", cwd=self.folder)
            self.touched = touched(self.folder, self.fork) if self.fork else None

    def title(self) -> str:
        return f"#{self.issue} {self.name}" if self.issue is not None and not self.main else self.name


def touched(folder: Path, fork: str) -> dict[str, str] | None:
    """Each path that differs in the worktree at `folder` or in its index from the commit `fork`, by its status, or
    None when git cannot say. A rename is its two paths: `--no-renames`. Read with `-z`, so no path is quoted."""
    # The working tree's, then the index's: a change staged and then undone in the file is still to be committed.
    changed = [git("diff", "--no-renames", "--name-status", "-z", *how, fork, cwd=folder) for how in ([], ["--cached"])]
    others = git("ls-files", "--others", "--exclude-standard", "-z", cwd=folder)
    if None in changed or others is None:
        return None
    found: dict[str, str] = {}
    for listing in changed:
        fields = (listing or "").split("\0")
        for status, path in zip(fields[0::2], fields[1::2], strict=False):
            if path:
                found.setdefault(path, status[:1])
    for path in others.split("\0"):
        if path:
            found[path] = "?"
    return found


def hunks(folder: Path, fork: str, path: str) -> list[tuple[float, float]] | None:
    """The line ranges a modified file's edits span on the side of `fork`, in the working tree and in the index, or
    None when git gives none it can read.

    A range that changes no line on that side, an insertion after line N, is the point N + 0.5, between the two
    lines it touches."""
    ranges = []
    for how in ([], ["--cached"]):
        try:
            done = launch.run(
                ["git", "diff", *how, "-U0", "--no-renames", "--no-ext-diff", "--no-color", fork, "--", path],
                cwd=folder,
                capture_output=True,
            )
        except OSError:  # its worktree was removed while the view ran
            return None
        if done.returncode != 0 or b"\nBinary files " in done.stdout or b"\nGIT binary patch" in done.stdout:
            return None
        for start, count in HUNK.findall(done.stdout):
            first, span = int(start), 1 if count == b"" else int(count)
            ranges.append((first + 0.5, first + 0.5) if span == 0 else (float(first), float(first + span - 1)))
    return ranges or None


def apart(one: list[tuple[float, float]], other: list[tuple[float, float]]) -> bool:
    """Whether no range of `one` overlaps or touches a range of `other`: two that are a line or less apart touch."""
    return all(low > high_b + 1 or low_b > high + 1 for low, high in one for low_b, high_b in other)


def github(number: int) -> dict | None:
    """GitHub's answer for issue `number`: its state, and each issue blocking it with that one's state; or None
    when gh is missing, fails or does not answer within GH_WAIT."""
    program = shutil.which("gh", path=pins.environment()["PATH"])
    if program is None:
        return None
    try:
        done = launch.run(
            [program, "issue", "view", str(number), "--json", "number,state,blockedBy"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=GH_WAIT,
        )
        held = json.loads(done.stdout) if done.returncode == 0 else None
        blockers = sorted([int(node["number"]), str(node["state"])] for node in held["blockedBy"]["nodes"])
        return {"state": str(held["state"]), "blocked_by": blockers}
    except (OSError, ValueError, subprocess.TimeoutExpired, KeyError, TypeError):
        return None


# What one session log's lines say: for each worktree a record names, by how it names it (`target` or `cwd`),
# and each agent (its CLI, session and agent id, "" for the session's own records), the first and last time; and
# for each agent, its type, its model and when that was given, its first and last time, and its last start and end.
Seen = dict[tuple[str, str, str, str, str], list[float]]
Agents = dict[tuple[str, str, str], dict]


def fold(entry: dict, seen: Seen, agents: Agents) -> None:
    """Add one record of the session log to what the view knows. A worker's record and any that is no hook's
    record of a session are passed over."""
    try:
        at, tool, session = float(entry["t"]), str(entry["tool"]), str(entry["session"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return
    if entry.get("worker") or entry.get("source") != "hook" or not math.isfinite(at):
        return
    agent = str(entry.get("agent") or "")
    row = agents.setdefault(
        (tool, session, agent),
        {"type": "", "model": "", "model_at": None, "first": at, "last": at, "start": None, "end": None},
    )
    row["first"], row["last"] = min(row["first"], at), max(row["last"], at)
    if entry.get("agent_type"):
        row["type"] = str(entry["agent_type"])
    if entry.get("model") and (row["model_at"] is None or at >= row["model_at"]):
        row["model"], row["model_at"] = str(entry["model"]), at
    if entry.get("kind") == ("subagent" if agent else "session") and entry.get("phase") in ("start", "end"):
        phase = str(entry["phase"])
        row[phase] = at if row[phase] is None else max(row[phase], at)
    for how, field in (("target", "target_worktree"), ("cwd", "worktree")):
        folder = entry.get(field)
        if folder and isinstance(folder, str):
            times = seen.setdefault((folder_key(folder), how, tool, session, agent), [at, at])
            times[0], times[1] = min(times[0], at), max(times[1], at)


def merged(into: tuple[Seen, Agents], add: tuple[Seen, Agents]) -> None:
    """Add what one part of the logs says to what another says: either may be read first."""
    seen, agents = into
    for key, (first, last) in add[0].items():
        times = seen.setdefault(key, [first, last])
        times[0], times[1] = min(times[0], first), max(times[1], last)
    for key, row in add[1].items():
        held = agents.setdefault(key, dict(row))
        if held is row:
            continue
        held["first"], held["last"] = min(held["first"], row["first"]), max(held["last"], row["last"])
        held["type"] = held["type"] or row["type"]
        if row["model_at"] is not None and (held["model_at"] is None or row["model_at"] >= held["model_at"]):
            held["model"], held["model_at"] = row["model"], row["model_at"]
        for phase in ("start", "end"):
            if row[phase] is not None:
                held[phase] = row[phase] if held[phase] is None else max(held[phase], row[phase])


AGENT_FIELDS = ("type", "model", "model_at", "first", "last", "start", "end")


def _parallel_tables(db: sqlite3.Connection, stamp: str) -> None:
    """Make the cache's tables, unless the file holds them as made under the digest `stamp`."""
    if db.execute("SELECT count(*) FROM sqlite_master WHERE name = 'made'").fetchone()[0]:
        if db.execute("SELECT stamp FROM made").fetchall() == [(stamp,)]:
            return
    for table in ("made", "files", "seen", "agents", "blockers"):
        db.execute(f"DROP TABLE IF EXISTS {table}")
    db.execute("CREATE TABLE made (stamp TEXT)")
    db.execute("INSERT INTO made VALUES (?)", (stamp,))
    db.execute("CREATE TABLE files (file INTEGER PRIMARY KEY, name TEXT UNIQUE, done INTEGER, guard BLOB)")
    db.execute(
        "CREATE TABLE seen (file INTEGER, worktree TEXT, how TEXT, tool TEXT, session TEXT, agent TEXT,"
        " first REAL, last REAL)"
    )
    db.execute(
        "CREATE TABLE agents (file INTEGER, tool TEXT, session TEXT, agent TEXT, type TEXT, model TEXT,"
        " model_at REAL, first REAL, last REAL, start REAL, end REAL)"
    )
    db.execute("CREATE TABLE blockers (issue INTEGER PRIMARY KEY, answer TEXT, fetched REAL)")


def _parallel_stamp() -> str:
    """A digest of what decides the cache's rows, as this worktree's tools hold them: the decoder, the fold, the
    refresh and the tables. A cache with another digest is emptied and made again."""
    deciding = (gatelog.located, gatelog._lines, folder_key, fold, merged, _file_rows, _refresh_sessions)
    deciding += (_parallel_tables, dispatch._guarded, dispatch._guard)
    return hashlib.sha256(b"\0".join([sys.version.encode(), *map(dispatch._source, deciding)])).hexdigest()


def _file_rows(db: sqlite3.Connection, file: int) -> tuple[Seen, Agents]:
    """What the cache holds of one session log file."""
    seen: Seen = {}
    for folder, how, tool, session, agent, first, last in db.execute(
        "SELECT worktree, how, tool, session, agent, first, last FROM seen WHERE file = ?", (file,)
    ):
        seen[(folder, how, tool, session, agent)] = [first, last]
    agents: Agents = {}
    for tool, session, agent, *values in db.execute(
        f"SELECT tool, session, agent, {', '.join(AGENT_FIELDS)} FROM agents WHERE file = ?", (file,)
    ):
        agents[(tool, session, agent)] = dict(zip(AGENT_FIELDS, values, strict=True))
    return seen, agents


def _refresh_sessions(db: sqlite3.Connection, paths: list[Path]) -> tuple[Seen, Agents, list[dict], list[str]]:
    """Bring the cache up to the session log's files, inside the caller's transaction, and give what they all say,
    with the records of each last line that no LF ends yet, which are kept in no table, and the name of each file
    that could not be read, whose rows stay as they were."""
    known = {name: (file, done, guard) for file, name, done, guard in db.execute("SELECT * FROM files")}
    names = {path.name for path in paths}
    for name, (file, _, _) in known.items():
        if name not in names:
            for table in ("files", "seen", "agents"):
                db.execute(f"DELETE FROM {table} WHERE file = ?", (file,))
    ends: list[dict] = []
    unread: list[str] = []
    for path in paths:
        file, done, guard = known.get(path.name, (None, 0, b""))
        began = done if file is not None else -1
        rejected = 0
        try:
            # Nothing is written to the cache until the file is read: a read that fails part-way changes nothing.
            with path.open("rb") as opened:
                head, tail = dispatch._guarded(dispatch.SESSION_LOG, opened, done)
                if file is not None and (
                    os.fstat(opened.fileno()).st_size < done or dispatch._guard(head, tail) != guard
                ):
                    # Cut short, written over, or another file under the name: nothing kept of it holds.
                    done, began, head, tail = 0, -1, b"", b""
                seen, agents = _file_rows(db, file) if file is not None and done else ({}, {})
                opened.seek(done)
                rest = b""
                while chunk := opened.read(CHUNK):
                    rest += chunk
                    whole = rest.rfind(b"\n") + 1
                    if not whole:
                        continue
                    lines, rest = rest[:whole], rest[whole:]
                    found, bad = gatelog.located(lines)
                    rejected += bad
                    for _, _, entry in found:
                        fold(entry, seen, agents)
                    done += whole
                    if len(head) < dispatch.GUARD_HEAD:
                        head = (head + lines[: dispatch.GUARD_HEAD])[: dispatch.GUARD_HEAD]
                    tail = (tail + lines)[-dispatch.GUARD_TAIL[dispatch.SESSION_LOG] :]
        except OSError:  # gone since it was listed, or held by another program: what is kept of it stays
            unread.append(path.name)
            continue
        gatelog.passed_over("doctor", path, rejected)
        if file is None:
            file = db.execute("INSERT INTO files (name, done) VALUES (?, 0)", (path.name,)).lastrowid
        if done != began:
            for table in ("seen", "agents"):
                db.execute(f"DELETE FROM {table} WHERE file = ?", (file,))
            db.executemany(
                "INSERT INTO seen VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(file, *key, first, last) for key, (first, last) in seen.items()],
            )
            db.executemany(
                "INSERT INTO agents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(file, *key, *(row[name] for name in AGENT_FIELDS)) for key, row in agents.items()],
            )
            db.execute("UPDATE files SET done = ?, guard = ? WHERE file = ?", (done, dispatch._guard(head, tail), file))
        ends += [entry for _, _, entry in gatelog.located(rest)[0]]
    whole: tuple[Seen, Agents] = ({}, {})
    for (file,) in db.execute("SELECT file FROM files").fetchall():
        merged(whole, _file_rows(db, file))
    return whole[0], whole[1], ends, unread


class Observed:
    """What the parallel view read through its cache, or directly."""

    def __init__(self) -> None:
        self.seen: Seen = {}
        self.agents: Agents = {}
        self.blockers: dict[int, tuple[dict, float]] = {}
        self.how = "read through the cache"
        # Each session log file that could not be read: what the cache held of it is shown, as it stood.
        self.unread: list[str] = []


def _answer(answer: object, when: object) -> tuple[dict, float] | None:
    """A kept answer from GitHub and when it came, or None when any part of it does not read as `github()` gives
    one: a cache is a file anyone can change."""
    try:
        held = json.loads(str(answer))
        state = held["state"]
        blockers = [(int(number), blocker) for number, blocker in held["blocked_by"]]
        at = float(when)  # type: ignore[arg-type]
    except (ValueError, TypeError, KeyError, OverflowError):
        return None
    if not isinstance(state, str) or not math.isfinite(at):
        return None
    if not all(isinstance(blocker, str) for _, blocker in blockers):
        return None
    return {"state": state, "blocked_by": [list(pair) for pair in blockers]}, at


def _cached_fetches(stamp: str) -> dict[int, float]:
    """When the cache last had GitHub's answer for each issue, read without waiting on a writer: {} when it cannot
    say, or holds tables made under another stamp than `stamp`, which the refresh will empty. Either only means
    each issue is asked again."""
    path = gatelog.log_dir() / PARALLEL
    if not path.is_file():
        return {}
    try:
        address = f"{path.resolve().as_uri()}?mode=ro"
        with contextlib.closing(sqlite3.connect(address, uri=True, timeout=dispatch.INDEX_WAIT)) as db:
            # One read transaction, so the stamp and the answers are of one state of the file.
            db.execute("BEGIN")
            if db.execute("SELECT stamp FROM made").fetchall() != [(stamp,)]:
                return {}
            rows = db.execute("SELECT issue, answer, fetched FROM blockers").fetchall()
            return {issue: read[1] for issue, answer, when in rows if (read := _answer(answer, when)) is not None}
    except sqlite3.Error:
        return {}


def _through_cache(work: Callable[[sqlite3.Connection], None], direct: bool = False) -> str:
    """Run `work` on the cache, in one transaction that one process at a time holds, and say how the view was read.

    When another process holds the file past dispatch.INDEX_WAIT, or this one cannot write it or commit to it,
    `work` runs on a copy in memory of what the file last held, and the file is left as it is. A file SQLite says
    is no database is deleted and made again, once. `direct` reads in memory from nothing, as a run with no cache would.
    """
    path = gatelog.log_dir() / PARALLEL
    last, why = None, "read directly: the cache could not be used"
    for again in (False, True):
        if direct:
            why = "read directly"
            break
        try:
            with contextlib.closing(dispatch._database(path)) as db:
                try:
                    db.execute("BEGIN IMMEDIATE")
                except sqlite3.OperationalError:
                    why = "read directly: another run held the cache"
                    with contextlib.suppress(sqlite3.Error):
                        db.execute("PRAGMA busy_timeout = 0")
                        last = db.serialize()
                    break
                try:
                    work(db)
                    db.execute("COMMIT")
                    return "read through the cache"
                except sqlite3.OperationalError:
                    # A commit that waited too long on another run's read, or a write the folder refused: the
                    # file holds what it held before, and the view is read from a copy of that.
                    with contextlib.suppress(sqlite3.Error):
                        db.execute("ROLLBACK")
                    why = "read directly: the cache could not be written"
                    with contextlib.suppress(sqlite3.Error):
                        db.execute("PRAGMA busy_timeout = 0")
                        last = db.serialize()
                    break
                except BaseException:
                    with contextlib.suppress(sqlite3.Error):
                        db.execute("ROLLBACK")
                    raise
        except sqlite3.DatabaseError as error:
            if dispatch._damaged(error) and not again:
                with contextlib.suppress(OSError):
                    dispatch._drop_index(path)
                continue
            break
    with contextlib.closing(sqlite3.connect(":memory:", isolation_level=None)) as copy:
        if last:
            with contextlib.suppress(sqlite3.Error):
                copy.deserialize(last)
        try:
            work(copy)
        except sqlite3.DatabaseError:
            # A copy of a file made by other code may hold anything: read from nothing.
            with contextlib.closing(sqlite3.connect(":memory:", isolation_level=None)) as fresh:
                work(fresh)
    return why


def _asked(number: int) -> tuple[dict | None, float]:
    """GitHub's answer for an issue, and the time it came."""
    answer = github(number)
    return answer, time.time()


def observe(
    listed: list[Worktree] | None, network: bool, direct: bool = False, listed_at: float | None = None
) -> Observed:
    """Refresh the cache and give what it holds, with what the spools and a last line with no LF add. `listed_at` is
    when git listed the worktrees: a worktree it did not list loses only what was recorded of it before then."""
    issues = {tree.issue for tree in listed or [] if tree.issue is not None}
    stamp = _parallel_stamp()
    fetched: dict[int, tuple[dict, float]] = {}
    if network and issues:
        cached = {} if direct else _cached_fetches(stamp)
        due = sorted(issue for issue in issues if time.time() - cached.get(issue, -math.inf) > LIVE)
        # Outside the cache's lock: a slow GitHub holds no other run back.
        with ThreadPoolExecutor(max_workers=8) as pool:
            answers = dict(zip(due, pool.map(_asked, due), strict=True))
        fetched = {issue: (answer, at) for issue, (answer, at) in answers.items() if answer is not None}
    listed_at = time.time() if listed_at is None else listed_at
    observed = Observed()
    # The spools first: a record a sweep moves from one into the log meanwhile is then read in the log.
    # Records are read, never moved.
    spooled: tuple[Seen, Agents] = ({}, {})
    for tree in listed or []:
        with contextlib.suppress(OSError):
            for entry in gatelog.read([tree.folder / gatelog.SPOOL], "doctor"):
                fold(entry, *spooled)

    def work(db: sqlite3.Connection) -> None:
        _parallel_tables(db, stamp)
        files = sorted(gatelog.log_dir().glob(gatelog.SESSIONS.format(month="*")))
        observed.seen, observed.agents, ends, observed.unread = _refresh_sessions(db, files)
        # Another run may have kept a later answer meanwhile: the later of the two stays.
        db.executemany(
            "INSERT INTO blockers VALUES (?, ?, ?) ON CONFLICT (issue) DO UPDATE SET answer = excluded.answer,"
            " fetched = excluded.fetched WHERE excluded.fetched > blockers.fetched",
            [(issue, json.dumps(answer), at) for issue, (answer, at) in fetched.items()],
        )
        if listed is not None:
            # Only a listing git gave clears anything: a failed one would clear every worktree's rows for good.
            # And only what was recorded before it: a worktree made since is in the log and not in the listing.
            keys = {tree.key for tree in listed}
            for (folder,) in db.execute("SELECT DISTINCT worktree FROM seen").fetchall():
                if folder not in keys:
                    db.execute("DELETE FROM seen WHERE worktree = ? AND last < ?", (folder, listed_at))
            for (issue,) in db.execute("SELECT issue FROM blockers").fetchall():
                if issue not in issues:
                    db.execute("DELETE FROM blockers WHERE issue = ? AND NOT fetched >= ?", (issue, listed_at))
        observed.blockers = {}
        for issue, answer, when in db.execute("SELECT * FROM blockers"):
            read = _answer(answer, when)
            if read is not None:
                observed.blockers[issue] = read
        extra: tuple[Seen, Agents] = ({}, {})
        for entry in ends:
            fold(entry, *extra)
        merged((observed.seen, observed.agents), extra)

    observed.how = _through_cache(work, direct)
    merged((observed.seen, observed.agents), spooled)
    return observed


def agent_state(key: tuple[str, str, str], agents: Agents, now: float) -> tuple[str, str]:
    """An agent's state, from its last record of any worktree: `live`, `quiet` or `ended`, and how a line says it."""
    row = agents[key]

    def ended(of: dict) -> float | None:
        """When `of`, the agent or its session, ended with nothing of either after it; or None."""
        end = of["end"]
        if end is None or (of["start"] is not None and of["start"] > end):
            return None
        return end if max(row["last"], of["last"]) <= end + LATE else None

    end, how = ended(row), ""
    if end is None and key[2] and (key[0], key[1], "") in agents:
        end, how = ended(agents[(key[0], key[1], "")]), " with its session"
    if end is not None:
        return "ended", f"ended{how} at {clock(end)}"
    if now - row["last"] <= LIVE:
        return "live", f"live, last seen {clock(row['last'])}"
    return "quiet", f"quiet since {clock(row['last'])}"


def kind_of(key: tuple[str, str, str], agents: Agents) -> str:
    return agents[key]["type"] or ("session" if not key[2] else "agent of no known type")


def agent_lines(tree: Worktree, observed: Observed, now: float) -> Iterable[Line]:
    """The agents a worktree's records name since it was made, by the rules of the docstring."""
    named: dict[tuple[str, str, str], float] = {}
    for (folder, how, tool, session, agent), (_, last) in observed.seen.items():
        if folder != tree.key or (tree.main and how != "target") or last < tree.made:
            continue
        if (tool, session, agent) in observed.agents:
            named[(tool, session, agent)] = max(named.get((tool, session, agent), last), last)
    if not named:
        yield LEAD, "no agent observed: no record names this worktree since it was made"
        return
    states = {key: agent_state(key, observed.agents, now) for key in named}
    live = [key for key in named if states[key][0] == "live"]
    rest = sorted((key for key in named if states[key][0] != "live"), key=lambda key: -observed.agents[key]["last"])
    for key in sorted(live, key=lambda key: -observed.agents[key]["last"]) + rest[:QUIET_SHOWN]:
        row = observed.agents[key]
        model = f" ({row['model']})" if row["model"] else ""
        state, said = states[key]
        yield FACT if state == "live" else LEAD, f"agent: {key[0]} {kind_of(key, observed.agents)}{model}, {said}"
    counted = Counter(kind_of(key, observed.agents) for key in rest[QUIET_SHOWN:])
    if counted:
        kinds = ", ".join(f"{count} {kind}" for kind, count in sorted(counted.items()))
        yield FACT, f"and {plural(sum(counted.values()), 'more agent')}, quiet or ended: {kinds}"


def blocker_lines(tree: Worktree, observed: Observed, network: bool, now: float) -> Iterable[Line]:
    if tree.issue is None:
        return
    if tree.issue not in observed.blockers:
        why = "GitHub was not asked: --no-fetch" if not network else "GitHub has not answered"
        yield LEAD, f"blocked by: unknown, {why}"
        return
    answer, at = observed.blockers[tree.issue]
    listed = ", ".join(f"#{number} ({state.lower()})" for number, state in answer["blocked_by"]) or "none"
    if now - at > LIVE:
        yield LEAD, f"blocked by: {listed}, as GitHub said at {clock(at)}: stale"
    else:
        yield FACT, f"blocked by: {listed}, as GitHub said at {clock(at)}"
    if answer["state"] != "OPEN":
        yield LEAD, f"#{tree.issue} is {answer['state'].lower()} on GitHub, as it said at {clock(at)}"


def block(tree: Worktree, observed: Observed, network: bool, now: float) -> Iterable[Line]:
    if tree.gone:
        yield LEAD, "its folder is gone from disk, and git still lists it: nothing else of it is observed"
        return
    branch = tree.branch or f"none: HEAD is detached at {tree.head[:7]}"
    fork = f", which left {MAIN} at {tree.fork[:7]}" if tree.fork else f": where it left {MAIN} is not known"
    yield FACT, f"branch: {branch}{fork}"
    yield from agent_lines(tree, observed, now)
    yield from blocker_lines(tree, observed, network, now)
    yield FACT, "claims: none recorded (no claim store yet: #106)"
    if tree.touched is None:
        yield LEAD, "touched: unknown, git could not say what differs here"
    elif not tree.touched:
        yield FACT, "touched: nothing"
    else:
        paths = ", ".join(f"{path} ({status})" for path, status in sorted(tree.touched.items()))
        yield FACT, f"touched: {plural(len(tree.touched), 'path')}: {paths}"


def shared(trees: list[Worktree]) -> list[Line]:
    """Each path two worktrees touch, a line for each pair, overlapping or disjoint by the docstring's rule."""
    lines: list[Line] = []
    by_path: dict[str, list[Worktree]] = {}
    for tree in trees:
        for path in tree.touched or {}:
            by_path.setdefault(path, []).append(tree)
    ranges: dict[tuple[str, str], list[tuple[float, float]] | None] = {}

    def of(tree: Worktree, path: str) -> list[tuple[float, float]] | None:
        if (tree.key, path) not in ranges:
            ranges[(tree.key, path)] = hunks(tree.folder, tree.fork or "", path)
        return ranges[(tree.key, path)]

    for path in sorted(by_path):
        holders = by_path[path]
        for at, one in enumerate(holders):
            for other in holders[at + 1 :]:
                both = f"{one.title()} and {other.title()}"
                same = one.fork is not None and one.fork == other.fork
                modified = (one.touched or {}).get(path) == "M" == (other.touched or {}).get(path)
                first = of(one, path) if same and modified else None
                second = of(other, path) if first else None
                if first and second and apart(first, second):
                    lines.append((FACT, f"{path}: disjoint edits in {both}"))
                else:
                    lines.append((LEAD, f"{path}: overlapping, or not known to be disjoint, in {both}"))
    return lines


def parallel(network: bool, now: float | None = None, direct: bool = False) -> int:
    """Print the parallel view. Its exit code is 0 whatever it shows."""
    listed_at = time.time()
    listing = git("worktree", "list", "--porcelain")
    listed: list[Worktree] | None = None
    if listing is not None:
        entries = worktrees(listing)
        main = Path(entries[0]["worktree"]).resolve() if entries else None
        listed = [Worktree(entry, main) for entry in entries]
    read_at = time.time()
    observed = observe(listed, network, direct, listed_at)
    now = time.time() if now is None else now
    print(f"== parallel: git read at {clock(read_at)}")
    failed, leads = listed is None, 0
    if listed is None:
        leads += 1
        print(f"{LEAD} git could not list the worktrees: nothing of them is observed, and nothing is cleared")
        listed = []
    for name in observed.unread:
        leads += 1
        print(f"{LEAD} the session log {name} could not be read: what is shown of it is as the cache last held it")
    for tree in listed:
        print(f"== {tree.title()}")
        for mark, text in block(tree, observed, network, now):
            leads += mark == LEAD
            print(f"{mark} {text}")
    lines = shared(listed)
    print("== shared paths")
    for mark, text in lines:
        leads += mark == LEAD
        print(f"{mark} {text}")
    unknown = [tree.title() for tree in listed if tree.touched is None]
    if failed:
        leads += 1
        print(f"{LEAD} not known: git could not list the worktrees")
    elif unknown:
        leads += 1
        print(f"{LEAD} not known for {', '.join(unknown)}: git could not say what differs there")
    elif not lines:
        print(f"{FACT} no path is touched in two worktrees")
    overlapping = sum(mark == LEAD for mark, _ in lines)
    print(
        f"== doctor --parallel: {plural(len(listed), 'worktree')}, {plural(len(lines), 'shared path')} by pair, "
        f"{overlapping} not known to be disjoint, {plural(leads, 'lead')}; {observed.how}"
    )
    return 0


def main(argv: list[str]) -> int:
    if argv in (["--parallel"], ["--parallel", "--no-fetch"]):
        network = argv == ["--parallel"]
        if network and git("fetch", "-q", "--prune", "origin") is None:
            network = False
            print(f"{LEAD} could not fetch from origin, so GitHub is not asked either: this is what is already here")
        return parallel(network)
    if argv not in ([], ["--no-fetch"]):
        print(__doc__)
        return 2
    network = not argv
    sections: list[tuple[str, Iterable[Line]]] = []
    if network and git("fetch", "-q", "--prune", "origin") is None:
        network = False
        sections.append(("fetch", [(LEAD, "could not fetch from origin: this is a report of what is already here")]))
    sections += [
        ("checkout", checkout()),
        ("hooks", hooks()),
        ("branches", branches()),
        ("sessions", sessions()),
        ("tools", tools(network)),
        ("verify", verified()),
        ("review", reviewed()),
    ]
    marks = {ACT: 0, LEAD: 0, FACT: 0}
    for name, lines in sections:
        print(f"== {name}", flush=True)
        for mark, text in lines:
            marks[mark] += 1
            print(f"{mark} {text}")
    print(f"== doctor: {marks[ACT]} to act on, {plural(marks[LEAD], 'lead')}")
    return 1 if marks[ACT] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
