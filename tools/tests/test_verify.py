"""The tests of tools/verify.py's tooltest step: the tools' tests are found by name, not by a list, and a run
that finds none fails verify.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

The step's own command runs for real, through verify's own _commands(), on a scratch folder of tests in place of
tools/tests: one holding a test file, and one holding none. Its output is captured, so the suite's stays clean.
"""

from __future__ import annotations

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import verify  # noqa: E402

A_TEST = """import unittest


class Found(unittest.TestCase):
    def test_found(self) -> None:
        pass
"""


def tooltest_on(folder: Path) -> list[str]:
    """verify's tooltest command, with `folder` in place of tools/tests."""
    (commands,) = [commands for name, commands in verify.STEPS if name == verify.TOOLTEST]
    (command,) = commands
    start = command.index("-s") + 1
    return [*command[:start], str(folder), *command[start + 1 :]]


def run_step(command: list[str]) -> tuple[int, str, str]:
    """What verify's _commands() returns for the tooltest step, what it printed, and what the command printed."""
    ran: list[subprocess.CompletedProcess[str]] = []
    real = subprocess.run

    def captured(*args: object, **given: object) -> subprocess.CompletedProcess[str]:
        done = real(*args, **given, capture_output=True, text=True)
        ran.append(done)
        return done

    out = io.StringIO()
    with mock.patch.object(verify.subprocess, "run", captured), contextlib.redirect_stdout(out):
        code = verify._commands(verify.TOOLTEST, [command], verify.pins.environment())
    child = "".join(done.stdout + done.stderr for done in ran)
    return code, out.getvalue(), child


class Tooltest(unittest.TestCase):
    def test_a_test_file_is_found_by_its_name_and_counted(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "test_found.py").write_text(A_TEST, encoding="utf-8")
            code, said, child = run_step(tooltest_on(Path(folder)))
        self.assertEqual((code, said), (0, ""))
        self.assertIn("Ran 1 test", child)

    def test_a_run_that_finds_no_test_fails_and_says_so(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "found_by_no_name.py").write_text(A_TEST, encoding="utf-8")
            code, said, child = run_step(tooltest_on(Path(folder)))
        self.assertEqual(code, verify.NO_TESTS_RAN)
        self.assertIn("NO TESTS RAN", child)
        self.assertIn(f"FAILED: {verify.TOOLTEST} (exit {verify.NO_TESTS_RAN})", said)
        self.assertIn("it found no test", said)

    def test_a_python_whose_unittest_passes_an_empty_run_is_refused_before_it_runs(self) -> None:
        out = io.StringIO()
        with (
            mock.patch.object(verify, "FINDS_NONE", (sys.version_info.major + 1, 0)),
            mock.patch.object(verify.subprocess, "run") as run,
            contextlib.redirect_stdout(out),
        ):
            code = verify._commands(verify.TOOLTEST, [["python", "-m", "unittest"]], {"PATH": ""})
        self.assertEqual(code, 1)
        run.assert_not_called()
        self.assertIn("passes a run that found no test", out.getvalue())

    def test_another_step_s_exit_5_is_not_read_as_no_test(self) -> None:
        out = io.StringIO()
        done = subprocess.CompletedProcess(["cargo"], verify.NO_TESTS_RAN)
        with mock.patch.object(verify.subprocess, "run", return_value=done), contextlib.redirect_stdout(out):
            code = verify._commands("fmt", [["cargo", "fmt"]], {"PATH": ""})
        self.assertEqual(code, verify.NO_TESTS_RAN)
        self.assertNotIn("found no test", out.getvalue())


if __name__ == "__main__":
    unittest.main()
