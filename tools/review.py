"""review: the landing gate. Both vendors that did not write a change read it, and the tree gets a stamp.

A change under crates/ is also read against the house rulebook, by the vendor that wrote it.

Usage, from the repo root:
    python tools/review.py                    take the review's next step for the tree as it stands
        --author VENDOR                       who wrote the change, when it is not the tool running this
        --issue NN                            the issue the change is for, when the branch does not name it
        --without VENDOR                      go on without a reviewer that cannot answer: on Tyler's word only
        --restart                             drop the review that is open and read the change afresh
        --timeout SECONDS                     how long one reviewer may take
    python tools/review.py --fixed N [N ...]  record that findings were fixed
    python tools/review.py --dismiss N WHY    record that a finding is dismissed, with the lead's reason
    python tools/review.py --status           print the review, and how the stamp stands for this tree
    python tools/review.py --scratch          make a scratch clone of the tree a review reads, outside the repo

Run it after verify has passed and before Tyler is asked for the commit. It reads the working tree, so what is
reviewed is what would be committed. A reviewer reports and the lead acts: this script gives no verdict on
the change, only a stamp that says each finding was closed.

The next step is the first of these that applies:
    1. No review is open. One starts: the two vendors that are not the author's each run the `bug-reviewer`
       brief (harness/agents/) on its tier, read-only through tools/dispatch.py, side by side. When the
       change touches crates/, the author's vendor runs the `house-reviewer` brief beside them, on that
       brief's tier: it holds the change to .agents/skills/house-review/SKILL.md, and what that asks for is
       a context that never saw the author's view, not another vendor. No reviewer is shown another's
       report, and each vendor has one brief in a review.
    2. A reviewer has not reported. It is run again. A run that failed is tried once more by itself; a
       vendor whose CLI is missing, that ran out of time, or whose report cannot be parsed has not reviewed.
    3. A finding is neither fixed nor dismissed. Nothing runs: the findings print, numbered.
    4. The tree has changed since a reviewer read it. Each reviewer with a finding marked fixed reads the
       diff since the tree it read, once; one whose findings were all dismissed does not read again. There
       is no third reading. This holds for either brief.
    5. The stamp is written, and the dismissals print for the lead's report to Tyler.

While reviewers read side by side, each report is previewed as it comes in: once its run has ended, its
report parses, and the tree outside docs/ is still the one they read, its findings print under a `-- preview:`
line while another reviewer still reads, so the lead can reproduce one before the last run ends. A preview
goes to this command's output alone and to no file: it adds nothing a reviewer could read, though the run
log beside the review log holds each answer whole once its run ends, as tools/dispatch.py has always written
it. It is provisional: nothing
is saved until every run has ended, so no preview can be closed, waive a reviewer or earn a stamp, and a
second command waits for the run as ever. Findings are numbered in the order their reports came in, and a
number a preview gives is the one its finding keeps. A run that failed, or whose report does not count, gives
no preview; once the tree has moved, no report of the run counts and every preview of it is void. The lead
reproduces a finding in the clone --scratch makes, which holds the tree verify passed: an edit to the
worktree itself moves the tree, and voids the run.

A prose change, one whose every path outside docs/ is a `.md` file outside crates/ and tools/ (a skill, a
brief, an instruction file), is read by one reviewer, once (Tyler, 2026-12-14): the first vendor of FAST
that did not write it. Its fixes are not read back, and the stamp lists them as such. A review that began as
a prose one writes no stamp once the change holds more: --restart reads it with both reviewers.

What a reviewer is given: the brief; the diff, as a file under local/review/, because a prompt is capped
(dispatch.MAX_PROMPT) and a worker reads nothing outside the repo; the files it changes; and the issue's
title and body when the account gh runs as wrote it. On a second reading, its own findings that were marked
fixed. Never the author's account of the change, so never a reason for a dismissal. The `house-reviewer`'s
diff holds what the change does under crates/ and nothing else: its rulebook is for the code there.

What a reviewer gives back beside its findings: what it left unread, and under `Fault:` what its environment
did to it, a tool call that was refused or failed, a command that printed nothing, a file its brief names
that is not there (tools/check/briefs.py holds that slot's one line). The fault is kept on the reading, in
the open review, the stamp and the review log, and printed beside `unread:`. One that says more than `none`
is printed again on a `--` line of its own, there, under --status and when the stamp is written: it is a
lead for the lead, to name in the build report, and it holds back no stamp. A report without the line still
counts, and its fault reads `not given`: a missing line is not worth another run of a large model. A report
that is refused has no reading to keep its fault on, whether it failed to parse, as one does that cannot
give the diff's last word because the diff would not open, or parsed and was refused for a rulebook left
unread or a tree that moved. Its `Fault:` lines are read all the same, from the whole answer: the fault is
printed under the refusal and written to the review log with it.

A `bug-reviewer` is given four lines more, to reach a caller the diff does not show: the reads its CLI has
(dispatch.READS), since the three read with different calls; the file list, every path of
the tree it reads; the names list, a row for each place a Python file uses a name the diff defines,
changes or removes; and the names folder, for a name the diff does not change. Both lists are files beside
the diff, written anew for each reading from the tree it reads, so both reviewers of one tree are given the
same two files and neither holds a word of a report. Each names its tree on its first line and its count on
its last. The names list matches by name alone, and its last lines name each file it could not read:
names_list() has which. The names folder is under local/names/, named by its tree and written once for it:
a file `NAME.txt` for each name a Python file of the tree defines, holding what tools/names.py prints for
NAME, each definition with its signature and each place that may call it. The names list and the folder are
made from one reading of the tree's Python, which tools/names.py does and keeps.

The diff runs from where the branch left origin/main to the working tree, with docs/ left out: a change
under docs/ is not reviewed. The stamp is keyed the same way, by the hash of the tree without docs/, so a
decisions entry written after the review leaves the stamp standing and any other edit makes it stale.
It also names the base its review measured from, keyed the same way (Tyler, 2026-12-09): one tree can be
reached from two bases, and the diff from the second is not the one that was read. So a stamp is stale for
the same tree measured from another base, as it is when a branch that took in main kept its own side of
every file, and with no base to measure from no stamp stands.
A push is refused without it: the pre-push hook runs the `review-stamp` check (tools/check/reviewed.py),
which reads the stamp through standing() here.

What is refused, each with a line that says why:
    a tree verify has not passed: no run is spent on one, no stamp is written for one, and no scratch clone
        is made of one, as no review reads it
    an author that is not named: the tool is read from the environment as tools/gatelog.py reads it, and a
        run from a person's own terminal carries no name, so it gives --author
    a report that is not one fenced block at the answer's end, that has no `Unread:` line, that gives
        neither a finding nor `Findings: none`, or whose finding lacks `path:line`, its claim or how it
        fails: it does not count as a review
    a report without the word the diff file ends on: nothing shows that its reviewer read the diff
    a `house-reviewer`'s report whose `Unread:` line names the rulebook: it read against no rules
    a dismissal whose reason is under three words
    a finding marked fixed while the tree is as its reviewer last read it, which for the `house-reviewer`
        is the part under crates/, the only part it is given again; or marked again once its
        reviewer has read the fix; and a stamp while a fix not yet read back was marked on another tree
    a tree that changed since it was last read when no fix is waiting to be read back, or while one
        reviewer has still to read it: every reviewer reads the one change, so --restart reads it
    a report on a tree that changed while its reviewer read: what it read is not one tree
    a stamp when where the branch left origin/main moved while the change was read, as a fetch can move it
    a review opened on another branch, or from another place on origin/main
    a restart while a finding is neither fixed nor dismissed: a finding is never dropped unanswered
    a stamp for a change that touches crates/ from a review that began before it did, and so has no
        `house-reviewer`: --restart reads it with one
    a second command while one is running in this worktree

Where things are kept, none of it committed:
    the open review        `o2-review.json` in this worktree's git directory
    the stamp              `o2-reviewed-tree` beside verify's record: the key, the base's key, the whole tree,
                           the reviewers with each reading and what it gave as unread and as its fault, who
                           was waived, each fix no reviewer read back, and the counts. One read by a single
                           bug-reviewer stands only for a change that is prose from the base it is asked from
    a scratch clone        `o2-scratch/<worktree>-<path>-<tree>` in the system's temporary folder, which is
                           refused inside the repo where reviewers read: named by this worktree's folder, a hash
                           of its path and the first 12 characters of the tree's hash, it holds the change
                           staged over the branch's commit. It is made whole or not at all, then found again as
                           it was left; the lead deletes it
    the review log         `o2-review-YYYY-MM.jsonl` beside the run log: each reading with its unread and its
                           fault, each finding and each outcome under the reviewer's vendor, model and
                           brief, and each waiver
    each run               tools/dispatch.py's log, kind `review`, tagged with the review's id and the round

Exit codes: 0 the stamp is written, or is for this tree, or no review is owed, or an outcome was recorded, or
a scratch clone is made or found; 1 the review is still open, or something was refused; 2 usage.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import commits  # noqa: E402
import dispatch  # noqa: E402
import gatelog  # noqa: E402
import issue  # noqa: E402
import names  # noqa: E402
import verify  # noqa: E402
from briefs import SLOT as FAULT  # noqa: E402

ROOT = TOOLS.parent
BRIEFS = ROOT / "harness" / "agents"
# The two briefs: every change gets the first from both other vendors, a prose change from one, and a change
# under HOUSED the second.
BUG, HOUSE = "bug-reviewer", "house-reviewer"
# The top-level folder the house rulebook is for.
HOUSED = "crates"
VENDORS = tuple(dispatch.CLI)
MAIN = "origin/main"
KIND = "review"
STATE = "o2-review.json"
STAMP = "o2-reviewed-tree"
LOCK = "o2-review.lock"
LOG = "o2-review-{month}.jsonl"
DIFFS = "local/review"
# The folder, in the system's temporary folder, where --scratch makes a clone of the tree under review.
SCRATCH = "o2-scratch"
# What a preview tells the lead, under each one.
PROVISIONAL = (
    "   Provisional until every run ends: then it counts if the tree has not moved, and a number here is the one\n"
    "   its finding keeps. Until then nothing closes a finding, waives a reviewer or stamps. Reproduce a finding\n"
    "   in the clone `python tools/review.py --scratch` makes: an edit to this worktree voids every reading."
)
VOID = "no report of this run counts, and every preview of it is void"
# The top-level folder a review leaves out, and so the stamp's key does too.
UNREVIEWED = "docs"
# What standing() answers.
UNOWED, STAMPED, STALE, UNSTAMPED = "unowed", "stamped", "stale", "unstamped"
# A reviewer reads the whole diff and the files around it, on its vendor's large model.
TIMEOUT = 1800
# How often one reviewer reads one change: the whole of it, then the fixes.
READINGS = 2
# The vendors in the order they read a change, fastest first by the run log: the one reviewer of a prose change
# is the first of them that did not write it.
FAST = ("chatgpt", "claude", "gemini")
# What a prose change's paths end in.
PROSE = ".md"
# The top-level folders whose files are never prose to a review, whatever they end in.
CODE = (HOUSED, "tools")
REASON_WORDS = 3
WAIVED = "waived on the dev's word"
# What the lead does with a fault a reviewer met: docs/design/harness.md, "Skills and agents", has the rule.
FAULT_NEXT = "It is a lead and stops no stamp: put right what the build can, and name it in the build report."
STAT_MAX = 6000
EARLIER_MAX = 6000
FENCE = re.compile(r"^\s*(?:```|~~~)")
FIELD = re.compile(rf"^(?:[-*]\s+)?\**(Diff end|Finding|Claim|Fails|Unread|Findings|{FAULT})\**\s*:\**\s*(.*)$")
# What a reading's fault reads when its report had no `Fault:` line, or one left empty or as the brief has it.
NOT_GIVEN = "not given"
# A fence's own line: its marks, and after backticks nothing that holds another, which a code span would.
FENCE_LINE = re.compile(r"^(?:`{3,}[^`]*|~{3,}.*)$")
# The diff file's last line, which ends in a word drawn for that file. A report gives the word back.
ENDING = "end of diff: {word}"
# What a house-reviewer's `Unread:` line names when it did not read the rules it reports against.
RULEBOOK = re.compile(r"SKILL\.md|(?<![\w/.-])rulebook(?!\.\w|[\w/-])", re.IGNORECASE)
# A slot of the brief's report block left as the brief has it.
UNFILLED = re.compile(r"<[^<>]*>")
PLACE = re.compile(r"(?P<path>[^\s:][^:]*?):(?P<line>\d+)(?:\s*[-–]\s*\d+)?")
# A hunk's header in a diff: where it starts on each side, and how many lines it holds there.
HUNK = re.compile(rb"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)
# How a row of the names list ends where the name is defined.
DEFINED = " defined"
# How much of a tree's key names its names folder.
FOLDER_KEY = 12


def git(*args: str, stdin: str | None = None) -> str:
    """Run git in the repo and return what it printed; raise if git fails."""
    done = subprocess.run(
        ["git", *args], cwd=ROOT, input=stdin, capture_output=True, text=True, encoding="utf-8", check=True
    )
    return done.stdout


def raw(*args: str) -> bytes:
    """What a git command printed, as bytes: a file's content is not always UTF-8, and git() reads only that."""
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def key_of(tree: str) -> str:
    """The tree that `tree` names with docs/ left out: what a review covers, and what its stamp is for."""
    rows = [row for row in git("ls-tree", "-z", tree).split("\0") if row]
    # The folder alone: a file or a link of that name at the top level is not under docs/.
    rows = [row for row in rows if not (row.startswith("040000 tree ") and row.split("\t", 1)[1] == UNREVIEWED)]
    return git("mktree", "-z", stdin="".join(f"{row}\0" for row in rows)).strip()


def kept(name: str) -> Path:
    """A file of this script's in this worktree's git directory, beside verify's record."""
    return (ROOT / git("rev-parse", "--git-path", name).strip()).resolve()


def load(name: str = STATE) -> dict | None:
    """The open review, or with STAMP the stamp; None if there is none."""
    path = kept(name)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def standing(key: str, base: str) -> tuple[str, dict | None]:
    """How the stamp stands for the tree whose key is `key`, and the stamp when there is one to read.

    `base` is the key of the tree the change is measured from: where the branch left main. The answer is
    UNOWED when the two keys are one, so nothing outside docs/ changed; STAMPED when the stamp is for
    `key` from `base`; STALE when it is for another tree, or for this one from another base; UNSTAMPED when
    no stamp is here. `base` is empty when the change can be measured from nowhere: a review is then owed,
    and no stamp stands for it. tools/check/reviewed.py and tools/doctor.py ask this too, so a push, the
    report and --status give one answer; stale_why() says which of the two a STALE stamp is for.

    A record that lacks what stamp() always writes is no stamp: its tree, its base, its review, the time,
    and who read the change or was waived. Neither is one for this tree whose review had no
    `house-reviewer`, read or waived, when the change from `base` touches crates/.
    """
    if key == base:
        return UNOWED, None
    try:
        held = load(STAMP)
    except ValueError:
        held = None  # not JSON, so nothing here wrote it
    if not isinstance(held, dict) or not all(held.get(name) for name in ("key", "base", "at", "review")):
        return UNSTAMPED, None
    if not held.get("reviewers") and not held.get("waived"):
        return UNSTAMPED, None
    # One tree can be reached from two bases, and its review read the diff from one of them alone.
    if held["key"] != key or held["base"] != base:
        return STALE, held
    # The author's vendor is a reviewer only as the house-reviewer, so its waiver is that brief's.
    house = any(isinstance(row, dict) and row.get("brief") == HOUSE for row in held.get("reviewers") or [])
    if base and housed(base, key) and not house and held.get("author") not in (held.get("waived") or []):
        return UNSTAMPED, None
    # A stamp read by one bug-reviewer, as a prose change's is, stands only for a change that is prose from `base`.
    rows = [row for row in held.get("reviewers") or [] if isinstance(row, dict)]
    # A row saved before there were two briefs names none, and was a bug-reviewer's, as role() has it.
    bugs = {row.get("vendor") for row in rows if row.get("brief", BUG) == BUG} | set(held.get("waived") or [])
    others = set(VENDORS) - {held.get("author")}
    if not others <= bugs and not (base and prose(base, key)):
        return UNSTAMPED, None
    return STAMPED, held


def stale_why(held: dict, key: str, base: str) -> str:
    """Why a stamp that standing() calls STALE for `key` from `base` stands for no review of it, in a clause."""
    if held["key"] != key:
        return f"the stamp is for tree {str(held['key'])[:12]}, and this tree is {key[:12]}"
    now_from = f"from {base[:12]}" if base else f"from nowhere, as where it left {MAIN} is not known"
    return (
        f"the stamp's review measured this tree from base {str(held['base'])[:12]}, and the change is now "
        f"measured {now_from}: the diff is not the one that was read"
    )


def write(name: str, text: str) -> None:
    """Put a file in place whole, so that a reader never finds half of one."""
    path = kept(name)
    scratch = path.with_name(f"{path.name}.new")
    scratch.write_text(text, encoding="utf-8")
    scratch.replace(path)


def save(state: dict) -> None:
    write(STATE, json.dumps(state, indent=1) + "\n")


@contextlib.contextmanager
def alone():
    """Hold this worktree's review for one command: two at once would each save over the other's work.

    Raises FileExistsError, with the lock's path, while another command holds it.
    """
    path = kept(LOCK)
    path.open("x").close()
    try:
        yield
    finally:
        path.unlink(missing_ok=True)


def log(kind: str, state: dict, **facts: object) -> None:
    """Append a record to the review log. Never raises: a review stands whether or not it is logged."""
    entry = {"at": now(), "kind": kind, "review": state["id"], "author": state["author"], **facts}
    try:
        path = gatelog.log_dir() / LOG.format(month=time.strftime("%Y-%m"))
        with path.open("a", encoding="utf-8") as held:
            held.write(json.dumps(entry) + "\n")
    except Exception as error:  # noqa: BLE001 - see the docstring
        print(f"review: not logged: {kind} ({type(error).__name__}: {error})", file=sys.stderr)


# --- what a reviewer is given


def brief(name: str) -> tuple[str, str]:
    """The brief `name`, BUG or HOUSE: its tier, and its body."""
    path = BRIEFS / f"{name}.md"
    _, front, body = path.read_text(encoding="utf-8").split("---\n", 2)
    tier = re.search(r"^tier:\s*(\S+)", front, re.MULTILINE)
    if tier is None:
        raise ValueError(f"{path.name} names no tier")
    return tier[1], body.strip()


def role(reviewer: dict) -> str:
    """The brief a reviewer of a review runs. A review saved before there were two briefs names none."""
    return reviewer.get("brief", BUG)


def housed(start: str, key: str) -> bool:
    """Whether anything under crates/ differs between two trees, so the change owes a house review."""
    return bool(git("diff", "--no-ext-diff", "--name-only", start, key, "--", f"{HOUSED}/").strip())


def prose(start: str, key: str) -> bool:
    """Whether every path that differs between two trees is a `.md` file outside crates/ and tools/.

    Renames are not detected, so a file moved out of tools/ or crates/ counts by the path it left as well.
    """
    names = git("diff", "--no-ext-diff", "--no-renames", "--ignore-submodules=none", "--name-only", "-z", start, key)
    paths = [path for path in names.split("\0") if path]
    return bool(paths) and all(path.endswith(PROSE) and path.split("/", 1)[0] not in CODE for path in paths)


def issue_text(number: int | None) -> tuple[str, str]:
    """The issue's title and body for the reviewers, and a line for the lead saying what they are given.

    The text is given only when the account gh runs as wrote the issue: any other account's is a report.
    """
    if number is None:
        return "", "no issue is given to the reviewers: the branch names none, and neither did --issue"
    try:
        held = json.loads(issue.asked("issue", "view", str(number), "--json", "author,title,body"))
        dev = issue.asked("api", "user", "--jq", ".login").strip()
    except (issue.GhError, ValueError) as error:
        return "", f"issue #{number} could not be read, so the reviewers are not given it: {error}"
    if held["author"]["login"].lower() != dev.lower():
        return "", f"issue #{number} was not written by the dev's account, so the reviewers are not given it"
    body = held["body"].replace("\r\n", "\n").strip()
    return f"#{number}: {held['title']}\n\n{body}", f"the reviewers are given issue #{number}"


def paths_of(tree: str) -> list[str]:
    """Every path of a tree."""
    return [path for path in git("ls-tree", "-r", "-z", "--name-only", tree).split("\0") if path]


def file_list(key: str) -> tuple[str, int]:
    """The file list of the tree `key`, and how many paths it holds: a reviewer opens a file by a path from it."""
    paths = paths_of(key)
    head = f"files of tree {key}, {UNREVIEWED}/ left out: {len(paths)} paths"
    return "\n".join([head, *paths, f"end of the file list: {len(paths)} paths"]) + "\n", len(paths)


def names_list(start: str, key: str, sources: dict[str, dict | None] | None = None) -> tuple[str, int]:
    """The names list of the diff from `start` to `key`, and how many rows it holds.

    A name is in it when a line the diff takes out or puts in sits in its definition, as names.touched()
    finds one, on either side: so a name the diff removes has its rows. A row is a place a Python file of
    `key` uses such a name: as a name, as an attribute, as a keyword in a call, in an import, or where it
    is defined. A use under another name that an import gives it,
    `from issue import asked as ask`, has a row too, wherever a file uses that other name. Only the name is
    matched, so another module's function of the same name has rows too, and the brief says so. Its last
    lines name each file it could not read: one that is not Python, one that does not parse, and one whose
    changed names could not all be found. `sources` is names.of_tree() of `key`, when the caller has it.
    """
    sides = ((start, set(paths_of(start))), (key, set(paths_of(key))))
    changed = git("diff", "--no-ext-diff", "--no-renames", "-z", "--name-only", start, key).split("\0")
    changed = [path for path in changed if path]
    moved = [path for path in changed if path.endswith(names.NAMED)]
    sources = names.of_tree(key) if sources is None else sources
    # The side the diff leaves is read for the files it changes alone, and nothing of it is kept.
    before = names.of_tree(start, moved, keep=False)
    found: set[str] = set()
    unfound: set[str] = set()
    for path in moved:
        spans: tuple[list[range], list[range]] = ([], [])
        # As text whatever an attribute says of the file, and as bytes: no `-diff` and no Latin-1 line hides a hunk.
        patch = raw("diff", "--no-ext-diff", "--no-color", "--no-renames", "--text", "-U0", start, key, "--", path)
        for hunk in HUNK.finditer(patch):
            at, taken, to, put = (1 if part is None else int(part) for part in hunk.groups())
            spans[0].append(range(at, at + taken))
            spans[1].append(range(to, to + put))
        for (_, held), facts, lines in zip(sides, (before.get(path), sources.get(path)), spans, strict=True):
            if facts is not None:
                found |= names.touched(facts, lines)
            elif path in held:
                unfound.add(path)
    unparsed = sorted(path for path, facts in sources.items() if facts is None)
    # The other names an import gives a changed name, in any file: each to the names it may stand for.
    others: dict[str, set[str]] = {}
    for facts in filter(None, sources.values()):
        for name, other in names.renamed(facts):
            if name in found:
                others.setdefault(other, set()).add(name)
    rows: dict[tuple[str, str, int], str] = {}
    for path, facts in sorted(sources.items()):
        for word, line, kind in names.uses_of(facts) if facts is not None else []:
            hits = [(word, DEFINED if kind == "defined" else "")] if word in found else []
            if kind == "ref":
                hits += [(name, f" as {word}") for name in others.get(word, ())]
            for name, how in hits:
                place = (name, path, line)
                # On one line a definition stands over a use, and a use under another name over a bare one.
                rows[place] = max(rows.get(place, ""), how, key=lambda held: (held == DEFINED, held))
    other = [path for path in changed if not path.endswith(names.NAMED)]
    listed = [
        f"names of tree {key}: {len(rows)} rows, `name path:line`, one for each place a Python file uses a name "
        "whose definition the diff changes: a name that a Python file or a class in it defines. "
        "Matched by the name alone. A function inside a function has no rows of its own.",
        *(f"{name} {path}:{line}{rows[name, path, line]}" for name, path, line in sorted(rows)),
        f"changed and not Python, so a name it holds has no rows: {', '.join(other) or 'none'}",
        f"Python that does not parse, so no use inside it has a row: {', '.join(unparsed) or 'none'}",
        "changed Python whose changed names could not all be found, so some have no rows: "
        f"{', '.join(sorted(unfound)) or 'none'}",
        f"end of the names list: {len(rows)} rows",
    ]
    return "\n".join(listed) + "\n", len(rows)


def aids_for(review: str, vendor: str, start: str, key: str, folder: Path) -> str:
    """The lines of a bug-reviewer's prompt that name its reads, its two lists and the names folder.

    This writes the lists beside the diff, and the folder where names.write_folder() keeps one. Each is
    named by the trees it is made from and not by the reviewer: two reviewers of one diff are given the
    same files.
    """
    text = f"Your reads: {dispatch.READS[vendor]}\n"
    sources = names.of_tree(key)
    rows = names_list(start, key, sources)
    made = (
        ("The file list", folder / f"{review}-{key[:8]}-files.txt", file_list(key), "paths"),
        ("The names list", folder / f"{review}-{start[:8]}-{key[:8]}-names.txt", rows, "rows"),
    )
    for title, path, (listed, count), unit in made:
        path.write_text(listed, encoding="utf-8")
        text += f"{title}: `{path.relative_to(ROOT).as_posix()}`, {count:,} {unit}\n"
    others = [path for path in paths_of(key) if not path.endswith(names.NAMED)]
    kept, count = names.write_folder(names.Tree(sources), f"tree {key}", key[:FOLDER_KEY], others)
    text += f"The names folder: `{kept.relative_to(ROOT).as_posix()}`, {count:,} names\n"
    return text


def prompt_for(
    body: str, diff: str, lines: int, stat: str, earlier: list[dict] | None, given: str, part: str, aids: str = ""
) -> str:
    """The brief, then the change as data. `earlier` is None on a first reading.

    `part` says which part of the change the diff holds, and is empty when it holds all of it. `aids` is
    what aids_for() gives a bug-reviewer, and empty for any other brief.
    A list of earlier findings too long for the prompt is written beside the diff, whole, and named.
    """
    if len(stat) > STAT_MAX:
        stat = f"{stat[:STAT_MAX]}\n(the list is cut here: the diff names every file)"
    reading = "the first: the diff is the whole change"
    if earlier is not None:
        reading = "the second: the diff is what changed since you last read"
    text = f"{body}\n\n## The change\n\nReading: {reading}\nThe diff: `{diff}`, {lines:,} lines{part}\n{aids}\n"
    text += f"Files changed:\n{stat.rstrip()}\n"
    if earlier is not None:
        listed = "\n".join(f"- {found['path']}:{found['line']}: {found['claim']}" for found in earlier) or "none"
        if len(listed) > EARLIER_MAX:
            beside = f"{diff.removesuffix('.diff')}-earlier.txt"
            (ROOT / beside).write_text(listed + "\n", encoding="utf-8")
            listed = f"{len(earlier)} findings, listed in `{beside}`: read that file too"
        text += f"\nYour earlier findings that this diff is meant to put right:\n{listed}\n"
    head = "\nThe issue this change is for, written by the dev's account:\n\n"
    room = dispatch.MAX_PROMPT - len(text) - len(head) - 200
    if given and room > 0:
        cut = f"\n(the issue is cut here, {len(given) - room:,} characters short)" if len(given) > room else ""
        text += head + given[:room] + cut + "\n"
    return text


# --- what a reviewer returns


def met(fault: str | None) -> bool:
    """Whether a reading's fault names one: it is given, and says more than `none`."""
    return fault not in (None, NOT_GIVEN) and fault.strip("`'\" .").lower() != "none"


def fault_in(lines: list[str], field: re.Pattern[str] = FIELD) -> str:
    """What the `Fault:` lines among `lines` say, or NOT_GIVEN when none says anything.

    It reads any answer, a report that does not count among them: a worker that could not open its diff
    says so here, in a report refused for want of the diff's last word. `field` matches a line that opens a
    slot of the report, the slot's name first and its text second. A line under a `Fault:` line carries it
    on, up to a blank line, a fence or another slot. A worker may give a line for each fault it met, and
    each is kept, in one. A line left empty, or as the brief has it, says nothing.
    """
    said: list[str] = []
    within = False
    for line in (line.strip() for line in lines):
        slot = field.match(line)
        if slot is not None:
            within = slot[1].lower() == FAULT.lower()
            if within:
                said.append(slot[2].strip())
        elif not line or FENCE_LINE.match(line):
            within = False
        elif within:
            said[-1] = f"{said[-1]} {line}".strip()
    return "; ".join(text for text in said if text and not UNFILLED.fullmatch(text)) or NOT_GIVEN


def parsed(answer: str, word: str) -> tuple[list[dict], str, str] | str:
    """The findings, the unread line and the fault of a report, or why it does not count as one.

    `word` is what the diff file its reviewer was given ends on. The fault is what fault_in() reads in the
    block: the slot is the worker's way to be heard and no proof that it read, so a report never fails on it.
    """
    lines = answer.strip().splitlines()
    fences = [index for index, line in enumerate(lines) if FENCE.match(line)]
    if len(fences) < 2:
        return "it has no fenced report block, or the block is cut short"
    if fences[-1] != len(lines) - 1 or lines[-1].strip() not in ("```", "~~~"):
        return "it goes on after its report block, and the brief ends on the block"
    lines = lines[fences[-2] + 1 : fences[-1]]
    found: list[dict] = []
    held: dict = {"unread": None, "none": "", "end": ""}
    target: dict | None = None
    slot = ""
    for line in (line.strip() for line in lines):
        field = FIELD.match(line)
        if field is None:
            if not line:
                slot = ""
            elif slot and target is not None:
                target[slot] = f"{target[slot]} {line}".strip()
            continue
        name, value = field[1].lower(), field[2].strip()
        if name == "diff end":
            held["end"], target, slot = value, None, ""
        elif name == "finding":
            found.append({"place": value, "claim": "", "fails": ""})
            target, slot = found[-1], ""
        elif name in ("claim", "fails"):
            if not found or target is not found[-1] or found[-1][name]:
                return f"a `{field[1]}:` line that belongs to no finding"
            found[-1][name], slot = value, name
        elif name == "unread":
            if held["unread"] is not None:
                return "it has two `Unread:` lines, and the block has one"
            held["unread"], target, slot = value, held, "unread"
        elif name == FAULT.lower():
            # fault_in() reads the slot; here its line only ends the slot above it.
            target, slot = None, ""
        else:
            held["none"], target, slot = value, None, ""
    if held["end"].strip("`'\" .").lower() != word.lower():
        return "it does not give the word the diff file ends on, so nothing shows that it read the diff"
    if held["unread"] is None:
        return "it has no `Unread:` line"
    if held["none"] and (found or held["none"].lower().rstrip(".") != "none"):
        return "its `Findings:` line is not `Findings: none` alone"
    if not held["none"] and not found:
        return "it gives neither a finding nor `Findings: none`"
    if not held["unread"] or UNFILLED.fullmatch(held["unread"]):
        return "its `Unread:` line is empty or the brief's own text: it says `none`, or what was not read"
    for entry in found:
        place = PLACE.fullmatch(entry["place"].strip("`'\" "))
        if place is None:
            return f"`Finding: {entry['place']}` is not `path:line`"
        if not all(entry[slot] and not UNFILLED.fullmatch(entry[slot]) for slot in ("claim", "fails")):
            return f"the finding at {entry['place']} does not give both its claim and how it fails"
        entry["path"], entry["line"] = place["path"].strip().replace("\\", "/"), int(place["line"])
        del entry["place"]
    return found, held["unread"], fault_in(lines)


# --- the readings


def last_key(state: dict, vendor: str) -> str:
    """The key of the tree `vendor` last read, or nothing if it has not read."""
    readings = state["reviewers"][vendor]["readings"]
    return readings[-1]["key"] if readings else ""


def stale_for(state: dict, vendor: str, key: str) -> bool:
    """Whether what `vendor` reads differs between the tree it last read and `key`.

    For the house-reviewer that is the part under crates/: an edit elsewhere gives it nothing to read.
    """
    last = last_key(state, vendor)
    if last == key:
        return False
    return role(state["reviewers"][vendor]) != HOUSE or housed(last, key)


def unread_back(state: dict) -> list[dict]:
    """The findings marked fixed whose reviewer has not read since they were marked."""
    fixed = [found for found in state["findings"] if found["outcome"] == "fixed"]
    return [found for found in fixed if len(state["reviewers"][found["vendor"]]["readings"]) == found["seen"]]


def judged(reviewer: dict, done: dispatch.Run, word: str) -> tuple[tuple[list[dict], str, str] | str, str]:
    """A finished run's report, or why it does not count, and the fault its answer names.

    It holds the report to every check that one run's answer can meet alone: whether the tree moved while it
    was read is asked of the whole run. `word` is what the diff file the run was given ends on.
    """
    report = f"its run was {done.status}: {done.error[:300]}"
    fault = NOT_GIVEN
    if done.status == "ok":
        report = parsed(done.output, word)
        # What an answer says of its reviewer's environment is true of the run, whether or not the report
        # counts: one that does not parse is read for its `Fault:` lines all the same.
        fault = fault_in(done.output.splitlines()) if isinstance(report, str) else report[2]
    if not isinstance(report, str) and role(reviewer) == HOUSE and RULEBOOK.search(report[1]):
        report = f"it left the rulebook unread ({report[1][:200]}), and a house review is a reading against it"
    return report, fault


def preview(reviewer: dict, vendor: str, done: dispatch.Run, report: tuple, first: int, left: int) -> None:
    """Print a report that counts so far, while `left` reviewers still read: its findings numbered from `first`.

    It goes to this command's output alone, never to a file: it adds nothing a reviewer still reading could open.
    """
    found, unread, fault = report
    print(f"-- preview: {vendor} {done.model}, the {role(reviewer)}, read it in {done.seconds} s; {left} still read")
    for number, entry in enumerate(found, first):
        print(f"{number:3}  {vendor}  {entry['path']}:{entry['line']}  provisional")
        print(f"     Claim: {entry['claim']}\n     Fails: {entry['fails']}")
    if not found:
        print("   no finding")
    print(f"   unread: {unread}; fault: {fault}\n{PROVISIONAL}", flush=True)


def read(state: dict, due: dict[str, str], key: str, timeout: int) -> None:
    """Run each reviewer in `due` on the diff from the key it is owed from to `key`, side by side.

    A reviewer whose run or whose report fails gets no reading, so it is still owed one. Each report that
    counts so far is previewed as its run ends, while another still runs; the docstring at the top says how.
    """
    given, said = issue_text(state["issue"])
    print(f"   {said}")
    folder = ROOT / DIFFS
    folder.mkdir(parents=True, exist_ok=True)
    prompts: dict[str, str] = {}
    words: dict[str, str] = {}
    for vendor, start in due.items():
        # One file per reviewer: each ends on its own word, and neither reviewer can give the other's.
        diff = folder / f"{state['id']}-{vendor}-{start[:8]}-{key[:8]}.diff"
        words[vendor] = os.urandom(4).hex()
        _, body = brief(role(state["reviewers"][vendor]))
        # The house rulebook is for the code under crates/, so its reader is given that part alone.
        within = role(state["reviewers"][vendor]) == HOUSE
        scope = ("--", f"{HOUSED}/") if within else ()
        part = f", and it holds what the change does under {HOUSED}/ alone" if within else ""
        git("diff", "--no-ext-diff", "--no-color", f"--output={diff}", start, key, *scope)
        with diff.open("ab") as end:
            end.write(f"\n{ENDING.format(word=words[vendor])}\n".encode())
        lines = diff.read_bytes().count(b"\n")
        stat = git("diff", "--no-color", "--stat=120", start, key, *scope)
        earlier = None
        if state["reviewers"][vendor]["readings"]:
            earlier = [found for found in unread_back(state) if found["vendor"] == vendor]
        aids = "" if within else aids_for(state["id"], vendor, start, key, folder)
        prompts[vendor] = prompt_for(body, diff.relative_to(ROOT).as_posix(), lines, stat, earlier, given, part, aids)

    def one(vendor: str) -> dispatch.Run:
        reviewer = state["reviewers"][vendor]
        tags = {"review": state["id"], "round": str(len(reviewer["readings"]) + 1), "brief": role(reviewer)}
        done = dispatch.run(vendor, reviewer["name"], prompts[vendor], kind=KIND, tags=tags, timeout=timeout)
        if done.status == "failed":
            # Once more: agy returns no answer at all when one of its tool calls is denied.
            done = dispatch.run(vendor, reviewer["name"], prompts[vendor], kind=KIND, tags=tags, timeout=timeout)
        return done

    # Each run in the order it ended, with its report or why that does not count: what a preview showed, in
    # the order it showed it, is what is kept.
    runs: dict[str, tuple[dispatch.Run, tuple[list[dict], str, str] | str, str]] = {}
    # How many findings the previews numbered, and how many previews printed: one may have no finding.
    shown, previews, void = 0, 0, False
    with ThreadPoolExecutor(max_workers=len(prompts)) as pool:
        running = {pool.submit(one, vendor): vendor for vendor in prompts}
        for ended in as_completed(running):
            vendor = running[ended]
            done = ended.result()
            report, fault = judged(state["reviewers"][vendor], done, words[vendor])
            runs[vendor] = done, report, fault
            left = len(prompts) - len(runs)
            if not left or void:
                continue  # the last report is shown with the rest; a void run shows none
            if isinstance(report, str):
                print(f"-- {vendor} has ended and gives no preview: {report}", flush=True)
                continue
            # The tree is asked again before each preview: a preview of a tree that moved would be void.
            if key_of(verify.working_tree()) != key:
                void = True
                print(f"!! the tree outside {UNREVIEWED}/ changed while the reviewers read: {VOID}", flush=True)
                continue
            preview(state["reviewers"][vendor], vendor, done, report, len(state["findings"]) + shown + 1, left)
            shown, previews = shown + len(report[0]), previews + 1
    # A reviewer opens the files around the diff as they stand, so a tree that moved was read by nobody: and one
    # that moved back was not one tree to a reviewer that read while it had moved.
    moved = void or key_of(verify.working_tree()) != key
    if moved and not void and previews:
        print(f"!! the tree outside {UNREVIEWED}/ changed while the reviewers read: {VOID}")
    for vendor, (done, report, fault) in runs.items():
        reviewer = state["reviewers"][vendor]
        turn = len(reviewer["readings"]) + 1
        if moved and not isinstance(report, str):
            report = f"the tree outside {UNREVIEWED}/ changed while it read, so what it read is not one tree"
        facts = {"vendor": vendor, "model": done.model, "brief": role(reviewer), "round": turn, "seconds": done.seconds}
        if isinstance(report, str):
            status = ("moved" if moved else "unparsed") if done.status == "ok" else done.status
            log("reading", state, **facts, status=status, findings=0, fault=fault)
            print(f"!! {vendor} {done.model}, the {role(reviewer)}, has not reviewed: {report}")
            if met(fault):
                print(f"-- {vendor}, the {role(reviewer)}, met a fault in that run: {fault}\n   {FAULT_NEXT}")
            continue
        found, unread, _ = report
        reading = {"round": turn, "model": done.model, "from": due[vendor], "key": key, "at": now()}
        reviewer["readings"].append({**reading, "seconds": done.seconds, "unread": unread, "fault": fault})
        state["read"] = key
        log("reading", state, **facts, status="ok", findings=len(found), unread=unread, fault=fault)
        for entry in found:
            number = len(state["findings"]) + 1
            raised = {"n": number, "vendor": vendor, "model": done.model, "round": turn, "key": key}
            entry = {**raised, **entry, "outcome": "open", "reason": ""}
            state["findings"].append(entry)
            log("finding", state, **{name: entry[name] for name in ("n", "path", "line", "claim", "fails")}, **facts)
        read_in = f"{vendor} {done.model}, the {role(reviewer)}, read it in {done.seconds} s"
        print(f"   {read_in}: {len(found)} finding(s); unread: {unread}; fault: {fault}")
        if met(fault):
            print(f"-- {vendor}, the {role(reviewer)}, met a fault in reading {turn}: {fault}\n   {FAULT_NEXT}")


def faults(reviewers: dict) -> list[str]:
    """A line for each reading whose reviewer met a fault. A reading made before the slot was read has none."""
    return [
        f"{vendor}, the {role(reviewer)}, met a fault in reading {reading['round']}: {reading['fault']}"
        for vendor, reviewer in reviewers.items()
        for reading in reviewer["readings"]
        if met(reading.get("fault"))
    ]


def show(state: dict) -> None:
    """Print the review: who read, each fault a reviewer met, and every finding with what became of it."""
    reviewers = state["reviewers"]
    print(f"== review {state['id']}: {state['author']} wrote the change")
    for vendor, reviewer in reviewers.items():
        read_it = f"{len(reviewer['readings'])} reading(s)" if reviewer["readings"] else "has not reported"
        print(f"   {vendor} {reviewer['model']}, the {role(reviewer)}: {WAIVED if reviewer['waived'] else read_it}")
    for line in faults(reviewers):
        print(f"-- {line}")
    for found in state["findings"]:
        missing = "" if (ROOT / found["path"]).is_file() else "  (no file at this path)"
        print(f"{found['n']:3}  {found['vendor']}  {found['path']}:{found['line']}  {found['outcome']}{missing}")
        print(f"     Claim: {found['claim']}\n     Fails: {found['fails']}")
        if found["reason"]:
            print(f"     Dismissed: {found['reason']}")
    if not state["findings"]:
        print("   no finding")


def branch() -> str:
    """The branch checked out, or nothing when HEAD is detached."""
    try:
        return git("symbolic-ref", "-q", "--short", "HEAD").strip()
    except subprocess.CalledProcessError:
        return ""


def begin(args: argparse.Namespace, base: str, key: str) -> dict | int:
    """A new review of the tree `key`, from the key the branch left origin/main at; or the exit code if none starts."""
    author = args.author or gatelog.who()["tool"]
    if author not in VENDORS:
        print(f"review: no tool names itself here, so say who wrote the change: --author {'|'.join(VENDORS)}")
        return 2
    light = prose(base, key)
    if light:
        briefs = {next(vendor for vendor in FAST if vendor != author): BUG}
    else:
        briefs = {vendor: BUG for vendor in VENDORS if vendor != author}
    if housed(base, key):
        briefs[author] = HOUSE
    reviewers = {}
    for vendor, runs in briefs.items():
        tier, _ = brief(runs)
        try:
            name = dispatch.tier(tier, vendor)
        except KeyError:
            print(f"review: harness/models.toml gives no `{tier}` row for {vendor}; a row is Tyler's word")
            return 1
        model = dispatch.models()[vendor][name]
        reviewers[vendor] = {"brief": runs, "name": name, "model": model, "waived": "", "readings": []}
    number = args.issue if args.issue is not None else commits.current_issue()
    # Every worktree shares the logs, so the second alone does not tell two reviews apart.
    review = f"{time.strftime('%Y%m%d-%H%M%S')}-{os.urandom(2).hex()}"
    return {
        "id": review,
        "author": author,
        "issue": number,
        "branch": branch(),
        "base": base,
        "read": "",
        "reviewers": reviewers,
        "findings": [],
        "stamped": "",
        "prose": light,
    }


def stamp(state: dict, tree: str, key: str) -> int:
    """Write the stamp for the tree and print what the lead reports to Tyler."""
    reviewers, findings = state["reviewers"], state["findings"]
    count = {outcome: sum(found["outcome"] == outcome for found in findings) for outcome in ("fixed", "dismissed")}
    held = {
        "key": key,
        # The open review is refused on another base (elsewhere()), so this is the base every reading measured from.
        "base": state["base"],
        "tree": tree,
        "head": git("rev-parse", "HEAD").strip(),
        "at": now(),
        "review": state["id"],
        "author": state["author"],
        "reviewers": [
            {
                "vendor": vendor,
                "brief": role(reviewer),
                "model": reviewer["readings"][-1]["model"],
                "readings": reviewer["readings"],
            }
            for vendor, reviewer in reviewers.items()
            if reviewer["readings"]
        ],
        "waived": [vendor for vendor, reviewer in reviewers.items() if reviewer["waived"]],
        # Each fix no reviewer read back, as a prose change's never are: the stamp names them, not just counts them.
        "unread_back": [
            {name: found[name] for name in ("n", "vendor", "path", "line", "claim")} for found in unread_back(state)
        ],
        **count,
    }
    write(STAMP, json.dumps(held) + "\n")
    state["stamped"] = held["at"]
    save(state)
    log("stamp", state, key=key, waived=held["waived"], **count)
    read_by = ", ".join(f"{row['vendor']} {row['model']} ({row['brief']})" for row in held["reviewers"])
    print(f"== reviewed: tree {key[:12]}, {UNREVIEWED}/ left out, read by {read_by or 'no reviewer'}")
    print(f"   {len(findings)} finding(s): {count['fixed']} fixed, {count['dismissed']} dismissed")
    if held["waived"]:
        print(f"   {WAIVED}: {', '.join(held['waived'])}")
    sections = [
        ("dismissed, for the report to the dev:", [found for found in findings if found["outcome"] == "dismissed"]),
        ("fixed, and not read back by the reviewer that raised it:", unread_back(state)),
    ]
    for title, rows in sections:
        if rows:
            print(f"   {title}")
        for found in rows:
            print(f"   {found['n']:3}  {found['vendor']}  {found['path']}:{found['line']}  {found['claim']}")
            if found["reason"]:
                print(f"        why: {found['reason']}")
    met_by = faults(reviewers)
    for line in met_by:
        print(f"-- {line}")
    if met_by:
        print(f"   {FAULT_NEXT}")
    return 0


def elsewhere(state: dict, base: str) -> bool:
    """Whether the open review is for another branch, or for this one as it left origin/main at another place."""
    if (state["branch"], state["base"]) == (branch(), base):
        return False
    print(
        f"review: review {state['id']} is open for {state['branch'] or 'a detached HEAD'} as it left {MAIN} "
        "then, and that is not what is checked out now: check that out, or --restart reads this change"
    )
    return True


def left_main() -> str | None:
    """The key of the tree where this branch left origin/main, or None, said, if that cannot be found."""
    try:
        return key_of(git("merge-base", MAIN, "HEAD").strip())
    except subprocess.CalledProcessError:
        print(f"review: where this branch left {MAIN} could not be found, so there is no diff to read")
        return None


def drop(state: dict) -> None:
    """End an open review with no stamp, and print its dismissals: they are still the lead's to report."""
    kept(STATE).unlink(missing_ok=True)
    log("dropped", state)
    print(f"review: dropped review {state['id']}")
    for found in state["findings"]:
        if found["outcome"] == "dismissed":
            print(f"   it dismissed {found['n']}, {found['vendor']}, {found['path']}:{found['line']}: {found['claim']}")
            print(f"        why: {found['reason']}")


def step(args: argparse.Namespace) -> int:
    """Take the review's next step for the working tree. The docstring lists the steps."""
    record, tree = verify.recorded(), verify.working_tree()
    if record is None or record[0] != tree:
        print("review: verify has not passed this tree, so no reviewer is run: python tools/verify.py first")
        return 1
    key = key_of(tree)
    base = left_main()
    if base is None:
        return 1
    state = load()
    # With nothing left to review an open review ends here too, and never with a finding unanswered.
    if state and not state["stamped"] and (args.restart or base == key):
        unclosed = [found["n"] for found in state["findings"] if found["outcome"] == "open"]
        if unclosed:
            numbers = ", ".join(str(number) for number in unclosed)
            print(f"review: review {state['id']} drops no finding unanswered. Fix or dismiss each first: {numbers}")
            return 1
        drop(state)
        state = None
    if base == key:
        print(f"review: nothing outside {UNREVIEWED}/ differs from where the branch left {MAIN}: no review is owed")
        return 0
    if state is None or state["stamped"]:
        how, held = standing(key, base)
        if how == STAMPED:
            print(f"review: this tree has its stamp, from review {held['review']}")
            return 0
        if how == STALE:
            print(f"   {stale_why(held, key, base)}")
        started = begin(args, base, key)
        if isinstance(started, int):
            return started
        state = started
        print(f"== review {state['id']}: {state['author']} wrote the change")
    elif args.author and args.author != state["author"]:
        print(f"review: review {state['id']} is open with {state['author']} as the author: --restart to change it")
        return 2
    elif elsewhere(state, base):
        return 1
    reviewers = state["reviewers"]
    if state.get("prose") and not prose(base, key):
        print(
            f"no stamp: review {state['id']} began on a prose change, read by one reviewer, and the change now "
            "holds more than prose. Both reviewers are owed: --restart reads it with them"
        )
        return 1
    owed = housed(base, key)
    if owed and HOUSE not in map(role, reviewers.values()):
        print(
            f"no stamp: the change touches {HOUSED}/, and review {state['id']} began before it did, so it has no "
            f"{HOUSE}. A house review is owed: --restart reads the change with one"
        )
        return 1
    for vendor in [vendor for vendor, reviewer in reviewers.items() if role(reviewer) == HOUSE]:
        # One that has read stays: its findings are still the lead's to close.
        if not owed and not reviewers[vendor]["readings"]:
            del reviewers[vendor]
            save(state)
            log("unowed", state, vendor=vendor, brief=HOUSE)
            print(f"   the change no longer touches {HOUSED}/, so {vendor} is not asked for a house review")
    if args.without:
        if args.without not in reviewers:
            print(f"review: {args.without} is not a reviewer of this change")
            return 2
        if not reviewers[args.without]["waived"]:
            reviewers[args.without]["waived"] = now()
            log("waived", state, vendor=args.without, model=reviewers[args.without]["model"])
        print(f"   {args.without} is waived, which is the dev's word to give: the stamp will say so")
    live = [vendor for vendor, reviewer in reviewers.items() if not reviewer["waived"]]

    def still_open() -> bool:
        """Save the review; if a reviewer or a finding still stands in the stamp's way, print it."""
        save(state)
        owed = [vendor for vendor in live if not reviewers[vendor]["readings"]]
        waiting = [found for found in state["findings"] if found["outcome"] == "open"]
        if not owed and not waiting:
            return False
        show(state)
        if owed:
            print(f"no stamp: {', '.join(owed)} has not reported. Run this again; --without is the dev's word")
        if waiting:
            print(f"no stamp: {len(waiting)} finding(s) neither fixed nor dismissed: --fixed N, or --dismiss N WHY")
        return True

    first = {vendor: state["base"] for vendor in live if not reviewers[vendor]["readings"]}
    if first:
        ahead = [vendor for vendor in live if vendor not in first and last_key(state, vendor) != key]
        if ahead:
            print(
                f"no stamp: {', '.join(first)} has still to read, and the tree has changed since "
                f"{', '.join(ahead)} read it. Every reviewer reads the one change: --restart"
            )
            return 1
        read(state, first, key, args.timeout)
    if still_open():
        return 1
    pending = unread_back(state)
    other = [found["n"] for found in pending if found["marked"] != key]
    if other:
        numbers = ", ".join(str(number) for number in other)
        print(f"no stamp: marked fixed on another tree than this one: {numbers}. Mark each again, or dismiss it")
        return 1
    # The last tree anyone read may move only for a fix, and every fix not yet read back is marked on this tree.
    # That holds for the whole tree, whether or not the move gives the reviewers still live anything to read.
    if any(last_key(state, vendor) != key for vendor in live) and state["read"] != key and not pending:
        print(
            f"no stamp: the tree outside {UNREVIEWED}/ has changed since it was read, and no fix is waiting to "
            "be read back. It is another change: --restart reads it afresh"
        )
        return 1
    # A prose change is read once: its fixes are not read back, and the stamp lists them as such.
    behind = [] if state.get("prose") else [vendor for vendor in live if stale_for(state, vendor, key)]
    if behind:
        # A reviewer whose findings were all dismissed has nothing of its own to read back.
        raised = {found["vendor"] for found in state["findings"] if found["outcome"] == "fixed"}
        second = {}
        for vendor in behind:
            if vendor in raised and len(reviewers[vendor]["readings"]) < READINGS:
                second[vendor] = last_key(state, vendor)
            elif vendor in raised:
                print(f"   {vendor} has read this change {READINGS} times and reads no more: there is no third reading")
        if second:
            read(state, second, key, args.timeout)
            if still_open():
                return 1
            if any(last_key(state, vendor) != key for vendor in second):
                print("no stamp: a second reading is still owed. Run this again; --without is the dev's word")
                return 1
    # A fetch while the reviewers read can move where the branch left main with the tree unchanged: a stamp for
    # the base they read from would be stale as soon as it was written.
    if left_main() != state["base"]:
        print(
            f"no stamp: where the branch left {MAIN} moved while the change was read, so the readings measured it "
            f"from another base: --restart reads it from where it left {MAIN} now"
        )
        return 1
    return stamp(state, tree, key)


def close(args: argparse.Namespace) -> int:
    """Record what became of findings: fixed, or dismissed with the lead's reason."""
    state = load()
    if state is None or state["stamped"]:
        print("review: no review is open, so there is no finding to close")
        return 1
    findings = {found["n"]: found for found in state["findings"]}
    wanted = [(number, "fixed", "") for number in args.fixed]
    for number, reason in args.dismiss:
        if not number.isdigit():
            print(f"review: --dismiss takes a finding's number and then the reason, not `{number}`")
            return 2
        if len(reason.split()) < REASON_WORDS:
            print(f"review: finding {number} is dismissed with a reason the dev can read, not `{reason}`")
            return 1
        wanted.append((int(number), "dismissed", reason.strip()))
    unknown = [number for number, _, _ in wanted if number not in findings]
    if unknown:
        print(f"review: review {state['id']} has no finding {', '.join(str(number) for number in unknown)}")
        return 1
    key = key_of(verify.working_tree())
    base = left_main()
    if base is None or elsewhere(state, base):
        return 1
    for number, outcome, _ in wanted:
        found = findings[number]
        if outcome != "fixed":
            continue
        if found["outcome"] == "fixed" and found not in unread_back(state):
            print(f"review: finding {number} is fixed and its reviewer has read the fix: it is not marked again")
            return 1
        if not stale_for(state, found["vendor"], key):
            house = role(state["reviewers"][found["vendor"]]) == HOUSE
            print(
                f"review: nothing {f'under {HOUSED}/' if house else f'outside {UNREVIEWED}/'} has changed since "
                f"{found['vendor']} last read, so finding {number} is not fixed: fix it, or dismiss it"
            )
            return 1
    for number, outcome, reason in wanted:
        found = findings[number]
        found["outcome"], found["reason"] = outcome, reason
        # The tree it was marked on, and how often its reviewer had read by then: a fix is unread until that
        # reviewer reads again, and until then it is what lets the tree differ from the one last read.
        found["marked"], found["seen"] = key, len(state["reviewers"][found["vendor"]]["readings"])
        facts = {"vendor": found["vendor"], "model": found["model"], "brief": role(state["reviewers"][found["vendor"]])}
        log("outcome", state, n=number, **facts, outcome=outcome, reason=reason)
    save(state)
    show(state)
    return 0


def status() -> int:
    """Print the review and how the stamp stands for this tree: 0 if a push would not want for a review."""
    state = load()
    key = key_of(verify.working_tree())
    if state:
        show(state)
    else:
        print("no review has been run here")
    # With nowhere to measure the change from, left_main() has said so, and no stamp stands.
    base = left_main() or ""
    how, held = standing(key, base)
    if how == UNOWED:
        print(f"nothing outside {UNREVIEWED}/ differs from where the branch left {MAIN}: no review is owed")
        return 0
    if how == STAMPED:
        print(f"the stamp is for this tree from where it left {MAIN}: {key[:12]}, review {held['review']}")
        return 0
    if how == STALE:
        print(f"the stamp is stale: {stale_why(held, key, base)}")
    else:
        print("this tree has no stamp")
    return 1


def scratch() -> int:
    """Make a scratch clone of the tree a review reads, or find the one made before, and print where it is.

    The tree is the one verify passed, the only one a review reads. The clone shares this repository's objects
    and checks the tree out over the branch's commit, with the change staged: an edit there leaves this
    worktree, and so the tree under review, as it was. It takes no lock, so it runs while the reviewers read.
    """
    record, tree = verify.recorded(), verify.working_tree()
    if record is None or record[0] != tree:
        print("review: verify has not passed this tree, so no review reads it: python tools/verify.py first")
        return 1
    home = scratch_home()
    if home.resolve().is_relative_to(ROOT.resolve()):
        print(f"review: the temporary folder {home} is inside the repository, where a reviewer may read: set TEMP")
        return 1
    # This worktree by its folder and its path, so two checkouts of one name never share a clone.
    named = f"{ROOT.name}-{hashlib.sha1(str(ROOT.resolve()).encode()).hexdigest()[:8]}-{tree[:FOLDER_KEY]}"
    folder = home / named
    there = f"review: the scratch clone of tree {tree[:12]} is there already, as it was left: {folder}"
    if folder.exists():
        print(there)
        return 0
    # Made in a folder of its own beside its place and moved in whole: a clone cut short, or another call's
    # clone still being made, is never found as one.
    home.mkdir(parents=True, exist_ok=True)
    making = Path(tempfile.mkdtemp(prefix=f"{named}.making-", dir=home))
    try:
        # Without the caller's variables that name a repository's parts: an index one names is this worktree's.
        local = set(git("rev-parse", "--local-env-vars").split())
        env = {name: value for name, value in os.environ.items() if name not in local}
        for args, where in (
            (("clone", "-q", "--shared", "--no-checkout", str(ROOT), str(making)), ROOT),
            (("read-tree", "-u", "--reset", tree), making),
        ):
            subprocess.run(["git", *args], cwd=where, env=env, capture_output=True, check=True)
        try:
            making.rename(folder)
        except OSError:
            if not folder.exists():
                raise
            print(there)  # another call made it first
            return 0
    finally:
        shutil.rmtree(making, ignore_errors=True)
    print(f"review: a scratch clone of tree {tree[:12]}, the change staged over the branch's commit: {folder}")
    return 0


def scratch_home() -> Path:
    """Where --scratch makes its clones: outside the repository, where no reviewer is pointed or searches."""
    return Path(tempfile.gettempdir()) / SCRATCH


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="review.py", description="The landing gate: the reviewers read a change.")
    parser.add_argument("--author", choices=VENDORS)
    parser.add_argument("--issue", type=int, metavar="NN")
    parser.add_argument("--without", choices=VENDORS, metavar="VENDOR")
    parser.add_argument("--restart", action="store_true")
    parser.add_argument("--timeout", type=int, default=TIMEOUT, metavar="SECONDS")
    parser.add_argument("--fixed", type=int, nargs="+", default=[], metavar="N")
    parser.add_argument("--dismiss", nargs=2, action="append", default=[], metavar=("N", "WHY"))
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--scratch", action="store_true")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        if args.status:
            return status()
        if args.scratch:
            return scratch()
        with alone():
            return close(args) if args.fixed or args.dismiss else step(args)
    except FileExistsError as error:
        print(f"review: another review command is running in this worktree. If none is, delete {error.filename}")
        return 1
    except subprocess.CalledProcessError as error:
        print(f"review: git failed: {' '.join(error.cmd)}: {(error.stderr or '').strip()}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
