"""Checks that keep the prose small and single-homed: word budgets and copied runs.

A prose rule costs every turn it is loaded. Each instruction file has a word budget in `budgets.toml`; the
budget ratchets down when a file is trimmed, so cut words cannot creep back. A run of words that appears in
two files is one fact with two homes.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Iterable
from pathlib import Path

from core import ROOT, Hit, check, prose_files, read

BUDGETS = Path(__file__).with_name("budgets.toml")
BUDGETS_PATH = BUDGETS.relative_to(ROOT).as_posix()
# This many identical words in a row, in two files, is a copy.
COPY_WORDS = 12
WORD = re.compile(r"[a-z0-9']+")


@check(
    "prose-budget",
    rule=(
        f"Each instruction file has a word budget in {BUDGETS_PATH}: cut the file to fit, and never propose a "
        "raise. A file trimmed well under its row has the row lowered, so the trim holds."
    ),
)
def budgets() -> Iterable[Hit]:
    table = tomllib.loads(BUDGETS.read_text(encoding="utf-8"))
    slack = table["slack"]
    rows: dict[str, int] = table["files"]
    present = prose_files()
    for path in present:
        if path not in rows:
            yield Hit("prose-budget", path, 0, f"no row in {BUDGETS_PATH}; a row is added on Tyler's word")
            continue
        words = len(read(path).split())
        if words > rows[path]:
            yield Hit("prose-budget", path, 0, f"{words} words, budget {rows[path]}: cut it to fit")
        elif words < rows[path] - slack:
            yield Hit("prose-budget", path, 0, f"{words} words, budget {rows[path]}: lower the row so the trim holds")
    for path in sorted(set(rows) - set(present)):
        yield Hit("prose-budget", BUDGETS_PATH, 0, f"a row for {path}, which does not exist")


def numbered_words(text: str) -> list[tuple[str, int]]:
    """Each word of the text, lower-cased, with its 1-based line number."""
    return [(word, number) for number, line in enumerate(text.splitlines(), 1) for word in WORD.findall(line.lower())]


@check(
    "prose-copy",
    rule=f"A fact has one home and another file points to it: no {COPY_WORDS} words in a row appear in two files.",
)
def copies() -> Iterable[Hit]:
    first_seen: dict[tuple[str, ...], tuple[str, int]] = {}
    reported: set[tuple[str, str]] = set()
    for path in prose_files():
        words = numbered_words(read(path))
        for start in range(len(words) - COPY_WORDS + 1):
            run = tuple(word for word, _ in words[start : start + COPY_WORDS])
            line = words[start][1]
            other = first_seen.setdefault(run, (path, line))
            if other[0] != path and (other[0], path) not in reported:
                reported.add((other[0], path))
                yield Hit("prose-copy", path, line, f"repeats {other[0]}:{other[1]}: keep one home and point to it")
