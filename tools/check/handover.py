"""Check that a lead's hand-over fills every slot of its template: run by hand, before a fresh lead starts.

A lead that hands its issue to a fresh lead, by step 0 of the work-issue skill, fills `local/handover.md` in the
issue's worktree from the template beside the skill, and the fresh lead goes on from that file alone: what it
leaves out is lost. The first hand-over tried (issue #168's trial, run on #108) carried an untried premise as
settled, named no model and missed two docs sections, and each cost a round of work later. The template's slots
hold those now; this check refuses a hand-over that drops a slot or leaves one empty.

One rule, `handover-slots`, held two ways:
    by hand      `python tools/check --handover FILE` holds one hand-over to the template of the tree it runs in.
                 The lead that hands over runs it before it returns the file's path, and the main agent runs it
                 in the issue's worktree before it starts the fresh lead. The file is under `local/`, which git
                 ignores, so it is in no commit, no push and no tree that verify reads; a hand-over that git
                 could take into a commit, or that sits in no `local/` folder, is a hit, and so is one whose
                 place git cannot say. One in no repository is not held to that.
    in verify    the template itself: it is there and UTF-8, it heads at least one slot and none twice, and
                 each slot says what it holds.

What is read, line by line, the template and a hand-over alike:
    a fence      as tools/check/report.py reads one, through its patterns: it closes on its own mark, at least
                 as long, with nothing after it, and one never closed runs to the end. What is inside is text;
                 the fence's own marks are not, so an empty fence fills no slot.
    a comment    outside a fence and outside a code span, from `<!--` to the next `-->`, across lines; one never
                 closed runs to the end. It is guidance, not text, and a heading inside it heads nothing.
    a slot       a level-2 heading of the template, `## Name`. A hand-over's level-2 heading heads that slot when
                 the names match, with case, emphasis, a closing colon and a closing run of `#` aside. The
                 template is the one home of the slot names, and no list here repeats them.
    its text     every line under the heading to the next heading that heads a slot. Any other heading, a `## `
                 one included, is text of the slot above it, so a question quoted with its own headings stays
                 whole.
    empty        a slot with no text, or with only the template's own text for it. `none` is text: it is how a
                 slot says that nothing goes there.

tools/issue.py reads an issue draft's slots with a simpler reader, which takes any fence line for a toggle and a
comment by a pattern over the whole text; a hand-over quotes questions and tool output, so it gets this one.
A heading the template does not have is allowed, and the order of the slots is not held. What a slot says is not
read: "the default" in `Names` is the lead's to catch.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import launch
from core import ROOT, Hit, check
from report import CLOSING, FENCE, HEADING

TEMPLATE = ".agents/skills/work-issue/handover.md"
RULE = "handover-slots"
MISSING = "missing: the hand-over's slots are read from it"
NOT_PLACED = (
    "it is not in a `local/` folder that git ignores, so a commit could take it or a clean could remove it: "
    "write the hand-over as `local/handover.md` in the issue's worktree"
)
OPEN, SHUT = "<!--", "-->"
# What may come first on a line outside a comment: a run of backticks, which opens a code span, or a comment.
CODE_OR_OPEN = re.compile(r"`+|<!--")


@dataclass
class Slot:
    """A level-2 heading, outside a fence and a comment: its name as written, its line, and the text under it."""

    name: str
    line: int
    text: list[str] = field(default_factory=list)


def key(name: str) -> str:
    """A slot's name as two are compared: case, emphasis, a closing colon and a closing run of `#` aside.

    The run of `#` is a closing one only after a space, as GitHub reads it: `#Docs` is not `Docs`.
    """
    return CLOSING.sub("", name).strip(" \t*_").rstrip(":").strip(" \t*_").casefold()


def uncommented(line: str, inside: bool) -> tuple[str, bool]:
    """The part of a line outside comments, and whether a comment is still open at its end.

    A `<!--` inside a code span, as in `` `<!--` ``, opens nothing: a span runs from a run of backticks to the next
    run of the same length on the line, and a run with no such close is plain text.
    """
    kept = []
    while line:
        if inside:
            end = line.find(SHUT)
            if end < 0:
                return "".join(kept), True
            line, inside = line[end + len(SHUT) :], False
            continue
        found = CODE_OR_OPEN.search(line)
        if found is None:
            kept.append(line)
            break
        if found[0] == OPEN:
            kept.append(line[: found.start()])
            line, inside = line[found.end() :], True
            continue
        close = re.compile(rf"(?<!`){found[0]}(?!`)").search(line, found.end())
        stop = close.end() if close else found.end()
        kept.append(line[:stop])
        line = line[stop:]
    return "".join(kept), inside


def read(text: str) -> Iterator[tuple[int, str, str | None]]:
    """Each line that is read: its number, its text outside comments, and the name it heads at level 2 or None.

    A line inside a fence is read whole and heads nothing. A blank line, a line that is all comment and a fence's
    own opening or closing line are not read, so an empty fence fills no slot.
    """
    fence: tuple[str, int] | None = None
    inside = False
    for number, line in enumerate(text.splitlines(), 1):
        if fence is not None:
            mark = FENCE.fullmatch(line)
            if mark and mark[1][0] == fence[0] and len(mark[1]) >= fence[1] and not mark[2].strip():
                fence = None
            elif line.strip():
                yield number, line, None
            continue
        if not inside:
            mark = FENCE.fullmatch(line)
            if mark and (mark[1][0] == "~" or "`" not in mark[2]):
                fence = (mark[1][0], len(mark[1]))
                continue
        was_inside = inside
        line, inside = uncommented(line, inside)
        heading = None if was_inside else HEADING.fullmatch(line)
        if heading and len(heading[1]) == 2:
            yield number, line, heading[2] or ""
        elif line.strip():
            yield number, line, None


def slots(text: str, names: set[str] | None = None) -> list[Slot]:
    """The slots of a markdown text, in order. Given `names`, a level-2 heading whose key is not among them is
    text of the slot above it; without, every level-2 heading heads a slot."""
    found: list[Slot] = []
    for number, line, name in read(text):
        if name is not None and (names is None or key(name) in names):
            found.append(Slot(name, number))
        elif found:
            found[-1].text.append(line.strip())
    return found


def template_faults(template: str) -> Iterable[tuple[int, str]]:
    """Each fault of the template, with its line: no slot, a slot with no name or named twice, or one that says
    nothing of what it holds."""
    found = slots(template)
    if not found:
        yield 0, "heads no slot: each slot is a `## Name` heading"
    seen: set[str] = set()
    for slot in found:
        name = key(slot.name)
        if not name:
            yield slot.line, "a `## ` heading with no name"
        elif name in seen:
            yield slot.line, f'"## {slot.name}" is headed twice'
        elif not has_guidance(template, slot):
            yield slot.line, f'"## {slot.name}" says nothing under it: give the comment that says what the slot holds'
        seen.add(name)


def has_guidance(template: str, slot: Slot) -> bool:
    """Whether a template's slot says what it holds: text, or a comment with words in it, before the next slot."""
    lines = template.splitlines()
    following = [other.line for other in slots(template) if other.line > slot.line]
    under = lines[slot.line : (following[0] - 1) if following else len(lines)]
    words = "\n".join(line for line in under if not FENCE.fullmatch(line))
    return bool(slot.text) or bool(words.replace(OPEN, "").replace(SHUT, "").strip())


def faults(text: str, template: str) -> Iterable[tuple[int, str]]:
    """Each fault of a hand-over's text against the template's, with its line: a slot missing, headed twice, or
    empty."""
    wanted = slots(template)
    given: dict[str, list[Slot]] = {}
    for slot in slots(text, {key(slot.name) for slot in wanted}):
        given.setdefault(key(slot.name), []).append(slot)
    for slot in wanted:
        under = given.get(key(slot.name), [])
        if not under:
            yield 0, f'no slot "## {slot.name}": write it, with `none` under it if nothing goes there'
        elif len(under) > 1:
            yield under[1].line, f'"## {slot.name}" heads {len(under)} slots: put what they hold under one'
        elif under[0].text in ([], slot.text):
            yield under[0].line, f'"## {slot.name}" is empty: write what it holds, or `none`'


def read_template() -> tuple[str | None, str]:
    """The template's text, or None and why it cannot be read: it is not there, or it is not UTF-8."""
    path = ROOT / TEMPLATE
    try:
        if not path.is_file():
            return None, MISSING
        return path.read_text(encoding="utf-8"), ""
    except (OSError, UnicodeDecodeError) as error:
        return None, f"cannot be read: {error}"


def placed(path: str) -> str | None:
    """Why a hand-over sits where it should not, or None: in a repository it is a file in a folder named `local`
    that git ignores, so no commit takes it and no build step cleans it away.

    A file in no repository, as a test's temporary one, is not held here. The path is not resolved, so a link is
    judged where it sits, as git would judge it.
    """
    file = Path(path).absolute()

    def git(*args: str) -> subprocess.CompletedProcess[str]:
        return launch.run(["git", *args], cwd=file.parent, capture_output=True, text=True, check=False)

    if git("rev-parse", "--is-inside-work-tree").returncode != 0:
        return None
    ignored = git("check-ignore", "-q", "--", file.name).returncode
    if ignored not in (0, 1):
        return "git could not say whether it ignores it, so a commit might take it"
    if ignored == 1 or file.parent.name != "local":
        return NOT_PLACED
    return None


def hits(path: str) -> list[Hit]:
    """The hits on one hand-over file, held to the template of the tree this check runs in."""
    template, why = read_template()
    if template is None:
        return [Hit(RULE, TEMPLATE, 0, why)]
    broken = [Hit(RULE, TEMPLATE, line, fault) for line, fault in template_faults(template)]
    if broken:
        return broken
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        return [Hit(RULE, path, 0, f"cannot be read: {error}")]
    found = [Hit(RULE, path, line, fault) for line, fault in faults(text, template)]
    where = placed(path)
    if where:
        found.insert(0, Hit(RULE, path, 0, where))
    return found


@check(
    RULE,
    rule=(
        f"A lead's hand-over heads each slot of {TEMPLATE} once and fills it, `none` where nothing goes: "
        "`python tools/check --handover FILE` holds it before a fresh lead starts, and verify holds the template."
    ),
)
def template_held() -> Iterable[Hit]:
    """Yield a hit for each fault of the template, which the hand-over check reads its slots from."""
    template, why = read_template()
    if template is None:
        yield Hit(RULE, TEMPLATE, 0, why)
        return
    for line, fault in template_faults(template):
        yield Hit(RULE, TEMPLATE, line, fault)
