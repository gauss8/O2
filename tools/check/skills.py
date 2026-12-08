"""Check that a skill has one source and Claude's copy matches it.

Codex and Antigravity read a skill from .agents/skills/ and Claude Code reads nothing there, so each skill
file is copied to .claude/skills/. A copy that is edited, or left behind when its source moves, is a second
home for the same procedure.
"""

from __future__ import annotations

from collections.abc import Iterable

from core import ROOT, Hit, check, files

SOURCE = ".agents/skills/"
COPY = ".claude/skills/"


@check(
    "skill-copy",
    rule=f"A skill is written under {SOURCE} and every file there has a byte-for-byte copy under {COPY}.",
)
def copied() -> Iterable[Hit]:
    listed = set(files())
    for path in sorted(listed):
        if path.startswith(SOURCE):
            twin = COPY + path.removeprefix(SOURCE)
            if twin not in listed:
                yield Hit("skill-copy", path, 0, f"no copy at {twin}")
            elif (ROOT / path).read_bytes() != (ROOT / twin).read_bytes():
                yield Hit("skill-copy", twin, 0, f"differs from {path}: edit the source, then copy it over")
        elif path.startswith(COPY) and SOURCE + path.removeprefix(COPY) not in listed:
            yield Hit("skill-copy", path, 0, f"no source at {SOURCE + path.removeprefix(COPY)}")
