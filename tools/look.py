"""look: a worker's lookup. It lists the repository's files, finds the lines that hold a word, or finds where
a Python name is defined and what may call it, and only reads.

Usage, from the repo root:
    python tools/look.py list [FOLDER]         every file under FOLDER, or every file of the repository
    python tools/look.py find WORD [FOLDER]    each line that holds WORD, as `path:line: text`
    python tools/look.py name NAME [FOLDER]    each definition of the Python name NAME with its signature, and
                                               each place a Python file uses it, those under FOLDER alone

For a worker whose CLI has no tool of its own that lists a folder or searches. Antigravity's worker is the
one today: its plan mode declines every shell command, and tools/dispatch.py allows it this one, by the
exact shape LOOKUP there gives, which names this file by its whole path. Any CLI's worker may run it, from
any folder: what it lists and searches is the repository this file is in.

A file is one git tracks here or would track: the working tree as it stands, with what .gitignore names
left out, so nothing under local/ is listed or searched. FOLDER is a path from the repo root, a file's
path among them. One that leaves the repository is refused: a path that starts at a drive or at `/`, or
that holds `..`. WORD is matched as it is typed, by case, as plain text anywhere in a line: it is no
pattern. A file that is not text is not searched. Neither is a file reached through a link, its own or a
folder's above it: it is listed, never opened, and named on the last line of a search. What a link points
at may lie outside the repository, or under a folder .gitignore names.

`name` prints what tools/names.py does for NAME, and that file's docstring has the rows: a use is traced to
its definition or marked `by name alone`, and the lines under the rows say what no row can show. NAME is a
name, or `OWNER.NAME` for the one a module or a class OWNER defines. Here it keeps nothing: it reads the
record tools/names.py kept, when there is one, and writes none.

The last line is always the count: `3 paths`, or `2 lines hold WORD`. So a search that found nothing says
`0 lines hold WORD` and exits 0, which is not a search that could not run. A file that could not be read
is named on that line too, since a word it holds was not found. At most LIMIT lines are printed, and the last
line then says how many there were. A line is cut at WIDTH characters.

Exit codes: 0 it listed, searched or looked, whatever it found; 2 usage, or a FOLDER outside the repository.
"""

from __future__ import annotations

import os
import posixpath
import sys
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
VERBS = {"list": (1, 2), "find": (2, 3), "name": (2, 3)}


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


def lines_with(word: str, path: str) -> list[tuple[int, str]] | None:
    """Each line of one file that holds `word`, with its number: no line for a file that is not text.

    None when the file could not be read.
    """
    try:
        with (ROOT / path).open("rb") as file:
            held = file.read(SNIFF)
            if b"\0" in held:
                return []
            held += file.read()
    except OSError:
        return None
    text = held.decode("utf-8", errors="replace")
    return [(number, line) for number, line in enumerate(text.splitlines(), 1) if word in line]


def within(given: str) -> str | None:
    """A FOLDER as it was typed, as a path from the repo root: nothing for the root, None for one that leaves it."""
    plain = given.replace("\\", "/")
    if plain.startswith("/") or ":" in plain or ".." in plain.split("/"):
        return None
    folder = posixpath.normpath(plain) if plain else ""
    return "" if folder == "." else folder


def main(argv: list[str]) -> int:
    least, most = VERBS.get(argv[0] if argv else "", (1, 0))
    if not least <= len(argv) <= most:
        print(__doc__, file=sys.stderr)
        return 2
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
    sys.stdout.reconfigure(errors="backslashreplace")  # a line can hold a character the console cannot print
    sys.exit(main(sys.argv[1:]))
