"""Check that a pushed branch's issue has a build report with no question left open: read at the push.

The lead writes the build report as a comment on the issue before it asks for the commit. One of its slots,
"Open, for the dev", held each question that waited on him, and nothing read it again: the push agent merges
what is pushed, so a question written there landed on main unanswered, and so did a build with no report.

One rule, `open-question`, at a push: the issue a pushed branch is named for has a build report, and that
slot of the newest one reads `none`. A question leaves the slot when the dev rules on it, or when it is filed
as an issue of its own under `needs-dev`. Which of the two happened is the lead's to write; no script can
tell whose a ruling is.

What is read:
    the branch   every local branch named `NN-short-name` that points at the commit pushed, which the
                 pre-push hook names in `O2_PUSHED`, and the branch checked out. Those are the branches
                 tools/land.py would open a pull request for. A run by hand reads HEAD. A branch with any
                 other name is for no issue and gets no hit.
    the report   a comment the account gh runs as wrote that heads any slot of a build report, as step 8 of
                 the work-issue skill names them. Another account's comment is data and is never the report.
                 The newest report is the one read, so a report is put right by a new comment or by
                 `gh issue comment NN --edit-last`, and a newer report without the slot is a hit, whatever
                 an older one said.
    a head       a heading, or a line that opens with a slot's name in bold, a list mark before it or not:
                 `### Open, for the dev`, `**Open, for the dev**`, `- **Open, for the dev**: none`. The name
                 ends the head or a colon follows it, so a sentence that opens with the name heads nothing.
                 Nor does a line indented four spaces or more, which is code to GitHub.
    the slot     what follows the name on its line, and each line after it. It runs to the next heading that
                 is no deeper than its own, or than the one it sits under. A slot headed in bold also ends at
                 another slot's name in bold, indented no deeper. Any other line is the slot's own, a
                 bold-led question and a deeper heading among them. Blank lines and fenced code are not read.
    `none`       the slot holds that one word and nothing else; a list mark, a full stop and marks of emphasis
                 around it are allowed. An empty slot is not `none`: the lead has to say it.

A report with two such slots is held to both. Where the parse is unsure it refuses: a slot it cannot read as
`none` is a hit that quotes the slot's first line.

It runs at a push and not in verify because it asks GitHub, which verify never does. An issue whose comments
cannot be read is a hit, not a crash, so the other push checks still report in the same run.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable

import commits
from core import Hit, check, git

SLOT = "Open, for the dev"
# The other slots of a build report, as step 8 of the work-issue skill names them. A comment that heads any
# slot is a report, with the open slot or without, and one of these in bold ends a slot headed in bold.
OTHERS = (
    "What was built",
    "Tripped once",
    "Not tried",
    "Readers",
    "The review",
    "The lead's own choices",
    "Asked of the dev",
)
# The commit being pushed, as tools/hooks/pre-push exports it.
PUSHED = "O2_PUSHED"
# A heading: its marks, and the text it carries.
HEADING = re.compile(r" {0,3}(#{1,6})(?:[ \t]+(.*))?")
# The `#`s that may close a heading: GitHub takes them for a close only after a space.
CLOSING = re.compile(r"(?:^|[ \t]+)#+[ \t]*$")
# A line GitHub does not read as code: its indent, a list mark or none, and its text. More than four spaces
# after a list mark make the text code as well.
LEAD = re.compile(r"( {0,3})(?:(?:[-*+]|\d+[.)]) {1,4})?(\S.*)")
BOLD = ("**", "__")
# A code fence: its marks, and the rest of the line. Indented four spaces or more it is no fence.
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
# What may stand around the one word `none`: a list mark, emphasis, a code mark, a full stop.
DRESSING = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)?[*_`\s]*|[*_`.\s]*$")
# The most of a slot's first line a hit quotes.
QUOTED = 80


def after(text: str, name: str) -> str | None:
    """What follows `name` in a head's text, or None if the text does not open with that name.

    Case, emphasis and a colon aside: `**Open, for the dev**: none` gives `none`.
    """
    opened = text.lstrip(" \t*_")
    if not opened.casefold().startswith(name.casefold()):
        return None
    rest = opened[len(name) :].lstrip(" \t*_")
    if rest and not rest.startswith(":"):
        return None  # a longer name, or a sentence that opens with the name
    return rest.lstrip(" \t*_:").strip()


def unfenced(body: str) -> Iterable[str]:
    """The lines of a comment that are not fenced code.

    A fence closes on the mark that opened it, at least as long, with nothing after it; one never closed runs
    to the end, as it does on GitHub.
    """
    fence: tuple[str, int] | None = None
    for line in body.splitlines():
        mark = FENCE.fullmatch(line)
        if mark and fence is None and (mark[1][0] == "~" or "`" not in mark[2]):
            fence = (mark[1][0], len(mark[1]))
        elif mark and fence and mark[1][0] == fence[0] and len(mark[1]) >= fence[1] and not mark[2].strip():
            fence = None
        elif fence is None:
            yield line


def read(body: str) -> tuple[bool, list[list[str]]]:
    """Whether a comment is a build report, and the lines of each "Open, for the dev" slot in it."""
    is_report = False
    found: list[list[str]] = []
    current: list[str] | None = None
    level = 0  # the depth of the heading that ends the current slot: its own, or the one it sits under
    depth: int | None = None  # the indent of the bold name that heads the current slot; None under a heading
    under = 0  # the depth of the last heading read
    for line in unfenced(body):
        heading = HEADING.fullmatch(line)
        lead = None if heading else LEAD.fullmatch(line)
        bold = bool(lead and lead[2].startswith(BOLD))
        text = CLOSING.sub("", heading[2] or "") if heading else lead[2] if bold else None
        rest = after(text, SLOT) if text is not None else None
        other = text is not None and rest is None and any(after(text, name) is not None for name in OTHERS)
        is_report = is_report or rest is not None or other
        ends = current is not None and (
            len(heading[1]) <= level if heading else other and depth is not None and len(lead[1]) <= depth
        )
        if heading and (current is None or ends):
            under = len(heading[1])
        if rest is not None and (current is None or ends or heading is None):
            current = [rest] if rest else []
            level, depth = (len(heading[1]), None) if heading else (under, len(lead[1]))
            found.append(current)
        elif ends:
            current = None
        elif current is not None and line.strip():
            current.append(line.strip())
    return is_report, found


def is_none(slot: list[str]) -> bool:
    """Whether a slot says that nothing is open: the one word `none`."""
    return len(slot) == 1 and DRESSING.sub("", slot[0]).casefold() == "none"


def newest_report(comments: list[dict]) -> list[list[str]] | None:
    """The open slots of the newest build report among an issue's comments, or None if none is a report."""
    for comment in reversed(comments):
        if comment.get("viewerDidAuthor"):
            is_report, found = read(str(comment.get("body", "")))
            if is_report:
                return found
    return None


def pushed_issues() -> list[int]:
    """The issue of each branch that points at the commit pushed, and of the branch checked out."""
    commit = os.environ.get(PUSHED) or "HEAD"
    names = git("for-each-ref", "--points-at", commit, "--format=%(refname:short)", "refs/heads").split()
    numbers = {commits.issue_of(name) for name in names} | {commits.current_issue()}
    return sorted(number for number in numbers if number is not None)


def faults(number: int, comments: list[dict]) -> Iterable[str]:
    """Why issue `number` holds a push back, from its comments: no report, no slot, or a slot not `none`."""
    found = newest_report(comments)
    if found is None:
        yield (
            f"issue #{number} has no build report: no comment from this account heads one of a report's slots. "
            "Step 8 of the work-issue skill writes it"
        )
        return
    if not found:
        yield f'the newest build report on #{number} has no slot headed "{SLOT}": it reads `none` when nothing waits'
    for slot in found:
        if is_none(slot):
            continue
        if not slot:
            yield f'the build report on #{number} leaves "{SLOT}" empty: it reads `none` when nothing waits'
        else:
            yield (
                f'the build report on #{number} has {len(slot)} line(s) under "{SLOT}", the first: '
                f"{slot[0][:QUOTED]!r}. Put each question to the dev, then post the report again with `none` there"
            )


@check(
    "open-question",
    rule=(
        "The issue a pushed branch is named for carries a build report, a comment from the account gh runs as "
        'that heads a slot "Open, for the dev", and in the newest report that slot reads `none`: the push agent '
        "merges what is pushed, so a question left there lands unanswered. Before the report is written, the dev "
        "rules on each question, or it is filed as an issue under `needs-dev`."
    ),
    at_push=True,
)
def unanswered() -> Iterable[Hit]:
    """Yield a hit for each pushed issue with no build report, or whose newest one leaves a question open."""
    import issue  # only here: its imports cost time that a commit and a verify run should not pay

    for number in pushed_issues():
        try:
            comments = json.loads(issue.asked("issue", "view", str(number), "--json", "comments"))["comments"]
        except (issue.GhError, ValueError, KeyError, TypeError) as error:
            yield Hit("open-question", "", 0, f"the comments of issue #{number} could not be read: {error}")
            continue
        for fault in faults(number, comments):
            yield Hit("open-question", "", 0, fault)
