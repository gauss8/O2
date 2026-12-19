"""look: a worker's lookup. It lists the repository's files, finds the lines that hold a word, finds where a
Python name is defined and what may call it, or prints what the harness's owners say about a word, and only reads.

Usage, from the repo root:
    python tools/look.py list [FOLDER]         every file under FOLDER, or every file of the repository
    python tools/look.py find WORD [FOLDER]    each line that holds WORD, as `path:line: text`
    python tools/look.py name NAME [FOLDER]    each definition of the Python name NAME with its signature, and
                                               each place a Python file uses it, those under FOLDER alone
    python tools/look.py about WORD            each passage of an owner that holds WORD, as `path:line:` and its
                                               lines, kind by kind in OWNERS's order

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

The last line is always the count: `3 paths`, `2 lines hold WORD`, or `4 passages hold WORD` and then how many
of each kind. So a search that found nothing says `0 lines hold WORD`, or `0 passages hold WORD`, and exits 0,
which is not a search that could not run. A file that could not be read is named on that line too, since a word
it holds was not found. At most LIMIT lines are printed, and the last line then says how many there were; `about`
prints whole passages alone, so it stops before the one that would pass LIMIT. A line of `find` is cut at WIDTH
characters.

Exit codes: 0 it listed, searched or looked, whatever it found; 2 usage, or a FOLDER outside the repository.
"""

from __future__ import annotations

import ast
import io
import json
import os
import posixpath
import re
import subprocess
import sys
import textwrap
import tokenize
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent / "check")]

import launch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# The most lines one search prints: a worker's context is spent on every one.
LIMIT = 200
WIDTH = 200
# How much of a file is read to tell that it is not text.
SNIFF = 8192
# Each verb, with the fewest and the most arguments it takes, itself among them.
VERBS = {"list": (1, 2), "find": (2, 3), "name": (2, 3), "about": (2, 2)}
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


def main(argv: list[str]) -> int:
    least, most = VERBS.get(argv[0] if argv else "", (1, 0))
    if not least <= len(argv) <= most:
        print(__doc__, file=sys.stderr)
        return 2
    if argv[0] == "about":
        # No FOLDER: its one argument is WORD, whatever it holds.
        about(argv[1])
        return 0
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
