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
                 ignores, so it is in no commit, no push and no tree that verify reads.
    in verify    the template itself: it is there, it heads at least one slot and none twice, and each slot
                 says what it holds.

What is read, line by line, the template and a hand-over alike:
    a fence      as tools/check/report.py reads one, through its patterns: it closes on its own mark, at least
                 as long, with nothing after it, and one never closed runs to the end. What is inside is text.
    a comment    outside a fence, from `<!--` to the next `-->`, across lines; one never closed runs to the end.
                 It is guidance, not text, and a heading inside it heads nothing.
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

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from core import ROOT, Hit, check
from report import CLOSING, FENCE, HEADING

TEMPLATE = ".agents/skills/work-issue/handover.md"
RULE = "handover-slots"
MISSING = "missing: the hand-over's slots are read from it"
OPEN, SHUT = "<!--", "-->"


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
    """The part of a line outside comments, and whether a comment is still open at its end."""
    kept = []
    while line:
        if inside:
            end = line.find(SHUT)
            if end < 0:
                return "".join(kept), True
            line, inside = line[end + len(SHUT) :], False
        else:
            start = line.find(OPEN)
            if start < 0:
                kept.append(line)
                break
            kept.append(line[:start])
            line, inside = line[start + len(OPEN) :], True
    return "".join(kept), inside


def read(text: str) -> Iterator[tuple[int, str, str | None]]:
    """Each line that is read: its number, its text outside comments, and the name it heads at level 2 or None.

    A line inside a fence is read whole and heads nothing; a line that is all comment is not read.
    """
    fence: tuple[str, int] | None = None
    inside = False
    for number, line in enumerate(text.splitlines(), 1):
        if fence is not None:
            mark = FENCE.fullmatch(line)
            if mark and mark[1][0] == fence[0] and len(mark[1]) >= fence[1] and not mark[2].strip():
                fence = None
            yield number, line, None
            continue
        if not inside:
            mark = FENCE.fullmatch(line)
            if mark and (mark[1][0] == "~" or "`" not in mark[2]):
                fence = (mark[1][0], len(mark[1]))
                yield number, line, None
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
    under = "\n".join(lines[slot.line : (following[0] - 1) if following else len(lines)])
    return bool(slot.text) or bool(under.replace(OPEN, "").replace(SHUT, "").strip())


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


def read_template() -> str | None:
    """The template's text, or None if it is not there."""
    path = ROOT / TEMPLATE
    return path.read_text(encoding="utf-8") if path.is_file() else None


def hits(path: str) -> list[Hit]:
    """The hits on one hand-over file, held to the template of the tree this check runs in."""
    template = read_template()
    if template is None:
        return [Hit(RULE, TEMPLATE, 0, MISSING)]
    broken = [Hit(RULE, TEMPLATE, line, fault) for line, fault in template_faults(template)]
    if broken:
        return broken
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        return [Hit(RULE, path, 0, f"cannot be read: {error}")]
    return [Hit(RULE, path, line, fault) for line, fault in faults(text, template)]


@check(
    RULE,
    rule=(
        f"A lead's hand-over heads each slot of {TEMPLATE} once and fills it, `none` where nothing goes: "
        "`python tools/check --handover FILE` holds it before a fresh lead starts, and verify holds the template."
    ),
)
def template_held() -> Iterable[Hit]:
    """Yield a hit for each fault of the template, which the hand-over check reads its slots from."""
    template = read_template()
    if template is None:
        yield Hit(RULE, TEMPLATE, 0, MISSING)
        return
    for line, fault in template_faults(template):
        yield Hit(RULE, TEMPLATE, line, fault)
