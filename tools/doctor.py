"""doctor: the state of this checkout and this machine, and what needs doing before work starts.

Usage, from the repo root:
    python tools/doctor.py              fetch from origin, then report
    python tools/doctor.py --no-fetch   report from what is already here; nothing touches the network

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
the fetch it changes nothing. It is a report, not a gate: verify and the review stamp decide whether a tree
is fit to push.
"""

from __future__ import annotations

import contextlib
import io
import math
import shutil
import subprocess
import sys
import time
from collections.abc import Iterable
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent / "check")]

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


def git(*args: str, cwd: Path = ROOT) -> str | None:
    """What a git command printed, less the newline that ends it, or None if git refused it."""
    done = launch.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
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


def worktrees() -> list[dict[str, str]]:
    """Each worktree git lists, the main one first: its folder under `worktree`, then what else git says of it."""
    blocks = (git("worktree", "list", "--porcelain") or "").split("\n\n")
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


def main(argv: list[str]) -> int:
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
