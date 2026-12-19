"""Check what a comment in engine code says: placeholder wording, change narration, and citations.

Agents write every comment here, and a comment is where a model's text is least checked. Three habits show
in the wording alone, so a script can hold them:

- `comment-placeholder`: wording that marks the code as unfinished or a stand-in, such as "for now".
- `comment-narration`: wording that tells what the code used to do, such as "previously" and "now uses".
- `comment-citation`: an issue number, a date, or a path under docs/ that is not under docs/design/.

It reads the comments of every `.rs` and `.slang` file under crates/: line comments, block comments and doc
comments, the code blocks inside a doc comment among them. A string or a character literal is stepped over,
so a `//` inside one is not read as a comment. A URL is not read as a citation, so a link to another
project's tracker passes.

Each rule is a list of phrases, and the lists are short on purpose: a phrase belongs only if a comment that
is right would not use it. What a list misses is the reviewer's, under the `house-review` skill, and so is
everything about a comment that is not its wording: whether it restates the code, and whether it is true.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Iterable

from core import Hit, check, files, read

FOLDER = "crates/"
RUST, SLANG = ".rs", ".slang"
WHERE = f"A comment in a {RUST} or {SLANG} file under {FOLDER}"

# Where a comment, a string or a character literal starts. Rust alone has raw strings.
SLANG_TOKEN = re.compile(r"""//[^\n]*|/\*|"|'""")
RUST_TOKEN = re.compile(r"""//[^\n]*|/\*|\b(?:br|cr|r)(#*)"|"|'""")
STRING_REST = re.compile(r'(?:[^"\\]|\\.)*"', re.DOTALL)
BLOCK_EDGE = re.compile(r"/\*|\*/")


def phrases(*patterns: str) -> re.Pattern[str]:
    """One pattern that finds any of the phrases as whole words, in either case."""
    return re.compile(r"\b(?:" + "|".join(patterns) + r")\b", re.IGNORECASE)


PLACEHOLDER = phrases(
    r"todo",
    r"fixme",
    r"hack(?:y|ish)?",
    r"for now",
    r"for the time being",
    r"placeholder",
    r"temporarily",
    r"temporary (?:fix|hack|workaround|solution|measure|implementation|version)",
    r"stub(?:bed)? (?:out|implementation|version)",
    r"in a (?:real|full|proper|production) (?:implementation|version|engine|system|solver|renderer)",
    r"simplified (?:version|implementation)",
    r"not (?:yet )?implemented",
    r"(?:to|will) be implemented",
    r"implement(?:ed)? later",
    r"quick and dirty",
    r"left as an exercise",
    r"revisit",
)
NARRATION = phrases(
    r"previously",
    r"formerly",
    r"used to be",
    r"refactor(?:ed|ing)?",
    r"rewritten",
    r"rewrote",
    r"reworked",
    r"(?:changed|switched|migrated|renamed) from",
    r"(?:old|previous|original|earlier|prior) (?:implementation|version|code|approach|behaviou?r|logic)",
    r"new (?:implementation|approach|behaviou?r|logic)",
    r"now (?:uses?|returns?|handles?|takes?|supports?|calls?|checks?|does)",
    r"we now",
    r"replac(?:es|ed|ing) the (?:old|previous|original)",
    r"fix(?:es|ed)? (?:a|an|the) (?:bug|crash|regression|issue)",
    r"(?:before|after|in|with) this (?:change|fix|commit|patch|pr)",
)
MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?"
    r"|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
# What a citation is, and the pattern that finds it; a line's hit names the first that matches. The path is
# first because a dated file name holds a date as well. A year alone is not a date: a paper is cited by one.
CITATIONS: list[tuple[str, re.Pattern[str]]] = [
    ("a path outside docs/design/", re.compile(r"(?<![\w/.-])docs/(?!design(?:/|\b))[\w.-]+(?:/[\w.-]+)*")),
    (
        "an issue number",
        re.compile(r"(?<![\w&#])#\d{1,5}(?!\w)|\b(?:issue|pull request|ticket)s? #?\d+\b|\bGH-\d+\b", re.IGNORECASE),
    ),
    # In capitals only: `Pr 7` is a Prandtl number.
    ("an issue number", re.compile(r"\bPR #?\d+\b")),
    (
        "a date",
        re.compile(
            rf"\b\d{{4}}-\d{{2}}-\d{{2}}\b|\b\d{{1,2}} {MONTH} \d{{4}}\b|\b{MONTH} \d{{1,2}},? \d{{4}}\b", re.IGNORECASE
        ),
    ),
]


def block_end(text: str, start: int, nested: bool) -> int:
    """Where the block comment whose body starts at `start` ends: past its `*/`, or -1 when it does not end."""
    depth = 1
    for edge in BLOCK_EDGE.finditer(text, start):
        if edge.group() == "*/":
            depth -= 1
        elif nested:
            depth += 1
        if depth == 0:
            return edge.end()
    return -1


def literal_end(text: str, quote: int) -> int:
    """Where the character literal opening at `quote` ends, or -1 when it does not end. A Rust lifetime is a
    quote with no literal: the answer is then just past the quote."""
    if text.startswith("\\", quote + 1):
        close = text.find("'", quote + 3)
        return -1 if close < 0 else close + 1
    return quote + 3 if text.startswith("'", quote + 2) else quote + 1


# The kinds of span spans() gives: the two comments, and the three literals a comment's marks may stand in.
LINE, BLOCK, STRING, RAW, CHARACTER = "line", "block", "string", "raw", "character"


def spans(text: str, rust: bool) -> Iterable[tuple[str, int, int, bool]]:
    """Each comment and each string or character literal of a source file, in turn: its kind, where it starts,
    where it ends, and whether it ended. One that does not end runs to the end of the text.

    `rust` turns on what Rust has and Slang has not: raw strings, and block comments that nest. A quote that
    opens no character literal, a Rust lifetime's, is no span. This is the one place that says where a comment
    or a literal ends: comment_lines() reads the comments from it, and tools/review.py what is left without them.
    """
    token = RUST_TOKEN if rust else SLANG_TOKEN
    position = 0
    while found := token.search(text, position):
        start, lead = found.start(), found.group()
        if lead.startswith("//"):
            kind, end = LINE, found.end()
        elif lead == "/*":
            kind, end = BLOCK, block_end(text, found.end(), nested=rust)
        elif lead == "'":
            kind, end = CHARACTER, literal_end(text, start)
        elif lead == '"':
            rest = STRING_REST.match(text, found.end())
            kind, end = STRING, rest.end() if rest else -1
        else:  # a raw string: it ends at a quote followed by as many hashes as opened it
            close = text.find('"' + found.group(1), found.end())
            kind, end = RAW, -1 if close < 0 else close + 1 + len(found.group(1))
        position = len(text) if end < 0 else end
        if kind != CHARACTER or position != start + 1:
            yield kind, start, position, end >= 0


def comment_lines(text: str, rust: bool) -> Iterable[tuple[int, str]]:
    """Each line of comment text in a source file, with its 1-based line number.

    `rust` turns on what Rust has and Slang has not: raw strings, and block comments that nest.
    """
    line, position = 1, 0
    for kind, start, end, _ in spans(text, rust):
        line += text.count("\n", position, start)
        if kind == LINE:
            yield line, text[start + 2 : end]
        elif kind == BLOCK:
            for offset, part in enumerate(text[start + 2 : end].removesuffix("*/").split("\n")):
                yield line + offset, part
        line += text.count("\n", start, end)
        position = end


@functools.cache
def sources() -> list[tuple[str, int, str]]:
    """Every comment line of the engine's Rust and Slang, as (path, line number, text). Read once a run."""
    return [
        (path, number, text)
        for path in files()
        if path.startswith(FOLDER) and path.endswith((RUST, SLANG))
        for number, text in comment_lines(read(path), rust=path.endswith(RUST))
    ]


@check(
    "comment-placeholder",
    rule=(
        f'{WHERE} does not mark the code as unfinished or a stand-in: no "TODO", "for now", "placeholder", '
        '"in a real implementation" or their kin. Finish the code, or take it out: work for later is an issue.'
    ),
)
def placeholders() -> Iterable[Hit]:
    for path, number, text in sources():
        if found := PLACEHOLDER.search(text):
            message = f'"{found.group()}" marks the code as unfinished: finish it, or take it out'
            yield Hit("comment-placeholder", path, number, message)


@check(
    "comment-narration",
    rule=(
        f'{WHERE} does not narrate a change: no "previously", "now uses", "refactored", "the old '
        'implementation" or their kin. It says what the code is, and git holds what it was.'
    ),
)
def narration() -> Iterable[Hit]:
    for path, number, text in sources():
        if found := NARRATION.search(text):
            message = f'"{found.group()}" narrates a change: say what the code does, not what it did'
            yield Hit("comment-narration", path, number, message)


@check(
    "comment-citation",
    rule=(
        f"{WHERE} cites no issue number, no date and no path under docs/ but docs/design/: an issue closes, a "
        "date ages, and a design file is the one kind of doc kept current."
    ),
)
def citations() -> Iterable[Hit]:
    for path, number, text in sources():
        for kind, pattern in CITATIONS:
            if found := pattern.search(text):
                message = f'"{found.group()}" is {kind}: state the fact, or point to a file in docs/design/'
                yield Hit("comment-citation", path, number, message)
                break
