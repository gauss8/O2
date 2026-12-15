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
    harness   every harness rule over the whole tree (tools/check)
    record    note the tree that passed, so another tool can tell whether the tree has changed since

The first exception: the five Rust steps, fmt, clippy, docs, test and deps, are skipped when no Rust-owned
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

Nothing is piped and nothing is filtered: a step's own output is what you read. The pre-push hook runs this
script, so a push carries only a tree that passed. Exit code: 0 passed, otherwise the failing step's code.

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
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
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
    (HARNESS := "harness", [[PYTHON, "tools/check"]]),
]
# The remote-tracking ref in full: a local branch named origin/main would take the short name.
MAIN = "refs/remotes/origin/main"
AGAIN = "--if-changed"
# A full object id, SHA-1 or SHA-256.
OBJECT_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
RUST = ("fmt", "clippy", "docs", "test", "deps")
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


def _step(steps: list[dict], name: str, action: Callable[[], int]) -> int:
    """Print a step's heading, run it, and note its result and seconds for the run's record."""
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
        code = subprocess.run(pins.resolved(command, env), cwd=ROOT, env=env).returncode
        if code != 0:
            print(f"FAILED: {name} (exit {code}): {' '.join(command)}")
            if name == TOOLTEST and code == NO_TESTS_RAN:
                print("  it found no test: unittest runs a TestCase's test* methods, in tools/tests/test*.py")
            return code
    return 0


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


def _steps(run: gatelog.Run, steps: list[dict], facts: dict, again: bool) -> int:
    """Run the steps in order and return the first failing code, or 0. `steps` and `facts` fill as it goes.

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
        code = _step(steps, "pins", _pins)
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
        code = _step(steps, name, lambda name=name, commands=commands: _commands(name, commands, env))
        if code:
            return code
    return _step(steps, "record", lambda: _record(before))


def main(argv: list[str] | None = None) -> int:
    given = sys.argv[1:] if argv is None else argv
    if given not in ([], [AGAIN]):
        print(f"usage: python tools/verify.py [{AGAIN}]")
        return 2
    run = gatelog.Run("verify")
    steps: list[dict] = []
    facts: dict = {"tree": "", "head": "", "skipped": []}
    try:
        code = _steps(run, steps, facts, again=bool(given))
    except BaseException:
        run.end(gatelog.UNFINISHED, **facts, steps=steps, stopped=steps[-1]["name"] if steps else "")
        raise
    run.end("fail" if code else "pass", **facts, steps=steps, stopped=steps[-1]["name"] if code else "")
    if code == 0:
        print("== verify passed")
    return code


if __name__ == "__main__":
    sys.exit(main())
