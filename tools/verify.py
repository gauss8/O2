"""verify: the one check. If it passes, the tree is fit to push; nothing else decides that.

Usage, from the repo root:
    python tools/verify.py                  run the steps in order; stop at the first that fails
    python tools/verify.py --if-changed     the same, unless the tree is the one verify last passed here

The steps, each a gate with two exceptions, both below:
    pins      every tool is installed and at its pinned version (tools/pins.py)
    tools     the harness's own Python is lint-clean (ruff)
    tooltest  the harness's own tests pass (tools/tests, through unittest), and it found a test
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

Every run, passed or failed, also leaves a record in the gate log (tools/gatelog.py): the tree, the branch,
the tool that ran it, each step's result and seconds, the steps it skipped, and the step it stopped at. That
record is for the tally. It decides nothing, and a run whose record cannot be written passes or fails all the
same.

The tools' tests are found, not listed: `python -m unittest discover -s tools/tests`, from the repo root, runs
every TestCase in a file there named `test*.py` and ends `Ran N tests`. A run that finds none fails, as unittest
has had it since Python 3.12 (exit 5); the step refuses an older Python, whose unittest passes such a run. A test
that is skipped is found: a run whose every test is skipped passes, with its skips counted on its last line.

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

Not here yet, and added with the code they check: the shader build, the host-and-shader layout step, the GPU
tests under the validation layer, and each kernel against its CPU reference.
"""

from __future__ import annotations

import contextlib
import functools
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

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gatelog  # noqa: E402
import pins  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable
RECORD = "o2-verified-tree"
TOOLTEST = "tooltest"
NO_TESTS_RAN = 5  # unittest's exit code when it found no test, from Python 3.12
FINDS_NONE = (3, 12)  # the first Python whose unittest fails a run that found no test

STEPS: list[tuple[str, list[list[str]]]] = [
    ("tools", [[PYTHON, "-m", "ruff", "check", "tools"]]),
    (TOOLTEST, [[PYTHON, "-m", "unittest", "discover", "-s", "tools/tests"]]),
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
# A full object id, SHA-1 or SHA-256.
OBJECT_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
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
# How many paths each list of the state line names before it counts the rest.
LISTED = 10
# The line the tooltest step's unittest ends its count on.
RAN = re.compile(r"^Ran (\d+) tests? in [\d.]+s\n\n(?:OK|FAILED)", re.MULTILINE)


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
        (self.file or self.whole).write(text)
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
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, check=True)
    return done.stdout.decode("utf-8", errors="replace")


def ending(writer: Held, root: Path, said: str, state: str) -> None:
    """Print a run's end to the terminal: `said`, its counts on a pass and what failed otherwise; then the state
    line and the full output file's path."""
    where = writer.path.relative_to(root).as_posix() if writer.path.is_relative_to(root) else str(writer.path)
    writer.console.write(f"{said.rstrip(chr(10))}\n{state}\nfull output: {where}\n")
    writer.console.flush()


def _git(*args: str, env: dict[str, str] | None = None) -> str:
    """Run git in the repo and return what it printed; raise if git fails."""
    done = subprocess.run(["git", *args], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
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
    done = subprocess.run(asked, cwd=root, capture_output=True, text=True, check=True)
    return (root / done.stdout.strip()).resolve()


def record_path() -> Path:
    """Where the record is kept: this worktree's git directory."""
    return git_path(RECORD)


def recorded() -> tuple[str, str, str] | None:
    """The tree verify last passed here, the commit it was on and the time, or None if it never passed."""
    path = record_path()
    if not path.is_file():
        return None
    parts = path.read_text(encoding="utf-8").split()
    return (parts[0], parts[1], parts[2]) if len(parts) == 3 else None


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
    if name == TOOLTEST and sys.version_info < FINDS_NONE:
        found = ".".join(map(str, sys.version_info[:3]))
        print(f"FAILED: {name}: Python {found} is older than 3.12, and its unittest passes a run that found no test")
        return 1
    for command in commands:
        code = _run(pins.resolved(command, env), env)
        if code != 0:
            print(f"FAILED: {name} (exit {code}): {' '.join(command)}")
            if name == TOOLTEST and code == NO_TESTS_RAN:
                print("  it found no test: unittest runs a TestCase's test* methods, in tools/tests/test*.py")
            return code
    return 0


def _run(command: list[str], env: dict[str, str]) -> int:
    """Run one command, its output and errors printed line by line as they come; return its exit code. The
    command is stopped if anything goes wrong while it runs, an interrupt included."""
    # A Python command writes UTF-8 to the pipe as it is read, whatever the console's code page.
    env = {**env, "PYTHONIOENCODING": "utf-8"}
    with subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
        try:
            for line in child.stdout:
                sys.stdout.write(line.decode("utf-8", errors="replace").replace("\r\n", "\n"))
            sys.stdout.flush()
        except BaseException:
            child.kill()
            raise
    return child.returncode


def _record(before: str) -> int:
    try:
        if working_tree() != before:
            print("FAILED: record: the tree changed while verify ran, so neither tree was checked whole. Run it again.")
            return 1
        record_path().write_text(f"{before} {_head()} {time.strftime('%Y-%m-%dT%H:%M:%S%z')}\n", encoding="utf-8")
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"FAILED: record: the verified tree could not be recorded ({error})")
        return 1
    print(f"  tree {before[:12]}")
    return 0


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
    # The ref by its full name alone: git would take a local branch of that name when the ref is missing.
    with contextlib.suppress(subprocess.CalledProcessError):
        main = _git("show-ref", "--verify", "--hash", MAIN)
        sides.append(("where the branch left origin/main", _git("merge-base", main, "HEAD")))
    # A record that cannot be read, or whose tree is no object id, is no tree to measure from; the run that
    # follows writes a new one.
    with contextlib.suppress(OSError, ValueError, subprocess.CalledProcessError):
        held = recorded()
        if held and OBJECT_ID.fullmatch(held[0]):
            sides.append(("the tree verify last passed here", held[0]))
    for said, other in sides:
        # As bytes, read as UTF-8 whatever the locale: git gives a path's bytes as they are.
        asked = ["diff", "--no-ext-diff", "--no-renames", "--ignore-submodules=none", "--name-only", "-z", other, tree]
        done = subprocess.run(["git", *asked], cwd=ROOT, capture_output=True)
        if done.returncode != 0:
            continue
        names = done.stdout.decode("utf-8", errors="surrogateescape").split("\0")
        if not any(rust_owned(path) for path in names if path):
            return f"{said}, {other[:12]}"
    return None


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
    passed = _again(before) if again else None
    if passed:
        print(f"verify: tree {before[:12]} passed here at {passed}, so only the steps that read the commits run")
        facts["skipped"] = ["pins", *(name for name, _ in STEPS if name != HARNESS)]
    else:
        code = _step(steps, "pins", _pins, marks)
        if code:
            return code
        same = rust_passed(before)
        if same:
            print(f"== {', '.join(RUST)} skipped: no Rust-owned path differs from {same}")
            facts["skipped"] = list(RUST)
    env = {**pins.environment(), gatelog.PARENT: run.id}
    for name, commands in STEPS:
        if name in facts["skipped"]:
            continue
        code = _step(steps, name, lambda name=name, commands=commands: _commands(name, commands, env), marks)
        if code:
            return code
    return _step(steps, "record", lambda: _record(before), marks)


def main(argv: list[str] | None = None) -> int:
    given = sys.argv[1:] if argv is None else argv
    if given not in ([], [AGAIN]):
        print(f"usage: python tools/verify.py [{AGAIN}]")
        return 2
    with contextlib.suppress(AttributeError):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    run = gatelog.Run("verify")
    steps: list[dict] = []
    facts: dict = {"tree": "", "head": "", "skipped": []}
    marks: dict[str, int] = {}
    started = time.monotonic()
    with held(ROOT, "verify") as out:
        try:
            code = _steps(run, steps, facts, bool(given), marks)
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
        else:
            said, step = counts(steps, facts, out.since(marks.get(TOOLTEST, 0)), time.monotonic() - started), _next()
        ending(out, ROOT, said, state_line(ROOT, facts["tree"], step))
    return code


def counts(steps: list[dict], facts: dict, tested: str, seconds: float) -> str:
    """A passing run's one line: the steps that passed and those skipped, the tools' tests run, the seconds.
    `tested` is what was kept from the tooltest step on, which ends on unittest's count when the step ran."""
    passed = [note["name"] for note in steps if note["result"] == "pass"]
    said = f"verify passed: {len(passed)} steps ({', '.join(passed)})"
    if facts["skipped"]:
        said += f", {len(facts['skipped'])} skipped ({', '.join(facts['skipped'])})"
    # unittest's own count is its last such line: a test may print one of its own before it.
    ran = RAN.findall(tested) if TOOLTEST in passed else []
    return f"{said}{f', {ran[-1]} tests' if ran else ''}, {seconds:.0f} s"


def _next() -> str:
    """The next step once verify has passed: the push the hook checks goes on, or the review comes next."""
    if os.environ.get(gatelog.SOURCE) == "pre-push":
        return "the push goes on"
    return "python tools/review.py, which says if no review is owed or its stamp stands"


if __name__ == "__main__":
    sys.exit(main())
