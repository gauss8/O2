"""verify: the one check. If it passes, the tree is fit to push; nothing else decides that.

Usage, from the repo root:
    python tools/verify.py                  run the steps in order; stop at the first that fails
    python tools/verify.py --focused        before review: pins, Python lint, the touched tools' tests, harness rules
    python tools/verify.py --if-changed     the same, unless the tree is the one verify last passed here
    python tools/verify.py --evidence [FILE]  print the evidence record; with FILE, give the lead's lines first

The focused pass runs pins, tools, touched and harness, and leaves its own o2-focused-tree record and output. It
can admit a tree to review and reporting. Only a full pass can satisfy --if-changed, supply a Rust baseline or
authorize a merge. The pre-push hook runs the full check unless that exact tree already has a full pass.

For an agent the full check is the pre-push hook's (#309). A full run, with --if-changed or without, that an agent's
CLI starts outside the hook is refused before anything runs or is written, and names --focused; the hook sets
O2_SOURCE=pre-push, so a push the agent starts still runs it. An agent is any tool gatelog.who() names, a worker
tools/dispatch.py starts among them, and the dev's own terminal carries no such mark. The marks only keep an agent
from a full run by mistake: they authenticate no one. A refusal is a hit of the rule `full-at-push` in the gate
log, and an agent's failed full run, which is a push's, names the focused checks and the way back to the push.

The touched step (#299) runs in a focused pass alone, after tools and before harness, so a lead runs no test file by
hand before review. It is not the tooltest step, and the gate log never reads it as one. It runs the test files in
tools/tests of the tools the change touches, the change being every path that differs between where the branch left
origin/main and the tree. A test file counts when it is a changed path itself; when it imports a changed module,
directly or through the tools' own imports, read from every `.py` file directly under tools/, tools/check/ and
tools/tests/ as lines of text, so an import inside a function or inside a string counts too, and each part of a
dotted name and each name a `from` line imports, over lines in parentheses, counts as a module it may name. A file
under tools/ that no import names (not `.py`, or `__main__.py`) is reached by each of those files whose text holds
its name or its path in quotes. Reach is followed both ways until it stops, so a test that loads `__main__.py` by
its path is run for a change to a module `__main__.py` imports. With no origin/main, every test file runs. The files
run in one tools/tooltest.py run, a `-p` each, side by side as the tooltest step's do, and a failing test is named
by its id, which holds its file. A touched pass is never noted in the shared record below, which holds whole tooltest
passes alone. With none selected, the step is skipped and says so. It
misses a file a test reads from outside tools/, such as a skill's template, and a tool a test reaches by a path no
import or quoted name gives: the full run, last, catches those.

The steps, each a gate with three exceptions, all below:
    pins      every tool is installed and at its pinned version (tools/pins.py)
    tools     the harness's own Python is lint-clean (ruff)
    tooltest  the harness's own tests pass (tools/tests, through tools/tooltest.py), and it found a test
    fmt       cargo fmt --check
    clippy    cargo clippy, every target, warnings as errors
    docs      cargo doc for the workspace, private items in and dependencies out: rustdoc's lints run here alone
    test      cargo nextest, then the doc tests nextest does not run
    deps      cargo deny check
    shear     cargo shear: a crate a manifest lists that no code uses, a workspace row no member takes included
    harness   every harness rule over the whole tree (tools/check)
    record    note the tree that passed, so another tool can tell whether the tree has changed since

The first exception: the six Rust steps, fmt, clippy, docs, test, deps and shear, are skipped when no Rust-owned
path differs between the tree and either of two trees whose Rust-owned files have passed: where the branch
left origin/main (the remote-tracking ref; verify never uses the network), and the tree verify last passed in
this worktree. A path is Rust-owned when a change to it can change what those steps check or how they run:
a `.rs` file, a `Cargo.toml` or `Cargo.lock` anywhere, anything under `.cargo/`, `.config/` or `crates/`,
`rust-toolchain.toml`, `clippy.toml`, `.clippy.toml`, `deny.toml`, `rustfmt.toml`, `.rustfmt.toml`, and this
script, tools/pins.py and tools/pins.toml, which hold the steps' commands and tools. A rename counts by both
its paths, and a submodule's commit by its path. With neither tree to measure from, as with no origin/main and
no record, every step runs. The deps step's verdict also rests on cargo deny's advisory database, which moves
on its own: a new advisory against a pinned crate is first seen on a change that runs the Rust steps (Tyler,
2026-12-14).

The second exception: with --if-changed, a tree that is the one the record holds is not checked again. Only
the harness step runs, since its secret and commit checks read the commits a push sends and not the tree
alone, and then the record step, which notes the commit now checked out. The pre-push hook runs verify so:
the push agent merges only a commit the record names (tools/land.py).

The third exception: on a full run, the tooltest step is skipped when nothing but the top-level docs/ folder differs
between the tree and a tree whose whole tooltest step passed, in any worktree of the repository (#298): where the
branch left origin/main, as for the Rust steps, or a tree in the shared record. The output names the tree and why.
docs/design/glossary.md is the exception within docs/: tools/land.py reads it as it runs, so a change to it runs
the step. No other file under docs/ is read by a tool's test, which the skip rests on, and nothing checks that it
stays so. The shared record is `o2-tooltest-passed` in the git directory every worktree shares, a line
`tree name branch time` a pass, the newest last, appended and never rewritten; its last TOOLTEST_READ bytes are read,
some 300 passes, and it grows by some 170 bytes a pass;
`name` is outside_docs()'s hash of all of the tree but docs/, so a tree is matched with no git call for each line
and with no need for its objects. A line is added once the whole step passes, when the tree is still the one the
step ran on, whatever the steps after it do; a focused run adds none. To run the tests on a tree that passed, remove
the record.

Every run, passed or failed, also leaves a record in the gate log (tools/gatelog.py): the tree, the branch,
the tool that ran it, each step's result and seconds, the steps it skipped, and the step it stopped at. That
record is for the tally. It decides nothing, and a run whose record cannot be written passes or fails all the
same.

The tools' tests are found, not listed: tools/tooltest.py, from the repo root, finds every TestCase in a file in
tools/tests named `test*.py` as `python -m unittest discover -s tools/tests` does, runs them side by side, and ends
as unittest does, `Ran N tests`. A run that finds none fails, as unittest
has had it since Python 3.12 (exit 5), and verify adds a line that says no test was found and where unittest
looks; the step refuses an older Python, whose unittest passes such a run. A test
that is skipped is found: a run whose every test is skipped passes, with its skips counted on its last line. The
tests run without the variables git names a repository's parts by, GIT_DIR among them (dispatch.git_locals()), which
git sets for the pre-push hook: left in, a test's throwaway repository would be the pushed worktree (#255).

A case tried once in a scratch clone becomes a kept test: a method in the tool's `test_<tool>.py`, or in a new file
named `test*.py`, where nothing else is edited. The test calls the tool's own functions or its `main()`, never a
copy of its logic. `gh`, a model run (`dispatch.run`), the clock and the network are replaced by `unittest.mock`
stand-ins, and the files and git repositories it needs are made in `tempfile.TemporaryDirectory`, never in the
checkout. Before it is kept the case is tripped: the tool is broken in a scratch copy as the reproduction broke it,
the test is seen to fail and to name itself in verify's output, and the break is undone and the test is seen to
pass. One file runs alone with `python tools/tooltest.py -p test_<tool>.py`. tools/tooltest.py says which files
run each test in a process of their own, and why.

cargo shear honours its own ignore list, `ignored = [...]` under `[package.metadata.cargo-shear]` or
`[workspace.metadata.cargo-shear]`: a crate listed there passes the shear step, and the step's failure output
advises that list. No gate refuses the list yet.

What it prints (#167). Every line a step prints, its commands' own output included, goes to the full output
file, `local/out/verify.txt` in this checkout, written anew by each run and growing as the steps print, so a long
step can be watched there. None of it reaches the terminal as it comes. At the end the terminal gets, on a pass,
one line of counts: the steps that passed and those skipped, the tools' tests run, the seconds. On a failure it
gets what failed, in full: the failing step's heading, its commands' whole output and its `FAILED:` line. Either
way, then, the state line: the branch, the tree verify read, each path staged and each not (an untracked one
among them), and the next step; and last the full output file's path. The state line is what a lead would
otherwise ask git for after the step, and each such call costs it a model turn. tools/review.py ends the same
way, through held(), live(), state_line() and ending() here. A command's output is read as UTF-8, a byte that
is not being replaced; each command is run with PYTHONIOENCODING set to UTF-8, so a Python one writes it so, and
so does each child it starts unless it sets its own. Two runs at once in one checkout race on the record as on
the file; on Windows, where an open file cannot be removed, the second keeps its own, `verify-PID.txt`.

The pre-push hook runs this script, so a push carries only a tree that passed. Exit code: 0 passed, otherwise
the failing step's code.

The record is one line, `tree head time`, in this worktree's git directory (never committed). `tree` is the
hash git gives the working tree as it stands: every tracked file plus every file git would track. It is
taken before the steps and again after them; if the two differ, something edited the tree while verify ran,
the run checked neither tree whole, and it fails. tools/doctor.py reads the record.

A reviewer reads the results of a pass (#102). Full and focused passes keep their output at the record step
in `local/out/verify-passed.txt` and `local/out/focused-passed.txt` respectively. The first line names the
tree by its whole hash. A cached --if-changed pass leaves those files alone. A run
that fails leaves the copy as it was, and a copy that cannot be written costs the pass nothing: passed_output()
gives the text only for the tree its first line names, so a copy of another tree is never taken for this one.
tools/review.py hands it to each bug-reviewer of that tree.

The evidence record (#130) is what the docs hand-over, the build report and the pull request each read of one
change, so that none of them works the change out again. Each fact the three repeat has one of three sources. The
change and its review are read from git, from verify's record and from the review's record, so no agent states
them from memory. The lead's judgement is written by the lead, once. Tyler's word is his message or the choice he
picked, kept as he gave it. It runs no step and writes nothing to the full output
file or the gate log. It is `o2-evidence.json`, beside the record: the issue, from the branch's name; the base,
where the branch left origin/main; and the lead's line for each path the change holds, with the blob of that path
as it stood when the line was given. The change is the diff from the base to the working tree as `tree` hashes
it, so a file git would track counts, and a rename is its two paths. FILE holds a line a path, `PATH: what it now
does`, with `- ` before it and backticks around PATH if the lead likes. A line that does not parse, a path given
twice, or a path the change does not hold refuses the whole FILE, and nothing is stored. Otherwise its lines
replace the record's for those paths; a line for a path the change no longer holds is dropped, and when the
record is another issue's, or was given from another base, its lines are all dropped first.
    The block it prints names the issue, the branch, the base and the tree; then a line for each path, `- ` and
the lead's line where it can be used, and `!!` where it cannot: no line given, changed since its line was given,
or the change does not hold it. A FILE line in the `!!` shape is refused, so a status cannot come back as the lead's
words.
    The lines reach two public pages, the build report and the pull request, and the doc-keeper writes tracked docs
from them, so they are held to what a public page's text is (#133, tools/check/leaks.py's public_fault()): no
secret's shape, no path into a user's folder, no character a page does not show, no HTML comment, no link's
definition and no `@name`, a code span's inside too. A FILE line that holds one is refused with the rest, by its
number and the kind of thing it holds, never its text. A line already in the record that holds one, as a record
edited by hand can, is `!!`, and so is a path whose name holds one, printed without its name (printed()). Any other
path is printed in a code span whose backticks outnumber any run in the name (spanned()). Then which checks passed
on this tree, and tools/review.py's line for the stamp. It exits 0 only when every path has a usable line
and this tree passed focused or full checks. After docs, refresh the lines and the focused pass.
    tools/land.py gives the `pr-writer` the lead's lines only when the record matches the pushed commit: the
branch's issue, the base the push leaves main at, the same paths, and each path's blob in the commit. Otherwise
the prompt is as it was without the record: a record missing, unreadable, stale or at odds with the push falls
back to the commits and the diff, and land's report says why.

Not here yet, and added with the code they check: the shader build, the host-and-shader layout step, the GPU
tests under the validation layer, and each kernel against its CPU reference.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent / "check")]

import dispatch  # noqa: E402
import gatelog  # noqa: E402
import launch  # noqa: E402
import pins  # noqa: E402

CHECKS = Path(__file__).resolve().parent / "check"

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable
RECORD = "o2-verified-tree"
EVIDENCE = "o2-evidence.json"
SHOW = "--evidence"
# A line of the lead's FILE: the path, in backticks or bare, then a colon and what the path now does. A path that
# holds a backtick is given bare.
GIVEN = re.compile(r"(?:[-*]\s+)?(?:`([^`]+)`|(\S.*?)):\s+(\S.*)")
# What the block marks a path with whose line cannot be used, before the path in backticks; a FILE line that
# opens so is refused, so a status cannot come back as the lead's words.
UNUSABLE = "!!"
# How a fault opens when it is the path's name that no public page may hold.
NAMED = "its name"
TOOLTEST = "tooltest"
# The focused pass's step that runs the touched tools' test files alone; not a row of STEPS, which are a full run's.
TOUCHED = "touched"
TESTS = "tools/tests"
# The folders whose Python files make the tools' import graph, a module named by its file's stem.
GRAPH = ("tools", "tools/check", TESTS)
# An absolute import on a line of its own, at any indent, inside a string too: `import a, b` or `from a import`.
IMPORTS = re.compile(
    r"^[ \t]*(?:import[ \t]+(\w[\w., \t]*)|from[ \t]+(\w[\w.]*)[ \t]+import[ \t]*(\([^)]*\)|[\w., \t]*))", re.MULTILINE
)
NO_TESTS_RAN = 5  # unittest's exit code when it found no test, from Python 3.12
FINDS_NONE = (3, 12)  # the first Python whose unittest fails a run that found no test

STEPS: list[tuple[str, list[list[str]]]] = [
    ("tools", [[PYTHON, "-m", "ruff", "check", "tools"]]),
    (TOOLTEST, [[PYTHON, "tools/tooltest.py", "-s", "tools/tests"]]),
    ("fmt", [["cargo", "fmt", "--all", "--check"]]),
    ("clippy", [["cargo", "clippy", "--workspace", "--all-targets", "--locked", "--", "-D", "warnings"]]),
    ("docs", [["cargo", "doc", "--workspace", "--no-deps", "--document-private-items", "--locked"]]),
    (
        "test",
        [
            ["cargo", "nextest", "run", "--workspace", "--locked"],
            ["cargo", "test", "--doc", "--workspace", "--locked"],
        ],
    ),
    ("deps", [["cargo", "deny", "check"]]),
    # The rule `unused-deps`: a crate a manifest lists, as a dependency of any kind or a workspace row, is one its
    # code uses, since a model that changes its approach leaves the crate it added behind. Warnings fail it.
    ("shear", [["cargo", "shear", "--deny-warnings", "--locked"]]),
    (HARNESS := "harness", [[PYTHON, "tools/check"]]),
]
# The remote-tracking ref in full: a local branch named origin/main would take the short name.
MAIN = "refs/remotes/origin/main"
AGAIN = "--if-changed"
FOCUSED = "--focused"
# What the pre-push hook sets O2_SOURCE to, and the rule an agent's full run outside it is refused by.
PRE_PUSH = "pre-push"
AT_PUSH = "full-at-push"
REFUSED = 2
FOCUS_RECORD = "o2-focused-tree"
FOCUS_OUTPUT = "focused-passed.txt"
# A full object id, SHA-1 or SHA-256.
OBJECT_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
SHA256 = re.compile(r"[0-9a-f]{64}")
RUST = ("fmt", "clippy", "docs", "test", "deps", "shear")
# The Rust-owned paths, as the docstring lists them: by name at any depth, by whole path, and by folder.
RUST_NAMES = ("Cargo.toml", "Cargo.lock")
RUST_FILES = (
    "rust-toolchain.toml",
    "clippy.toml",
    ".clippy.toml",
    "deny.toml",
    "rustfmt.toml",
    ".rustfmt.toml",
    "tools/verify.py",
    "tools/pins.py",
    "tools/pins.toml",
)
RUST_FOLDERS = (".cargo/", ".config/", "crates/")
# Where verify's and review's full output files are kept, from the checkout's root.
OUT = "local/out"
# The copy of a pass's full output, under OUT; its first line names the tree that passed.
PASSED = "verify-passed.txt"
# How many paths each list of the state line names before it counts the rest.
LISTED = 10
# The line the tooltest step's unittest ends its count on.
RAN = re.compile(r"^Ran (\d+) tests? in [\d.]+s\n\n(?:OK|FAILED)", re.MULTILINE)
# The trees whose whole tooltest step passed, in the git directory every worktree of the repository shares; the
# folder a change to which alone leaves the tools' tests as they were; how much of the record's end is read.
TOOLTEST_RECORD = "o2-tooltest-passed"
DOCS = b"docs"
TOOLTEST_READ = 64 * 1024


class Held(io.TextIOBase):
    """What stands for sys.stdout while verify or review runs: what is printed goes to the full output file, and
    all of it but what is printed inside live() is kept, for ending() to print on a failure."""

    def __init__(self, path: Path, console: io.TextIOBase, stream: bool) -> None:
        super().__init__()
        self.console = console
        self.kept, self.whole = io.StringIO(), io.StringIO()
        self.live = False
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            # A run that does not stream has no file while it runs: one left by the run before is removed.
            path.unlink(missing_ok=True)
            self.file = path.open("w", encoding="utf-8", newline="\n", buffering=1) if stream else None
        except OSError:
            # Another run here holds it open, as Windows refuses its removal: this one keeps a file of its own.
            path = path.with_name(f"{path.stem}-{os.getpid()}{path.suffix}")
            self.file = path.open("w", encoding="utf-8", newline="\n", buffering=1) if stream else None
        self.path = path

    def writable(self) -> bool:
        return True

    def write(self, text: str) -> int:
        (self.console if self.live else self.kept).write(text)
        # The whole is kept in memory as well as in the file: another run may replace the file by its path.
        self.whole.write(text)
        if self.file:
            self.file.write(text)
        return len(text)

    def flush(self) -> None:
        if self.file:
            self.file.flush()
        if self.live:
            self.console.flush()

    def mark(self) -> int:
        """Where what is kept ends now, for since()."""
        return self.kept.tell()

    def since(self, mark: int = 0) -> str:
        """What was kept from `mark` on."""
        return self.kept.getvalue()[mark:]

    def finish(self) -> None:
        """Close the file, or write it now for a run that did not stream it."""
        if self.file:
            self.file.close()
            self.file = None
        else:
            self.path.write_text(self.whole.getvalue(), encoding="utf-8", newline="\n")
        self.close()


@contextlib.contextmanager
def held(root: Path, name: str, stream: bool = True) -> Iterator[Held]:
    """Stand a Held writer for `name`'s full output file under `root` in for sys.stdout and sys.stderr while the
    block runs.

    With `stream`, the file grows as the run prints. Without it, the file is written once the block ends, and no
    file holds what the run printed until then: tools/review.py runs so, as a reviewer may open a file under the
    checkout while another still reads (tools/dispatch.py, `_unread()`)."""
    console, errors = sys.stdout, sys.stderr
    writer = Held(root / OUT / f"{name}.txt", console, stream)
    sys.stdout = sys.stderr = writer
    try:
        yield writer
    finally:
        sys.stdout, sys.stderr = console, errors
        writer.finish()


@contextlib.contextmanager
def live() -> Iterator[None]:
    """What is printed inside reaches the terminal as it comes, besides the file. Outside held() it changes
    nothing."""
    writer = sys.stdout
    if not isinstance(writer, Held):
        yield
        return
    writer.live = True
    try:
        yield
    finally:
        writer.live = False
        writer.console.flush()


def state_line(root: Path, tree: str, next_step: str) -> str:
    """The state line: the branch, `tree`, each path staged and each not, untracked ones among them, and the
    next step. Renames are not paired, so a renamed path is its two paths: the one removed and the one added."""
    try:
        branch = _out(root, "symbolic-ref", "-q", "--short", "HEAD").strip() or "(detached)"
    except subprocess.CalledProcessError:
        branch = "(detached)"
    except OSError as error:
        branch = f"not read ({error})"
    try:
        listed = _out(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames")
    except (OSError, subprocess.CalledProcessError) as error:
        paths = f"git status failed ({error})"
    else:
        staged, unstaged = [], []
        for entry in filter(None, listed.split("\0")):
            # A path with a control character is quoted, its escapes inside the quotes, so the line stays one
            # line and no other path reads the same.
            path = entry[3:] if entry[3:].isprintable() else json.dumps(entry[3:], ensure_ascii=False)
            if entry[0] not in " ?":
                staged.append(path)
            if entry[1] != " ":
                unstaged.append(path)
        paths = f"staged: {_named(staged)}; not staged: {_named(unstaged)}"
    return f"state: branch {branch}; tree {tree[:12] if tree else 'not read'}; {paths}; next: {next_step}"


def _named(paths: list[str]) -> str:
    more = len(paths) - LISTED
    return (", ".join(paths[:LISTED]) or "none") + (f" and {more} more" if more > 0 else "")


def _out(root: Path, *args: str) -> str:
    done = launch.run(["git", *args], cwd=root, capture_output=True, check=True)
    return done.stdout.decode("utf-8", errors="replace")


def ending(writer: Held, root: Path, said: str, state: str) -> None:
    """Print a run's end to the terminal: `said`, its counts on a pass and what failed otherwise; then the state
    line and the full output file's path."""
    where = writer.path.relative_to(root).as_posix() if writer.path.is_relative_to(root) else str(writer.path)
    writer.console.write(f"{said.rstrip(chr(10))}\n{state}\nfull output: {where}\n")
    writer.console.flush()


def _git(*args: str, env: dict[str, str] | None = None) -> str:
    """Run git in the repo and return what it printed; raise if git fails."""
    done = launch.run(["git", *args], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def working_tree() -> str:
    """The hash git gives the working tree as it stands: tracked files plus those git would track.

    The files are added to a scratch copy of the index, so the real index and the tree are left alone. The copy
    keeps the modification time of the index its bytes were read from, both taken through one open file, so an
    index git swaps in meanwhile cannot lend its time: git hashes a file again only when it is no older than the
    index, so a copy with a newer time would trust a stale entry for a file rewritten at the same size in that
    second (#171).
    """
    index = git_path("index")
    with tempfile.TemporaryDirectory() as folder:
        scratch = Path(folder) / "index"
        if index.is_file():
            with index.open("rb") as source, scratch.open("wb") as copy:
                shutil.copyfileobj(source, copy)
                held = os.fstat(source.fileno())
            os.utime(scratch, ns=(held.st_atime_ns, held.st_mtime_ns))
        env = {**os.environ, "GIT_INDEX_FILE": str(scratch)}
        _git("add", "--all", env=env)
        return _git("write-tree", env=env)


def git_path(name: str, root: Path | None = None) -> Path:
    """Where git keeps `name` for the worktree at `root`, this one unless given. git is asked once a process
    for each worktree, name and set of GIT_ variables, which can move it: the answer never changes otherwise."""
    held = tuple(sorted((key, value) for key, value in os.environ.items() if key.startswith("GIT_")))
    return _git_path(ROOT if root is None else root, name, held)


@functools.cache
def _git_path(root: Path, name: str, _variables: tuple) -> Path:
    asked = ["git", "rev-parse", "--git-path", name]
    done = launch.run(asked, cwd=root, capture_output=True, text=True, check=True)
    return (root / done.stdout.strip()).resolve()


def record_path() -> Path:
    """Where the record is kept: this worktree's git directory."""
    return git_path(RECORD)


def recorded() -> tuple[str, str, str] | None:
    """The tree verify last passed here, the commit it was on and the time, or None if it never passed."""
    return _read_record(record_path())


def _read_record(path: Path) -> tuple[str, str, str] | None:
    if not path.is_file():
        return None
    parts = path.read_text(encoding="utf-8").split()
    return (parts[0], parts[1], parts[2]) if len(parts) == 3 else None


def review_trees() -> Iterator[str]:
    """Trees eligible for review. A focused pass is never a full verification record."""
    for name in (FOCUS_RECORD, RECORD):
        with contextlib.suppress(OSError, ValueError, subprocess.CalledProcessError):
            held = _read_record(git_path(name))
            if held and OBJECT_ID.fullmatch(held[0]):
                yield held[0]


# --- the evidence record: the docstring has what it holds and who reads it


def read_evidence() -> dict | None:
    """The evidence record, or None when there is none. Raises ValueError when the file is not one."""
    path = git_path(EVIDENCE)
    if not path.is_file():
        return None
    held = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_once)
    lines = held.get("lines") if isinstance(held, dict) else None
    if not (
        isinstance(lines, dict)
        and isinstance(held.get("issue"), int)
        and isinstance(held.get("base"), str)
        and all(
            isinstance(line, dict) and isinstance(line.get("blob"), str) and _one_line(line.get("does"))
            for line in lines.values()
        )
    ):
        raise ValueError(f"{EVIDENCE} is not an evidence record")
    return held


def _one_line(does: object) -> bool:
    """Whether a path's line is words on one line, as a FILE gives them."""
    return isinstance(does, str) and does == does.strip() and bool(does) and len(does.splitlines()) == 1


def _once(pairs: list[tuple[str, object]]) -> dict:
    """A JSON object whose every key is given once: a path with two lines is no record."""
    held = dict(pairs)
    if len(held) != len(pairs):
        raise ValueError(f"{EVIDENCE} gives a key twice")
    return held


def write_evidence(record: dict) -> None:
    """Put the record in place whole, so that a reader never finds half of one. A path that is not UTF-8 is kept
    escaped, as JSON writes a lone surrogate."""
    path = git_path(EVIDENCE)
    scratch = path.with_name(f"{path.name}.new")
    scratch.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    scratch.replace(path)


def changed_blobs(base: str, tree: str) -> dict[str, str]:
    """Each path that differs between `base` and `tree`, a commit or a tree, with its mode and blob in `tree`:
    empty for a path `tree` does not hold. A rename is its two paths. A path's bytes that are not UTF-8 are kept
    apart, as surrogates, so no two paths read as one."""
    asked = ["diff", "--raw", "--no-renames", "--no-abbrev", "--ignore-submodules=none", "-z", base, tree]
    done = launch.run(["git", *asked], cwd=ROOT, capture_output=True, check=True)
    fields = done.stdout.decode("utf-8", errors="surrogateescape").split("\0")
    blobs: dict[str, str] = {}
    # Each entry is `:old-mode new-mode old-blob new-blob status`, then the path. The mode is kept with the blob:
    # a file whose executable bit moved is not the file its line was given for.
    for meta, path in zip(fields[0::2], fields[1::2], strict=False):
        if not meta.startswith(":"):
            break
        parts = meta.split()
        mode, new = parts[1], parts[3]
        blobs[path] = "" if not new.strip("0") else f"{mode} {new}"
    return blobs


def unusable(lines: dict, blobs: dict[str, str]) -> dict[str, str]:
    """Each path whose line cannot be used, and why: it has none, it changed since its line was given, the change
    does not hold it, or its line or its name holds what no public page may."""
    unfit = _leaks().public_fault
    why = {path: f"its line {fault}" for path in lines if (fault := unfit(lines[path]["does"]))}
    why |= {path: "no line given for it" for path in blobs if path not in lines}
    why |= {path: "the change does not hold it" for path in lines if path not in blobs}
    moved = (path for path in lines.keys() & blobs.keys() if lines[path]["blob"] != blobs[path])
    why |= {path: "changed since its line was given" for path in moved}
    # Last, so that it stands over the rest: a name no page may hold is never printed (printed()).
    why |= {path: f"{NAMED} {fault}" for path in {*lines, *blobs} if (fault := unfit(spanned(path), names=True))}
    return dict(sorted(why.items()))


def printed(path: str, why: str) -> str:
    """The path as the block and a fault print it: in its span, or, when its name is what no page may hold, not at
    all, so the name is not carried on in a line about it."""
    if why.startswith(NAMED):
        return "a path whose name is not printed (`git status` or `git diff --name-only origin/main` lists it)"
    return spanned(path)


def spanned(path: str) -> str:
    """The path in a code span that no backtick in it can close: its backticks are one more than the longest run
    in the path, with a space inside each end when there is more than one."""
    fence = "`" * (1 + max(map(len, re.findall(r"`+", path)), default=0))
    pad = " " if len(fence) > 1 else ""
    return f"{fence}{pad}{path}{pad}{fence}"


def _leaks():  # noqa: ANN202 - a module
    """tools/check/leaks.py, which holds what a public page's text is held to. Its folder is put on the path here
    and not at the top, so nothing verify runs before it finds the check's modules first."""
    if str(CHECKS) not in sys.path:
        sys.path.append(str(CHECKS))
    import leaks

    return leaks


def evidence_for(number: int, commit: str) -> tuple[list[tuple[str, str]], str]:
    """The lead's line for each path `commit` changes, from the record, when it matches the commit; otherwise no
    lines and why not. What tools/land.py gives the `pr-writer`. Never raises for a record or a commit it cannot
    read: that is one more reason to fall back to the source."""
    try:
        record = read_evidence()
    except (OSError, ValueError) as error:
        return [], f"it could not be read ({error})"
    if record is None:
        return [], "this checkout holds none"
    if record["issue"] != number:
        return [], f"it is issue #{record['issue']}'s"
    try:
        base = _git("merge-base", MAIN, commit)
        blobs = changed_blobs(base, commit)
    except (OSError, subprocess.CalledProcessError) as error:
        return [], f"the pushed change could not be read ({error})"
    if record["base"] != base:
        return [], f"its lines were given from main at {record['base'][:12]}, and the push leaves it at {base[:12]}"
    faults = unusable(record["lines"], blobs)
    if faults:
        path, why = next(iter(faults.items()))
        more = f", and {len(faults) - 1} more" if len(faults) > 1 else ""
        return [], f"{printed(path, why)}: {why}{more}"
    return [(path, record["lines"][path]["does"]) for path in sorted(blobs)], ""


def given_lines(text: str, blobs: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """The lead's lines in a FILE's text, by path, and each fault that refuses the FILE."""
    lines: dict[str, str] = {}
    faults: list[str] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        found = GIVEN.fullmatch(line.strip())
        path = (found[1] or found[2]) if found else ""
        if line.strip().startswith(f"{UNUSABLE} `"):
            faults.append(f"line {number} is a status the block printed, not a line of the lead's words")
        elif found is None:
            faults.append(f"line {number} is not `PATH: what it now does`: {line.strip()[:80]}")
        elif path in lines:
            faults.append(f"line {number} gives `{path}` a second time")
        elif path not in blobs:
            faults.append(f"line {number} names `{path}`, which the change does not hold")
        elif unfit := _leaks().public_fault(found[3].strip()):
            faults.append(f"line {number} {unfit}: its words reach the build report and the pull request")
        else:
            lines[path] = found[3].strip()
    return lines, faults


def evidence(file: str | None) -> int:
    """`--evidence [FILE]`: give the lead's lines from FILE, then print the record checked against its sources."""
    # review.py imports this module, so it is imported here, once this one is loaded. It holds commits.py's
    # reading of a branch's name.
    import review

    commits = review.commits
    with contextlib.suppress(AttributeError):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        branch = _git("symbolic-ref", "-q", "--short", "HEAD")
    except subprocess.CalledProcessError:
        branch = ""
    number = commits.issue_of(branch)
    if number is None:
        print(f"evidence: the branch is not named NN-short-name ({branch or 'detached'}), so it is no issue's")
        return 1
    try:
        base = _git("merge-base", MAIN, "HEAD")
        tree = working_tree()
        blobs = changed_blobs(base, tree)
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"evidence: the change could not be read from where the branch left origin/main ({error})")
        return 1
    try:
        record = read_evidence()
    except (OSError, ValueError) as error:
        print(f"evidence: the record could not be read, so its lines are set aside ({error})")
        record = None
    if record and (record["issue"], record["base"]) != (number, base):
        given_from = f"#{record['issue']}'s from main at {record['base'][:12]}"
        print(f"evidence: the record is {given_from}: its lines are set aside")
        record = None
    lines = dict(record["lines"]) if record else {}
    if file is not None:
        try:
            given, faults = given_lines(Path(file).read_text(encoding="utf-8"), blobs)
        except (OSError, ValueError) as error:
            given, faults = {}, [f"{file} could not be read ({error})"]
        if faults:
            print(*(f"evidence: {fault}" for fault in faults), f"evidence: nothing was stored from {file}", sep="\n")
            return 1
        lines = {path: line for path, line in lines.items() if path in blobs}
        lines |= {path: {"blob": blobs[path], "does": does} for path, does in given.items()}
        record = {"issue": number, "base": base, "lines": lines}
        try:
            write_evidence(record)
        except OSError as error:
            print(f"evidence: the record could not be written ({error})")
            return 1
    faults = unusable(lines, blobs)
    print(f"evidence: #{number}, branch {branch}, from origin/main at {base[:12]}, tree {tree[:12]}")
    for path in sorted({*blobs, *lines}):
        shown = printed(path, faults.get(path, ""))
        print(f"{UNUSABLE} {shown}: {faults[path]}" if path in faults else f"- {shown}: {lines[path]['does']}")
    passed = _again(tree)
    ready = bool(passed) or tree in review_trees()
    if passed:
        print(f"verify: passed on this tree at {passed}")
    elif ready:
        print("focused checks passed on this tree. Full verification pending at pre-push.")
    else:
        print("verify: has not passed on this tree")
    said = review.summary(tree)
    if said:
        print(said)
    if faults:
        print(f"next: give a line for each path marked {UNUSABLE}: python tools/verify.py {SHOW} FILE")
    elif not ready:
        print(f"next: python tools/verify.py {FOCUSED}, then python tools/verify.py {SHOW}")
    return 1 if faults or not ready else 0


def _step(steps: list[dict], name: str, action: Callable[[], int], marks: dict[str, int]) -> int:
    """Print a step's heading, run it, and note its result and seconds for the run's record. `marks` gets where
    the step's output begins in what is kept, when the run is held."""
    if isinstance(sys.stdout, Held):
        marks[name] = sys.stdout.mark()
    print(f"== {name}", flush=True)
    note: dict = {"name": name, "result": gatelog.UNFINISHED, "seconds": 0.0}
    steps.append(note)
    started = time.monotonic()
    try:
        code = action()
    finally:
        note["seconds"] = round(time.monotonic() - started, 2)
    note["result"] = "fail" if code else "pass"
    return code


def _pins() -> int:
    problems = pins.faults()
    for problem in problems:
        print(f"!! {problem}")
    if problems:
        print("FAILED: pins")
    return 1 if problems else 0


def _commands(name: str, commands: list[list[str]], env: dict[str, str]) -> int:
    tests = name in (TOOLTEST, TOUCHED)
    if tests and sys.version_info < FINDS_NONE:
        found = ".".join(map(str, sys.version_info[:3]))
        print(f"FAILED: {name}: Python {found} is older than 3.12, and its unittest passes a run that found no test")
        return 1
    if tests:
        # git runs the pre-push hook with GIT_DIR and its kin set, naming the pushed worktree: left in, they send
        # the git of a test that makes a throwaway repository to that worktree instead (#255).
        env = {key: value for key, value in env.items() if key not in dispatch.git_locals()}
    for command in commands:
        code = _run(pins.resolved(command, env), env)
        if code != 0:
            print(f"FAILED: {name} (exit {code}): {' '.join(command)}")
            if tests and code == NO_TESTS_RAN:
                print("  it found no test: unittest runs a TestCase's test* methods, in tools/tests/test*.py")
            return code
    return 0


def touched_tests(tree: str) -> list[str] | None:
    """The names of the test files in tools/tests that the change to `tree` touches, sorted, as the docstring says;
    None, for every one, when where the branch left origin/main cannot be found."""
    try:
        # The ref by its full name alone: git would take a local branch of that name when the ref is missing.
        main = _git("show-ref", "--verify", "--hash", MAIN)
        changed = changed_blobs(_git("merge-base", main, "HEAD"), tree)
    except (OSError, subprocess.CalledProcessError):
        return None
    texts = {
        f"{folder}/{path.name}": path.read_text(encoding="utf-8", errors="replace")
        for folder in GRAPH
        for path in sorted((ROOT / folder).glob("*.py"))
        if path.is_file()
    }
    imports = {path: _imported(text) for path, text in texts.items()}
    # Each path the change reaches: a changed path under tools/, then each file of the graph that imports a module
    # reached, or quotes the name or the path of a reached file no import can name, until none is added.
    reached = {path for path in changed if path.startswith("tools/")}
    while True:
        modules = {Path(path).stem for path in reached if _importable(path)}
        quoted = [
            f"{mark}{name}{mark}"
            for path in reached
            if not _importable(path)
            for name in (Path(path).name, path)
            for mark in "\"'"
        ]
        more = {
            path
            for path, text in texts.items()
            if path not in reached and (imports[path] & modules or any(name in text for name in quoted))
        }
        if not more:
            return sorted(Path(path).name for path in reached & texts.keys() if path.startswith(f"{TESTS}/test"))
        reached |= more


def _importable(path: str) -> bool:
    """Whether an import can name the file at `path`: a `.py` file of the graph's folders but `__main__.py`."""
    folder, _, name = path.rpartition("/")
    return folder in GRAPH and name.endswith(".py") and name != "__main__.py"


def _imported(text: str) -> set[str]:
    """Every name a file's text may import a module by, on the lines IMPORTS reads: each part of a dotted name, and
    each name a `from` line imports, since `from tools.alpha import A` and `from check import core` both name a
    module of the graph. A name that is no module of the graph is never looked for."""
    found: set[str] = set()
    for listed, source, names in IMPORTS.findall(text):
        for part in [*listed.split(","), source, *names.strip("()").split(",")]:
            if words := part.split():
                found.update(words[0].split("."))
    return found


def _touched_commands(names: list[str] | None) -> list[list[str]]:
    """The tooltest command with one `-p` a chosen file, so they run side by side; the whole command for None."""
    (whole,) = dict(STEPS)[TOOLTEST]
    return [whole] if names is None else [[*whole, *(part for name in names for part in ("-p", name))]]


def _run(command: list[str], env: dict[str, str]) -> int:
    """Run one command, its output and errors printed line by line as they come; return its exit code. The
    command is stopped, with each program it started, if anything goes wrong while it runs. On Windows it runs in a
    console of its own, which a Ctrl+C here does not reach: tools/check/launch.py ends it then, so the read below
    ends and the interrupt is raised."""
    # A Python command writes UTF-8 to the pipe as it is read, whatever the console's code page.
    env = {**env, "PYTHONIOENCODING": "utf-8"}
    with launch.start(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
        try:
            for line in child.stdout:
                sys.stdout.write(line.decode("utf-8", errors="replace").replace("\r\n", "\n"))
            sys.stdout.flush()
        except BaseException:
            launch.stop(child)
            raise
    return child.returncode


def _record(before: str, keep: bool = True, *, focused: bool = False) -> int:
    """Note the tree that passed; with `keep`, keep the run's output so far as that tree's results."""
    try:
        if working_tree() != before:
            print("FAILED: record: the tree changed while verify ran, so neither tree was checked whole. Run it again.")
            return 1
        path = git_path(FOCUS_RECORD) if focused else record_path()
        path.write_text(f"{before} {_head()} {time.strftime('%Y-%m-%dT%H:%M:%S%z')}\n", encoding="utf-8")
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"FAILED: record: the verified tree could not be recorded ({error})")
        return 1
    print(f"  tree {before[:12]}")
    if keep:
        _keep(before, FOCUS_OUTPUT if focused else PASSED)
    return 0


def _keep(tree: str, name: str) -> None:
    """Keep what this run has printed as the results of a pass of `tree`, for passed_output(). Never fails the run:
    a copy that cannot be written is removed, so it is never another tree's results either."""
    writer = sys.stdout
    if not isinstance(writer, Held):
        return
    writer.flush()
    path = ROOT / OUT / name
    scratch = path.with_name(f"{path.name}.new")
    try:
        # This run's own output, never the file by its path, which another run may have replaced.
        text = writer.whole.getvalue()
        scratch.write_text(f"tree {tree}\n{text}", encoding="utf-8", newline="\n")
        scratch.replace(path)
    except OSError as error:
        print(f"-- the results of this pass were not kept for a reviewer ({error})")
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)


def passed_output(tree: str, name: str = PASSED) -> str | None:
    """The full output of the pass that ran verify's steps on `tree` in this checkout, or None when the copy kept is
    another tree's, or none is kept or it cannot be read."""
    try:
        head, _, text = (ROOT / OUT / name).read_text(encoding="utf-8").partition("\n")
    except (OSError, UnicodeDecodeError):
        return None
    return text if head == f"tree {tree}" and OBJECT_ID.fullmatch(tree) else None


def _head() -> str:
    try:
        return _git("rev-parse", "HEAD")
    except subprocess.CalledProcessError:
        return "none"  # no commit yet


def rust_owned(path: str) -> bool:
    """Whether a change to `path` can change what a Rust step checks or how it runs, as the docstring says."""
    return (
        path.endswith(".rs")
        or path.rsplit("/", 1)[-1] in RUST_NAMES
        or path in RUST_FILES
        or path.startswith(RUST_FOLDERS)
    )


def rust_passed(tree: str) -> str | None:
    """Which tree with passed Rust-owned files has the same ones as `tree`, in a clause; None if neither has.

    The two are where HEAD left origin/main and the tree in this worktree's record. One that cannot be found
    or compared is passed over, so with neither the Rust steps run.
    """
    sides: list[tuple[str, str]] = []
    left = _left_main()
    if left:
        sides.append(("where the branch left origin/main", left))
    # A record that cannot be read, or whose tree is no object id, is no tree to measure from; the run that
    # follows writes a new one.
    with contextlib.suppress(OSError, ValueError, subprocess.CalledProcessError):
        held = recorded()
        if held and OBJECT_ID.fullmatch(held[0]):
            sides.append(("the tree verify last passed here", held[0]))
    for said, other in sides:
        # As bytes, read as UTF-8 whatever the locale: git gives a path's bytes as they are.
        asked = ["diff", "--no-ext-diff", "--no-renames", "--ignore-submodules=none", "--name-only", "-z", other, tree]
        done = launch.run(["git", *asked], cwd=ROOT, capture_output=True)
        if done.returncode != 0:
            continue
        names = done.stdout.decode("utf-8", errors="surrogateescape").split("\0")
        if not any(rust_owned(path) for path in names if path):
            return f"{said}, {other[:12]}"
    return None


def _left_main() -> str | None:
    """The commit where the branch left origin/main, or None when there is no origin/main to leave."""
    # The ref by its full name alone: git would take a local branch of that name when the ref is missing.
    with contextlib.suppress(subprocess.CalledProcessError):
        return _git("merge-base", _git("show-ref", "--verify", "--hash", MAIN), "HEAD")
    return None


def shared_path(name: str) -> Path:
    """Where `name` is kept in the git directory that every worktree of the repository shares."""
    return (ROOT / _git("rev-parse", "--git-common-dir")).resolve() / name


def outside_docs(tree: str) -> str:
    """A name for all of `tree`, a tree or a commit, but what its docs/ folder holds that no tool reads: a hash of
    each of its top-level entries but docs/, as git lists them, and of the glossary's, which tools/land.py reads
    through tools/check/glossary.py as it runs, and so its tests too. Two trees have the same name when nothing
    else differs between them, since git names each folder by what it holds."""
    listed = ["git", "ls-tree", "-z", "--full-tree", tree]
    top = launch.run(listed, cwd=ROOT, capture_output=True, check=True).stdout
    read = launch.run([*listed, "--", _glossary().GLOSSARY], cwd=ROOT, capture_output=True, check=True).stdout
    kept = [entry for entry in top.split(b"\0") if entry and entry.split(b"\t", 1)[-1] != DOCS]
    return hashlib.sha256(b"\0".join([*kept, read])).hexdigest()


def _glossary():  # noqa: ANN202 - a module
    """tools/check/glossary.py, which names the glossary; put on the path as _leaks() puts its own."""
    if str(CHECKS) not in sys.path:
        sys.path.append(str(CHECKS))
    import glossary

    return glossary


def tooltest_passed(tree: str) -> str | None:
    """Which tree whose tooltest step passed has all but docs/ the same as `tree`, in a clause; None if none has.

    The trees are where the branch left origin/main, as for the Rust steps, then each tree in the shared record,
    the newest first. One that cannot be read is passed over."""
    try:
        mine = outside_docs(tree)
    except (OSError, ValueError, subprocess.CalledProcessError):
        return None
    left = _left_main()
    with contextlib.suppress(OSError, subprocess.CalledProcessError):
        if left and outside_docs(left) == mine:
            return f"where the branch left origin/main, {left[:12]}"
    for passed, name, branch, when in reversed(_tooltest_record()):
        if name == mine:
            return f"the tree tooltest passed on branch {branch} at {when}, {passed[:12]}"
    return None


def _tooltest_record() -> list[tuple[str, ...]]:
    """The shared record's lines, `tree name branch time`, the oldest first, from its last TOOLTEST_READ bytes: a line
    that is no such line is passed over, a byte that is not UTF-8 with it, and a record that cannot be read holds
    none."""
    try:
        with shared_path(TOOLTEST_RECORD).open("rb") as record:
            record.seek(max(0, record.seek(0, os.SEEK_END) - TOOLTEST_READ))
            text = record.read().decode("utf-8", errors="replace")
    except (OSError, subprocess.CalledProcessError):
        return []
    rows = (line.split() for line in text.splitlines())
    # The first line read may be the tail of one cut where the read began: it is no such line.
    return [tuple(row) for row in rows if len(row) == 4 and OBJECT_ID.fullmatch(row[0]) and SHA256.fullmatch(row[1])]


def _note_tooltest(before: str) -> None:
    """Add `before`, the tree the whole tooltest step just passed on, to the shared record, when it is still the
    tree as it stands. Never fails the run: a tree left out costs another run the tests, no more."""
    try:
        if working_tree() != before:
            return  # the record step fails this run
        try:
            branch = _git("symbolic-ref", "-q", "--short", "HEAD") or "(detached)"
        except subprocess.CalledProcessError:
            branch = "(detached)"
        line = f"{before} {outside_docs(before)} {branch} {time.strftime('%Y-%m-%dT%H:%M:%S%z')}"
        # In one write, as the gate log's lines are, so that two worktrees' runs that end together each keep theirs;
        # on a line of its own, whatever a run cut short left at the end. Never rewritten, so no line is lost.
        gatelog._add(shared_path(TOOLTEST_RECORD), f"\n{line}\n")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"-- the tooltest pass on tree {before[:12]} was not noted for other runs ({error})")


def _again(before: str) -> str | None:
    """When the record holds `before`, the time verify passed it here; otherwise None."""
    with contextlib.suppress(OSError, ValueError, subprocess.CalledProcessError):
        held = recorded()
        if held and held[0] == before:
            return held[2]
    return None


def _steps(run: gatelog.Run, steps: list[dict], facts: dict, again: bool, marks: dict[str, int]) -> int:
    """Run the steps in order and return the first failing code, or 0. `steps`, `facts` and `marks` fill as it
    goes.

    `again` is --if-changed: a tree the record holds runs the harness and record steps alone.
    """
    try:
        facts["tree"] = before = working_tree()
        facts["head"] = _head()
    except (OSError, subprocess.CalledProcessError) as error:
        steps.append({"name": "record", "result": "fail", "seconds": 0.0})
        print(f"FAILED: record: the working tree could not be hashed ({error})")
        return 1
    focused = facts["focused"]
    passed = _again(before) if again else None
    if passed:
        print(f"verify: tree {before[:12]} passed here at {passed}, so only the steps that read the commits run")
        facts["skipped"] = ["pins", *(name for name, _ in STEPS if name != HARNESS)]
    else:
        code = _step(steps, "pins", _pins, marks)
        if code:
            return code
        if focused:
            facts["skipped"] = [name for name, _ in STEPS if name not in ("tools", HARNESS)]
            print(f"Focused checks only. Deferred to pre-push: {', '.join(facts['skipped'])}")
        else:
            if same := rust_passed(before):
                print(f"== {', '.join(RUST)} skipped: no Rust-owned path differs from {same}")
                facts["skipped"] = list(RUST)
            if same := tooltest_passed(before):
                print(f"== {TOOLTEST} skipped: nothing but docs/ differs from {same}")
                facts["skipped"].append(TOOLTEST)
    touched = touched_tests(before) if focused else []
    if focused and touched == []:
        print(f"== {TOUCHED} skipped: no tool the change touches has a test file")
        facts["skipped"].append(TOUCHED)
    env = {**pins.environment(), gatelog.PARENT: run.id}
    for name, commands in STEPS:
        if name == HARNESS and focused and touched != []:
            code = _step(steps, TOUCHED, lambda: _commands(TOUCHED, _touched_commands(touched), env), marks)
            if code:
                return code
        if name in facts["skipped"]:
            continue
        code = _step(steps, name, lambda name=name, commands=commands: _commands(name, commands, env), marks)
        if code:
            return code
        if name == TOOLTEST and not focused:
            # Every one of the tools' tests passed on this tree: a run in any worktree may now skip them.
            _note_tooltest(before)
    return _step(steps, "record", lambda: _record(before, keep=not passed, focused=focused), marks)


def main(argv: list[str] | None = None) -> int:
    given = sys.argv[1:] if argv is None else argv
    if given[:1] == [SHOW] and len(given) <= 2:
        return evidence(given[1] if len(given) == 2 else None)
    if given not in ([], [AGAIN], [FOCUSED]):
        print(f"usage: python tools/verify.py [{FOCUSED} | {AGAIN} | {SHOW} [FILE]]")
        return 2
    with contextlib.suppress(AttributeError):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if given != [FOCUSED] and os.environ.get(gatelog.SOURCE) != PRE_PUSH and (tool := agent()):
        return refuse(tool)
    run = gatelog.Run("verify")
    steps: list[dict] = []
    facts: dict = {"tree": "", "head": "", "skipped": [], "focused": given == [FOCUSED]}
    marks: dict[str, int] = {}
    started = time.monotonic()
    with held(ROOT, "verify") as out:
        try:
            code = _steps(run, steps, facts, given == [AGAIN], marks)
        except BaseException:
            run.end(gatelog.UNFINISHED, **facts, steps=steps, stopped=steps[-1]["name"] if steps else "")
            at = steps[-1]["name"] if steps else ""
            said = out.since(marks.get(at, 0))
            ending(out, ROOT, said, state_line(ROOT, facts["tree"], f"verify stopped in its {at or 'first'} step"))
            raise
        stopped = steps[-1]["name"] if code else ""
        run.end("fail" if code else "pass", **facts, steps=steps, stopped=stopped)
        if code:
            said, step = out.since(marks.get(stopped, 0)), f"fix the {stopped} step, then python tools/verify.py"
            if facts["focused"]:
                step += f" {FOCUSED}"
            elif agent():
                # An agent's full run is a push's: the fix needs the focused checks, the review and a commit again.
                step += f" {FOCUSED}, the review and the commit, then push again: pre-push runs the full check"
        else:
            tested = out.since(marks.get(TOOLTEST, marks.get(TOUCHED, 0)))
            said, step = counts(steps, facts, tested, time.monotonic() - started), _next()
        ending(out, ROOT, said, state_line(ROOT, facts["tree"], step))
    return code


def agent() -> str:
    """The agent's CLI that runs verify, as gatelog.who() names it, or empty for the dev's own terminal."""
    tool = gatelog.who()["tool"]
    return "" if tool == gatelog.UNNAMED else tool


def refuse(tool: str) -> int:
    """Refuse an agent's full run outside the pre-push hook, as the docstring says: nothing has run or been written
    but the hit, whose loss costs the refusal nothing."""
    from core import Hit

    said = f"{tool} is an agent, and an agent's full check is pre-push's, run on every push"
    print(f"verify: refused [{AT_PUSH}]: {said}. Run python tools/verify.py {FOCUSED}")
    gatelog.record(os.environ.get(gatelog.SOURCE, "") or "cli", [Hit(AT_PUSH, "", 0, said)])
    return REFUSED


def counts(steps: list[dict], facts: dict, tested: str, seconds: float) -> str:
    """A passing run's one line: the steps that passed and those skipped, the tools' tests run, the seconds.
    `tested` is what was kept from the tooltest or touched step on, which ends on unittest's count when the step
    ran."""
    passed = [note["name"] for note in steps if note["result"] == "pass"]
    label = "focused checks" if facts.get("focused") else "verify"
    said = f"{label} passed: {len(passed)} steps ({', '.join(passed)})"
    if facts["skipped"]:
        said += f", {len(facts['skipped'])} skipped ({', '.join(facts['skipped'])})"
    # unittest's own count is its last such line: a test may print one of its own before it.
    ran = RAN.findall(tested)[-1:] if TOOLTEST in passed or TOUCHED in passed else []
    return f"{said}{f', {ran[-1]} tests' if ran else ''}, {seconds:.0f} s"


def _next() -> str:
    """The next step once verify has passed: the push the hook checks goes on, or the review comes next."""
    if os.environ.get(gatelog.SOURCE) == PRE_PUSH:
        return "the push goes on"
    return "python tools/review.py, which says if no review is owed or its stamp stands"


if __name__ == "__main__":
    sys.exit(main())
