"""The tests of tools/issue.py's ready view: `--ready` lists every ready issue, past gh's default page of 30, and
says when the view may have been cut.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test runs issue.py's own main() with issue.gh replaced by a stand-in that answers the ready view as gh
2.106.0 does: newest first, as many as its `--limit` asks for, and 30 when it is given none. Nothing asks gh, and
no credential is used.
"""

from __future__ import annotations

import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import issue  # noqa: E402
import launch  # noqa: E402 - on the path issue.py sets

# The number of issues `gh issue list` gives when it is given no `--limit`.
PAGE = 30


class Desk:
    """A stand-in for issue.gh that holds `count` ready issues and answers only the ready view."""

    def __init__(self, count: int) -> None:
        self.numbers = list(range(count, 0, -1))
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, *args: str, **given: object) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        if list(args[: len(issue.READY)]) != issue.READY:
            raise AssertionError(f"the stand-in gh was asked something it does not answer: {args}")
        rest = list(args[len(issue.READY) :])
        limit = PAGE
        if "--limit" in rest:
            limit = int(rest[rest.index("--limit") + 1])
        rows = "".join(f"{number}\tOPEN\tIssue {number}\tharness\n" for number in self.numbers[:limit])
        return subprocess.CompletedProcess(["gh", *args], 0, rows, "")


def text_stream() -> io.TextIOWrapper:
    """A text stream over bytes, as a terminal's is: main() sets its encoding, which a StringIO cannot take."""
    return io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="\n")


def ready(gh: object) -> tuple[int, str, str]:
    """What `issue.py --ready` returns with `gh` standing in for issue.gh, and what it printed to each stream."""
    out, err = text_stream(), text_stream()
    with mock.patch.object(issue, "gh", gh), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = issue.main(["--ready"])
    out.flush()
    err.flush()
    return code, out.buffer.getvalue().decode("utf-8"), err.buffer.getvalue().decode("utf-8")


def numbers(printed: str) -> list[int]:
    """The number of each issue printed, in order."""
    return [int(line.split("\t", 1)[0]) for line in printed.splitlines()]


class Ready(unittest.TestCase):
    def test_the_stand_in_cuts_the_view_at_gh_s_default_page(self) -> None:
        desk = Desk(PAGE + 15)
        self.assertEqual(len(desk(*issue.READY).stdout.splitlines()), PAGE)

    def test_more_ready_issues_than_gh_s_default_page_are_all_listed_once(self) -> None:
        desk = Desk(PAGE + 15)
        code, out, err = ready(desk)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(numbers(out), desk.numbers)
        self.assertEqual(len(desk.calls), 1)

    def test_the_view_asks_for_the_number_issue_py_holds(self) -> None:
        desk = Desk(3)
        ready(desk)
        (call,) = desk.calls
        self.assertEqual(call[call.index("--limit") + 1], str(issue.MOST_READY))

    def test_a_view_as_long_as_it_asked_for_is_said_to_be_maybe_cut_and_exits_1(self) -> None:
        desk = Desk(8)
        with mock.patch.object(issue, "MOST_READY", 5):
            code, out, err = ready(desk)
        self.assertEqual(code, 1)
        self.assertEqual(numbers(out), desk.numbers[:5])
        self.assertIn("may have been cut", err)

    def test_a_view_one_short_of_what_it_asked_for_is_whole(self) -> None:
        with mock.patch.object(issue, "MOST_READY", 5):
            code, _, err = ready(Desk(4))
        self.assertEqual((code, err), (0, ""))

    def test_what_a_gh_that_succeeded_wrote_to_stderr_is_shown(self) -> None:
        def noted(*args: str, **given: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(["gh", *args], 0, "1\tOPEN\tIssue 1\tharness\n", "a note from gh\n")

        code, out, err = ready(noted)
        self.assertEqual((code, numbers(out)), (0, [1]))
        self.assertIn("a note from gh", err)

    def test_a_failed_gh_exits_2_and_shows_why(self) -> None:
        def failed(*args: str, **given: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(["gh", *args], 1, "", "gh failed\n")

        code, _, err = ready(failed)
        self.assertEqual(code, 2)
        self.assertIn("gh failed", err)


class Shown(unittest.TestCase):
    """gh(show=True) leaves gh's streams to the terminal off Windows, as it did, and on Windows prints them once gh
    ends, since a stream left to gh there would go to a console no one sees. gh is a stand-in."""

    def shown(self, windows: bool) -> tuple[dict, str, str]:
        done = subprocess.CompletedProcess([], 0, "said\n", "warned\n")
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(launch, "WINDOWS", windows),
            mock.patch.object(issue.shutil, "which", return_value="gh"),
            mock.patch.object(launch.subprocess, "run", return_value=done) as run,
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            self.assertIs(issue.gh("issue", "list", show=True), done)
        return run.call_args.kwargs, out.getvalue(), err.getvalue()

    def test_off_windows_the_streams_are_the_terminals(self) -> None:
        given, out, err = self.shown(windows=False)
        self.assertIs(given["capture_output"], False)
        self.assertNotIn("creationflags", given)
        self.assertEqual((out, err), ("", ""))

    def test_on_windows_they_are_printed_once_gh_ends(self) -> None:
        given, out, err = self.shown(windows=True)
        self.assertIs(given["capture_output"], True)
        self.assertEqual((out, err), ("said\n", "warned\n"))


if __name__ == "__main__":
    unittest.main()
