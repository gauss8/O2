"""Check that the kept-current prose uses one word for each thing: the glossary's.

docs/design/glossary.md is the one table. Each term there is a bullet in one shape,

    - **term** — meaning. Not: phrase, phrase.

and the phrases after `Not:` are the ones not used for that term. This check reads them from the glossary
itself, so there is no second list to keep in step, and refuses each in the files that are kept current:
every AGENTS.md, the design files, the skills, the briefs and README.md. docs/decisions/ and docs/research/
keep the words they were written in. tools/land.py holds a pull request's text to the same phrases, through
`refused()`.

A phrase is matched as whole words, in any case, with a plural of its last word, and across one line break
inside a paragraph or a list item. It does not reach across a blank line, out of a heading or into the
next list item.
What is not prose is not read:
    a code span, and a fenced block that names a language other than `text`: a name in code is not prose
    a link's destination or its reference, though its label is read as the words it shows
    a path, a URL or a file name: a token with `://`, with a backslash between two names, with two slashes,
        with one slash at its start or its end, or with a file extension. A bare `folder/name` is read as
        two words, so a path that holds a refused phrase goes in a code span
    a longer glossary term that holds the phrase, as `native subagent` holds `subagent`
What is left out becomes a character that is neither a word nor white space, so the words on either side
of it never join into a phrase nobody wrote. Emphasis marks go, and the words they sat in stay whole.

The glossary's own shape is held too, since a line the parser passes over is a phrase nobody refuses. Each
of these is a hit: a glossary with no term; a list item that is not a term, whatever its marker; a line
that carries a bullet on without two spaces of indent; a term or a `Not:` phrase that is not plain words; a
`Not:` that is not the bullet's tail; a term given twice; and a phrase that is listed twice or is itself a
term. The last two are compared as the matcher matches, plural and apostrophe included. `refused()` raises
on any of them, so a caller never reads half a glossary as a whole one.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from core import ROOT, Hit, check, files, prose_files, read

GLOSSARY = "docs/design/glossary.md"
RULE = "glossary-word"
ENTRY = re.compile(r"- \*\*(?P<term>[^*]+)\*\* — (?P<meaning>.+)")
REFUSED = re.compile(r"(?:^|\s)Not:\s(?P<phrases>[^:]+)$")
PHRASE = re.compile(r"[\w'’-]+(?: [\w'’-]+)*")
MARKER = re.compile(r"\s*(?:[-*+]|\d+[.)])\s")
# What a character that is not prose becomes: no word, and no white space for a phrase to reach across.
FILL = "\0"
# A fence opens on three or more backticks or tildes, and a backtick fence's line holds no other backtick.
FENCE = re.compile(r" {0,3}(?:(?P<ticks>`{3,})[ \t]*(?P<info>[^`]*)|(?P<tildes>~{3,})[ \t]*(?P<other>.*))")
CLOSING = re.compile(r" {0,3}(?P<mark>`{3,}|~{3,})[ \t]*")
HEADING = re.compile(r" {0,3}#{1,6}(?:\s|$)")
QUOTE = re.compile(r"\s*>+")
# A code span opens and closes on a run of backticks of one length, and never leaves its own block.
CODE = re.compile(r"(?<!`)(?P<ticks>`+)(?!`)(?:(?!\n[ \t]*\n)[^\0])+?(?<!`)(?P=ticks)(?!`)")
# After a link's label: its destination, which may hold a title and one pair of brackets, or its reference.
TARGET = re.compile(r"(?<=\])(?:\((?:[^()\n]|\([^()\n]*\))*\)|\[[^\]\n]*\])")
TOKEN = re.compile(r"[^\s\0|—–]+")
EXTENSION = re.compile(r"(?<=\w)\.[A-Za-z0-9]{1,12}$")
DRIVE = re.compile(r"[A-Za-z]:[/\\]")
AROUND = "()[]<>{}\"'“”‘’,;:!?*_"
EDGE_BEFORE, EDGE_AFTER = r"(?<![\w-])", r"(?![\w-])"
# Between two words of a phrase: white space with one line break at most, so never a blank line.
GAP = r"(?:[ \t\r]+(?:\n[ \t\r]*)?|\n[ \t\r]*)"


@dataclass(frozen=True)
class Entry:
    """One term of the glossary: its line there, its meaning, and the phrases not used for it."""

    term: str
    line: int
    meaning: str
    refused: tuple[str, ...]


@dataclass(frozen=True)
class Found:
    """One use of a refused phrase: the line it starts on, the phrase as written, and the term to use."""

    line: int
    phrase: str
    term: str


def filled(text: str) -> str:
    """The text with every character but a line break turned to FILL, so each offset still names its place."""
    return re.sub(r"[^\n]", FILL, text)


def shape(phrase: str) -> re.Pattern[str]:
    """The pattern for a phrase: whole words, any case, either apostrophe, any white space, a plural at its end."""
    *head, last = (re.sub("['’]", "['’]", re.escape(word)) for word in phrase.split())
    last = f"(?:{last[:-1]}ies|{last}(?:e?s)?)" if last.lower().endswith("y") else f"{last}(?:e?s)?"
    return re.compile(EDGE_BEFORE + GAP.join([*head, last]) + EDGE_AFTER, re.IGNORECASE)


def written(phrase: str) -> set[str]:
    """Each way the matcher takes a phrase to be written: as it is, and in each plural."""
    plain = " ".join(phrase.split())
    return {plain, f"{plain}s", f"{plain}es"} | ({f"{plain[:-1]}ies"} if plain.lower().endswith("y") else set())


def same(one: str, other: str) -> bool:
    """Whether two phrases are one to the matcher: some way of writing either is matched by the other."""
    return any(shape(one).fullmatch(form) for form in written(other)) or any(
        shape(other).fullmatch(form) for form in written(one)
    )


# --- the glossary's own lines


def blocks(text: str) -> tuple[list[tuple[int, int, int]], list[Hit]]:
    """Each bullet as its first line and where it starts and ends in the text; and a hit for each stray line."""
    found: list[tuple[int, int, int]] = []
    hits: list[Hit] = []
    open_bullet = False
    offset = 0
    for number, line in enumerate(text.splitlines(keepends=True), 1):
        end = offset + len(line)
        if MARKER.match(line):
            found.append((number, offset, end))
            open_bullet = True
        elif not line.strip():
            open_bullet = False
        elif open_bullet and line.startswith("  "):
            found[-1] = (found[-1][0], found[-1][1], end)
        elif open_bullet:
            hits.append(Hit(RULE, GLOSSARY, number, "a line that carries a bullet on is indented two spaces"))
            open_bullet = False
        offset = end
    return found, hits


def entry(line: int, block: str) -> Entry | None:
    """The term a bullet defines, or None when the bullet is not in the glossary's shape."""
    match = ENTRY.fullmatch(" ".join(block.split()))
    if match is None or not PHRASE.fullmatch(match["term"].strip()):
        return None
    meaning = match["meaning"]
    bare = CODE.sub(lambda span: filled(span[0]), meaning)
    if "Not:" not in bare:
        return Entry(match["term"].strip(), line, meaning, ())
    tail = REFUSED.search(bare)
    if tail is None or bare.count("Not:") != 1 or not meaning[: tail.start()].strip():
        return None
    phrases = tuple(phrase.strip() for phrase in tail["phrases"].rstrip(". ").split(","))
    if not all(PHRASE.fullmatch(phrase) for phrase in phrases):
        return None
    return Entry(match["term"].strip(), line, meaning[: tail.start()].strip(), phrases)


def parse(text: str) -> tuple[list[Entry], list[Hit]]:
    """The glossary's terms, and a hit for each line or phrase the check cannot act on."""
    found, hits = blocks(text)
    entries: list[Entry] = []
    for line, start, end in found:
        term = entry(line, text[start:end])
        if term is None:
            hits.append(Hit(RULE, GLOSSARY, line, "a bullet here is one term, in the shape the file's head gives"))
            continue
        first = next((other for other in entries if same(other.term, term.term)), None)
        if first:
            hits.append(Hit(RULE, GLOSSARY, line, f'"{term.term}" is already a term, at line {first.line}'))
            continue
        entries.append(term)
    owners: list[tuple[str, str]] = []
    for term in entries:
        for phrase in term.refused:
            held = next((other for other in entries if same(phrase, other.term)), None)
            taken = next((owner for other, owner in owners if same(phrase, other)), None)
            if held:
                message = f'"{phrase}" is refused here and is a term at line {held.line}: it is one or the other'
                hits.append(Hit(RULE, GLOSSARY, term.line, message))
            elif taken:
                message = f'"{phrase}" is listed twice, here and under "{taken}": one term takes its place, once'
                hits.append(Hit(RULE, GLOSSARY, term.line, message))
            owners.append((phrase, term.term))
    if not entries:
        hits.append(Hit(RULE, GLOSSARY, 0, "it defines no term: every word check is off without one"))
    return entries, hits


def own_prose(text: str) -> str:
    """The glossary with each term's `Not:` list filled in: what is left is prose, held as any other file is."""
    for line, start, end in blocks(text)[0]:
        term = entry(line, text[start:end])
        if term and term.refused:
            cut = text.rindex("Not:", start, end)
            text = text[:cut] + filled(text[cut:end]) + text[end:]
    return text


# --- any prose


def is_path(token: str) -> bool:
    """Whether a token is a path, a URL or a file name, as the module's docstring draws the line."""
    core = token.strip(AROUND).rstrip(".")
    if not core:
        return False
    if "://" in core:
        return True
    if re.search(r"\w\\\w", core) or core.count("/") >= 2:
        return True
    if "/" in core and (core[0] in "./~" or core[-1] == "/" or DRIVE.match(core)):
        return True
    return EXTENSION.search(core) is not None


def blocked(body: str) -> str:
    """One line outside a fence, marked where its block starts or ends so that no phrase reaches across."""
    if HEADING.match(body):
        return body + FILL
    body = QUOTE.sub(lambda quote: " " * len(quote[0]), body, count=1)
    return MARKER.sub(lambda marker: FILL * len(marker[0]), body, count=1) if MARKER.match(body) else body


def prose(text: str) -> str:
    """The text as its words read, with what is not prose turned to FILL. Every line break stays where it was."""
    lines: list[str] = []
    fence: tuple[str, bool] | None = None  # the open fence's mark, and whether what it holds is read
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        ending = line[len(body) :]
        opening = FENCE.fullmatch(body)
        closing = CLOSING.fullmatch(body)
        if fence is None and opening:
            language = (opening["info"] or opening["other"] or "").split()[:1]
            fence = (opening["ticks"] or opening["tildes"], not language or language[0].lower() == "text")
            lines.append(FILL + ending)
        elif fence and closing and closing["mark"][0] == fence[0][0] and len(closing["mark"]) >= len(fence[0]):
            fence = None
            lines.append(FILL + ending)
        elif fence:
            lines.append((body if fence[1] else FILL) + ending)
        else:
            lines.append(blocked(body) + ending)
    text = CODE.sub(lambda span: filled(span[0]), "".join(lines))
    text = TARGET.sub(FILL, text).replace("[", " ").replace("]", " ")
    text = TOKEN.sub(lambda token: FILL if is_path(token[0]) else token[0], text)
    text = re.sub(r"(?<=\w)\*+(?=\w)", "", text)
    return re.sub(r"\*+|(?<![A-Za-z0-9])_+|_+(?![A-Za-z0-9])", " ", text)


def uses(text: str, entries: list[Entry]) -> list[Found]:
    """Every use of a refused phrase in the text, in the order they come."""
    read_as = prose(text)
    found: list[tuple[int, Found]] = []
    for owner in entries:
        for phrase in owner.refused:
            pattern = shape(phrase)
            holders = [other.term for other in entries if pattern.search(other.term) and not same(phrase, other.term)]
            held = [match.span() for term in holders for match in shape(term).finditer(read_as)]
            for match in pattern.finditer(read_as):
                if not any(start <= match.start() and match.end() <= end for start, end in held):
                    line = read_as.count("\n", 0, match.start()) + 1
                    found.append((match.start(), Found(line, " ".join(match[0].split()), owner.term)))
    return [use for _, use in sorted(found, key=lambda pair: pair[0])]


def refused(*texts: str) -> list[Found]:
    """Every use of a refused phrase in each text, read apart so that no phrase forms across two of them.

    Raises OSError or ValueError when the glossary cannot be read or the check has a hit on its shape: a
    caller that could not check has not passed.
    """
    entries, hits = parse((ROOT / GLOSSARY).read_text(encoding="utf-8"))
    if hits:
        raise ValueError(f"{GLOSSARY}:{hits[0].line} {hits[0].message}")
    return [use for text in texts for use in uses(text, entries)]


def kept_current() -> list[str]:
    """The files held to the glossary: the instruction files, the skills, the design files, the briefs, the README."""
    others = [
        path
        for path in files()
        if path == "README.md"
        or (path.startswith("docs/design/") and path.endswith(".md") and path != GLOSSARY)
        or (path.startswith("harness/agents/") and path.endswith(".md"))
    ]
    return list(dict.fromkeys([*prose_files(), *others]))


@check(
    RULE,
    rule=(
        f"A kept-current file uses the glossary's word for each thing: no phrase that {GLOSSARY} lists after a "
        "term's `Not:` appears in an AGENTS.md, a design file, a skill, a brief or README.md, save in code, a "
        "path or a longer glossary term. Each bullet of the glossary is one term, in the shape its head gives."
    ),
)
def words() -> Iterable[Hit]:
    if GLOSSARY not in files():
        yield Hit(RULE, GLOSSARY, 0, "missing: it is the one table of the words used here")
        return
    text = read(GLOSSARY)
    entries, hits = parse(text)
    yield from hits
    for path in [GLOSSARY, *kept_current()]:
        for use in uses(own_prose(text) if path == GLOSSARY else read(path), entries):
            yield Hit(RULE, path, use.line, f'"{use.phrase}": the word here is "{use.term}"')
