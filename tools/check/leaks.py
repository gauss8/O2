"""Check that no token or private key is in the tree, or in a commit that no remote holds yet.

The repository is public, and a pushed secret cannot be taken back: it has to be revoked. So the scan runs
before the push, over two things:

- every file git tracks or would track, as it stands;
- every line added by a commit reachable from HEAD that no remote-tracking branch holds. A secret added in
  one commit and removed in the next is still pushed, so the lines are read commit by commit.

verify runs this with the other checks and the pre-push hook runs verify, and that hook only lets HEAD be
pushed, so every commit a push can send has been read. A git-ignored file is never opened.

What it knows is the fixed shape of the tokens below. It does not guess at a password or a random string,
and a hit never prints the text it matched.

It also holds what a public page's text is held to, which no check of the tree runs (#133). tools/land.py holds
a pull request's text and a review's to private(), and a pull request's title and description, and its plain
title, to public_fault() as well; tools/verify.py holds the lead's lines in the evidence record to
public_fault(), since they reach the build report and the pull request. public_fault() refuses:
    private()        a secret's shape above, or a path into a user's folder
    hidden text      a character a page does not show (hidden()): every character of Unicode category Cf
                     (zero-width, the direction marks, the tag characters, the byte-order mark, the soft
                     hyphen) and the variation selectors, the grapheme joiner and the blank fillers, which are
                     not Cf; an HTML comment's `<!--` outside a code span; and a link's definition,
                     `[label]: ...` at a line's start, in a quote or a list item too, read before any code
                     span, which a page does not show either
    an `@name`       outside a code span and not after a word's character, as in an email address: GitHub
                     notifies that account
A code span runs from a run of backticks no backslash escapes to the next run of the same length, within a
paragraph (uncoded()); a text of many lines is read whole, so a span or a link's label that runs over a line is
read as a page reads it, and a line that opens with `<!--` is refused wherever a span would put it.
shown() is what a fenced block on a page gets in place of refusing: each hidden character as `<U+XXXX>`, since
a fence shows a `<!--` and an `@name` as they are, and no character it cannot show.
"""

from __future__ import annotations

import re
import subprocess
import unicodedata
from collections.abc import Iterable

from core import ROOT, Hit, check, files

# What a hit calls the match, and the shape that gives it away.
SHAPES: list[tuple[str, re.Pattern[str]]] = [
    ("a private key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY")),
    ("a GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})")),
    ("an Anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{24,}")),
    ("an OpenAI key", re.compile(r"\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{40,}")),
    ("a Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("a crates.io token", re.compile(r"\bcio[A-Za-z0-9]{32}\b")),
    ("an AWS access key id", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("a Slack token", re.compile(r"\bxox[abeprs]-[A-Za-z0-9-]{10,}")),
]
# A path into a user's folder, on Windows or elsewhere: it names the user.
HOME = re.compile(r"(?i)\b[a-z]:[\\/]+users[\\/]|/home/\w|/users/\w")
# The characters a page does not show that are not of category Cf: the variation selectors, the grapheme joiner,
# and the Hangul and Braille blanks. Each run is from its first to its last, both in.
INVISIBLE = ((0x034F, 0x034F), (0x115F, 0x1160), (0x2800, 0x2800), (0x3164, 0x3164), (0xFE00, 0xFE0F),
             (0xFFA0, 0xFFA0), (0xE0100, 0xE01EF))  # fmt: skip
MENTION = re.compile(r"(?<!\w)@[A-Za-z0-9]")
# What may open a line before its text: indents, quote marks and list marks.
OPENING = r"^(?:[ \t>]|[-*+][ \t]|\d{1,9}[.)][ \t])*"
# A link's definition: at a line's start, a label in brackets that may run over lines and may hold an escaped
# bracket, then a colon. It is read before any code span, as a page reads it.
DEFINITION = re.compile(OPENING + r"\[(?:\\.|[^\]\\])+\]:", re.MULTILINE | re.DOTALL)
# An HTML comment that opens a line opens a block of its own, which ends any code span a line above began.
COMMENT_LINE = re.compile(OPENING + r"<!--", re.MULTILINE)
# A blank line, which ends a paragraph: no code span runs over one.
BLANK = re.compile(r"\n[ \t]*\n")
HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
# A file with a NUL in its first bytes is binary, as git itself decides it.
BINARY_PROBE = 8000


def kind(line: str) -> str | None:
    """What secret a line of text looks like it holds, or None."""
    return next((name for name, shape in SHAPES if shape.search(line)), None)


def private(line: str) -> str | None:
    """Why a line may not be on a public page because of what it gives away, or None: a secret's shape or a path
    into a user's folder."""
    found = kind(line)
    if found:
        return f"looks like {found}"
    return "holds a path into a user's folder" if HOME.search(line) else None


def hidden(character: str) -> bool:
    """Whether a page shows nothing for the character."""
    point = ord(character)
    return unicodedata.category(character) == "Cf" or any(low <= point <= high for low, high in INVISIBLE)


def public_fault(text: str) -> str | None:
    """Why text, a line or many, may not be on a public page, or None: the module's docstring has each reason."""
    said = next(filter(None, map(private, text.splitlines())), None)
    if said:
        return said
    unseen = next((character for character in text if hidden(character)), None)
    if unseen is not None:
        return f"holds U+{ord(unseen):04X}, a character a page does not show"
    if DEFINITION.search(text):
        return "holds a link's definition, which a page does not show"
    bare = "\n\n".join(map(uncoded, BLANK.split(text)))
    if COMMENT_LINE.search(text) or "<!--" in bare:
        return "holds an HTML comment, which a page does not show"
    return "names an account with @, which notifies it" if MENTION.search(bare) else None


def uncoded(paragraph: str) -> str:
    """The paragraph with each code span put as a space. A span opens at a run of backticks that no backslash
    escapes, a backslash itself escaped by one before it, and closes at the next run of the same length, over
    lines too; a run with no such close is text. Inside a span a backslash is only a backslash."""
    kept: list[str] = []
    at = 0
    while at < len(paragraph):
        if paragraph[at] == "\\":
            kept.append(paragraph[at : at + 2])
            at += 2
            continue
        if paragraph[at] != "`":
            kept.append(paragraph[at])
            at += 1
            continue
        end = at
        while end < len(paragraph) and paragraph[end] == "`":
            end += 1
        run = paragraph[at:end]
        close = next((found.start() for found in re.finditer(r"`+", paragraph[end:]) if found[0] == run), None)
        if close is None:
            kept.append(run)
            at = end
        else:
            kept.append(" ")
            at = end + close + len(run)
    return "".join(kept)


def shown(text: str) -> str:
    """The text with each character a page does not show written as `<U+XXXX>`."""
    return "".join(f"<U+{ord(character):04X}>" if hidden(character) else character for character in text)


def unpushed_log() -> str:
    """The patch of every commit reachable from HEAD that no remote holds, one NUL-led short hash each."""
    done = subprocess.run(
        [
            "git", "log", "-p", "-U0", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames",
            "--diff-merges=remerge", "--format=%x00%h", "HEAD", "--not", "--remotes",
        ],  # fmt: skip
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    # No commit yet: there is no history to read.
    return done.stdout if done.returncode == 0 else ""


def added_lines(log: str) -> Iterable[tuple[str, str, int, str]]:
    """Each line a commit in the log adds, as (short hash, path, line number in that commit, text).

    The hunk header says how many lines it removes and adds, and they are counted off, so an added line that
    happens to read like a diff header is still taken as text.
    """
    sha = path = ""
    number = removed = added = 0
    for text in log.split("\n"):
        if text.startswith("\\"):
            continue  # "\ No newline at end of file"
        if removed and text.startswith("-"):
            removed -= 1
        elif added and text.startswith("+"):
            yield sha, path, number, text[1:]
            number += 1
            added -= 1
        elif text.startswith("\0"):
            sha, removed, added = text[1:], 0, 0
        elif text.startswith("+++ "):
            path = text[4:].strip('"').removeprefix("b/")
        elif hunk := HUNK.match(text):
            removed = int(hunk[1]) if hunk[1] is not None else 1
            number = int(hunk[2])
            added = int(hunk[3]) if hunk[3] is not None else 1


@check(
    "secret",
    rule=(
        "No token or private key is in a file git would track, or in a commit no remote holds yet: the "
        "repository is public, and a pushed secret can only be revoked, never taken back."
    ),
)
def secrets() -> Iterable[Hit]:
    for path in files():
        data = (ROOT / path).read_bytes()
        if b"\0" in data[:BINARY_PROBE]:
            continue
        for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
            found = kind(line)
            if found:
                yield Hit("secret", path, number, f"looks like {found}: take it out, and revoke it if it is real")
    for sha, path, number, line in added_lines(unpushed_log()):
        found = kind(line)
        if found:
            message = (
                f"commit {sha} adds what looks like {found}: a later commit does not take it out of what is "
                "pushed. Revoke it if it is real; rewriting the commit is Tyler's call"
            )
            yield Hit("secret", path, number, message)
