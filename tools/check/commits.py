"""Check the commits on a branch: each subject's shape, the issue it names, and that the branch holds main.

The to-dos are GitHub's issues, and each lands on main as one squashed commit whose subject is its pull
request's title, to which GitHub adds the pull request's number: `Issue #NN: what changed (#PP)`. GitHub links
a commit into an issue's timeline by the `#NN` in its subject, and
`git log --grep` finds an issue's commit by the same prefix. The commits on a branch are held to the shape
too, because a pull request with one commit takes its title from that commit.

Four rules, each over the commits on HEAD that main does not hold:

- `commit-subject`: the shape, `Issue #NN: what changed` or `Area: what changed`.
- `commit-issue`: on a branch named `NN-short-name`, the number is that branch's. A subject git writes for a
  revert of such a commit carries it too; a merge commit is not read.
- `issue-open`, at a push: every `#NN` in a subject is an open issue. A model invents an issue number as
  easily as a crate name, and GitHub links the commit into whatever the number names.
- `main-held`, at a push: the branch holds the commit origin's main is at. A squash puts the branch's tree
  on main, so a branch without main's head would put a tree there that verify never saw.

The first two are also held when a commit is made, by the commit-msg hook: a subject found wrong later can
only be put right by rewriting the commit. The two at a push ask origin where main is, with `git ls-remote`,
and not the remote-tracking ref, which is as old as the last fetch. Nothing is fetched and no ref moves.
"""

from __future__ import annotations

import functools
import re
import subprocess
from collections.abc import Iterable

from core import Hit, check, git

SUBJECT = re.compile(r'^(Issue #\d+: \S|Revert "|Reapply "|Merge |(?!Issue\b|To-do\b)[A-Z][\w ,/&.-]*: \S)')
SHAPE = "'Issue #NN: what changed', or 'Area: what changed' with the area capitalised"
# The one branch per issue. tools/land.py reads a branch's issue from here as well.
BRANCH = re.compile(r"(\d+)-[a-z0-9]+(?:-[a-z0-9]+)*")
# An issue number as GitHub links one: `#` and digits, not in the middle of a word.
NUMBER = re.compile(r"(?<!\w)#(\d+)\b")
MAIN = "origin/main"


def subject_fault(subject: str) -> str | None:
    """Why a subject line is refused, or None if it is fine."""
    return None if SUBJECT.match(subject) else f"subject {subject!r} is not {SHAPE}"


def issue_of(branch: str) -> int | None:
    """The issue a branch named `NN-short-name` is for, or None for any other name."""
    named = BRANCH.fullmatch(branch)
    return int(named[1]) if named else None


def current_issue() -> int | None:
    """The issue of the branch checked out, or None: another name, or no branch at all."""
    try:
        return issue_of(git("symbolic-ref", "-q", "--short", "HEAD").strip())
    except subprocess.CalledProcessError:
        return None  # HEAD is detached, as it is in the middle of a rebase


def number_fault(subject: str, number: int) -> str | None:
    """Why a subject is refused on the branch of issue `number`, or None if it carries that number."""
    if re.match(rf'(?:(?:Revert|Reapply) ")*Issue #{number}: ', subject):
        return None
    return f"subject {subject!r} does not start 'Issue #{number}:', and this is the branch of issue #{number}"


def message_hits(subject: str) -> list[Hit]:
    """The hits on the subject of a commit about to be made on the branch checked out."""
    hits = []
    fault = subject_fault(subject)
    if fault:
        hits.append(Hit("commit-subject", "", 0, fault))
    number = current_issue()
    fault = number_fault(subject, number) if number is not None else None
    if fault:
        hits.append(Hit("commit-issue", "", 0, fault))
    return hits


def subjects(base: str, *, merges: bool = False) -> list[tuple[str, str]]:
    """The short hash and subject of each commit on HEAD that `base` does not hold, newest first."""
    try:
        log = git("log", *([] if merges else ["--no-merges"]), "--format=%h%x00%s", f"{base}..HEAD")
    except subprocess.CalledProcessError:
        return []  # `base` is not known here, or there is no commit yet: nothing to read
    return [(sha, subject) for sha, _, subject in (line.partition("\0") for line in log.splitlines())]


@check("commit-subject", rule="A commit subject is `Issue #NN: what changed`, else `Area: what changed`.")
def branch_subjects() -> Iterable[Hit]:
    """Yield a hit for each commit on this branch, not yet on origin/main, whose subject is malformed."""
    for sha, subject in subjects(MAIN):
        fault = subject_fault(subject)
        if fault:
            yield Hit("commit-subject", "", 0, f"{sha}: {fault}")


@check(
    "commit-issue",
    rule="On a branch named `NN-short-name`, every commit's subject starts `Issue #NN:` with that branch's number.",
)
def branch_numbers() -> Iterable[Hit]:
    """Yield a hit for each commit on the issue's branch, not yet on origin/main, that names no or another issue."""
    number = current_issue()
    if number is None:
        return
    for sha, subject in subjects(MAIN):
        fault = number_fault(subject, number)
        if fault:
            yield Hit("commit-issue", "", 0, f"{sha}: {fault}. Rewording a commit is Tyler's word")


# --- at a push


@functools.cache
def origin_main() -> str | None:
    """The commit origin's main is at now, asked of origin itself; None if origin has no main."""
    try:
        listed = git("ls-remote", "origin", "refs/heads/main")
    except subprocess.CalledProcessError as error:
        lines = error.stderr.strip().splitlines() or [f"git exit {error.returncode}"]
        said = next((line for line in lines if line.startswith("fatal:")), lines[-1])
        raise RuntimeError(f"origin could not be asked where its main is: git said: {said}") from error
    return listed.split()[0] if listed.strip() else None


def here(commit: str) -> bool:
    """Whether this clone has the commit."""
    try:
        git("cat-file", "-e", f"{commit}^{{commit}}")
    except subprocess.CalledProcessError:
        return False
    return True


def holds(ancestor: str, descendant: str) -> bool:
    """Whether `descendant` contains the commit `ancestor`. False if either is not in this clone."""
    try:
        git("merge-base", "--is-ancestor", ancestor, descendant)
    except subprocess.CalledProcessError:
        return False
    return True


@check(
    "main-held",
    rule=(
        "A pushed branch holds the commit origin's main is at: the squash puts the branch's tree on main, and "
        "without main's head in the branch that is a tree verify never saw."
    ),
    at_push=True,
)
def main_held() -> Iterable[Hit]:
    """Yield a hit if HEAD does not hold the commit origin's main is at."""
    main = origin_main()
    if main is None or holds(main, "HEAD"):
        return
    fetch = "" if here(main) else "fetch, then "
    message = f"origin's main is at {main[:7]} and HEAD does not hold it: {fetch}bring main in, on Tyler's word"
    yield Hit("main-held", "", 0, message)


@check(
    "issue-open",
    rule=(
        "Every `#NN` in a pushed commit's subject is an open issue here: not a pull request, not a closed issue, "
        "not a number that does not exist. GitHub links the commit into whatever the number names."
    ),
    at_push=True,
)
def issues_open() -> Iterable[Hit]:
    """Yield a hit for each number, in a subject main does not hold, that is not an open issue on GitHub."""
    import issue  # only here: its imports cost time that a commit and a verify run should not pay

    main = origin_main()
    named: dict[int, list[str]] = {}
    for sha, subject in subjects(main if main and here(main) else MAIN, merges=True):
        for number in NUMBER.findall(subject):
            named.setdefault(int(number), []).append(sha)
    for number in sorted(named):
        fault = issue.not_open(number)
        if fault:
            yield Hit("issue-open", "", 0, f"{', '.join(named[number])} names #{number}: {fault}")
