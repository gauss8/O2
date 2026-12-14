"""Check that every brief's report template ends on the one `Fault:` line.

A worker runs with nobody reading along, and its report is all that comes back. The slots a brief had were
for what the worker was handed and could not use. A fault in the environment itself had none: a tool call
that was refused or failed, a command that printed nothing, a file the brief names that is not there. A
worker that met one worked round it, and its report read as if nothing had happened.

So each brief under harness/agents/ carries one more slot, `Fault`, and this check holds its wording to one:
the line is written here, in `LINE`, and each brief's copy is held to it byte for byte. A brief written
tomorrow gets a hit until it has the line.

What is read:
    a brief      every `.md` file under harness/agents/ that git tracks or would track
    a template   the brief's last fenced block: a line of three or more backticks or tildes opens it, and a
                 line of as many of the same character, alone, closes it. A line of backticks that holds
                 another backtick further on opens nothing: it is a code span in a line of prose. A brief
                 ends on its template, and the one with two blocks, the `issue-drafter`, ends on the block
                 its notes go in
    the slot     the block's last line that is not blank. It is `LINE` and nothing else: no indent, no list
                 mark, no word changed

Each of these is a hit: a brief with no fenced block, or whose last one is left open; a template whose last
line is not `LINE`; and a template with a second line that opens with the slot's name, in these words or in
any other, since a worker given two such slots is given two instructions. The tools that parse a report read the slot by
its name: tools/review.py, tools/idleq.py and tools/land.py each say what they do with it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from core import Hit, check, files, read

BRIEFS = "harness/agents/"
RULE = "brief-fault"
# The slot's name, as a report's parser reads it.
SLOT = "Fault"
# The one wording (Tyler, 2026-12-13). A brief's copy is this line.
LINE = (
    f"{SLOT}: <each tool call that was refused or failed, each command that printed nothing, and each file "
    "this brief names that is not there, with what you did then; or none>"
)
# A fence: up to three spaces, three or more of one character, then what the line goes on with.
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
# A line of a template that opens with the slot's name, as a report's parser would read one.
NAMED = re.compile(rf"\s*(?:[-*]\s+)?\**{SLOT}\**\s*:")


def template(lines: list[str]) -> tuple[int, int] | str:
    """Where a brief's last fenced block opens and closes, as indexes into `lines`; or why it has none."""
    opened: tuple[str, int, int] | None = None
    found: tuple[int, int] | None = None
    for index, line in enumerate(lines):
        fence = FENCE.fullmatch(line)
        if fence is None:
            continue
        mark, rest = fence[1], fence[2].strip()
        if opened is None:
            # Backticks that open a fence have no backtick after them on the line; a code span does.
            if not (mark[0] == "`" and "`" in rest):
                opened = (mark[0], len(mark), index)
        elif mark[0] == opened[0] and len(mark) >= opened[1] and not rest:
            found, opened = (opened[2], index), None
    if opened is not None:
        return "its last fenced block is left open, so its report template has no end"
    return found if found is not None else "it has no fenced block, so no report template"


@check(
    RULE,
    rule=(
        f"Every brief under {BRIEFS} ends its report template, the last fenced block of the file, on this one "
        f"line, word for word, so that a worker nobody reads along with has a slot for what its environment did: "
        f"`{LINE}`"
    ),
)
def slots() -> Iterable[Hit]:
    for path in files():
        if not (path.startswith(BRIEFS) and path.endswith(".md")):
            continue
        lines = read(path).splitlines()
        block = template(lines)
        if isinstance(block, str):
            yield Hit(RULE, path, 0, block)
            continue
        start, end = block
        inside = [(index, lines[index]) for index in range(start + 1, end) if lines[index].strip()]
        if not inside or inside[-1][1] != LINE:
            yield Hit(RULE, path, end, f"its report template does not end on the `{SLOT}:` line, as the rule has it")
            continue
        for index, line in inside[:-1]:
            if NAMED.match(line):
                yield Hit(RULE, path, index + 1, f"its report template has a second `{SLOT}:` line: it is given once")
