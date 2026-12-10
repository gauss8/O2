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
    branches   local branches and worktrees that origin/main already holds, or whose upstream is gone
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
import shutil
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dispatch  # noqa: E402
import pins  # noqa: E402
import review  # noqa: E402
import verify  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HOOKS = "tools/hooks"
REQUIRED_HOOKS = ("commit-msg", "pre-push", "reference-transaction")
MAIN = "origin/main"
ACT, LEAD, FACT = "!!", "--", "  "
Line = tuple[str, str]


def git(*args: str, cwd: Path = ROOT) -> str | None:
    """What a git command printed, less the newline that ends it, or None if git refused it."""
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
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


def branches() -> Iterable[Line]:
    known = git("rev-parse", "--verify", "-q", MAIN) is not None
    current = git("symbolic-ref", "-q", "--short", "HEAD")
    clutter = 0
    rows = git("for-each-ref", "refs/heads", "--format=%(refname:short)%00%(upstream:track)") or ""
    for row in rows.splitlines():
        name, _, track = row.partition("\0")
        if name in ("main", current):
            continue
        if known and holds(name, MAIN):
            clutter += 1
            yield LEAD, f"branch {name} is in {MAIN}: it can go"
        elif track == "[gone]":
            clutter += 1
            yield LEAD, f"branch {name}: its upstream is gone, so it was squashed into main or deleted. Check first"

    here = ROOT.resolve()
    for block in (git("worktree", "list", "--porcelain") or "").split("\n\n"):
        entry = dict(line.partition(" ")[::2] for line in block.splitlines())
        folder = Path(entry.get("worktree", ""))
        if "worktree" not in entry or folder.resolve() == here or "bare" in entry:
            continue
        if "prunable" in entry:
            clutter += 1
            yield LEAD, f"worktree {folder} is gone from disk: `git worktree prune` forgets it"
        elif known and "HEAD" in entry and holds(entry["HEAD"], MAIN):
            clutter += 1
            if git("status", "--porcelain", cwd=folder):
                yield ACT, f"worktree {folder} is in {MAIN} but has changes that are not committed"
            elif "locked" in entry:
                yield LEAD, f"worktree {folder} is in {MAIN} and locked"
            else:
                yield LEAD, f"worktree {folder} is in {MAIN}: it can go"
    if not clutter:
        yield FACT, "no branch or worktree to clear"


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
            signed_in = subprocess.run([gh, "auth", "status"], capture_output=True, timeout=60).returncode == 0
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
    if record is None:
        yield LEAD, "verify has not passed in this checkout: run `python tools/verify.py`"
    elif record[0] == tree:
        yield FACT, f"this tree passed verify at {minute(record[2])}"
    else:
        yield LEAD, f"the tree has changed since verify last passed, at {minute(record[2])}"


def reviewed() -> Iterable[Line]:
    fork = git("merge-base", MAIN, "HEAD")
    try:
        # With no fork to measure from, the stamp is still told: a tree that has its stamp needs no more.
        how, held = review.standing(review.key_of(verify.working_tree()), review.key_of(fork) if fork else "")
    except (OSError, subprocess.CalledProcessError) as error:
        yield LEAD, f"could not tell whether this tree has its review stamp ({error})"
        return
    outside = f"outside {review.UNREVIEWED}/"
    if fork is None and how != review.STAMPED:
        has = "has no review stamp" if how == review.UNSTAMPED else "has a stamp for another tree"
        yield LEAD, (
            f"could not tell whether this tree needs a review: where HEAD left {MAIN} is not known here. It {has}"
        )
    elif how == review.UNOWED:
        yield FACT, f"nothing {outside} differs from where this branch left {MAIN}: a push needs no review"
    elif how == review.STAMPED:
        yield FACT, f"this tree has its review stamp, written at {minute(held['at'])}"
    elif how == review.STALE:
        yield LEAD, (
            f"the tree has changed {outside} since it was stamped, at {minute(held['at'])}: a push needs "
            "`python tools/review.py`"
        )
    else:
        yield LEAD, "this tree has no review stamp, and a push needs one: `python tools/review.py`, after verify"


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
