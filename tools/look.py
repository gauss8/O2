"""look: a worker's lookup. It lists the repository's files, finds the lines that hold a word, finds where a
Python name is defined and what may call it, prints what the harness's owners say about a word, cites the
passages of the owners and the docs that best fit a few words, or reads the source of a crate that Cargo.lock
pins, and only reads.

Usage, from the repo root:
    python tools/look.py list [FOLDER]         every file under FOLDER, or every file of the repository
    python tools/look.py find WORD [FOLDER]    each line that holds WORD, as `path:line: text`
    python tools/look.py name NAME [FOLDER]    each definition of the Python name NAME with its signature, and
                                               each place a Python file uses it, those under FOLDER alone
    python tools/look.py about WORD            each passage of an owner that holds WORD, as `path:line:` and its
                                               lines, kind by kind in OWNERS's order
    python tools/look.py cite WORD [WORD ...]  the passages of the owners and of the docs that hold the WORDs,
                                               one to CITE_WORDS of them, the best first, each as `path:line:`,
                                               its kind and its heading, then its lines; at most CITE_LINES lines
    python tools/look.py crate NAME list [FOLDER]
                                               every file of the crate NAME as Cargo.lock pins it, or those
                                               under FOLDER, each as a path from the crate's root
    python tools/look.py crate NAME find WORD [FOLDER]
                                               each line of that crate's source that holds WORD, as
                                               `path:line: text`
    python tools/look.py crate NAME read FILE [LINE]
                                               FILE's lines from LINE, or from its first, each as `line: text`

For a worker whose CLI has no tool of its own that lists a folder or searches. Antigravity's worker is the
one today: in a headless run its CLI refuses every shell command that asks, and tools/dispatch.py allows it
this one, by the exact shape LOOKUP there gives, which names this file by its whole path. Any CLI's worker may
run it, from any folder: what it lists and searches is the repository this file is in.

A file is one git tracks here or would track: the working tree as it stands, with what .gitignore names
left out, so nothing under local/ is listed or searched. FOLDER is a path from the repo root, a file's
path among them. One that leaves the repository is refused: a path that starts at a drive or at `/`, or
that holds `..`. WORD is matched as it is typed, by case, as plain text anywhere in a line: it is no
pattern. A file that is not text is not searched. Neither is a file reached through a link, its own or a
folder's above it: it is listed, never opened, and named on the last line of a search. What a link points
at may lie outside the repository, or under a folder .gitignore names.

`about` reads the owners of what the harness says, each kind in its turn (OWNERS): the module docstring of each
Python file under tools/ but its tests, each rule of the check registry as `python tools/check --list` prints it,
each skill under .agents/skills/, whose copy under .claude/skills/ the `skill-copy` check holds byte for byte and
which is not read again, each brief under harness/agents/, each AGENTS.md, the glossary and the rulings under
docs/decisions/. It holds no text of its own: what it prints is the owners' words as the files hold them now. A
passage is a block of lines between blank lines. In a Markdown file a list item or a heading opens one too, so a
glossary term and a ruling's bullet are each a passage, and a fenced block is one, closed by a fence of its own
kind: at the margin, a blank line around it or none, and indented under an item, a part of the item. A numbered
item opens one as 1 or as the next of its list, so a line that starts with a number does not. A
passage holds WORD when one of its lines does, and is printed whole: `path:line:` for its first line, then each of
its lines, the indentation they share taken off and four spaces before each. A line longer than WIDTH is broken at
spaces into lines no longer than WIDTH, each further one indented as it is, so that a long ruling shows WORD; a word
longer than WIDTH alone is cut. A rule is printed as its id, then its sentence, at the line of its `@check`, or of
its row in EXTERNAL. The registry is loaded in a Python of its own, isolated, so that no file at the repo root
stands in for a module of the standard library, and that neither writes nor reads a compiled copy, so this script
holds none of it and each file runs as it stands; a registry that cannot be loaded, or one a file of
tools/ is reached through a link, is named on the last line instead, and the run goes on. That link is sought in the
folder itself, since Python imports what .gitignore names too, and is named on the last line with the others.

`name` prints what tools/names.py does for NAME, and that file's docstring has the rows: a use is traced to
its definition or marked `by name alone`, and the lines under the rows say what no row can show. NAME is a
name, or `OWNER.NAME` for the one a module or a class OWNER defines. Here it keeps nothing: it reads the
record tools/names.py kept, when there is one, and writes none.

`cite` (#271) reads what `about` reads and every Markdown file under docs/ (SOURCES): a design file, a study under
docs/research/, a study moved to its archive/, each a kind of its own after `about`'s seven. A rule is cited only
when the file that registers it is a source: one .gitignore names is loaded with the registry and left out. A
passage is the one `about` draws, with the heading it is under, the nearest above it in its file; a heading's own
line is no part of a passage here, and the passage it opens starts at the line below. It is for a question of a few
words where `about` takes one: `cite subgroup size` where `about` would be asked for each. A WORD is looked for
whatever its case and in its other forms, `limits` for `limit` (SQLite's porter stemmer), in a passage's lines and
in its heading; a WORD with a mark in it, as a path has, is looked for as its parts in a row. The passages that
hold every WORD are found first; when none does, those that hold one or more are, and the last line says so. They
are ordered by SQLite's `bm25` rank, a word in a passage's lines weighing WEIGHTS[0] and one in its heading
WEIGHTS[1], then by path and by line, so the same files give the same passages in the same order, on any machine
with the same SQLite.

Each passage is printed as `N. path:line: kind, under "heading"`, the line being its first in the file, and then
its lines as `about` prints them. A passage of more than PASSAGE_LINES printed lines is cut to that many: its
first, or, when the first of its lines that holds a WORD as it is typed is further down than those, fewer of
its first and then KEPT_LINES from that line on; a line `... N lines not shown` stands wherever lines were left
out. Under the first passage shown of a study come the study's caveats, `caveat, path:line:` and the lines, in
the study's own words: the block that opens `> **Provenance.**`, the one that opens `> **Status:` when it is a
block of its own, and for an archived study the passage under its title, which says what replaced it. A
provenance block that ends on a colon goes on through the list under it, which says what the marks on the
study's lines mean. A caveat is cut as a passage is, at CAVEAT_LINES, keeping the line that opens `> **Status:`.
A later passage of the same study says `caveat above, at path:line`, and a caveat that is itself a passage
found is printed under it again only when that says more: the list under it, or lines the passage was cut of.
`cite` does not say which of a study's
sources a passage rests on: it gives the passage's heading and what the study says of itself, and the reader
tells them apart. The budget is CITE_LINES printed lines before the last line. Passages are printed whole
entries alone, the best first, and printing stops before the first entry, its caveats with it, that would pass
the budget; the longest entry there can be fits it. The last line then says how many passages there are, how
many of each kind, how many are shown and how many of those were cut.

The passages index is a SQLite file beside the logs, `o2-passages.sqlite` (INDEX) in the folder tools/gatelog.py's
`log_dir()` gives, one for every worktree. It is a cache: the files are what is cited, and it may be deleted at any
time. This script opens it to read alone and has no verb that writes it: `python tools/dispatch.py --passages`
builds it for the checkout it is run in or brings it up to that checkout's files, and `--passages --rebuild`
empties it first. A worker's rules do not let that command write: Claude's and agy's allow this script alone, and
Codex's sandbox refuses the write. The index holds a snapshot for each checkout that built one: a full-text table
of the checkout's passages, kept under a manifest, the digest of everything the passages are made from
(`Read.manifest()`): each source's path, kind and bytes, every file under tools/ outside its tests, listed by git
or not, which is where the check registry and this script are, the paths a link keeps unopened, and the versions of
Python and SQLite. Every `cite` reads the checkout's sources and computes that manifest first. When the index holds
a snapshot under it, the snapshot answers: it is found and searched in one transaction, it must hold as many
passages as it was built with, and each passage it gives is held to its file as it is now, its line, heading and
lines; but a rule, which is taken on the manifest's word, since the registry is not loaded again for it. A worker's
throwaway copy has its lead's files and its lead's logs folder, so it finds its lead's snapshot. In every other
case the same table is made in memory from the sources just read, and answers the same: no index, no snapshot of
these files, as after an edit nobody committed, a rename, a deletion or in another worktree, a file that is no
database or is damaged, one that keeps a write-ahead log, beside which a reader would make files, one another
process holds for longer than INDEX_WAIT, a file of tools/ reached through a link, or a passage that is not what
its file holds. Nothing is said of which way it went, since the passages and their order are the same. A Python
with no SQLite, or a SQLite with no full-text search (FTS5), scans the same passages instead: a WORD is then held
where its letters are, the order is by how many of the WORDs a passage holds, then how often, then path and line,
and the last line says so.

`crate` reads the source of a crate that Cargo.lock pins, where cargo unpacked it, which is outside the
repository (#238): not every worker's own reads reach there, and one whose reads do has nothing to list or search
it with. NAME is a package's `name` in the Cargo.lock at the repository root, `-` and `_` taken as the same,
since Rust writes `tracy_client` for `tracy-client`. Where the lock pins a name more than once, `NAME:VERSION`
names one, with the version's build part, a `+` and what follows it, left off or not. The package must be pinned
from a registry: one with no `source` is a crate of this repository, a git source is kept elsewhere, and a name
or a version of the lock that is not a plain word (SPELLED) names no crate, since the folder it gave could be any.
The source is the folder `NAME-VERSION` under `registry/src` of cargo's home, which is CARGO_HOME, else `.cargo`
in the user's home, inside the folder kept there for each registry. A folder's name does not say which registry
the lock means, so a folder is held to the lock by the archive cargo unpacked it from: `NAME-VERSION.crate`, in
the folder of the same name under `registry/cache`, must have the SHA-256 the lock gives as the package's
`checksum`, and the first registry's folder, by name, whose archive has it is the one read. Cargo's guide says
that layout may change; this is how cargo 1.100 lays it. When no folder holds the crate, cargo has not unpacked it
on this machine; when one does and no archive has the checksum, or the crate's folder or its archive is reached
through a link below cargo's home, it is not the pinned source for all this can show. Either way nothing is read,
the last line says so, and the exit is 0. The archive is held to the lock; what cargo unpacked from it is taken
as cargo left it. FOLDER and FILE are paths from the crate's root, refused when they leave it as a FOLDER of the
repository is; a path reached
through a link is named on the last line, never opened and never gone into, and so is a folder that could not be
listed. `list` and `find` print as they do for the repository, their paths from the crate's root. `read` prints at
most LIMIT lines a call and about MOST bytes, which is less than a Codex worker is shown of one command's output
(tools/dispatch.py, CODEX_CUT), each line cut at WIDTH, and its last line says which lines those were, of how
many, how many were cut, and the line to read on from. Each last line names the crate and its version. Nothing
printed names cargo's home, whose path names the user.

The last line is always the count: `3 paths`, `2 lines hold WORD`, or `4 passages hold WORD` and then how many
of each kind. So a search that found nothing says `0 lines hold WORD`, or `0 passages hold WORD`, and exits 0,
which is not a search that could not run. A file that could not be read is named on that line too, since a word
it holds was not found. At most LIMIT lines are printed, and the last line then says how many there were; `about`
prints whole passages alone, so it stops before the one that would pass LIMIT. A line of `find` is cut at WIDTH
characters. `cite` ends `3 passages hold each of WORD, WORD`, `hold one or more of WORD, WORD, and none holds
each`, or `0 passages hold any of WORD, WORD`, and for one WORD as `about` does.

Exit codes: 0 it listed, searched or looked, whatever it found; 2 usage, a FOLDER outside the repository, a
WORD of `cite` that holds no letter or digit, or for `crate` a NAME the lock does not pin once from a registry
with a checksum, a path outside the crate, or a LINE that is no line's number.
"""

from __future__ import annotations

import ast
import contextlib
import hashlib
import io
import json
import os
import posixpath
import re
import stat
import subprocess
import sys
import textwrap
import tokenize
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import sqlite3
    from collections.abc import Callable

sys.path[:0] = [str(Path(__file__).resolve().parent / "check")]

import launch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# The most lines one search prints: a worker's context is spent on every one.
LIMIT = 200
WIDTH = 200
# How much of a file is read to tell that it is not text.
SNIFF = 8192
# Each verb, with the fewest and the most arguments it takes, itself among them.
# The most words `cite` takes, the most lines it prints before its last, the most of one passage and of one caveat,
# and how many of those are kept for the lines from the first that holds a word, when that one is further down.
CITE_WORDS, CITE_LINES, PASSAGE_LINES, CAVEAT_LINES, KEPT_LINES = 8, 80, 12, 12, 4
VERBS = {
    "list": (1, 2), "find": (2, 3), "name": (2, 3), "about": (2, 2), "cite": (2, 1 + CITE_WORDS), "crate": (3, 5),
}  # fmt: skip
# The forms of `crate`, each with the fewest and the most words that follow it.
FORMS = {"list": (0, 1), "find": (1, 2), "read": (1, 2)}
# The lock at the repo root, and what a package's row of it must hold to name a crate.
LOCK, KEYS = "Cargo.lock", ("name", "version")
# Under cargo's home: the folder that holds, for each registry, a folder of each crate cargo unpacked; and the one
# that holds, for each registry under the same name, the archive each crate was unpacked from.
UNPACKED, ARCHIVES = ("registry", "src"), ("registry", "cache")
# How the lock's `source` starts for a crate that cargo unpacks there: a registry's, by either of its protocols.
REGISTRIES = ("registry+", "sparse+")
# A name or a version of the lock that names a folder and nothing else: no separator, and no `..`.
SPELLED = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]*")
# About how many bytes of UTF-8 one `read` prints before its last line: under tools/dispatch.py's CODEX_CUT, so
# that a Codex worker is shown a call's output whole. And the most digits a LINE may have.
MOST, DIGITS = 30_000, 9
# The owners `about` reads, in the order it prints them: each kind's name, and which of the repository's files are
# its own. The check rules are the registry's, read by RULES.
TOOLS, CHECKS = "tool docstrings", "check rules"
OWNERS = (
    (TOOLS, re.compile(r"tools/(?!tests/).*\.py")),
    (CHECKS, None),
    ("skills", re.compile(r"\.agents/skills/.*")),
    ("briefs", re.compile(r"harness/agents/.*")),
    ("AGENTS.md files", re.compile(r"(?:.*/)?AGENTS\.md")),
    ("glossary", re.compile(r"docs/design/glossary\.md")),
    ("decisions", re.compile(r"docs/decisions/.*")),
)
# What `cite` reads: the owners, and then every Markdown file under docs/, each under the first kind that fits it.
DESIGN, ARCHIVED, RESEARCH = "design", "archived research", "research"
SOURCES = (
    *OWNERS,
    (DESIGN, re.compile(r"docs/design/.*\.md")),
    (ARCHIVED, re.compile(r"docs/research/archive/.*\.md")),
    (RESEARCH, re.compile(r"docs/research/.*\.md")),
    ("docs", re.compile(r"docs/.*\.md")),
)
# A Markdown heading's line, and its text.
HEADING = re.compile(r"\s*#{1,6} +(.*?)[ #]*")
# How a research file's two blocks about itself open, as the `keep-docs` skill has them, and a list item's line.
CAVEATS = ("> **Provenance.**", "> **Status:")
ITEM = re.compile(r"\s*(?:[-*+] |\d{1,9}[.)] )")
# The passages index's file, beside the logs, and what its tables are made as: an index made as another is emptied.
INDEX, SCHEMA = "o2-passages.sqlite", "passages 1"
# The seconds `cite` waits for a process that is writing the index, before it answers from the files alone.
INDEX_WAIT = 0.25
# What a word found in a passage's lines, and in its heading, weighs in its rank.
WEIGHTS = (1.0, 0.5)
# A Markdown line that opens a passage of its own: a list item, its number caught when it has one, or a heading.
OPENS = re.compile(r"\s*(?:[-*+] |#{1,6} |(\d{1,9})[.)] )")
# A Markdown fence: its marker, and what follows it on the line.
FENCE = re.compile(r"\s*(`{3,}|~{3,})(.*)")
# The docstring's quotes, at the start of the string and at its end.
OPENING = re.compile(r"""^[rRuU]?(?:"{3}|'{3}|"|')""")
CLOSING = re.compile(r"""(?:"{3}|'{3}|"|')$""")
# A line's end, as Python's parser takes one.
ENDS = re.compile(r"\r\n|\r|\n")
# What the Python of its own prints: each rule of the registry, as `[id, file, line, sentence]`, a row of
# EXTERNAL with no file and line 0. Run from the repo root.
RULES = """
import json, runpy, sys
sys.path[:0] = ["tools/check", "tools"]
runpy.run_path("tools/check/__main__.py", run_name="registry")
import core
rows = [[rule, function.__code__.co_filename, function.__code__.co_firstlineno, core.RULES[rule]]
        for rule, function in core.OWNERS.items()]
rows += [[rule, "", 0, sentence] for rule, sentence in core.EXTERNAL.items()]
print(json.dumps([core.__file__, rows]))
"""
# How long the registry may take to load.
RULES_TIMEOUT = 60


def files(folder: str) -> list[str]:
    """Each file under `folder` that git tracks or would track, and that the working tree holds now."""
    done = launch.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True,
    )  # fmt: skip
    paths = sorted({path for path in done.stdout.split("\0") if path})
    under = [path for path in paths if not folder or path == folder or path.startswith(folder + "/")]
    return [path for path in under if (ROOT / path).is_file() or (ROOT / path).is_symlink()]


def linked(path: str) -> bool:
    """Whether a path of the repository is reached through a link: where it really is, is not where it is named."""
    named = ROOT / path
    try:
        return named.is_symlink() or os.path.normcase(os.path.realpath(named)) != os.path.normcase(str(named))
    except OSError:
        return True


def text_of(path: str) -> str | None:
    """One file's text, a UTF-8 byte order mark at its start left off, as Python does in a module: nothing for a file
    that is not text, and None when the file could not be read."""
    try:
        with (ROOT / path).open("rb") as file:
            held = file.read(SNIFF)
            if b"\0" in held:
                return ""
            held += file.read()
    except OSError:
        return None
    return held.decode("utf-8-sig", errors="replace")


def lines_with(word: str, path: str) -> list[tuple[int, str]] | None:
    """Each line of one file that holds `word`, with its number: no line for a file that is not text.

    None when the file could not be read.
    """
    text = text_of(path)
    if text is None:
        return None
    return [(number, line) for number, line in enumerate(text.splitlines(), 1) if word in line]


def passages(lines: list[str], markdown: bool) -> list[tuple[int, list[str]]]:
    """Each passage of `lines`, as the module's docstring draws one, with the index of its first line."""
    found: list[tuple[int, list[str]]] = []
    block: list[str] = []
    # The marker of the fence that is open, and whether it starts at the margin; and for each indentation that holds a
    # numbered list, the number of its last item that opened a passage.
    fence, margin = "", False
    numbers: dict[int, int] = {}
    for index, line in enumerate(lines):
        if not line.strip() and not fence:
            if block:
                found.append((index - len(block), block))
            block = []
            continue
        marker = FENCE.match(line) if markdown else None
        if marker is not None and marker[1][0] == "`" and "`" in marker[2]:
            marker = None  # code in backticks on one line, as ```this```: no fence
        opens = OPENS.match(line) if markdown and not fence else None
        indent = len(line) - len(line.lstrip())
        # A number opens an item as 1 or as the next of its list, the one at its indentation; any other is a line that
        # starts with a number.
        if opens is not None and opens[1] is not None and int(opens[1]) not in (1, numbers.get(indent, 0) + 1):
            opens = None
        if opens is not None:
            # An item or a heading ends the lists indented under it, and a bullet or a heading the one beside it too:
            # there the next number opens an item only as 1. A bullet nested in a numbered item leaves its list be.
            numbers = {depth: last for depth, last in numbers.items() if depth < indent}
            if opens[1] is not None:
                numbers[indent] = int(opens[1])
        # A fence at the margin opens a passage, as an item does; one indented under an item stays in it.
        if (opens is not None or (marker is not None and not fence and not line[:1].isspace())) and block:
            found.append((index - len(block), block))
            block = []
        block.append(line)
        if marker is not None and not fence:
            fence, margin = marker[1], not line[:1].isspace()
        elif marker is not None and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
            fence = ""
            # The fence of one at the margin closes its passage too.
            if margin:
                found.append((index + 1 - len(block), block))
                block = []
    if block:
        found.append((len(lines) - len(block), block))
    return found


def docstring(text: str) -> list[tuple[int, list[str]]] | None:
    """The passages of a Python file's module docstring, each with its line number, as the file writes them.

    None when the file does not parse.
    """
    try:
        body = ast.parse(text).body
    except (SyntaxError, ValueError):
        return None
    if not body or not isinstance(body[0], ast.Expr) or not isinstance(body[0].value, ast.Constant):
        return []
    node = body[0].value
    if not isinstance(node.value, str) or node.end_lineno is None:
        return []
    # The string alone, by its columns, which count UTF-8 bytes: what its lines hold before it or after it is no
    # part of it.
    lines = ENDS.split(text)[node.lineno - 1 : node.end_lineno]
    # A comment between literals that Python joins into one string is no part of it either: one after a literal is cut
    # off, and a line that holds a comment alone is left out of its passage, so that it does not split one.
    alone: set[int] = set()
    for row, column in comments(text, node.lineno, node.end_lineno):
        index = row - node.lineno
        lines[index] = lines[index][:column].rstrip()
        if not lines[index].strip():
            alone.add(index)
            lines[index] = "#"
    lines[-1] = lines[-1].encode()[: node.end_col_offset].decode(errors="replace")
    lines[0] = lines[0].encode()[node.col_offset :].decode(errors="replace")
    lines[0] = OPENING.sub("", lines[0], count=1)
    lines[-1] = CLOSING.sub("", lines[-1], count=1)
    found = []
    for start, block in passages(lines, markdown=False):
        kept = [(start + offset, line) for offset, line in enumerate(block) if start + offset not in alone]
        if kept:
            found.append((node.lineno + kept[0][0], [line for _, line in kept]))
    return found


def comments(text: str, first: int, last: int) -> list[tuple[int, int]]:
    """Where each comment starts that lies on the lines `first` to `last` of a Python file, as its line and column."""
    found = []
    try:
        # Universal newlines, so that its lines are those ENDS splits.
        for token in tokenize.generate_tokens(io.StringIO(text, newline=None).readline):
            if token.start[0] > last:
                break
            if token.type == tokenize.COMMENT and token.start[0] >= first:
                found.append(token.start)
    except (tokenize.TokenError, SyntaxError):
        return []
    return found


def rules() -> list[tuple[str, int, list[str]]] | None:
    """Each rule of the check registry as a passage: its file, its line and its lines. None when it cannot be loaded."""
    try:
        # -I puts neither the repo root nor the environment's paths before the standard library, so no file of the
        # repository stands in for a module of it; -B writes no compiled copy, and a cache prefix that is no folder
        # reads none, so each file runs as it is.
        fresh = ["-I", "-B", "-X", f"pycache_prefix={os.devnull}"]
        done = launch.run(
            [sys.executable, *fresh, "-c", RULES], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
            errors="replace", check=False, timeout=RULES_TIMEOUT,
        )  # fmt: skip
        core, rows = json.loads(done.stdout) if done.returncode == 0 else (None, None)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    if core is None:
        return None
    home = from_root(core)
    keys = external(text_of(home) or "")
    found = []
    texts: dict[str, str] = {}
    for rule, file, line, sentence in rows:
        if not file:
            # A row of EXTERNAL: the line of core.py that writes its key.
            file, line = home, keys.get(rule, 0)
        else:
            file = from_root(file)
            if file not in texts:
                texts[file] = text_of(file) or ""
            line = decorated(texts[file], line, rule)
        found.append((file, line, [rule, sentence]))
    return sorted(found, key=lambda row: (row[0], row[1], row[2][0]))


def decorated(text: str, first: int, rule: str) -> int:
    """The line that names `rule` among a function's decorators, from `first`, its first line, to its `def`: `first`
    when none does. Two rules registered on one function share its first line, and each has a decorator of its own."""
    named = re.compile(rf"""['"]{re.escape(rule)}['"]""")
    # Lines as Python counts them, and the line of the decorator that names it, which may name it on a later line.
    lines = ENDS.split(text)
    at = first
    for number in range(first, len(lines) + 1):
        line = lines[number - 1].lstrip()
        if line.startswith(("def ", "async def ")):
            break
        at = number if line.startswith("@") else at
        if named.search(line):
            return at
    return first


def external(text: str) -> dict[str, int]:
    """The line of each key of EXTERNAL, as tools/check/core.py's text writes it."""
    try:
        body = ast.parse(text).body
    except (SyntaxError, ValueError):
        return {}
    for node in body:
        if isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        else:
            continue
        if isinstance(target, ast.Name) and target.id == "EXTERNAL" and isinstance(value, ast.Dict):
            keys = [key for key in value.keys if isinstance(key, ast.Constant) and isinstance(key.value, str)]
            return {key.value: key.lineno for key in keys}
    return {}


def fitted(line: str) -> list[str]:
    """One printed line of a passage, broken at spaces into lines no longer than WIDTH when it is longer."""
    if len(line) <= WIDTH:
        return [line]
    lead = line[: len(line) - len(line.lstrip())]
    broken = textwrap.wrap(line, WIDTH, subsequent_indent=lead, break_long_words=False, break_on_hyphens=False)
    return [each[:WIDTH] for each in broken]


def from_root(path: str) -> str:
    """A path the registry gave, by its whole path, as a path from the repo root."""
    try:
        return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()


def within(given: str) -> str | None:
    """A FOLDER as it was typed, as a path from the repo root: nothing for the root, None for one that leaves it."""
    plain = given.replace("\\", "/")
    if plain.startswith("/") or ":" in plain or ".." in plain.split("/"):
        return None
    folder = posixpath.normpath(plain) if plain else ""
    return "" if folder == "." else folder


def links_under(folder: str) -> list[str]:
    """Each path under `folder` of the repository, the folder itself among them, that is reached through a link,
    whether git lists it or not: what a folder walk finds, a linked folder named and not gone into."""
    if linked(folder):
        return [folder]
    found: list[str] = []
    for top, folders, names in os.walk(ROOT / folder):
        base = Path(top).relative_to(ROOT).as_posix()
        tied = [name for name in (*folders, *names) if linked(f"{base}/{name}")]
        found += [f"{base}/{name}" for name in sorted(tied)]
        folders[:] = sorted(name for name in folders if name not in tied)
    return found


def about(word: str) -> None:
    """Print each passage of an owner that holds `word`, kind by kind, and the count."""
    found: dict[str, list[tuple[str, int, list[str]]]] = {kind: [] for kind, _ in OWNERS}
    unread: list[str] = []
    broken: list[str] = []
    links: list[str] = []
    for path in files(""):
        kind = next((kind for kind, owns in OWNERS if owns is not None and owns.fullmatch(path)), None)
        if kind is None:
            continue
        if linked(path):
            links.append(path)
            continue
        text = text_of(path)
        if text is None:
            unread.append(path)
            continue
        if kind == TOOLS:
            held = docstring(text)
            if held is None:
                broken.append(path)
                continue
        else:
            held = [(index + 1, block) for index, block in passages(text.splitlines(), markdown=True)]
        found[kind] += [(path, line, block) for line, block in held if any(word in each for each in block)]
    # The registry runs the files of tools/check/ and what they import from tools/: one reached through a link is not
    # opened, so neither is it. The folder itself is walked, since git lists neither what .gitignore names nor what is
    # under a linked folder, and Python imports both.
    tied = links_under("tools")
    links += [path for path in tied if path not in links]
    held_back = bool(tied)
    registry = None if held_back else rules()
    if held_back:
        unread.append("the check registry, since a file of tools/ is reached through a link")
    elif registry is None:
        unread.append("the check registry, which could not be loaded")
    else:
        found[CHECKS] = [(path, line, block) for path, line, block in registry if word in " ".join(block)]
    total = sum(len(each) for each in found.values())
    # Kind by kind, whole passages alone, until the next would pass LIMIT.
    ordered = [(kind, number, hit) for kind, _ in OWNERS for number, hit in enumerate(found[kind])]
    printed = shown = 0
    for kind, number, (path, line, block) in ordered:
        shared = min(len(each) - len(each.lstrip()) for each in block if each.strip())
        lines = [f"== {kind}"] if number == 0 else []
        lines += [f"{path}:{line}:"]
        lines += [part for each in block for part in fitted(("    " + each[shared:]).rstrip())]
        if printed + len(lines) > LIMIT:
            break
        for each in lines:
            print(each)
        printed += len(lines)
        shown += 1
    kinds = ", ".join(f"{kind} {len(found[kind])}" for kind, _ in OWNERS if found[kind])
    cut = f"; the first {shown} are shown, at most {LIMIT} lines" if shown < total else ""
    missed = f"; not searched, since it could not be read: {', '.join(unread)}" if unread else ""
    missed += f"; not searched, since it does not parse as Python: {', '.join(broken)}" if broken else ""
    missed += f"; not opened, being reached through a link: {', '.join(links)}" if links else ""
    print(f"{total} passages hold {word}{': ' + kinds if kinds else ''}{cut}{missed}")


class Unbuilt(Exception):
    """No snapshot of this checkout can be kept: the reason is its text."""


class Read:
    """What one `cite` read of the checkout: each source with its kind and its bytes, and what it did not open."""

    def __init__(self) -> None:
        # Each source that was opened, by its path: its kind and its bytes, None for one that could not be read.
        self.sources: dict[str, tuple[str, bytes | None]] = {}
        self.links: list[str] = []
        self.unread: list[str] = []
        for path in files(""):
            kind = next((kind for kind, owns in SOURCES if owns is not None and owns.fullmatch(path)), None)
            if kind is None:
                continue
            if linked(path):
                self.links.append(path)
                continue
            try:
                held: bytes | None = (ROOT / path).read_bytes()
            except OSError:
                held = None
                self.unread.append(path)
            self.sources[path] = (kind, held)
        tied = links_under("tools")
        self.links += [path for path in tied if path not in self.links]
        # Whether a file of tools/ is reached through a link, which holds the check registry back.
        self.tied = bool(tied)
        self._texts: dict[str, str] = {}
        self._held: dict[str, list[tuple[int, str, str]] | None] = {}
        self._caveats: dict[str, list[tuple[int, list[str]]]] = {}

    def text(self, path: str) -> str:
        """One source's text, as `text_of()` gives a file's: nothing for one that is not text or was not read."""
        if path not in self._texts:
            held = self.sources[path][1] or b""
            self._texts[path] = "" if b"\0" in held[:SNIFF] else held.decode("utf-8-sig", errors="replace")
        return self._texts[path]

    def held(self, path: str) -> list[tuple[int, str, str]] | None:
        """One source's passages, each as its first line's number, its heading and its lines: None for a tool
        that does not parse.

        A Markdown passage's heading is the nearest heading line above it. That line is no part of a passage: one
        that a heading opens with no blank line after it starts at the line below, and a heading alone is none.
        """
        if path not in self._held:
            if self.sources[path][0] == TOOLS:
                parsed = docstring(self.text(path))
                found = None if parsed is None else [(line, "", "\n".join(block)) for line, block in parsed]
            else:
                found, heading = [], ""
                for index, block in passages(self.text(path).splitlines(), markdown=True):
                    opened = HEADING.fullmatch(block[0])
                    if opened is not None:
                        heading, index, block = opened[1], index + 1, block[1:]
                    if block:
                        found.append((index + 1, heading, "\n".join(block)))
            self._held[path] = found
        return self._held[path]

    def registry(self) -> list[list[str]]:
        """Each file the check registry may be loaded from, with the digest of its bytes: every file under tools/
        as the folder holds it, whether git lists it or not, since Python imports what .gitignore names too; but
        its tests, a compiled copy, which the registry is loaded without, and what a link reaches, which holds
        the registry back and is in the links."""
        found = []
        for top, folders, names in os.walk(ROOT / "tools"):
            base = Path(top).relative_to(ROOT).as_posix()
            folders[:] = sorted(
                name
                for name in folders
                if name != "__pycache__" and f"{base}/{name}" != "tools/tests" and not linked(f"{base}/{name}")
            )
            for name in sorted(names):
                if linked(f"{base}/{name}"):
                    continue
                try:
                    found.append([f"{base}/{name}", digest((Path(top) / name).read_bytes())])
                except OSError:
                    found.append([f"{base}/{name}", ""])
        return found

    def manifest(self) -> str:
        """A digest of everything a snapshot's rows are made from: the Python and the SQLite that make them, each
        source's path, kind and bytes, each file the check registry may be loaded from, and each path a link
        keeps unopened. Two checkouts with one manifest have the same rows."""
        import sqlite3

        sources = [
            [path, kind, None if held is None else digest(held)]
            for path, (kind, held) in sorted(self.sources.items())
        ]
        made = [SCHEMA, sys.version, sqlite3.sqlite_version, sources, self.registry(), sorted(self.links)]
        return hashlib.sha256(json.dumps(made).encode()).hexdigest()

    def rows(self) -> tuple[list[tuple[str, str, int, str, str]], list[str], str]:
        """Each passage of the checkout, as `(kind, path, line, heading, body)` in the order SOURCES gives the
        kinds and then by path and line; the tools that do not parse; and why the check registry gave no rule, or
        nothing when it gave them."""
        found: dict[str, list[tuple[str, str, int, str, str]]] = {kind: [] for kind, _ in SOURCES}
        broken: list[str] = []
        for path, (kind, held) in sorted(self.sources.items()):
            if held is None:
                continue
            parsed = self.held(path)
            if parsed is None:
                broken.append(path)
                continue
            found[kind] += [(kind, path, line, heading, body) for line, heading, body in parsed]
        missing = ""
        if self.tied:
            missing = "the check registry, since a file of tools/ is reached through a link"
        else:
            registry = rules()
            if registry is None:
                missing = "the check registry, which could not be loaded"
            else:
                # A rule registered in a file that is no source, one .gitignore names, is not cited.
                listed = [each for each in registry if each[0] in self.sources]
                found[CHECKS] = [(CHECKS, path, line, "", "\n".join(block)) for path, line, block in listed]
        return [row for kind, _ in SOURCES for row in found[kind]], broken, missing

    def holds(self, kind: str, path: str, line: int, heading: str, body: str) -> bool:
        """Whether a passage an index gave is one the source holds now: at that line, under that heading, with
        those lines. A rule is taken on the manifest's word: the registry is not loaded again for it."""
        if kind == CHECKS:
            return True
        if path not in self.sources or self.sources[path][0] != kind:
            return False
        return (line, heading, body) in (self.held(path) or [])

    def caveats(self, path: str) -> list[tuple[int, list[str]]]:
        """What a research file says of itself, as passages with their lines: its provenance block and its status
        block, the first of each, and with them the first passage under an archived study's title, which says
        what replaced it. A block that ends on a colon goes on through the list under it, which says what each
        mark on a line of the study means. Nothing for a file of another kind."""
        kind = self.sources[path][0]
        if kind not in (RESEARCH, ARCHIVED):
            return []
        if path not in self._caveats:
            held = [(line, heading, body.split("\n")) for line, heading, body in self.held(path) or []]
            said = [0] if kind == ARCHIVED and held else []
            for opening in CAVEATS:
                said += [at for at, each in enumerate(held) if each[2][0].lstrip().startswith(opening)][:1]
            found = []
            for at in sorted(set(said)):
                line, heading, block = held[at]
                if block[-1].rstrip().endswith(":"):
                    # The list straight under it, as far as the next heading or the next line that is no item.
                    for _, under, item in held[at + 1 :]:
                        if under != heading or ITEM.match(item[0]) is None:
                            break
                        block = block + item
                found.append((line, block))
            self._caveats[path] = found
        return self._caveats[path]


def digest(held: bytes) -> str:
    """The digest of a file's bytes, the same whether its lines end CRLF or LF: a worker's copy is checked out with
    LF, and a passage is the same lines either way."""
    return hashlib.sha256(held.replace(b"\r\n", b"\n")).hexdigest()


def index_path() -> Path:
    """The passages index: beside the logs, as the reads index of tools/dispatch.py is, one for every worktree."""
    import gatelog

    return gatelog.log_dir() / INDEX


def fill(db: sqlite3.Connection, table: str, rows: list[tuple[str, str, int, str, str]]) -> None:
    """Make the full-text table `table` of these passages, in the order they are given."""
    db.execute(
        f"CREATE VIRTUAL TABLE {table} USING fts5(body, heading, path UNINDEXED, line UNINDEXED, kind UNINDEXED,"
        " tokenize = 'porter unicode61')"
    )
    held = [(body, heading, path, line, kind) for kind, path, line, heading, body in rows]
    db.executemany(f"INSERT INTO {table} VALUES (?, ?, ?, ?, ?)", held)


def matched(db: sqlite3.Connection, table: str, words: list[str]) -> tuple[list[tuple[str, str, int, str, str]], bool]:
    """The passages of `table` that hold every word, best first, and True; or, when none does, those that hold
    one or more, and False. A word is given as one quoted string, a quote in it doubled, so it is text and no
    part of a query: a word with a mark in it, as a path has, is the phrase of its parts."""
    asked = (
        f"SELECT kind, path, line, heading, body FROM {table} WHERE {table} MATCH ?"
        f" ORDER BY bm25({table}, {WEIGHTS[0]}, {WEIGHTS[1]}), path, line"
    )
    quoted = ['"' + word.replace('"', '""') + '"' for word in words]
    every = db.execute(asked, (" AND ".join(quoted),)).fetchall()
    if every or len(words) == 1:
        return every, True
    return db.execute(asked, (" OR ".join(quoted),)).fetchall(), False


def scanned(
    rows: list[tuple[str, str, int, str, str]], words: list[str]
) -> tuple[list[tuple[str, str, int, str, str]], bool]:
    """What `matched()` gives, for a Python whose SQLite has no full-text search: a word is held where its letters
    are, whatever their case, and the passages are ordered by how many of the words each holds, then by how often
    it holds them, then by path and line."""
    lowered = [word.lower() for word in words]
    held = []
    for row in rows:
        text = f"{row[3]}\n{row[4]}".lower()
        counts = [text.count(word) for word in lowered]
        if any(counts):
            held.append((-sum(1 for count in counts if count), -sum(counts), row[1], row[2], row))
    every = [each for each in held if each[0] == -len(words)]
    return [each[4] for each in sorted(every or held)], bool(every) or not held


def from_index(read: Read, words: list[str]) -> tuple[list[tuple[str, str, int, str, str]], bool, list[str]] | None:
    """What the index's snapshot of this checkout gives for the words, with the tools the snapshot says do not
    parse; None when the index has no snapshot of it, cannot be read, or gives what no snapshot holds.

    The file is opened to read alone, and only as a database that keeps a rollback journal, which is how
    `kept()`'s caller makes it: one that keeps a write-ahead log has files made beside it by a reader. The
    snapshot is found and searched in one transaction, so that no other checkout's refresh comes between the two.
    """
    try:
        import sqlite3
    except ImportError:
        return None
    try:
        path = index_path()
        with path.open("rb") as file:
            head = file.read(20)
        if head[:16] != b"SQLite format 3\0" or head[18:20] != b"\1\1":
            return None
        address = f"{path.resolve().as_uri()}?mode=ro"
        with contextlib.closing(sqlite3.connect(address, uri=True, timeout=INDEX_WAIT, isolation_level=None)) as db:
            db.execute("BEGIN")
            asked = "SELECT id, passages, said FROM snapshots WHERE manifest = ?"
            snapshot = db.execute(asked, (read.manifest(),)).fetchone()
            if snapshot is None:
                return None
            table = f"passages_{int(snapshot[0])}"
            # A snapshot that lost a passage is no longer these files: it says how many it was built with.
            if db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] != snapshot[1]:
                return None
            found, every = matched(db, table, words)
            broken = json.loads(snapshot[2])
    except Exception:  # noqa: BLE001 - whatever the index could not do, the files answer
        return None
    # What a database that is damaged and still opens may give is no passage: a row of another shape is refused.
    shapes = [tuple(type(each) for each in row) for row in found]
    if any(shape != (str, str, int, str, str) for shape in shapes):
        return None
    if not isinstance(broken, list) or not all(isinstance(each, str) for each in broken):
        return None
    return found, every, broken


def kept(db: sqlite3.Connection, empty: bool = False) -> tuple[int, int, int, bool]:
    """Bring the index that `db` is up to this checkout, inside the caller's transaction, and give how many
    passages its snapshot holds, of how many sources, how many checkouts the index holds, and whether the
    snapshot was built now. `empty` drops every snapshot first. Raises Unbuilt when the check registry cannot be
    loaded: a snapshot with no rule in it would answer for as long as the files stay as they are.

    A snapshot is the passages of one manifest, and each checkout's folder names the one snapshot that is its
    files' now: two worktrees with the same files share one, and it is dropped when no checkout names it. A
    checkout whose folder is gone, a worktree removed, names none.

    The lookup never calls this on the index's file: tools/dispatch.py's `--passages` does, with the file opened
    to write.
    """

    def has(table: str) -> bool:
        return bool(db.execute("SELECT count(*) FROM sqlite_master WHERE name = ?", (table,)).fetchone()[0])

    made = all(has(table) for table in ("made", "snapshots", "roots"))
    if empty or not made or db.execute("SELECT stamp FROM made").fetchall() != [(SCHEMA,)]:
        # Every full-text table by its name, whatever the table of snapshots says or whether there is one, and its
        # own tables with it: a snapshot's table left behind would stand where the next one is made.
        asked = "SELECT name FROM sqlite_master WHERE type = 'table' AND name GLOB 'passages_[0-9]*' AND sql LIKE ?"
        for (table,) in db.execute(asked, ("CREATE VIRTUAL TABLE%",)).fetchall():
            if table.removeprefix("passages_").isdecimal():
                db.execute(f"DROP TABLE {table}")
        for table in ("snapshots", "roots", "made"):
            db.execute(f"DROP TABLE IF EXISTS {table}")
        db.execute("CREATE TABLE made (stamp TEXT)")
        db.execute("INSERT INTO made VALUES (?)", (SCHEMA,))
        db.execute(
            "CREATE TABLE snapshots (id INTEGER PRIMARY KEY, manifest TEXT UNIQUE, sources INTEGER,"
            " passages INTEGER, said TEXT)"
        )
        db.execute("CREATE TABLE roots (root TEXT PRIMARY KEY, snapshot INTEGER)")
    read = Read()
    manifest = read.manifest()
    found = db.execute("SELECT id, passages FROM snapshots WHERE manifest = ?", (manifest,)).fetchone()
    lost = None
    if found is not None:
        # A snapshot whose table is gone, or holds another count than it was built with, answers no query: it is
        # built again, and each checkout that named it names the new one.
        table = f"passages_{int(found[0])}"
        if not has(table) or db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] != found[1]:
            db.execute(f"DROP TABLE IF EXISTS {table}")
            db.execute("DELETE FROM snapshots WHERE id = ?", (found[0],))
            lost, found = found[0], None
    if found is not None:
        snapshot = found[0]
    else:
        rows, broken, missing = read.rows()
        if missing and not read.tied:
            raise Unbuilt(missing)
        made_now = db.execute(
            "INSERT INTO snapshots (manifest, sources, passages, said) VALUES (?, ?, ?, ?)",
            (manifest, len(read.sources), len(rows), json.dumps(broken)),
        )
        snapshot = made_now.lastrowid
        fill(db, f"passages_{int(snapshot)}", rows)
        if lost is not None:
            db.execute("UPDATE roots SET snapshot = ? WHERE snapshot = ?", (snapshot, lost))
    # Written only where it is not so already: a refresh with nothing new leaves the file as it is.
    here = ROOT.resolve().as_posix()
    if db.execute("SELECT snapshot FROM roots WHERE root = ?", (here,)).fetchall() != [(snapshot,)]:
        db.execute("INSERT OR REPLACE INTO roots VALUES (?, ?)", (here, snapshot))
    for (root,) in db.execute("SELECT root FROM roots").fetchall():
        if not Path(root).is_dir():
            db.execute("DELETE FROM roots WHERE root = ?", (root,))
    for (unnamed,) in db.execute("SELECT id FROM snapshots WHERE id NOT IN (SELECT snapshot FROM roots)").fetchall():
        db.execute(f"DROP TABLE IF EXISTS passages_{int(unnamed)}")
        db.execute("DELETE FROM snapshots WHERE id = ?", (unnamed,))
    count, sources = db.execute("SELECT passages, sources FROM snapshots WHERE id = ?", (snapshot,)).fetchone()
    return count, sources, db.execute("SELECT count(*) FROM roots").fetchone()[0], found is None


def from_memory(
    rows: list[tuple[str, str, int, str, str]], words: list[str]
) -> tuple[list[tuple[str, str, int, str, str]], bool] | None:
    """What `matched()` gives of a full-text table made in memory of these passages: None when this Python has no
    SQLite, or its SQLite no full-text search."""
    try:
        import sqlite3
    except ImportError:
        return None
    try:
        with contextlib.closing(sqlite3.connect(":memory:")) as db:
            fill(db, "passages", rows)
            return matched(db, "passages", words)
    except sqlite3.Error:
        return None


def found_for(read: Read, words: list[str]) -> tuple[list[tuple[str, str, int, str, str]], bool, list[str], str, str]:
    """The passages that hold the words, best first; whether each holds every word; the tools that do not parse;
    why the check registry gave no rule; and how they were found: `index`, `memory` or `scan`.

    The index answers when it holds a snapshot of this checkout and each passage it gives is what the source
    holds now. Else the same table is built in memory from the files just read, so the passages and their order
    are the same either way. A Python with no SQLite, or a SQLite with no full-text search, scans.
    """
    # With a file of tools/ reached through a link, tools/gatelog.py may be one: the index's folder is not asked for.
    given = None if read.tied else from_index(read, words)
    if given is not None and all(row[2] >= 1 and read.holds(*row) for row in given[0]):
        return given[0], given[1], given[2], "", "index"
    rows, broken, missing = read.rows()
    made = from_memory(rows, words)
    if made is not None:
        return *made, broken, missing, "memory"
    return *scanned(rows, words), broken, missing, "scan"


def cite(words: list[str]) -> None:
    """Print the passages that hold the words, best first, inside the budget, and the count."""
    read = Read()
    found, every, broken, missing, how = found_for(read, words)
    lowered = [word.lower() for word in words]
    printed = shown = cut = 0
    said: set[tuple[str, int]] = set()
    for number, (kind, path, line, heading, body) in enumerate(found, 1):
        under = f', under "{heading}"' if heading else ""
        whole = shaped(body.split("\n"))
        lines = [f"{number}. {path}:{line}: {kind}{under}"]
        lines += cut_to(whole, PASSAGE_LINES, lambda each: any(word in each.lower() for word in lowered))
        saying = set()
        for at, block in read.caveats(path) if path in read.sources else []:
            saying.add((path, at))
            # The passage is this caveat, and was printed whole: it is not printed again under itself.
            if at == line and "\n".join(block) == body and len(whole) <= PASSAGE_LINES:
                continue
            if (path, at) in said:
                lines.append(f"  caveat above, at {path}:{at}")
                continue
            lines.append(f"  caveat, {path}:{at}:")
            lines += cut_to(shaped(block), CAVEAT_LINES, lambda each: each.lstrip().startswith(CAVEATS[1]))
        if printed + len(lines) > CITE_LINES:
            break
        for each in lines:
            print(each)
        printed += len(lines)
        shown += 1
        cut += len(whole) > PASSAGE_LINES
        said |= saying
    counts = {kind: sum(1 for row in found if row[0] == kind) for kind, _ in SOURCES}
    kinds = ", ".join(f"{kind} {count}" for kind, count in counts.items() if count)
    asked = ", ".join(words)
    if len(words) == 1:
        last = f"{len(found)} passages hold {asked}"
    elif not found:
        last = f"0 passages hold any of {asked}"
    elif every:
        last = f"{len(found)} passages hold each of {asked}"
    else:
        last = f"{len(found)} passages hold one or more of {asked}, and none holds each"
    last += f": {kinds}" if kinds else ""
    last += f"; the first {shown} are shown, at most {CITE_LINES} lines" if shown < len(found) else ""
    last += f"; of those shown, {cut} cut to {PASSAGE_LINES} lines" if cut else ""
    unread = read.unread + ([missing] if missing else [])
    last += f"; not searched, since it could not be read: {', '.join(unread)}" if unread else ""
    last += f"; not searched, since it does not parse as Python: {', '.join(broken)}" if broken else ""
    last += f"; not opened, being reached through a link: {', '.join(read.links)}" if read.links else ""
    last += "; ordered by count, since SQLite's full-text search could not be used" if how == "scan" else ""
    print(last)


def shaped(block: list[str]) -> list[str]:
    """A passage's lines as they are printed: the indentation they share taken off, four spaces before each, and a
    line longer than WIDTH broken."""
    shared = min((len(each) - len(each.lstrip()) for each in block if each.strip()), default=0)
    return [part for each in block for part in fitted(("    " + each[shared:]).rstrip())]


def cut_to(lines: list[str], most: int, wanted: Callable[[str], bool]) -> list[str]:
    """The lines printed of a passage: all of them when there are no more than `most`, else `most` of them, with
    a line that counts those left out wherever some are. They are the passage's first, and when the first line
    that is `wanted` is further down than those, the last KEPT_LINES of them are that line and what follows it."""
    if len(lines) <= most:
        return lines
    at = next((index for index, each in enumerate(lines) if wanted(each)), 0)
    if at < most:
        return [*lines[:most], f"    ... {len(lines) - most} lines not shown"]
    tail = lines[at : at + KEPT_LINES]
    head = most - len(tail)
    after = len(lines) - at - len(tail)
    return [
        *lines[:head],
        f"    ... {at - head} lines not shown",
        *tail,
        *([f"    ... {after} lines not shown"] if after else []),
    ]


class Refused(Exception):
    """Why `crate` reads nothing of what was asked: said on stderr, with exit 2."""


def pinned(asked: str) -> tuple[str, str, str]:
    """The name, the version and the checksum of the one package of the lock that `asked` names, each as the lock
    spells it.

    `asked` is a crate's name, `-` and `_` taken as the same, or `NAME:VERSION`, a version's build part after `+`
    left off or not. Raises Refused for a lock that cannot be read, a crate it does not pin, a name it pins more than
    once when no version tells them apart, a package cargo unpacks no registry source for, and one the lock gives
    no checksum.
    """
    try:
        with (ROOT / LOCK).open("rb") as file:
            held = tomllib.load(file).get("package")
    except (OSError, ValueError):
        raise Refused(f"{LOCK} could not be read, so it pins no crate here") from None
    rows = [row for row in held if isinstance(row, dict)] if isinstance(held, list) else []
    # A name or a version that is not a plain word names no folder of the registry: it could name one outside it.
    rows = [row for row in rows if all(isinstance(row.get(key), str) and SPELLED.fullmatch(row[key]) for key in KEYS)]
    name, _, version = asked.partition(":")
    named = [row for row in rows if row["name"].replace("_", "-") == name.replace("_", "-")]
    if not named:
        raise Refused(f"{LOCK} pins no crate {name}")
    # Each version as a worker may type it: the build part holds a `+`, which no worker's rule lets through.
    versions = ", ".join(sorted({row["version"].partition("+")[0] for row in named}))
    if version:
        named = [row for row in named if version in (row["version"], row["version"].partition("+")[0])]
        if not named:
            raise Refused(f"{LOCK} pins no {name} at {version}: it pins {versions}")
    if len(named) > 1:
        raise Refused(f"{LOCK} pins {name} {len(named)} times, at {versions}: name one, as {name}:VERSION")
    name, version, source = named[0]["name"], named[0]["version"], named[0].get("source")
    if not isinstance(source, str):
        raise Refused(f"{name} {version} is a crate of this repository: {LOCK} names no source for it")
    if not source.startswith(REGISTRIES):
        raise Refused(f"{name} {version} is not pinned from a registry, so cargo unpacked no source of it there")
    checksum = named[0].get("checksum")
    if not isinstance(checksum, str) or not checksum:
        raise Refused(f"{LOCK} gives no checksum for {name} {version}, so no folder of cargo's is held to it")
    return name, version, checksum


def checksum_of(path: Path) -> str:
    """The SHA-256 of a file, as the lock writes a checksum: nothing for a file that could not be read."""
    held = hashlib.sha256()
    try:
        with path.open("rb") as file:
            while block := file.read(1 << 20):
                held.update(block)
    except OSError:
        return ""
    return held.hexdigest()


def kind_of(path: Path) -> str:
    """What is at a path of cargo's: `folder`, `file`, `none` when nothing is there to read, or `unread` when that
    could not be told, as under a folder that may not be gone into."""
    try:
        mode = path.stat().st_mode
    except (FileNotFoundError, NotADirectoryError):
        return "none"
    except OSError:
        return "unread"
    return "folder" if stat.S_ISDIR(mode) else "file" if stat.S_ISREG(mode) else "none"


def unpacked(name: str, version: str, checksum: str) -> tuple[Path | None, str]:
    """The folder cargo unpacked a pinned crate into, by where it really is; or None, and why nothing is read.

    Cargo's home is CARGO_HOME, else `.cargo` in the user's home, and may itself be reached through a link, as one
    kept on another drive is. Under it UNPACKED holds a folder for each registry, each with a folder `NAME-VERSION`
    for each crate unpacked, and ARCHIVES a folder of the same name for each registry, with the archive
    `NAME-VERSION.crate` each crate was unpacked from. A folder's name does not say which registry the lock means,
    so the crate is read from the first registry's folder, by name, whose archive has the lock's checksum. Below
    cargo's home neither that folder nor that archive is one reached through a link: a link there could pair one
    registry's archive with another's source.
    """
    crate, what = f"{name}-{version}", f"{name} {version}"
    try:
        home = Path(os.path.realpath(os.environ.get("CARGO_HOME") or Path.home() / ".cargo"))
        kept = sorted(each.name for each in home.joinpath(*UNPACKED).iterdir())
    except (OSError, RuntimeError):
        # No such folder, or no home to look in.
        return None, f"the source of {what} is not in cargo's registry on this machine"
    there = tied = unread = False
    for registry in kept:
        folder = home.joinpath(*UNPACKED, registry, crate)
        archive = home.joinpath(*ARCHIVES, registry, f"{crate}.crate")
        kind = kind_of(folder)
        unread = unread or kind == "unread"
        if kind != "folder":
            continue
        there = True
        if linked(str(folder)) or linked(str(archive)):
            tied = True
        elif checksum_of(archive) == checksum.lower():
            return folder, ""
    if tied:
        return None, f"{what} is reached through a link in cargo's registry, its folder or its archive, and is not read"
    if there:
        return None, f"cargo's cache holds no archive of {what} with the lock's checksum, so its source is not read"
    if unread:
        return None, f"a folder of cargo's registry could not be read, so the source of {what} was not found"
    return None, f"the source of {what} is not in cargo's registry on this machine"


def crate_files(home: Path, folder: str) -> tuple[list[str], list[str], list[str]]:
    """Each file under `folder` of the crate unpacked at `home`, as a path from the crate's root; each path there
    that is reached through a link, which is named, never gone into and never opened; and each folder there that
    could not be listed. `folder` may be a file's path."""
    start = home / folder
    if linked(str(start)):
        return [], [folder], []
    kind = kind_of(start)
    if kind != "folder":
        # A file is its own listing, a path the crate has not holds nothing, and one that could not be told is named.
        return ([folder] if kind == "file" else []), [], ([folder or "."] if kind == "unread" else [])
    found: list[str] = []
    links: list[str] = []
    unlisted: list[str] = []

    def failed(error: OSError) -> None:
        # The folder os.walk could not list, which it would otherwise pass over in silence.
        where = Path(error.filename or start)
        unlisted.append(where.relative_to(home).as_posix() if where.is_relative_to(home) else where.name)

    for top, folders, names in os.walk(start, onerror=failed):
        base = Path(top).relative_to(home)
        tied = [name for name in (*folders, *names) if linked(str(home / base / name))]
        links += [(base / name).as_posix() for name in tied]
        folders[:] = [name for name in folders if name not in tied]
        found += [(base / name).as_posix() for name in names if name not in tied]
    return sorted(found), sorted(links), sorted(unlisted)


def crate_lines(home: Path, what: str, path: str, first: int) -> str:
    """Print the lines of one file of a crate from line `first`, each as `number: text`, and return the last line:
    which lines those were, and where to read on. At most LIMIT lines and about MOST bytes of UTF-8 a call."""
    file = home / path
    if path and linked(str(file)):
        return f"0 lines: {path} of {what} is reached through a link, and is not opened"
    kind = kind_of(file) if path else "folder"
    if kind in ("folder", "none"):
        return f"0 lines: {what} has no file {path or '.'}"
    text = text_of(str(file)) if kind == "file" else None
    if text is None:
        return f"0 lines: {path} of {what} could not be read"
    lines = text.splitlines()
    if not lines:
        return f"0 lines: {path} of {what} is empty, or is not text"
    if first > len(lines):
        return f"0 lines: {path} of {what} has {len(lines)} lines"
    last, size, long = first - 1, 0, 0
    for line in lines[first - 1 : first - 1 + LIMIT]:
        shown = f"{last + 1}: {line.rstrip()[:WIDTH]}"
        # In bytes as they are printed, which is what Codex counts. One line at the least, so that a call moves on.
        width = len(shown.encode("utf-8", errors="replace"))
        if last >= first and size + width > MOST:
            break
        print(shown)
        last, size, long = last + 1, size + width + 1, long + (len(line.rstrip()) > WIDTH)
    more = f"; read on from line {last + 1}" if last < len(lines) else ""
    cut = f"; {long} of them longer than {WIDTH} characters, cut there" if long else ""
    return f"lines {first} to {last} of {len(lines)} of {what} {path}{more}{cut}"


def crate(argv: list[str]) -> int:
    """`crate NAME FORM ...`: list, search or print the source of one crate the lock pins. Returns the exit code."""
    asked, form, rest = argv[0], argv[1], argv[2:]
    least, most = FORMS.get(form, (1, 0))
    if not least <= len(rest) <= most:
        print(__doc__, file=sys.stderr)
        return 2
    # The path: FILE for `read`, else the FOLDER when one is given, which is the last word.
    given = rest[0] if form == "read" else rest[-1] if len(rest) == most else ""
    path = within(given)
    line = rest[1] if form == "read" and len(rest) == 2 else "1"
    try:
        if path is None:
            raise Refused(f"{given} is not a path inside the crate")
        # Digits few enough for Python to read as a number: it refuses a string of thousands of them.
        if not (line.isascii() and line.isdigit() and len(line) <= DIGITS and int(line) > 0):
            raise Refused(f"{line[:DIGITS]}{'...' if len(line) > DIGITS else ''} is not a line's number")
        name, version, checksum = pinned(asked)
    except Refused as why:
        print(f"look: {why}", file=sys.stderr)
        return 2
    what = f"{name} {version}"
    home, why = unpacked(name, version, checksum)
    if home is None:
        print(f"0 {'paths' if form == 'list' else 'lines'}: {why}")
        return 0
    if form == "read":
        print(crate_lines(home, what, path, int(line)))
        return 0
    paths, links, unlisted = crate_files(home, path)
    where = f" under {path}" if path else ""
    missed = f"; not opened, being reached through a link: {', '.join(links)}" if links else ""
    missed += f"; not listed, since the folder could not be read: {', '.join(unlisted)}" if unlisted else ""
    if form == "list":
        for each in paths[:LIMIT]:
            print(each)
        cut = f"; the first {LIMIT} are shown, so name a folder to see fewer" if len(paths) > LIMIT else ""
        print(f"{len(paths)} paths of {what}{where}{cut}{missed}")
        return 0
    word = rest[0]
    found: list[tuple[str, int, str]] = []
    unread: list[str] = []
    for each in paths:
        lines = lines_with(word, str(home / each))
        if lines is None:
            unread.append(each)
        found += [(each, number, text) for number, text in lines or []]
    for each, number, text in found[:LIMIT]:
        print(f"{each}:{number}: {text.strip()[:WIDTH]}")
    cut = f"; the first {LIMIT} are shown, so name a folder to see fewer" if len(found) > LIMIT else ""
    missed = (f"; not searched, since it could not be read: {', '.join(unread)}" if unread else "") + missed
    print(f"{len(found)} lines of {what} hold {word}{where}{cut}{missed}")
    return 0


def main(argv: list[str]) -> int:
    least, most = VERBS.get(argv[0] if argv else "", (1, 0))
    if not least <= len(argv) <= most:
        print(__doc__, file=sys.stderr)
        return 2
    if argv[0] == "about":
        # No FOLDER: its one argument is WORD, whatever it holds.
        about(argv[1])
        return 0
    if argv[0] == "cite":
        bare = [word for word in argv[1:] if not any(letter.isalnum() for letter in word)]
        if bare:
            print(f"look: {bare[0]} holds no letter or digit to look for", file=sys.stderr)
            return 2
        # This script only reads: Python is not to leave a compiled copy of what is imported for it.
        sys.dont_write_bytecode = True
        cite(argv[1:])
        return 0
    if argv[0] == "crate":
        return crate(argv[1:])
    given = argv[-1] if len(argv) == most else ""
    folder = within(given)
    if folder is None:
        print(f"look: {given} is not a path inside the repository", file=sys.stderr)
        return 2
    if argv[0] == "name":
        # Here and not at the top: tools/names.py reads the files this script lists. And this script only
        # reads: Python is not to leave a compiled copy of what is imported for it either.
        sys.dont_write_bytecode = True
        import names

        print(names.lookup(argv[1], folder, keep=False), end="")
        return 0
    where = f" under {folder}" if folder else ""
    paths = files(folder)
    if argv[0] == "list":
        for path in paths:
            print(path)
        print(f"{len(paths)} paths{where}")
        return 0
    word = argv[1]
    found: list[tuple[str, int, str]] = []
    unread: list[str] = []
    links: list[str] = []
    for path in paths:
        # Asked of each file as its turn comes, and not of all before the first is opened.
        if linked(path):
            links.append(path)
            continue
        lines = lines_with(word, path)
        if lines is None:
            unread.append(path)
        found += [(path, number, line) for number, line in lines or []]
    for path, number, line in found[:LIMIT]:
        print(f"{path}:{number}: {line.strip()[:WIDTH]}")
    cut = f"; the first {LIMIT} are shown, so name a folder to see fewer" if len(found) > LIMIT else ""
    missed = f"; not searched, since it could not be read: {', '.join(unread)}" if unread else ""
    missed += f"; not opened, being reached through a link: {', '.join(links)}" if links else ""
    print(f"{len(found)} lines hold {word}{where}{cut}{missed}")
    return 0


if __name__ == "__main__":
    # UTF-8 to a pipe as well, which Windows would write in its code page, and a character a console cannot print
    # escaped.
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main(sys.argv[1:]))
