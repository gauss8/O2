"""land: open the pull request for a pushed branch, merge it, and clear the branches that have landed.

Usage, from the repo root:
    python tools/land.py --hook REF:SHA ...   what tools/hooks/reference-transaction calls; not for a hand
    python tools/land.py --clear              fetch, then clear what has landed: for when a hook's run could not
    python tools/land.py --last               print the last report again
    python tools/land.py --after JOB          what a run starts to remove the worktree it was in; not for a hand

git runs the hook when a remote-tracking ref moves, and this script acts on two moves.

`origin/NN-short-name` moved to the tip of the local branch of that name: a push went through.
    1. If the branch has no open pull request, one is opened: title `Issue #NN: what changed`, body ending
       `Closes #NN`. The title and the description are written by the `pr-writer` brief (harness/agents/), run
       read-only through tools/dispatch.py on Claude's small tier. If the model cannot run, or its text fails
       a check below, the title is the last commit's subject and the body is the closing line alone.
       The writer is given the lead's line for each path from this checkout's evidence record (tools/verify.py)
       only when the record matches the pushed commit; otherwise its prompt is the commits and the diff alone,
       and a `--` line says why the record was not used.
    2. The review that stamped the pushed tree is posted on the pull request, one comment per reviewer.
    3. The pull request is merged by squash, at exactly the commit that was pushed.
    4. A pop-up tells the dev how the landing ended, through tools/notify.py: that the issue has landed,
       with the pull request's number, or that it did not, with the report's line that says why.
    5. The clear below runs.

`origin/main` moved: a fetch brought a merge in. The clear runs.
    Local `main` is fast-forwarded to `origin/main`, by a merge in the worktree that has it checked out when
    one does. Each local branch whose pull request GitHub shows as merged, at the branch's tip or at a commit
    that holds it, is deleted with its remote-tracking ref. If the main worktree has it checked out, that
    checkout moves to `main` first. If another worktree has it, that worktree is removed first: moved aside,
    which on Windows fails while a process has the folder open, then removed by `git worktree remove`, after
    the gate records waiting in its spool are moved into the log.
    The worktree this run is in, when its branch has landed, cannot go while this run is in it, nor on Windows
    while the push that started it is. This run starts a process of its own in the main worktree, `--after`,
    and ends. That process is started through tools/check/launch.py in a process group of its own (a session of
    its own off Windows), its three streams at nothing, so the push waits on none of them; on Windows its console
    is one of its own with no window, so the push's console never reaches it, and the git, gh and python it
    starts open no window either. That process waits 15 seconds, then tries every second for two minutes more
    to remove the worktree and then the branch. Its report is logged as one of its own that names the landing
    it follows, so `--last` shows it once it has ended.

What is left alone, each with a line in the report that says why:
    a branch not named `NN-short-name`, or whose NN is not an open issue here: no pull request is opened
    a commit GitHub already merged: no second pull request for it
    a pull request that is a draft, conflicts, or is not into `main`: not merged
    a commit verify has no pass on record for in this checkout, or a branch that does not hold
        `origin/main`'s head: not merged, since main takes only a tree verify passed
    a branch whose pull request is open or was closed without a merge, or that holds a commit its merged
        pull request does not: kept
    a merged branch the main worktree has checked out with uncommitted changes: kept
    a merged branch whose worktree holds a change not committed or a file not tracked, or that git could not
        move aside or remove: kept, with its worktree. A file git ignores goes with the worktree
    a merged branch that moved on from the commit found merged before it could go, or whose worktree no
        longer has it checked out: kept, with its worktree
    `main`, when it holds a commit `origin/main` does not: it changes only by a fast-forward
    `main`, when git refuses the merge in the worktree that has it: as when the merge would overwrite a change
        not committed or a file not tracked there

The model's text is refused, and the plain title used, when the title is not one line `Issue #NN: ...` of at
most 100 characters with this branch's number; when the description is empty or over 4,000 characters; when
either names an issue to close, which would close it at the merge; when either is unfit for a public page by
tools/check/leaks.py's public_fault(): a secret's shape, a path into a user's folder, a character a page does
not show, an HTML comment, a link's definition, or an `@name`, in a code span or not; when either
holds a line of a file in the pushed diff (added, removed or unchanged; a line of a hunk, whatever it reads
like) of COPY_WORDS words and COPY_MIN letters and digits or more, its letters and digits in order whatever is
put between them, so a wrapped, quoted or marked-up copy is one; or a line that opens a file's part or a hunk of a
diff, as a copy of the whole prompt does; when the diff cannot be read to see; or when either
uses a phrase that the glossary lists as not used for a term (tools/check/glossary.py).
    Those are #133's. The writer is given the diff and the lead's lines as data, and either can carry an
instruction another hand planted or a marker that is not for a public page. Its brief tells it to follow none
and to write its own words; these checks hold what it posts, whatever it did, so a writer that copied its whole
input into its answer posts none of it. And its copy of the tree carries nothing from `local/` (dispatch.run's
`carry`), though the diff or the lines name a file there: an instruction to read one finds nothing to read.
The plain title is held to the same checks, the glossary's among them: a last commit's subject that fails them,
or that holds a line of the diff, or when the diff cannot be read, gives way to the branch's name as words, and a
name that fails them, or holds a line of the diff, to `Issue #NN: see its commits`.

The `pr-writer`'s block ends on a `Fault:` line, as every brief's does (tools/check/briefs.py): what its
environment did to it. That line is for the lead and no part of the description. Before any check above,
the description ends where the slot begins: at the last such line below the title, or at the first of the
`Fault:` lines that stand straight above it with only blank lines between, when the writer gave a line for
each fault. Nothing from there to the answer's end is posted, a second paragraph and a remark under the
block among them. The fault is those lines' text, up to the fence that closes the block, and one that says
more than `none` is a `--` line of this report. A line higher up that opens with the slot's name is the
description's own and stays. So an answer that leaves the slot out, and whose description has such a line,
loses the description from there on; and a fault whose first line is carried on before a second `Fault:`
line keeps that first line in the description. What a worker says of its environment is kept off a public
page before a description is kept whole, and the `--` line shows what was taken. An answer with no title
is searched whole for the slot.

What is posted of a review (tools/review.py), read from the stamp for the pushed tree and the review behind
it in this checkout: for each reviewer the brief it ran, the vendor, the model, each reading with what it
left unread and what it gave as its fault, and each finding with where it is, its claim, how it fails,
whether it was fixed or dismissed, the reason for a dismissal, and whether its reviewer read the fix back.
A reading of an earlier review of the change, which the review counts toward its cap (#263), names that
review, and the comment says that review's findings are not on the page, but for those it left open or fixed
and not read back, which the review carried on as its own and names with the review they were raised in; the
files changed since the reviewer's last reading that it did not read, as the stamp names them, are posted too.
A reviewer waived on the dev's word gets a comment that says so. It is a comment and never a GitHub review
or an approval. A reviewer's and the lead's words sit in a fenced block, so a `@name` in them notifies nobody
and a `#NN` links nothing.
    A report is refused, and a comment posted in its place that gives the reviewer, the counts and that the
        text was withheld, when any of its text names an issue to close, looks like a secret or holds a
        path into a user's folder: three of the checks above, and not the glossary's. In the fence a `<!--`
        and an `@name` show as they are, so they withhold nothing; a character a page does not show is
        written as `<U+XXXX>` (leaks.shown()), so the review is posted whole and nothing in it is hidden.
        A report too long for one comment is cut, with a line that says how much is left out.
    Nothing is posted for a push that changes only docs/, which no review reads, measured from origin's
        main as a fetch finds it; for a tree this checkout holds no stamp for; when the review behind the
        stamp is no longer here; or on an open pull request for which GitHub holds another commit.
    A review is posted on a pull request once: what was posted is noted in `o2-land-posted.jsonl` beside
        the log, so pushing again does not post it again. A posted comment is never changed.
    A comment GitHub refuses, or anything else that stops the posting, is a `!!` line and the merge goes
        on: the stamp is the gate, and the comment is the record.

The pop-up is raised once for each pushed branch that is an issue's, when its landing has ended and before
the clear: merged, left alone, failed, or stopped by a crash of this script. A commit GitHub already merged
into `main` has landed, and the pop-up says so. A branch that is no issue's gets none, and neither does a commit a fetch
brought or a run of --clear. It is news of the landing and no part of it: a pop-up that cannot be raised is
a `--` line that says why, and the landing ends as it would have.

This script never pushes, never deletes a branch on GitHub, and reads no issue or pull request text: the
model is given the commits, their diff and the lead's lines from this checkout, so nothing another account
wrote reaches it.

The report prints as it goes: `  ` done, `--` left alone, `!!` failed. It is also appended to a log in the
git common directory, because a caller that captures git's output never shows it. A failure here never
fails the push or the fetch that started it: push again, or run --clear, once the cause is fixed.

Exit codes: 0 done; 1 a `!!` line under --clear; 2 usage.
"""

from __future__ import annotations

import functools
import itertools
import json
import os
import re
import subprocess
import sys
import textwrap
import time
from collections.abc import Iterable
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import commits  # noqa: E402
import dispatch  # noqa: E402
import gatelog  # noqa: E402
import glossary  # noqa: E402
import issue  # noqa: E402
import launch  # noqa: E402
import leaks  # noqa: E402
import notify  # noqa: E402
import review  # noqa: E402
import verify  # noqa: E402

ROOT = TOOLS.parent
BRIEF = ROOT / "harness" / "agents" / "pr-writer.md"
MAIN = "origin/main"
LOG = "o2-land.log"
# Which review is on which pull request, a line each: what keeps a second push from posting it twice.
POSTED = "o2-land-posted.jsonl"
HEADER = "== land"
# Set for every git command run here; tools/hooks/reference-transaction leaves at once when it finds it.
GUARD = "O2_LANDING"
PULL = re.compile(r"/pull/(\d+)\s*$", re.MULTILINE)
FENCE = re.compile(r"^\s*(?:```|~~~)")
# The line a brief's report block ends on, as the `pr-writer` gives it back: the slot's name, then its text.
FAULT_LINE = re.compile(rf"^(?:[-*]\s+)?\**{review.FAULT}\**\s*:\**\s*(.*)$")
# The fence that closes a block: its marks alone on the line.
CLOSED = re.compile(r"^(?:`{3,}|~{3,})$")
# The most of a `pr-writer`'s fault that this report holds.
FAULT_MAX = 400
# The words GitHub closes an issue on at a merge, before a number or a link.
CLOSING = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b:?\s*(?:[\w.-]+/[\w.-]+)?(?:#\d|https?://)", re.I)
# The fewest words that hold a letter or a digit, and letters and digits, a line of a file in the diff has for the
# writer's text to be refused when it holds that line: an instruction planted in the diff is a sentence at least
# this long, and a path alone, as a list of paths has, is one word.
COPY_WORDS, COPY_MIN = 2, 16
# A line that opens a file's part of a diff, and one that opens a hunk of it: a line between the two is a header,
# and a line after a hunk's opening is a line of the file, whatever it reads like.
DIFF_FILE = re.compile(r"^diff --git ")
DIFF_HUNK = re.compile(r"^@@ -\d")
# Either, anywhere in the writer's text, however it is marked up: a copy of the whole prompt holds both.
DIFF_OWN = re.compile(r"diff\s+--git\s|@@\s*-\d")
# A Markdown link's or image's target, `](...)`, and a reference's, `][...]`.
LINK_TARGET = re.compile(r"\]\([^)]*\)|\]\[[^\]]*\]")
TITLE_MAX = 100
DESCRIPTION_MAX = 4000
WRITER_TIMEOUT = 180
# The lead's lines take at most this share of the writer's prompt, a third: the rest is the brief, the commits and
# the diff.
EVIDENCE_SHARE = 3
# GitHub takes a comment of 65,536 characters; a report is cut well short of it.
COMMENT_MAX = 60_000
# A fenced block does not wrap on GitHub, so a review's text is wrapped here.
WIDTH = 100
BACKTICKS = re.compile(r"`+")
FIELDS = "number,state,headRefOid,url,isCrossRepository,baseRefName"
# GitHub works out whether a new pull request can merge a moment after it is opened.
WAITS, WAIT_SECONDS = 10, 3
# How after() waits to remove the worktree a run was in, in seconds: before it first tries, so that the push's
# caller is done with the folder; how long it goes on trying after that; and how often.
AFTER_FIRST, AFTER_WAIT, AFTER_EVERY = 15, 120, 1


class Report:
    """What this run did, left alone and failed at. A line prints as it is added."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        # The pull request that merged each branch's pushed commit into main, in this run or before it: what
        # tells a landed push from one that did not.
        self.merged: dict[str, int] = {}
        # The worktree this run is in, when its branch has landed: removed by a process of its own once this
        # run is over, since nothing can remove a folder that a running process is in. after() has the rest.
        self.later: list[dict] = []

    def _add(self, mark: str, text: str) -> None:
        if not self.lines:
            print(HEADER, flush=True)
        self.lines.append(f"{mark} {text}")
        print(self.lines[-1], flush=True)

    def did(self, text: str) -> None:
        self._add("  ", text)

    def left(self, text: str) -> None:
        self._add("--", text)

    def failed(self, text: str) -> None:
        self._add("!!", text)

    @property
    def failures(self) -> int:
        return sum(line.startswith("!!") for line in self.lines)

    def keep(self) -> None:
        """Append the report to the log. Never raises: the work is done whether or not it is logged."""
        if not self.lines:
            return
        try:
            with log_path().open("a", encoding="utf-8") as log:
                log.write(f"{HEADER} {time.strftime('%Y-%m-%dT%H:%M:%S%z')}\n" + "\n".join(self.lines) + "\n")
        except Exception as error:  # noqa: BLE001 - see the docstring
            print(f"land: the report was not logged ({type(error).__name__}: {error})", file=sys.stderr)


def log_path() -> Path:
    """Where the reports are kept: beside the gate log."""
    return gatelog.log_path().with_name(LOG)


@functools.cache
def located() -> tuple[str, ...]:
    """The variables by which git finds a repository, as git itself lists them."""
    done = launch.run(["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, check=False)
    return tuple(done.stdout.split()) or ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_PREFIX")


def apart() -> dict[str, str]:
    """This process's environment without git's repository variables.

    git sets GIT_DIR and GIT_WORK_TREE for the hook that starts this script, naming the worktree of the push.
    Left set, they would send a git command meant for another worktree to that one.
    """
    return {key: value for key, value in os.environ.items() if key not in located()}


def git(*args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    """Run git in the repo, marked so that the hook which started this script does not start it again.

    `cwd` is the worktree git runs in: this one, unless the caller names another.
    """
    env = {**apart(), GUARD: "1"}
    return launch.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )


def ask(*args: str, cwd: Path = ROOT) -> str | None:
    """What a git command printed, or None if git refused it."""
    done = git(*args, cwd=cwd)
    return done.stdout.strip() if done.returncode == 0 else None


def refusal(*args: str, cwd: Path = ROOT) -> str:
    """Run a git command that changes something: empty if it worked, else why not.

    Why is git's first `error:` or `fatal:` line, which names the fault where the lines under it list files
    or say what to do, else the last line git said.
    """
    done = git(*args, cwd=cwd)
    if done.returncode == 0:
        return ""
    said = done.stderr.strip().splitlines() or [f"exit {done.returncode}"]
    first = next((index for index, line in enumerate(said) if line.startswith(("error:", "fatal:"))), len(said) - 1)
    # A line that ends on a colon is followed by what it names, a file to a line, each indented.
    named = [line.strip() for line in itertools.takewhile(lambda line: line[:1].isspace(), said[first + 1 :])]
    return " ".join([said[first], ", ".join(named)]) if said[first].endswith(":") and named else said[first]


def holds(ancestor: str, descendant: str) -> bool:
    """Whether `descendant` contains the commit `ancestor`. False if either is not in this clone."""
    return git("merge-base", "--is-ancestor", ancestor, descendant).returncode == 0


def pull_requests(branch: str) -> list[dict]:
    """This repository's own pull requests from `branch`, newest first. A fork's are another account's."""
    found = json.loads(issue.asked("pr", "list", "--head", branch, "--state", "all", "--limit", "50", "--json", FIELDS))
    return [pr for pr in found if not pr["isCrossRepository"]]


# --- the pull request's text


def brief() -> tuple[str, str]:
    """The pr-writer brief: its tier, and its body."""
    _, front, body = BRIEF.read_text(encoding="utf-8").split("---\n", 2)
    tier = re.search(r"^tier:\s*(\S+)", front, re.MULTILINE)
    if tier is None:
        raise ValueError(f"{BRIEF.name} names no tier")
    return tier[1], body.strip()


def evidence_of(number: int, sha: str) -> tuple[str, str]:
    """The lead's lines from the evidence record (tools/verify.py), as the prompt gives them, or empty when the
    record does not match the push; and a line for this report that says which. Never raises: a record that
    cannot be read is one more that is not used, and the pr-writer still runs."""
    try:
        lines, why = verify.evidence_for(number, sha)
    except Exception as error:  # noqa: BLE001 - whatever goes wrong, the prompt is as it was without the record
        lines, why = [], f"it could not be read ({type(error).__name__}: {error})"
    if why:
        return "", f"the evidence record was not used: {printable(why)}"
    given = "\n".join(f"- {printable(verify.spanned(path))}: {printable(does)}" for path, does in lines)
    block = f"What each path does, in the lead's words, from the evidence record that matches this push:\n{given}\n\n"
    if len(block) > dispatch.MAX_PROMPT // EVIDENCE_SHARE:
        # Lines that long would crowd out the diff.
        most = dispatch.MAX_PROMPT // EVIDENCE_SHARE
        return "", f"the evidence record was not used: its lines are {len(block):,} characters, more than {most:,}"
    return block, f"the pr-writer was given the lead's evidence record: a line for each of {len(lines)} path(s)"


def printable(text: str) -> str:
    """The text with what UTF-8 cannot write, as a path's byte that is not UTF-8 is held, put as `?`: the report
    is printed and logged as UTF-8."""
    return text.encode("utf-8", errors="replace").decode("utf-8")


def prompt_for(body: str, branch: str, number: int, sha: str, given: str = "") -> tuple[str, bool]:
    """The brief, then the push as data: the commits, the files, the lead's lines when `given` holds them, and as
    much of the diff as fits; and whether the lines were kept. They are left out when the prompt, without the diff,
    would be more than dispatch takes with them in it."""
    base = ask("merge-base", MAIN, sha) or MAIN
    commits = ask("log", "--reverse", "--format=- %s%n%b", f"{base}..{sha}") or "(could not be read)"
    stat = ask("diff", "--stat", "--no-color", base, sha) or "(could not be read)"

    def head_with(lines: str) -> str:
        return (
            f"{body}\n\n## The push\n\nBranch: {branch}\nIssue number: {number}\n\n"
            f"Commits, oldest first:\n{commits}\n\nFiles changed:\n{stat}\n\n{lines}The diff:\n"
        )

    head = head_with(given)
    kept = bool(given) and len(head) + 200 <= dispatch.MAX_PROMPT
    if given and not kept:
        head = head_with("")
    diff = ask("diff", "--no-ext-diff", "--no-color", base, sha) or ""
    room = max(dispatch.MAX_PROMPT - len(head) - 200, 0)
    if len(diff) > room:
        diff = f"{diff[:room]}\n(the diff is cut here, {len(diff) - room:,} characters short: read the files)"
    return head + diff, kept


def parsed(answer: str) -> tuple[str, str, str]:
    """The title, the description and the fault in the model's answer; an empty title if it has no `Title:` line.

    The block ends on its slot, and the description ends where the slot begins: split() has where. With no
    title, the whole answer is searched for the slot. The fault is review.NOT_GIVEN when there is no
    `Fault:` line, or none says anything.
    """
    lines = answer.strip().splitlines()
    if len(lines) > 1 and FENCE.match(lines[0]) and FENCE.match(lines[-1]):
        lines = lines[1:-1]  # the block it was told to return, fence and all
    start = next((index for index, line in enumerate(lines) if line.startswith("Title:")), None)
    described, given = split(lines if start is None else lines[start + 1 :])
    if start is None:
        return "", "", given
    return lines[start].removeprefix("Title:").strip(), "\n".join(described).strip(), given


def split(below: list[str]) -> tuple[list[str], str]:
    """The lines of a `pr-writer`'s answer that are its description, and the fault the rest of them give.

    The slot begins at the last `Fault:` line, or at the first of the `Fault:` lines straight above that one
    with only blank lines between. No line from there on is the description's. The fault is the text of
    those lines, one part for each `Fault:` line and what stands under it, up to the fence that closes the
    block: a remark under the fence is no part of the report.
    """
    marks = [FAULT_LINE.match(line.strip()) is not None for line in below]
    if not any(marks):
        return below, review.NOT_GIVEN
    first = len(marks) - 1 - marks[::-1].index(True)
    for index in range(first - 1, -1, -1):
        if marks[index]:
            first = index
        elif below[index].strip():
            break
    said: list[str] = []
    for line in (line.strip() for line in below[first:]):
        slot = FAULT_LINE.match(line)
        if CLOSED.match(line):
            break
        if slot is not None:
            said.append(slot[1])
        elif line:
            said[-1] = f"{said[-1]} {line}"
    given = "; ".join(flat(text) for text in said if text.strip() and not review.UNFILLED.fullmatch(text.strip()))
    return below[:first], given or review.NOT_GIVEN


def text_fault(title: str, description: str, number: int, diff: str | None) -> str | None:
    """Why the model's text is not posted, or None if it is fit to post. `diff` is the pushed diff, or None when it
    could not be read."""
    if not re.fullmatch(rf"Issue #{number}: \S.*", title):
        return f"its title is not one line `Issue #{number}: what changed`"
    if len(title) > TITLE_MAX:
        return f"its title is {len(title)} characters; the most is {TITLE_MAX}"
    if not description:
        return "it gave no description"
    if len(description) > DESCRIPTION_MAX:
        return f"its description is {len(description):,} characters; the most is {DESCRIPTION_MAX:,}"
    fault = line_fault((title, *description.splitlines())) or public_fault((title, description))
    if fault:
        return fault
    if diff is None:
        return "the pushed diff could not be read, so whether it copies the diff went unchecked"
    copied = copy_of(diff, (title, description))
    if copied:
        return copied
    # The glossary's words are held here and not in line_fault: a review's text is its reviewer's own.
    try:
        found = glossary.refused(title, description)
    except (OSError, ValueError):
        return "the glossary could not be read, so its words went unchecked"
    return f'it says "{found[0].phrase}" where the glossary has "{found[0].term}"' if found else None


def line_fault(lines: Iterable[str]) -> str | None:
    """Why text is not fit for a public page, or None: what a pull request's text and a review's are both held to."""
    for line in lines:
        if CLOSING.search(line):
            return "it names an issue to close"
        said = leaks.private(line)
        if said:
            return f"a line {said}"
    return None


def public_fault(texts: Iterable[str]) -> str | None:
    """Why a pull request's title or description is not fit for a public page beyond line_fault(), or None. Each
    text is read whole, so a code span or a link's label that runs over a line is read as the page reads it."""
    for text in texts:
        fault = leaks.public_fault(text)
        if fault:
            return f"its text {fault}"
    return None


def file_lines(diff: str) -> list[str]:
    """The lines of the files in a diff, each without its mark: what follows a hunk's opening, up to the next
    file's part. A line of a file that reads like a header is still the file's."""
    lines: list[str] = []
    within = False
    # git ends a line at a newline alone: a form feed or another separator inside a line is the line's own.
    for line in diff.split("\n"):
        if DIFF_FILE.match(line):
            within = False
        elif DIFF_HUNK.match(line):
            within = True
        elif within and line[:1] in ("+", "-", " "):
            lines.append(line[1:])
    return lines


def copy_of(diff: str, texts: Iterable[str]) -> str | None:
    """Why the title or the description, in that order in `texts`, copies the diff, or None. Text that holds the
    opening of a file's part or a hunk of a diff anywhere holds the diff's own, as any copy of the whole prompt
    does. And a text copies a line of a file in the diff when it holds that line's letters and digits in order,
    whatever stands between them but a link's target: a line of COPY_WORDS words or more and COPY_MIN letters and
    digits, so a path or a short line that a description may name is no copy. Which line is not said: it may be
    what no report should hold.

    It is a backstop for a copy, not a reader of meaning: a copy disguised past it, as an instruction a writer
    obeys in its own words, is held by the brief alone."""
    lines = (line for line in file_lines(diff) if len([word for word in line.split() if letters(word)]) >= COPY_WORDS)
    held = {key for key in map(letters, lines) if len(key) >= COPY_MIN}
    for number, text in enumerate(texts):
        where = "its title" if number == 0 else "its description"
        if DIFF_OWN.search(text):
            return f"{where} holds a line of the diff's own"
        # A link's target is not shown on the page: what it shows is the words around it.
        whole = letters(LINK_TARGET.sub("", text))
        if any(key in whole for key in held):
            return f"{where} holds a line of the diff, whatever is put between its words"
    return None


def letters(text: str) -> str:
    """The text's letters and digits alone, in lower case."""
    return "".join(character for character in text.casefold() if character.isalnum())


def pushed_diff(sha: str) -> str | None:
    """The diff from where `sha` left main to `sha`, or None when git cannot give it."""
    base = ask("merge-base", MAIN, sha)
    return None if base is None else ask("diff", "--no-ext-diff", "--no-color", base, sha)


def written(branch: str, number: int, sha: str, report: Report) -> tuple[tuple[str, str] | str, str]:
    """The model's title and description, or why there is none to use; and the fault its report gave. The report
    gets a line that says whether the writer was given the lead's lines, from evidence_of(). Never raises."""
    given, used = evidence_of(number, sha)
    try:
        tier, body = brief()
        name = dispatch.tier(tier, "claude")
        prompt, kept = prompt_for(body, branch, number, sha, given)
        if given and not kept:
            given, used = "", "the evidence record was not used: with its lines, the prompt is more than dispatch takes"
        (report.did if given else report.left)(f"{branch}: {used}")
        done = dispatch.run(
            "claude",
            name,
            prompt,
            kind="pr-text",
            effort="low",
            tags={"branch": branch},
            timeout=WRITER_TIMEOUT,
            carry=False,
        )
    except Exception as error:  # noqa: BLE001 - whatever stops the model, the plain title is the answer
        return f"the pr-writer could not be run ({type(error).__name__}: {error})", review.NOT_GIVEN
    if done.status != "ok":
        said = done.error.splitlines()[0][:200] if done.error else "no answer"
        return f"the pr-writer's run was {done.status}: {said}", review.NOT_GIVEN
    title, description, met = parsed(done.output)
    fault = text_fault(title, description, number, pushed_diff(sha))
    return (f"the pr-writer's text was refused: {fault}" if fault else (title, description)), met


def plain_title(branch: str, number: int, sha: str) -> str:
    """The last commit's subject if it names this issue, else the branch's own name as words; each only when it is
    fit for a public page, and `Issue #NN: see its commits` when neither is."""
    subject = ask("log", "-1", "--format=%s", sha) or ""
    named = f"Issue #{number}: {branch.partition('-')[2].replace('-', ' ')}"
    # A title that copies a line of the diff is not used, nor a subject when the diff cannot be read to see.
    diff = pushed_diff(sha)
    readable = diff is not None
    fits = [subject] if subject.startswith(f"Issue #{number}: ") and len(subject) <= TITLE_MAX and readable else []
    for title in (*fits, named[:TITLE_MAX]):
        if not (line_fault([title]) or public_fault([title]) or worded(title) or (readable and copy_of(diff, [title]))):
            return title
    return f"Issue #{number}: see its commits"


def worded(title: str) -> str | None:
    """Why a title uses a phrase the glossary lists as not used for a term, as text_fault() holds the writer's, or
    None. A glossary that cannot be read refuses the title, as it refuses the writer's."""
    try:
        found = glossary.refused(title, "")
    except (OSError, ValueError):
        return "the glossary could not be read"
    return f'it says "{found[0].phrase}"' if found else None


# --- the review, as comments


def review_of(sha: str) -> tuple[dict, dict] | str:
    """The stamp for the tree of `sha` and the review behind it, or why there is no review to post."""
    left = ask("merge-base", MAIN, sha)
    how, stamp = review.standing(review.key_of(sha), review.key_of(left) if left else "")
    if how == review.UNOWED:
        return f"the push changes only files under {review.UNREVIEWED}/, which no review reads"
    if how != review.STAMPED:
        return f"this checkout holds no review stamp for the tree of {sha[:7]}"
    state = review.load()
    if not state or state["id"] != stamp["review"]:
        return f"review {stamp['review']} stamped the tree, and its findings are no longer in this checkout"
    return stamp, state


def flat(text: object) -> str:
    """The text on one line."""
    return " ".join(str(text).split())


def filled(first: str, text: str, indent: str) -> str:
    """`first` and then the text, wrapped under `indent`. No word is split, so a line stays as searchable as it was."""
    whole = {"break_long_words": False, "break_on_hyphens": False}
    return textwrap.fill(flat(text), WIDTH, initial_indent=first, subsequent_indent=indent, **whole)


def comment_for(vendor: str, stamp: dict, state: dict) -> tuple[str, str | None]:
    """The comment for one reviewer of a stamped review, and why its text is withheld when it is."""
    reviewer = state["reviewers"][vendor]
    readings = reviewer["readings"]
    findings = [found for found in state["findings"] if found["vendor"] == vendor]
    count = {outcome: sum(found["outcome"] == outcome for found in findings) for outcome in ("fixed", "dismissed")}
    # The model that read last, as the stamp has it; a reviewer that never read has only the one it was to use.
    model = readings[-1]["model"] if readings else reviewer["model"]
    # Which brief it ran is the comment's first word: a house review is by the vendor that wrote the change.
    runs = review.role(reviewer)
    head = (
        f"### {runs.removesuffix('-reviewer').capitalize()} review by {vendor} {model}\n\n"
        f"Review `{state['id']}` of tree `{stamp['key'][:12]}`, with `{review.UNREVIEWED}/` left out, read as the "
        f"`{runs}`; {state['author']} wrote the change.\n\n"
    )
    if not readings:
        return f"{head}This reviewer did not read the change: it was {review.WAIVED}.\n", None
    # A reading of an earlier review of the change counts toward its cap (#263). That review's findings are not here,
    # but for each it left open or fixed and not read back, which this review carried on and names.
    before = [reading for reading in readings if reading.get("review", state["id"]) != state["id"]]
    unread = [row for row in stamp.get("unread_change") or [] if row.get("vendor") == vendor]
    head += f"{len(readings)} reading(s) and {len(findings)} finding(s)"
    head += f": {count['fixed']} fixed, {count['dismissed']} dismissed." if findings else "."
    if before:
        head += f" {len(before)} of the readings were in an earlier review of the change, whose findings are not here"
        head += " but for those it carried on."
    if reviewer["waived"]:
        head += f" After that it was {review.WAIVED}."
    head += "\n\n"
    # A reading made before the slot was read has no fault on record.
    said = [text for reading in readings for text in (reading["unread"], reading.get("fault", review.NOT_GIVEN))]
    for found in findings:
        said += [f"{found['path']}:{found['line']}", found["claim"], found["fails"], found["reason"]]
    said += [path for row in unread for path in row.get("paths") or []]

    def withheld(fault: str) -> tuple[str, str]:
        return f"{head}The text of this report is withheld from this page: {fault}.\n", fault

    fault = line_fault(flat(text) for text in said)
    if fault:
        return withheld(fault)
    unread_back = review.unread_back(state)
    lines = []
    for reading in readings:
        where = f" in review {reading['review']}" if reading in before else ""
        first = f"Reading {reading['round']}{where}, by {reading['model']}, {reading['at']}, {reading['seconds']} s. "
        lines.append(filled(first + "Unread: ", reading["unread"], "    "))
        lines.append(filled(f"    {review.FAULT}: ", reading.get("fault", review.NOT_GIVEN), "    "))
    for found in findings:
        outcome = f"raised in reading {found['round']}; {found['outcome']}"
        if found.get("of"):
            outcome = f"raised in reading {found['round']} of review {found['of'][0]}; {found['outcome']}"
        if found in unread_back:
            outcome += ", and its reviewer has not read the fix"
        lines += ["", filled(f"{found['n']:3}  ", f"{found['path']}:{found['line']}  {outcome}", "     ")]
        lines.append(filled("     Claim: ", found["claim"], "     "))
        lines.append(filled("     Fails: ", found["fails"], "     "))
        if found["reason"]:
            lines.append(filled("     Dismissed: ", found["reason"], "     "))
    if not findings:
        lines += ["", "Findings: none"]
    for row in unread:
        lines += ["", filled("Not read: what changed since its last reading, in ", ", ".join(row["paths"]), "    ")]
    # A fence shows what it holds, but not a character no page shows: that is written out, so none is hidden.
    text = leaks.shown("\n".join(lines))
    # The fence is longer than any run of backticks inside it, so no text of a model's can close it.
    fence = "`" * max(3, 1 + max(map(len, BACKTICKS.findall(text)), default=0))
    # 200 is for the fence's tag, the lines between the parts and the line that says a report is cut.
    room = COMMENT_MAX - len(head) - 2 * len(fence) - 200
    if room < 0:
        return withheld("it does not fit in one comment")
    if len(text) > room:
        kept = text[:room].rpartition("\n")[0]
        short = len(text) - len(kept)
        text = f"{kept}\n\n(the report is cut here, {short:,} characters short: the review log holds the whole of it)"
    return f"{head}{fence}text\n{text}\n{fence}\n", None


def posted() -> set[tuple[int, str, str]]:
    """The pull request, review and vendor of each comment this clone has posted."""
    path = log_path().with_name(POSTED)
    if not path.is_file():
        return set()
    found = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
            found.add((row["pr"], row["review"], row["vendor"]))
        except (ValueError, KeyError, TypeError):
            continue  # a line cut short by a crash: at worst its comment is posted a second time
    return found


def post_review(number: int, sha: str, report: Report) -> None:
    """Post the review of the pushed tree on pull request `number`: a comment per reviewer, each once.

    Never raises: the stamp is the gate and the comment is the record, so the merge does not wait on one.
    """
    try:
        # Whether a review is owed is measured from origin's main as it is now, as the check at the push
        # measures it: an older main could show a push under docs/ alone as one that a stamp here covers.
        said = refusal("fetch", "-q", "--no-write-fetch-head", "origin", "main")
        if said:
            report.failed(f"#{number} gets no review comment: {MAIN} could not be fetched to measure from: {said}")
            return
        found = review_of(sha)
        if isinstance(found, str):
            report.left(f"#{number} gets no review comment: {found}")
            return
        stamp, state = found
        already = posted()
        there = [vendor for vendor in state["reviewers"] if (number, state["id"], vendor) in already]
        if there:
            report.left(f"#{number} already has the review by {' and '.join(there)}, so it was not posted again")
        for vendor in state["reviewers"]:
            if vendor in there:
                continue
            body, fault = comment_for(vendor, stamp, state)
            done = issue.gh("pr", "comment", str(number), "--body-file", "-", body=body)
            if done.returncode != 0:
                said = done.stderr.strip() or f"exit {done.returncode}"
                report.failed(f"#{number}: the review by {vendor} was not posted, and the merge goes on: gh: {said}")
                continue
            if fault:
                report.left(f"posted the review by {vendor} on #{number} without its text: {fault}")
            else:
                report.did(f"posted the review by {vendor} on #{number}")
            note = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "pr": number, "review": state["id"], "vendor": vendor}
            try:
                with log_path().with_name(POSTED).open("a", encoding="utf-8") as held:
                    held.write(json.dumps(note) + "\n")
            except OSError as error:
                report.failed(f"that it is posted could not be noted, so another push posts it again: {error}")
    except Exception as error:  # noqa: BLE001 - see the docstring
        why = f"{type(error).__name__}: {error}"
        report.failed(f"#{number}: the review was not posted in full, and the merge goes on ({why})")


# --- a push went through


def open_pull_request(branch: str, number: int, sha: str, report: Report) -> int | None:
    """Open the branch's pull request and return its number, or None if gh did not open it."""
    text, met = written(branch, number, sha, report)
    if review.met(met):
        # The pr-writer's own words, for the lead: they stay in this report, which is on no public page.
        report.left(f"{branch}: the pr-writer met a fault: {met[:FAULT_MAX]}")
    if isinstance(text, str):
        title, body = plain_title(branch, number, sha), f"Closes #{number}\n"
    else:
        title, body = text[0], f"{text[1]}\n\nCloses #{number}\n"
    done = issue.gh("pr", "create", "--head", branch, "--base", "main", "--title", title, "--body-file", "-", body=body)
    opened = PULL.search(done.stdout)
    if opened is None:
        report.failed(f"{branch}: gh did not open a pull request (exit {done.returncode}): {done.stderr.strip()}")
        return None
    report.did(f"opened #{opened[1]} for {branch}: {title}\n   {done.stdout.strip().splitlines()[-1]}")
    if isinstance(text, str):
        report.left(f"#{opened[1]} has the plain title and no description: {text}")
    return int(opened[1])


def merge(number: int, branch: str, sha: str, report: Report) -> bool:
    """Merge the pull request by squash at `sha`, if everything it rests on holds. True if it merged."""
    record = verify.recorded()
    if record is None or record[1] != sha or record[0] != ask("rev-parse", f"{sha}^{{tree}}"):
        report.left(
            f"#{number} is open and was not merged: verify has no pass on record in this checkout for "
            f"{sha[:7]}, and main takes only a tree verify passed"
        )
        return False
    said = refusal("fetch", "-q", "--no-write-fetch-head", "origin", "main")
    if said:
        report.failed(f"#{number} is open and was not merged: {MAIN} could not be fetched: {said}")
        return False
    if not holds(MAIN, sha):
        report.left(
            f"#{number} is open and was not merged: {branch} does not hold {MAIN}'s head, so the squash would "
            "put a tree on main that verify never saw. Bringing main in is the dev's word"
        )
        return False
    fields = "state,isDraft,baseRefName,headRefOid,mergeable"
    for _ in range(WAITS):
        held = json.loads(issue.asked("pr", "view", str(number), "--json", fields))
        if held["mergeable"] != "UNKNOWN":
            break
        time.sleep(WAIT_SECONDS)
    why = None
    if held["state"] != "OPEN":
        why = f"GitHub shows it as {held['state'].lower()}"
    elif held["isDraft"]:
        why = "it is a draft"
    elif held["baseRefName"] != "main":
        why = f"it is into {held['baseRefName']}, not main"
    elif held["headRefOid"] != sha:
        why = f"GitHub holds {held['headRefOid'][:7]} for it, not the {sha[:7]} that was pushed"
    elif held["mergeable"] == "CONFLICTING":
        why = "it conflicts with main"
    if why:
        report.left(f"#{number} was not merged: {why}")
        return False
    done = issue.gh("pr", "merge", str(number), "--squash", "--match-head-commit", sha)
    if done.returncode != 0:
        report.failed(f"#{number} was not merged: gh said: {done.stderr.strip() or f'exit {done.returncode}'}")
        return False
    report.did(f"merged #{number} by squash, at {sha[:7]}")
    report.merged[branch] = number
    said = refusal("fetch", "-q", "--no-write-fetch-head", "origin", "main")
    if said:
        report.failed(f"{MAIN} could not be fetched after the merge, so nothing was cleared: {said}")
        return False
    return True


def pushed(branch: str, sha: str, report: Report) -> bool:
    """Carry a branch whose push went through. True if it was merged, so the clear is owed."""
    if ask("rev-parse", "-q", "--verify", f"refs/heads/{branch}") != sha:
        return False  # a fetch brought this commit: it was not pushed from here
    number = commits.issue_of(branch)
    if number is None:
        report.left(f"{branch}: not named NN-short-name, so no issue is its own and no pull request was opened")
        return False
    found = pull_requests(branch)
    for pr in found:
        if pr["state"] == "MERGED" and pr["headRefOid"] == sha:
            report.left(f"{branch}: #{pr['number']} already merged {sha[:7]}, so no pull request was opened")
            if pr["baseRefName"] == "main":
                report.merged[branch] = pr["number"]
            return False
    current = next((pr for pr in found if pr["state"] == "OPEN"), None)
    if current is not None:
        report.left(f"{branch}: #{current['number']} is already open, so no second one was opened\n   {current['url']}")
        opened = current["number"]
    else:
        fault = issue.not_open(number)  # `Closes #NN` is written only for an open issue
        if fault:
            report.left(f"{branch}: {fault}, so no pull request was opened")
            return False
        opened = open_pull_request(branch, number, sha, report)
        if opened is None:
            return False
    # GitHub holding another commit for an open pull request means a later push: merge() says so, and the
    # review of this commit is not put beside that one.
    if current is None or current["headRefOid"] == sha:
        post_review(opened, sha, report)
    return merge(opened, branch, sha, report)


def tell(branch: str, report: Report, start: int, stopped: str = "") -> None:
    """Raise the dev's pop-up for a branch whose landing has ended; its lines of the report begin at `start`.

    `stopped` is why, when the landing ended in a crash that the report does not hold yet.
    Never raises: the landing has ended, and what a pop-up could not say is in the report.
    """
    how = "landed" if branch in report.merged else "did not land"
    try:
        number = commits.issue_of(branch)
        said = report.lines[start:]
        if number is None or not (said or stopped):
            return  # no landing was begun: the branch is no issue's, or a fetch brought the commit
        if branch in report.merged:
            why = notify.popup("landed", number, f"It is pull request #{report.merged[branch]}.")
        else:
            # The last line that is not a thing done says why: each way out without a merge adds one.
            line = next((line[3:] for line in reversed(said) if not line.startswith("  ")), "")
            why = notify.popup("failed", number, stopped or line or "`python tools/land.py --last` shows the report.")
    except Exception as error:  # noqa: BLE001 - see the docstring
        why = f"{type(error).__name__}: {error}"
    if why:
        report.left(f"{branch}: no pop-up told the dev that it {how}: {why}")
    else:
        report.did(f"{branch}: a pop-up told the dev that it {how}")


# --- clearing what has landed


def landed_by(tip: str, found: list[dict]) -> tuple[dict | None, str]:
    """The merged pull request that holds everything on a branch, or None and why the branch is kept."""
    merged = [pr for pr in found if pr["state"] == "MERGED"]
    for pr in merged:
        if pr["headRefOid"] == tip or holds(tip, pr["headRefOid"]):
            return pr, ""
    current = next((pr for pr in found if pr["state"] == "OPEN"), None)
    if current is not None:
        return None, f"its pull request #{current['number']} is open"
    if merged:
        number, head = merged[0]["number"], merged[0]["headRefOid"][:7]
        return None, f"it holds a commit that #{number} did not merge: it is at {tip[:7]}, and {head} was merged"
    if found:
        return None, f"its pull request #{found[0]['number']} was closed without a merge"
    return None, "it has no pull request"


def worktrees(cwd: Path = ROOT) -> list[dict]:
    """Each worktree git lists, the main one first: its folder under `path`, and the branch it has checked out."""
    listed = ask("worktree", "list", "--porcelain", cwd=cwd)
    if listed is None:
        raise RuntimeError("git could not list the worktrees")  # an empty list would read as every one gone
    found = []
    for block in listed.split("\n\n"):
        said = dict(line.partition(" ")[::2] for line in block.splitlines())
        if "worktree" in said:
            found.append({"path": Path(said["worktree"]), "branch": said.get("branch", "").removeprefix("refs/heads/")})
    return found


def same(one: Path, other: Path) -> bool:
    """Whether two paths name one folder."""
    return one.resolve() == other.resolve()


def shown(folder: Path, main: Path) -> str:
    """A worktree as the report names it: `the main worktree`, or its folder from the main worktree's root."""
    if same(folder, main):
        return "the main worktree"
    try:
        return folder.resolve().relative_to(main.resolve()).as_posix()
    except ValueError:
        return folder.as_posix()


def forward(report: Report) -> None:
    """Fast-forward local main to origin/main, where it is checked out or not. Nothing else ever moves main."""
    local = ask("rev-parse", "-q", "--verify", "refs/heads/main")
    remote = ask("rev-parse", "-q", "--verify", f"refs/remotes/{MAIN}")
    if not local or not remote or local == remote:
        return
    if not holds(local, remote):
        report.left(f"main holds a commit {MAIN} does not, and it changes only by a fast-forward")
        return
    trees = worktrees()
    holder = next((tree["path"] for tree in trees if tree["branch"] == "main"), None)
    if holder is None:
        # A fetch from this clone into main: git refuses it unless it is a fast-forward.
        said = refusal("fetch", "-q", "--no-write-fetch-head", ".", f"refs/remotes/{MAIN}:refs/heads/main")
        where = ""
    else:
        # The merge runs in the worktree that has main checked out, whichever one this run is in. git refuses
        # it there unless it is a fast-forward, and when it would overwrite a change not committed or a file
        # not tracked; a change to another file is carried over.
        where = f" in {shown(holder, trees[0]['path'])}"
        if not holder.is_dir():
            said = "its folder is not there, so git still counts main checked out: `git worktree prune` clears that"
        elif ask("symbolic-ref", "-q", "HEAD", cwd=holder) != "refs/heads/main":
            said = "it no longer has main checked out"  # it moved since it was listed: a merge would move another
        else:
            said = refusal("merge", "-q", "--ff-only", MAIN, cwd=holder)
    if said:
        report.left(f"main was not fast-forwarded{where}: {said}")
    else:
        report.did(f"fast-forwarded main{where} to {MAIN}, {remote[:7]}")


def unclean(folder: Path) -> str:
    """Why a worktree is kept for what it holds, or empty: a change not committed, or a file not tracked.

    A file git ignores is no reason: it goes with the worktree, as `git worktree remove` has it.
    """
    if not folder.is_dir():
        return "its folder is not there, so git still counts it checked out: `git worktree prune` clears that"
    # Named here, so that a setting of the repository's or the user's cannot hide a file from the count.
    said = ask("status", "--porcelain", "--untracked-files=normal", "--ignore-submodules=none", cwd=folder)
    # A file marked assume-unchanged (a lower-case tag) or skip-worktree (`S`) has changes status does not show.
    tags = ask("ls-files", "-v", cwd=folder)
    if said is None or tags is None:
        return "git could not read its status"
    if said:
        return "it holds files that are not committed or not tracked"
    if any(line[:1].islower() or line[:1] == "S" for line in tags.splitlines()):
        return "it holds files marked assume-unchanged or skip-worktree, whose changes git does not show"
    return ""


def removed(folder: Path, main: Path, name: str, tip: str) -> tuple[str, bool]:
    """Remove the worktree of branch `name`, landed at `tip`; never the main one. Empty if it is gone, else why not.

    The second value is whether to try again later: only when something had the folder open.
    """
    why = unclean(folder)
    if why:
        return why, False
    # What was found landed is what goes: the worktree still has that branch checked out, at that commit. One
    # git process reads both, from one reading of HEAD's name.
    head = (ask("rev-parse", "HEAD", "--symbolic-full-name", "HEAD", cwd=folder) or "").splitlines()
    if len(head) != 2 or head[1] != f"refs/heads/{name}":
        return f"it no longer has {name} checked out", False
    if head[0] != tip:
        return f"{name} moved on from {tip[:7]}, the commit found merged", False
    # The gate records that wait in its spool go to the log first, or they would go with the folder.
    try:
        gatelog._sweep([folder])
    except Exception:  # noqa: BLE001 - the spool is checked for below, whatever stopped the move
        pass
    if (folder / gatelog.SPOOL).exists():
        return "its spool of gate records could not be moved into the log", False
    # It is moved aside first. On Windows a folder that a process is in, or holds a file of, cannot be moved,
    # and git would otherwise delete every file it could before finding that the folder itself will not go.
    aside = folder.with_name(f"{folder.name}.landed-{os.urandom(3).hex()}")
    said = refusal("worktree", "move", str(folder), str(aside), cwd=main)
    if said:
        return f"git could not move it aside to remove it, as when a process has the folder open: {said}", True
    said = refusal("worktree", "remove", str(aside), cwd=main)
    if said:
        back = refusal("worktree", "move", str(aside), str(folder), cwd=main)
        left = f"; it is left at {aside.name}, as git would not move it back: {back}" if back else ""
        return f"git would not remove it: {said}{left}", False
    return "", False


def delete(name: str, tip: str, pr: dict, report: Report, cwd: Path = ROOT) -> None:
    """Delete a local branch that `pr` merged, found at `tip`, with its remote-tracking ref when that is at the
    merged head."""
    # Deleted only if it is still at `tip`: git checks that and deletes in one step. A branch a worktree has
    # checked out is not deleted: its worktree goes first, or it stays.
    trees = worktrees(cwd)
    where = next((tree["path"] for tree in trees if tree["branch"] == name), None)
    if where is not None:
        shown_as = shown(where, trees[0]["path"])
        report.left(f"kept {name}: #{pr['number']} merged it, but {shown_as} has it checked out")
        return
    said = refusal("update-ref", "-d", f"refs/heads/{name}", tip, cwd=cwd)
    if said:
        if ask("rev-parse", "-q", "--verify", f"refs/heads/{name}", cwd=cwd) is None:
            report.did(f"{name} was already gone: another run deleted it")
        else:
            report.left(f"kept {name}: it is no longer at {tip[:7]}, the commit #{pr['number']} was found to hold")
        return
    refusal("config", "--remove-section", f"branch.{name}", cwd=cwd)  # its upstream, if it had one
    report.did(f"deleted {name}: #{pr['number']} merged it")
    remote = f"refs/remotes/origin/{name}"
    if ask("rev-parse", "-q", "--verify", remote, cwd=cwd) == pr["headRefOid"]:
        refusal("update-ref", "-d", remote, cwd=cwd)  # GitHub deletes the branch at the merge; this is its record


def clear(report: Report) -> None:
    """Fast-forward main, and delete each local branch that GitHub shows as merged, with its worktree."""
    current = ask("symbolic-ref", "-q", "--short", "HEAD")
    trees = worktrees()
    main = trees[0]["path"] if trees else ROOT
    gone: list[tuple[str, str, dict]] = []
    try:
        rows = ask("for-each-ref", "refs/heads", "--format=%(refname:short) %(objectname)") or ""
        for row in rows.splitlines():
            name, _, tip = row.partition(" ")
            if name == "main":
                continue
            pr, why = landed_by(tip, pull_requests(name))
            if pr is None:
                report.left(f"kept {name}: {why}")
            else:
                gone.append((name, tip, pr))
    except issue.GhError as error:
        report.failed(f"GitHub could not be asked which branches have landed, so none was cleared: {error}")
        gone = []
    for name, tip, pr in list(gone):
        if name != current:
            continue
        if not same(ROOT, main):
            # The branch is this worktree's own, and this run is in its folder: a process of its own removes
            # them both once this run is over (after()).
            gone.remove((name, tip, pr))
            where = shown(ROOT, main)
            why = unclean(ROOT)
            if why:
                report.left(f"kept {name} and its worktree {where}: #{pr['number']} merged it, but {why}")
                continue
            at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
            report.later.append(
                {"branch": name, "tip": tip, "pr": pr, "path": ROOT.as_posix(), "main": main.as_posix(), "at": at}
            )
            report.did(
                f"{where} and {name} go once nothing has the folder open, as this run and the command that started "
                f"it do: #{pr['number']} merged it. `python tools/land.py --last`, from another folder, says when"
            )
            continue
        said = "it is checked out with changes that are not committed"
        if ask("status", "--porcelain", "--untracked-files=no") == "":
            said = refusal("checkout", "-q", "main")
            said = f"git would not switch to main: {said}" if said else ""
        if said:
            gone.remove((name, tip, pr))
            report.left(f"kept {name}: #{pr['number']} merged it, but {said}")
        else:
            report.did(f"switched from {name} to main")
    forward(report)
    # A branch another worktree has checked out goes with that worktree; the main worktree is never removed.
    held = {tree["branch"]: tree["path"] for tree in worktrees()[1:] if tree["branch"]}
    for name, tip, pr in gone:
        folder = held.get(name)
        if folder is not None:
            why, _ = removed(folder, main, name, tip)
            if why:
                report.left(f"kept {name} and its worktree {shown(folder, main)}: #{pr['number']} merged it, but {why}")
                continue
            report.did(f"removed the worktree {shown(folder, main)}: #{pr['number']} merged {name}")
        delete(name, tip, pr, report)


def after(job: dict) -> int:
    """Remove the worktree a run of this script was in, and its branch, once nothing has the folder open.

    Started by that run, as a process of its own in the main worktree, when its branch had landed: no process
    can remove the folder it is in, and on Windows none can while another is in it, as the push that started
    that run is. It waits AFTER_FIRST seconds, so that what the push's caller does next in the folder is done,
    then tries every AFTER_EVERY seconds for AFTER_WAIT more. Its report is a block of its own in the log, which
    names the landing it follows, since another run may have logged one since.
    """
    report = Report()
    folder, main = Path(job["path"]), Path(job["main"])
    name, tip, pr = job["branch"], job["tip"], job["pr"]
    try:
        log_path()  # found now, from the worktree's own files, while they are there
        where = shown(folder, main)
        report.did(f"after the landing of {name} by #{pr['number']}, at {job['at']}: its worktree {where}")
        time.sleep(AFTER_FIRST)
        ends = time.monotonic() + AFTER_WAIT
        while True:
            listed = next((tree for tree in worktrees(main) if same(tree["path"], folder)), None)
            if listed is None:
                # Another run removed the worktree meanwhile; the branch goes, if it is still there as it was.
                if ask("rev-parse", "-q", "--verify", f"refs/heads/{name}", cwd=main) is None:
                    report.did(f"{where} and {name} were already gone: another run removed them")
                else:
                    report.did(f"{where} was already gone: another run removed it")
                    delete(name, tip, pr, report, cwd=main)
                break
            why, again = removed(folder, main, name, tip)
            if not why:
                report.did(f"removed the worktree {where}: #{pr['number']} merged {name}")
                delete(name, tip, pr, report, cwd=main)
                break
            if not again or time.monotonic() > ends:
                report.left(f"kept {name} and its worktree {where}: #{pr['number']} merged it, but {why}")
                break
            time.sleep(AFTER_EVERY)
    except Exception as error:  # noqa: BLE001 - nothing waits on this process, so the log is where a crash goes
        report.failed(f"the removal of {name}'s worktree stopped ({type(error).__name__}: {error})")
    report.keep()
    return 0


def hand_on(report: Report) -> None:
    """Start after() for the worktree this run is in, when its branch has landed. Never raises."""
    for job in report.later:
        try:
            # A process group of its own, and on Windows the windowless console launch.start() gives it, so that
            # nothing the push's console or group is sent reaches it, and the push returns without waiting for it.
            if launch.WINDOWS:
                detached = {"creationflags": launch.CREATE_NEW_PROCESS_GROUP}
            else:
                detached = {"start_new_session": True}
            launch.start(
                [sys.executable, str(Path(__file__).resolve()), "--after", json.dumps(job)],
                cwd=job["main"],
                env={**apart(), GUARD: "1"},
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                **detached,
            )
        except Exception as error:  # noqa: BLE001 - the worktree stays, and the report says so
            report.left(
                f"kept {job['branch']} and its worktree: the process that removes them could not start "
                f"({type(error).__name__}: {error})"
            )
    report.later = []


# --- entry


def hooked(pairs: list[str], report: Report) -> None:
    """Act on the remote-tracking refs the hook saw move, each given as REF:SHA."""
    main_moved = merged = False
    for pair in pairs:
        ref, _, sha = pair.rpartition(":")
        name = ref.removeprefix("refs/remotes/origin/")
        if name == "main":
            main_moved = True
        elif name != "HEAD" and sha.strip("0"):
            start = len(report.lines)
            try:
                merged = pushed(name, sha, report) or merged
            except issue.GhError as error:
                report.failed(f"{name}: GitHub could not be reached, so nothing was opened or merged: {error}")
            except Exception as error:
                # main reports the crash and the run stops there; the dev is told first that this landing did.
                tell(name, report, start, f"land.py stopped ({type(error).__name__}: {error})")
                raise
            tell(name, report, start)
    if main_moved or merged:
        clear(report)


def last() -> int:
    path = log_path()
    blocks = path.read_text(encoding="utf-8").split(f"{HEADER} ") if path.exists() else []
    print(f"{HEADER} {blocks[-1]}".rstrip() if len(blocks) > 1 else "land has not reported yet")
    return 0


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if argv == ["--last"]:
        return last()
    if len(argv) == 2 and argv[0] == "--after":
        return after(json.loads(argv[1]))
    by_hand = argv == ["--clear"]
    if not by_hand and (argv[:1] != ["--hook"] or len(argv) < 2):
        print(__doc__)
        return 2
    report = Report()
    try:
        if by_hand:
            said = refusal("fetch", "-q", "--prune", "origin")
            if said:
                report.failed(f"could not fetch from origin, so this clears from what is already here: {said}")
            clear(report)
            if not report.lines:
                report.did("nothing to clear: main is at origin/main and no local branch has landed")
        else:
            hooked(argv[1:], report)
    except Exception as error:  # noqa: BLE001 - a crash is a line of the report: the push or the fetch stands
        report.failed(f"land.py stopped ({type(error).__name__}: {error}); what is above was done")
    # Started before this run's report is kept, so that a failure to start is a line of it. The report after()
    # logs comes well after this one: it waits AFTER_FIRST seconds first.
    hand_on(report)
    report.keep()
    return 1 if by_hand and report.failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
