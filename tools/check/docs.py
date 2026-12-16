"""Check what a script can hold of the docs: a decisions file is only added to, and a study says where it is from.

Where a doc sits and how it is named is `repo-layout`'s, and its words are `glossary-word`'s. The rest of the
rules for a doc are in the `keep-docs` skill, which the `doc-keeper` worker writes by. Two of them have a
shape a script can read:

- `decisions-append`: a file under docs/decisions/ that main holds still opens with every byte main holds of
  it. A ruling is replaced by a later entry and never by an edit, so the decisions log keeps what was ruled
  on the day. Main's bytes are read as they are stored; the working copy's are read as a commit would store
  them, a CRLF as the LF that .gitattributes makes of it. Where main's last line has no ending, giving it
  one changes nothing, and an empty file opens any file. What main holds is read at the commit where HEAD
  left origin/main, from the remote-tracking ref: verify never uses the network, and a branch gets main's
  commits only through a fetch, which moves that ref. Where the two share no commit this checkout holds, as
  in a shallow clone, or HEAD has no commit yet, the file is held to origin/main itself. A checkout with no
  origin/main has nothing to hold a file to, and gets no hit; any other failure of git, a ref that names no
  commit among them, is the checker's failure and never a pass.
- `research-provenance`: a file under docs/research/, its archive/ included, opens with a block quote that
  starts `> **Provenance.**`. A study is a snapshot that nobody corrects, so what a reader may rest on it is
  said once, at its head. Above the block only blank lines, one `# ` title as the first line, and plain
  paragraphs may stand. A paragraph's line is told by how it starts: BLOCK below lists what starts any other
  kind of line, and such a line above the block is a hit, a rule under the title included. So the check
  reads no Markdown beyond the start of a line, nothing it lets stand above the block can hide the block,
  and a block it passes is one a reader sees at the top. The block has text: a letter or a digit on the
  marker's line or in the rest of its paragraph, quoted or carried on unquoted. What the text says is never
  read.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterable

import launch
from commits import MAIN
from core import ROOT, Hit, check, files, git

DECISIONS = "docs/decisions/"
RESEARCH = "docs/research/"
MARKER = "> **Provenance.**"
TITLE = re.compile(r"# \S")
# How a line starts that is no paragraph's: an indent, a heading, a quote, HTML, a table row, a list item, a
# fence, a rule or the underline of a heading, and a link's definition.
BLOCK = re.compile(
    r"\s|#|>|<|\||[-+*](?:\s|$)|\d+[.)](?:\s|$)|`{3,}[^`]*$|~{3}|(?:=+|-+|_{3,}|\*{3,})\s*$|\[[^\]]*\]:"
)
WORD = re.compile(r"[^\W_]")


def commit(name: str) -> str | None:
    """The commit `name` is at, or None when nothing here has that name; raise if it names no commit."""
    try:
        git("rev-parse", "--verify", "--quiet", name)
    except subprocess.CalledProcessError as error:
        if error.returncode != 1:
            raise
        return None
    return git("rev-parse", "--verify", f"{name}^{{commit}}").strip()


def left_main() -> str | None:
    """The commit to read main's files at: where HEAD left origin/main, or None when there is no origin/main."""
    main = commit(MAIN)
    if main is None or commit("HEAD") is None:
        return main
    try:
        return git("merge-base", "HEAD", MAIN).strip() or main
    except subprocess.CalledProcessError as error:
        if error.returncode != 1:
            raise
        return main  # the two share no commit this checkout holds


def held_by(base: str, path: str) -> bytes:
    """The bytes of `path` at the commit `base`."""
    done = launch.run(["git", "show", f"{base}:{path}"], cwd=ROOT, capture_output=True, check=True)
    return done.stdout


def first_change(held: bytes, now: bytes) -> int | None:
    """The 1-based line at which `now` stops opening with `held`, or None when it holds all of it."""
    now = now.replace(b"\r\n", b"\n")
    # Where main's last line has no ending, a line break straight after it changes nothing main holds.
    ended = not held or held.endswith(b"\n") or now[len(held) : len(held) + 1] in (b"", b"\n")
    if now.startswith(held) and ended:
        return None
    was, is_now = held.split(b"\n"), now.split(b"\n")
    last = max(1, len(was) - held.endswith(b"\n"))
    for number, line in enumerate(was, 1):
        if number > len(is_now) or is_now[number - 1] != line:
            return min(number, last)
    return last


@check(
    "decisions-append",
    rule=(
        "A file under docs/decisions/ that main holds is only added to, at its end: no line main holds is "
        "changed, moved or removed. A ruling is replaced by a later entry, never by rewriting the earlier one."
    ),
)
def appended() -> Iterable[Hit]:
    """Yield a hit for each decisions file whose lines on main no longer open it, at the first such line."""
    base = left_main()
    if base is None:
        return
    present = set(files())
    for path in git("ls-tree", "-r", "--name-only", base, "--", DECISIONS).splitlines():
        if path not in present:
            yield Hit("decisions-append", path, 0, "main holds this file and it is gone: the decisions log is kept")
            continue
        number = first_change(held_by(base, path), (ROOT / path).read_bytes())
        if number is not None:
            message = "is not as main holds it, or is gone: add a new entry at the end instead"
            yield Hit("decisions-append", path, number, message)


def has_provenance(text: str) -> bool:
    """Whether `text` opens with a provenance block that has text, under nothing but a title and paragraphs."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.startswith(MARKER):
            said = line[len(MARKER) :]
            for more in lines[index + 1 :]:
                quoted = more.startswith(">")
                rest = more.lstrip("> \t") if quoted else more
                if not rest.strip() or (not quoted and BLOCK.match(more)):
                    break  # the block's first paragraph ends: at a blank line, quoted or not, or at another block
                said += f" {rest}"
            return bool(WORD.search(said))
        title = TITLE.match(line) and not any(earlier.strip() for earlier in lines[:index])
        if line.strip() and not title and BLOCK.match(line):
            return False
    return False


@check(
    "research-provenance",
    rule=(
        "A file under docs/research/ opens with a block quote that starts `> **Provenance.**` and says who or "
        "what produced the study, when, from which sources, and how far its claims were checked. Only its title "
        "and plain paragraphs stand above that block."
    ),
)
def sourced() -> Iterable[Hit]:
    """Yield a hit for each research file that does not open with its provenance block."""
    for path in files():
        if path.startswith(RESEARCH) and path.endswith(".md"):
            if not has_provenance((ROOT / path).read_text(encoding="utf-8")):
                message = f"no `{MARKER}` block with text at its head, under the title and plain paragraphs alone"
                yield Hit("research-provenance", path, 1, message)
