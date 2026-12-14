"""verify: the one check. If it passes, the tree is fit to push; nothing else decides that.

Usage, from the repo root:
    python tools/verify.py      run every step in order; stop at the first that fails

The steps, each a gate with no exceptions:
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

Every run, passed or failed, also leaves a record in the gate log (tools/gatelog.py): the tree, the branch,
the tool that ran it, each step's result and seconds, and the step it stopped at. That record is for the
tally. It decides nothing, and a run whose record cannot be written passes or fails all the same.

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

import os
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
    ("harness", [[PYTHON, "tools/check"]]),
]


def _git(*args: str, env: dict[str, str] | None = None) -> str:
    """Run git in the repo and return what it printed; raise if git fails."""
    done = subprocess.run(["git", *args], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def working_tree() -> str:
    """The hash git gives the working tree as it stands: tracked files plus those git would track.

    The files are added to a scratch copy of the index, so the real index and the tree are left alone.
    """
    index = ROOT / _git("rev-parse", "--git-path", "index")
    with tempfile.TemporaryDirectory() as folder:
        scratch = Path(folder) / "index"
        if index.is_file():
            shutil.copyfile(index, scratch)
        env = {**os.environ, "GIT_INDEX_FILE": str(scratch)}
        _git("add", "--all", env=env)
        return _git("write-tree", env=env)


def record_path() -> Path:
    """Where the record is kept: this worktree's git directory."""
    return (ROOT / _git("rev-parse", "--git-path", RECORD)).resolve()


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


def _steps(run: gatelog.Run, steps: list[dict], facts: dict) -> int:
    """Run the steps in order and return the first failing code, or 0. `steps` and `facts` fill as it goes."""
    try:
        facts["tree"] = before = working_tree()
        facts["head"] = _head()
    except (OSError, subprocess.CalledProcessError) as error:
        steps.append({"name": "record", "result": "fail", "seconds": 0.0})
        print(f"FAILED: record: the working tree could not be hashed ({error})")
        return 1
    code = _step(steps, "pins", _pins)
    if code:
        return code
    env = {**pins.environment(), gatelog.PARENT: run.id}
    for name, commands in STEPS:
        code = _step(steps, name, lambda name=name, commands=commands: _commands(name, commands, env))
        if code:
            return code
    return _step(steps, "record", lambda: _record(before))


def main() -> int:
    run = gatelog.Run("verify")
    steps: list[dict] = []
    facts = {"tree": "", "head": ""}
    try:
        code = _steps(run, steps, facts)
    except BaseException:
        run.end(gatelog.UNFINISHED, **facts, steps=steps, stopped=steps[-1]["name"] if steps else "")
        raise
    run.end("fail" if code else "pass", **facts, steps=steps, stopped=steps[-1]["name"] if code else "")
    if code == 0:
        print("== verify passed")
    return code


if __name__ == "__main__":
    sys.exit(main())
