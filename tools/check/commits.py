"""Check commit subjects: `Issue #NN: what changed`, or `Area: what changed`.

The to-dos are GitHub's issues, and each lands on main as one squashed commit whose subject is its pull
request's title. GitHub links a commit into an issue's timeline by the `#NN` in its subject, and
`git log --grep` finds an issue's commit by the same prefix. The commits on a branch are held to the shape
too, because a pull request with one commit takes its title from that commit.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterable

from core import Hit, check, git

SUBJECT = re.compile(r'^(Issue #\d+: \S|Revert "|Reapply "|Merge |(?!Issue\b|To-do\b)[A-Z][\w ,/&.-]*: \S)')
SHAPE = "'Issue #NN: what changed', or 'Area: what changed' with the area capitalised"


def subject_fault(subject: str) -> str | None:
    """Why a subject line is refused, or None if it is fine."""
    return None if SUBJECT.match(subject) else f"subject {subject!r} is not {SHAPE}"


@check("commit-subject", rule="A commit subject is `Issue #NN: what changed`, else `Area: what changed`.")
def branch_subjects() -> Iterable[Hit]:
    """Yield a hit for each commit on this branch, not yet on origin/main, whose subject is malformed."""
    try:
        log = git("log", "--no-merges", "--format=%h%x00%s", "origin/main..HEAD")
    except subprocess.CalledProcessError:
        return  # no origin/main yet, or no commits: nothing to check
    for line in log.splitlines():
        sha, _, subject = line.partition("\0")
        fault = subject_fault(subject)
        if fault:
            yield Hit("commit-subject", "", 0, f"{sha}: {fault}")
