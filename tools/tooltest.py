"""tooltest: the tools' own tests, run side by side. verify's tooltest step runs it.

Usage, from the repo root:
    python tools/tooltest.py                         every test in tools/tests, in its files named test*.py
    python tools/tooltest.py -s FOLDER -p PATTERN    the tests in FOLDER's files whose names match PATTERN; -p may
                                                     be given again, for the files that match any of them

The tests are found as `python -m unittest discover -s FOLDER -p PATTERN` finds them: by unittest's own loader,
which honours each file's `load_tests` hook. They then run in processes of their own, as many at once as the
machine has cores:
    a file whose hook is `alone()` here: each of its tests in a process of its own. Nearly all of such a file's time
        is git's process start-up, which no machine makes faster, and none of its tests shares a folder, a log or
        a variable with another. tools/tests/test_review.py, test_land.py and test_verify.py are so; another file
        that is so needs a reason.
    every other file: all its tests in one process, in their order, as unittest runs a file.
    a test that unittest makes for a file it could not import: in this process, where it raises the import's error.
The files with the most tests start first, then the tests that run alone, in the order they were found.

Each process notes what became of each of its tests in a file this run names, a line as each test ends, and what
the process printed is kept. The tests' results are then given to unittest's own text runner in the order the
loader found them, so the run prints and ends as `python -m unittest` does: a failure or an error under its test's
name and id, with the traceback its process gave and all that process printed; then `Ran N tests in Xs` and `OK`,
`FAILED (...)` or `NO TESTS RAN`. The failures of a test's subtests are given as one failure of that test, and a
skipped subtest as its test's skip, since unittest then gives the test no success. A process that does not end
well, ended before it noted its end, past CHILD_TIMEOUT seconds, or with an exit code that is not 0, gives the run
an error of its own, with its exit code and all it printed; each test it was asked for and never noted is an error
too. A test a process never began, as when its class's setUpClass failed, is not counted, as unittest counts it,
and the setUpClass's failure is given in its place, as is a test the process could not make from its id. A test is
made again in its process from its id, so a hook that changes a test it gives, past choosing which, is not honoured
there: no file in tools/tests has one. A test a process runs, found twice, as by two patterns that match one file,
runs once.

Exit code, as `python -m unittest`'s from Python 3.12: 0 when every test passed or was skipped, 1 when one failed
or erred, a setUpClass among them, 5 when none was found, and 2 for a folder it cannot search.

A file run alone by hand, `python -m unittest discover -s tools/tests -p test_review.py`, runs side by side too: its
hook's suite runs its tests so. Run as a script the file is __main__, which no other process can import by that
name, so it runs in-process, as one of its tests run with `python -m unittest <id>` does.

A test's scratch repository is made by seeded(): within a run, the first process that asks for a seed makes it with
git, and each process after it copies that seed into a folder of its own (#319). The run's seeds are kept in a
folder of the run's, named to its processes by SEEDS, and go when the run ends.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parent / "check"))

import launch  # noqa: E402

if __name__ == "__main__":
    # Run as a script, this module is __main__; a test file's hook imports it as tooltest, which must be this same
    # module, so that the suites its hooks give are the ones this run looks for.
    sys.modules.setdefault("tooltest", sys.modules[__name__])

# How long one process may run before it is ended and its tests fail; the longest file takes about a minute.
CHILD_TIMEOUT = 600
NO_TESTS_RAN = 5  # unittest's exit code when it found no test, from Python 3.12
CHILD = "--child"
# What became of a test, the worst last: a test is given the worst its process noted for it.
KINDS = ("pass", "skip", "expected", "unexpected", "failure", "error")
# What a process may note of no test it was asked for that changes what a run gives.
LOOSE = ("skip", "unexpected", "failure", "error")
STARTED, ENDED = "start", "end"
# The variable that names a run's folder of seeds to its processes; seeded() reads it.
SEEDS = "O2_TOOLTEST_SEEDS"
# How long a process waits for a seed another is building, before it builds its own; the longest build takes
# seconds.
SEED_WAIT = 60


def seeded(root: Path, build: Callable[[], object]) -> None:
    """Fill the empty folder `root` with what `build()` makes there: a test's scratch repository, its files, its
    index and its refs.

    Out of a run, `build()` runs, as ever. In a run, the first process to ask for a build runs it, then copies
    `root` into the run's folder of seeds, under the build's module and qualified name; each process after it copies
    that seed into its own `root`, and starts no git. A process that asks while another builds it waits for that
    seed, and builds its own when none comes. A copy is the test's alone: what a test then changes in its files, its
    index or its refs reaches no other test, nor the seed. So a build writes nothing outside `root`, and makes the
    same thing whatever the test that asks: a subclass that needs another builds under a name of its own, by
    overriding it. A seed lasts no longer than its run, so an edit to a build is never met by an older seed.
    """
    folder = os.environ.get(SEEDS)
    if not folder:
        build()
        return
    name = seed_name(build)
    seed, claim = Path(folder) / name, Path(folder) / f"{name}.building"
    if not seed.is_dir():
        try:
            claim.mkdir()
        except FileExistsError:
            # Another process is building it: wait for its seed, or build here if it gives none.
            if not waited(seed, claim):
                build()
                return
        else:
            try:
                if not seed.is_dir():
                    build()
                    put(root, seed)
                    return
            finally:
                with contextlib.suppress(OSError):
                    claim.rmdir()
    shutil.copytree(seed, root, dirs_exist_ok=True)


def seed_name(build: Callable[[], object]) -> str:
    """The name of `build`'s seed: its module and qualified name, each character no folder name may hold, as the
    `<locals>` of a function defined in another, made an underscore."""
    return re.sub(r"[^\w.-]", "_", f"{build.__module__}.{build.__qualname__}")


def waited(seed: Path, claim: Path) -> bool:
    """Whether `seed` was put in place while another process held `claim`; False once it lets go with none, or
    after SEED_WAIT seconds, as when its process was ended half-way."""
    deadline = time.monotonic() + SEED_WAIT
    while time.monotonic() < deadline:
        if seed.is_dir():
            return True
        if not claim.exists():
            return seed.is_dir()
        time.sleep(0.05)
    return False


def put(root: Path, seed: Path) -> None:
    """Copy what a build made in `root` to `seed`, whole or not at all: a rename puts it in place at once, so no
    process copies one half made. A copy that fails leaves no seed, and the processes after build their own."""
    staged = Path(tempfile.mkdtemp(prefix=f".{seed.name}.", dir=seed.parent))
    with contextlib.suppress(OSError):
        shutil.copytree(root, staged, dirs_exist_ok=True)
        staged.rename(seed)


class Alone(unittest.TestSuite):
    """A file's tests, each run in a process of its own, side by side. A hook made by `alone()` gives it; a whole
    run finds it among the suites the loader gave, and runs its tests so with the rest."""

    def run(self, result: unittest.TestResult, debug: bool = False) -> unittest.TestResult:
        give(self, result)
        return result


def alone(name: str) -> Callable[[unittest.TestLoader, unittest.TestSuite, str | None], unittest.TestSuite]:
    """The `load_tests` hook of the test file whose module is `name`, which runs each of its tests in a process of
    its own: `load_tests = tooltest.alone(__name__)`. A file run as a script is __main__, and runs in-process."""

    def load_tests(_loader: unittest.TestLoader, tests: unittest.TestSuite, _pattern: str | None) -> unittest.TestSuite:
        return tests if name == "__main__" else Alone(tests)

    return load_tests


class Whole(unittest.TestSuite):
    """Every test a run found, run side by side."""

    def run(self, result: unittest.TestResult, debug: bool = False) -> unittest.TestResult:
        give(self, result)
        return result


@dataclass
class Unit:
    """The tests one process runs, by id, and the folder their modules are imported from."""

    top: str
    ids: list[str]


@dataclass
class Ran:
    """What one process noted, by test: each note in its order; the notes of no test it began, as a setUpClass's
    failure is; whether it noted its own end; and what it printed, with how it ended."""

    notes: dict[str, list[dict]] = field(default_factory=dict)
    loose: list[dict] = field(default_factory=list)
    ended: bool = False
    printed: str = ""
    given: bool = False


def flat(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    """Every test of a suite, in its order, out of the suites it is nested in."""
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from flat(test)
        else:
            yield test


def here(case: unittest.TestCase) -> bool:
    """Whether a test runs in this process: one unittest made for a file it could not import, or one of a file run
    as a script, which no other process can import by its name."""
    return type(case).__module__.split(".")[0] in ("unittest", "__main__")


def units(suite: unittest.TestSuite) -> list[Unit]:
    """The processes a run starts: a process for each test of a file whose hook runs them alone, and one for all
    the tests of any other file, the files with the most tests first."""
    files: dict[str, Unit] = {}
    single: list[Unit] = []
    # A test found twice, as by two patterns that match one file, runs once.
    seen: set[str] = set()

    def walk(tests: unittest.TestSuite, apart: bool) -> None:
        for test in tests:
            if isinstance(test, unittest.TestSuite):
                walk(test, apart or isinstance(test, Alone))
            elif not here(test) and test.id() not in seen:
                seen.add(test.id())
                module = type(test).__module__
                # The folder the module was imported from: the one above it for each dot in its name.
                top = str(Path(sys.modules[module].__file__).resolve().parents[module.count(".")])
                if apart:
                    single.append(Unit(top, [test.id()]))
                else:
                    files.setdefault(module, Unit(top, [])).ids.append(test.id())

    walk(suite, isinstance(suite, Alone))
    return sorted(files.values(), key=lambda unit: len(unit.ids), reverse=True) + single


def give(suite: unittest.TestSuite, result: unittest.TestResult) -> None:
    """Run the suite's tests side by side, and give `result` each in its order: one a process ran, as that process
    noted it, and any other as it runs here."""
    planned = units(suite)
    # A seed's git objects are read-only: the folder is cleared as well as it can be, and the rest left to the system.
    with tempfile.TemporaryDirectory(prefix="o2-tooltest-", ignore_cleanup_errors=True) as folder:
        (Path(folder) / "seeds").mkdir()
        with ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as pool:
            done = list(pool.map(lambda pair: run_unit(*pair, Path(folder)), enumerate(planned)))
    by_test = {test: (ran, unit) for unit, ran in zip(planned, done, strict=True) for test in unit.ids}
    given_once: set[str] = set()
    for case in flat(suite):
        if result.shouldStop:
            break
        if case.id() not in by_test:
            case.run(result)
            continue
        if case.id() in given_once:
            continue
        given_once.add(case.id())
        ran, unit = by_test[case.id()]
        if not ran.given:
            # What the process noted of no test it began is given before its first test, as unittest gives it.
            ran.given = True
            for note in ran.loose:
                loose(note, result)
        replay(case, ran, result)


def run_unit(number: int, unit: Unit, folder: Path) -> Ran:
    """Run one unit's tests in a process of its own, and read back what it noted and printed."""
    asked, notes = folder / f"{number}.json", folder / f"{number}.jsonl"
    asked.write_text(json.dumps(unit.ids), encoding="utf-8")
    command = [sys.executable, str(Path(__file__).resolve()), CHILD, unit.top, str(asked), str(notes)]
    # Each child writes UTF-8 to its pipe and is read so, whatever the console's code page; and is given the run's
    # seeds, which seeded() makes and copies.
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", SEEDS: str(folder / "seeds")}
    child = launch.start(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    why = ""
    try:
        out, _ = child.communicate(timeout=CHILD_TIMEOUT)
    except subprocess.TimeoutExpired:
        launch.stop(child)
        try:
            out, _ = child.communicate(timeout=30)
        except subprocess.TimeoutExpired as late:
            # A program it started, which outlived it, holds the pipe open: what was read so far is all there is.
            out = late.output or b""
        why = f"it ran past {CHILD_TIMEOUT} s, and its process was ended"
    except BaseException:
        launch.stop(child)
        raise
    ran = Ran(printed=out.decode("utf-8", errors="replace").replace("\r\n", "\n"))
    try:
        lines = notes.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    asked_for = set(unit.ids)
    for line in lines:
        try:
            note = json.loads(line)
        except ValueError:
            continue  # a line the process was ended half-way through
        if note.get("kind") == ENDED:
            ran.ended = True
        elif note["case"] and note["test"] in asked_for:
            ran.notes.setdefault(note["test"], []).append(note)
        elif note["kind"] in LOOSE:
            # No test it was asked for: a setUpClass's failure, or a test its loader could not make from its id.
            ran.loose.append(note)
    if why or not ran.ended or child.returncode:
        # However its tests went, a process that did not end well is an error of the run, as unittest's would be.
        if why or not ran.ended:
            why = why or f"its process ended with exit {child.returncode} before it noted its end"
        else:
            why = f"its process noted its end, then ended with exit {child.returncode}"
        said = f"{why}\n\nIts process printed:\n{ran.printed}"
        ran.loose.append({"test": f"the process of {unit.ids[0]}", "kind": "error", "text": said})
        ran.printed = ""
    return ran


class Reported(Exception):
    """What stands for a failure a process reported, so that `result` takes it; its text is the process's own."""


class Holder:
    """What stands for something a process noted that is no test, a setUpClass for one, as unittest's own holder
    does: it has a name and an id, and no test is run under it."""

    failureException = AssertionError

    def __init__(self, description: str) -> None:
        self.description = description

    def id(self) -> str:
        return self.description

    def shortDescription(self) -> None:  # noqa: N802 - unittest's name
        return None

    def __str__(self) -> str:
        return self.description


def replay(case: unittest.TestCase, ran: Ran, result: unittest.TestResult) -> None:
    """Give `result` the test as its process noted it: its worst outcome, and the text of each failure."""
    notes = ran.notes.get(case.id(), [])
    if not notes and ran.ended:
        return  # never begun, as its class's setUpClass failed: unittest counts it nowhere
    result.startTest(case)
    kinds = [note["kind"] for note in notes if note["kind"] in KINDS]
    if not kinds:
        why = "its process began it and noted no end" if notes else "its process never noted it"
        given(result, "error", case, why, ran)
    else:
        worst = max(kinds, key=KINDS.index)
        texts = [note["text"] for note in notes if note["kind"] == worst]
        given(result, worst, case, "\n".join(texts), ran)
    result.stopTest(case)


def loose(note: dict, result: unittest.TestResult) -> None:
    """Give `result` what a process noted of no test, under a holder by its name."""
    given(result, note["kind"], Holder(note["test"]), note["text"], None)


def given(result: unittest.TestResult, kind: str, test: object, text: str, ran: Ran | None) -> None:
    """Give `result` one outcome of `kind` for `test`, a failure's text as the process gave it, with what the
    process printed once, after its first failure."""
    if kind == "pass":
        result.addSuccess(test)
    elif kind == "skip":
        result.addSkip(test, text)
    elif kind == "unexpected":
        result.addUnexpectedSuccess(test)
    else:
        if ran is not None and ran.printed and kind in ("failure", "error"):
            text = f"{text.rstrip()}\n\nIts process printed:\n{ran.printed}"
            ran.printed = ""
        err = (Reported, Reported(text), None)
        add, listing = {
            "expected": (result.addExpectedFailure, result.expectedFailures),
            "failure": (result.addFailure, result.failures),
            "error": (result.addError, result.errors),
        }[kind]
        add(test, err)
        # The text as the process gave it, in place of one that would name this stand-in.
        if listing and listing[-1][0] is test:
            listing[-1] = (test, text)


class Noted(unittest.TestResult):
    """A child's result: a line in its notes file for each test it begins and each outcome, as each comes, so that
    a process ended half-way leaves what it had done."""

    def __init__(self, notes: Path) -> None:
        super().__init__()
        self.file = notes.open("a", encoding="utf-8")

    def note(self, test: object, kind: str, text: str = "") -> None:
        # A subtest's note is its test's. unittest names no public type for a subtest: _SubTest has been its own
        # since Python 3.4.
        if isinstance(test, unittest.case._SubTest):
            test = test.test_case
        case = isinstance(test, unittest.TestCase)
        named = test.id() if case else str(test)
        self.file.write(json.dumps({"test": named, "kind": kind, "text": text, "case": case}) + "\n")
        self.file.flush()

    def startTest(self, test: unittest.TestCase) -> None:  # noqa: N802 - unittest's name
        super().startTest(test)
        self.note(test, STARTED)

    def addSuccess(self, test: unittest.TestCase) -> None:  # noqa: N802
        super().addSuccess(test)
        self.note(test, "pass")

    def addError(self, test: unittest.TestCase, err: object) -> None:  # noqa: N802
        super().addError(test, err)
        self.note(test, "error", self.errors[-1][1])

    def addFailure(self, test: unittest.TestCase, err: object) -> None:  # noqa: N802
        super().addFailure(test, err)
        self.note(test, "failure", self.failures[-1][1])

    def addSkip(self, test: unittest.TestCase, reason: str) -> None:  # noqa: N802
        super().addSkip(test, reason)
        # A subtest skipped is its test's skip: unittest then gives that test no success.
        self.note(test, "skip", reason)

    def addExpectedFailure(self, test: unittest.TestCase, err: object) -> None:  # noqa: N802
        super().addExpectedFailure(test, err)
        self.note(test, "expected", self.expectedFailures[-1][1])

    def addUnexpectedSuccess(self, test: unittest.TestCase) -> None:  # noqa: N802
        super().addUnexpectedSuccess(test)
        self.note(test, "unexpected")

    def addSubTest(self, test: unittest.TestCase, subtest: unittest.TestCase, err: object) -> None:  # noqa: N802
        super().addSubTest(test, subtest, err)
        if err is not None:
            failed = issubclass(err[0], test.failureException)
            kind, listing = ("failure", self.failures) if failed else ("error", self.errors)
            self.note(test, kind, f"{subtest}\n{listing[-1][1]}")


def child(top: str, asked: str, notes: str) -> int:
    """A process of a run: the tests `asked` names, imported from `top`, each noted in `notes` as it ends."""
    sys.path.insert(0, top)
    ids = json.loads(Path(asked).read_text(encoding="utf-8"))
    result = Noted(Path(notes))
    try:
        suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(test) for test in ids)
        suite.run(result)
        result.file.write(json.dumps({"kind": ENDED}) + "\n")
    finally:
        result.file.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    given_args = sys.argv[1:] if argv is None else argv
    if given_args[:1] == [CHILD] and len(given_args) == 4:
        return child(*given_args[1:])
    parser = argparse.ArgumentParser(prog="python tools/tooltest.py", description="the tools' tests, side by side")
    parser.add_argument("-s", dest="start", default="tools/tests", help="the folder to search (tools/tests)")
    parser.add_argument(
        "-p", dest="patterns", action="append", help="the files' names to match (test*.py); given again, each"
    )
    args = parser.parse_args(given_args)
    try:
        loader = unittest.TestLoader()
        suite = unittest.TestSuite(loader.discover(args.start, pattern) for pattern in args.patterns or ["test*.py"])
    except (ImportError, OSError) as error:
        print(f"tooltest: {args.start} cannot be searched for tests ({error})", file=sys.stderr)
        return 2
    result = unittest.TextTestRunner().run(Whole(suite))
    if not result.wasSuccessful():
        return 1
    return NO_TESTS_RAN if result.testsRun == 0 and not result.skipped else 0


if __name__ == "__main__":
    sys.exit(main())
