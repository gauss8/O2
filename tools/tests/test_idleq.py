"""The tests of tools/idleq.py's run limits: a failed attempt spends a run, a resume keeps the count, and a batch
whose runs or time are spent starts nothing. And of `--wait`: a message's record moves the due time on.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test runs the batch itself, start() and resume(), in a temporary folder that stands for the repository, with
stand-ins for the clock, the model runs, gh and the tree, passed through idleq.Means. The real dispatch.run and gh
are replaced by stand-ins that fail the test if they are reached: no model run is spent and no credential is used.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import dispatch  # noqa: E402
import idleq  # noqa: E402
import issue  # noqa: E402
import review  # noqa: E402

DEV = "dev"
TREE = "a" * 40
# The statuses dispatch.run gives a run that did not finish, besides `stopped`, which a stop gives.
UNFINISHED = ("failed", "timeout", "missing", "refused")
# The batch's means, taken before a test puts a guard in its place: idleq reaching for Means() on its own would
# take the real clock, model runs and gh.
MEANS = idleq.Means
# A report in the tracer brief's shape, for the assignment every row here is given.
REPORT = """\
```text
Assignment: callers

Evidence: none

Decision: none

Unread: none

Fault: none
```"""


class Clock:
    """A monotonic clock that moves only when a stand-in run says so."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Desk:
    """A stand-in for gh: each issue open, ready and filed by the dev, and the dev able to write."""

    def __init__(self, numbers: list[int]) -> None:
        self.numbers = numbers

    def __call__(self, *args: str) -> str:
        if list(args[:2]) == ["issue", "view"]:
            number = int(args[2])
            held = {"state": "OPEN", "author": {"login": DEV}, "labels": [], "title": f"Issue {number}"}
            held |= {"body": f"The body of {number}.", "url": f"https://example.invalid/issues/{number}"}
            return json.dumps(held)
        if list(args) == idleq.WHO:
            return json.dumps({"data": {"viewer": {"login": DEV}, "repository": {"viewerPermission": "ADMIN"}}})
        if list(args[: len(issue.READY)]) == issue.READY:
            return json.dumps([{"number": number} for number in self.numbers])
        raise AssertionError(f"the stand-in gh was asked something it does not answer: {args}")


class Runs:
    """A stand-in for dispatch.run that ends each run as its script says, in order, and moves the clock.

    `ok` returns a report that counts; one of UNFINISHED a run that ended with that status of dispatch.run's;
    `garbled` a run whose answer is no report; `raise` a launch that raised. Every call is recorded before
    anything else, one the script did not expect among them: idleq takes a run that raised for a failed attempt,
    so a test sees an unexpected launch in `calls`, never in what was raised. `during` is called inside each
    run, while its attempt is saved as active.
    """

    def __init__(self, clock: Clock, script: list[str], seconds: float = 30.0) -> None:
        self.clock, self.script, self.seconds = clock, list(script), seconds
        self.calls: list[dict] = []
        self.during = lambda: None

    def __call__(self, vendor: str, name: str, prompt: str, **given: object) -> dispatch.Run:
        self.calls.append({"vendor": vendor, "timeout": given.get("timeout")})
        if not self.script:
            raise AssertionError("a run was launched that the test did not expect")
        self.during()
        self.clock.now += self.seconds
        how = self.script.pop(0)
        if how == "raise":
            raise RuntimeError("the stand-in launch raised")
        if how in UNFINISHED:
            return dispatch.Run(vendor, "stand-in-model", "high", how, "", "it did not finish", self.seconds)
        output = {"ok": REPORT, "garbled": "no report here"}[how]
        return dispatch.Run(vendor, "stand-in-model", "high", "ok", output, "", self.seconds)


def unreachable(*args: object, **kwargs: object) -> None:
    raise AssertionError("a test reached the real gh, the real dispatch.run or Means' own defaults")


class Batch(unittest.TestCase):
    """A batch worked against stand-ins, its files kept in a temporary folder in place of local/idleq/."""

    def setUp(self) -> None:
        inside = os.environ.pop(dispatch.INSIDE, None)
        if inside is not None:
            self.addCleanup(os.environ.__setitem__, dispatch.INSIDE, inside)
        folder = self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        self.root = Path(folder).resolve()
        self.enterContext(mock.patch.object(idleq, "ROOT", self.root))
        self.assertTrue(idleq.home().is_relative_to(self.root))
        tier, _ = review.brief(idleq.BRIEF)
        table = {"tier": {tier: {"claude": "big"}}, "claude": {"big": "stand-in-model"}}
        self.enterContext(mock.patch.object(dispatch, "models", return_value=table))
        # The tree and the instruction files are stood in for, so that no git command reads this checkout.
        self.enterContext(mock.patch.object(review, "paths_of", return_value=["tools/idleq.py"]))
        self.enterContext(mock.patch.object(idleq, "instruction_files", return_value=["AGENTS.md"]))
        self.enterContext(mock.patch.object(issue, "gh", side_effect=unreachable))
        self.enterContext(mock.patch.object(dispatch, "run", side_effect=unreachable))
        self.enterContext(mock.patch.object(idleq, "Means", side_effect=unreachable))
        self.clock = Clock()

    def means(self, runs: Runs, numbers: list[int]) -> idleq.Means:
        return MEANS(
            clock=self.clock, run=runs, asked=Desk(numbers), tree=lambda: TREE, wall=self.clock, sleep=lambda _: None
        )

    def plan(self, minutes: int, runs: int, numbers: list[int]) -> str:
        path = self.root / "plan.txt"
        rows = "".join(f"#{number} callers claude\n" for number in numbers)
        path.write_text(f"Minutes: {minutes}\nRuns: {runs}\n\n{rows}", encoding="utf-8")
        return str(path)

    def start(self, minutes: int, runs: int, numbers: list[int], runner: Runs | list[str]) -> tuple[dict, Runs]:
        runner = runner if isinstance(runner, Runs) else Runs(self.clock, runner)
        with contextlib.redirect_stdout(io.StringIO()):
            code = idleq.start(self.plan(minutes, runs, numbers), self.means(runner, numbers))
        self.assertEqual(code, 0)
        return idleq.load(), runner

    def resume(self, numbers: list[int], script: list[str]) -> tuple[dict, Runs]:
        runner = Runs(self.clock, script)
        with contextlib.redirect_stdout(io.StringIO()):
            code = idleq.resume(self.means(runner, numbers))
        self.assertEqual(code, 0)
        return idleq.load(), runner

    def test_every_kind_of_failed_attempt_spends_a_run(self) -> None:
        for how in (*UNFINISHED, "garbled", "raise"):
            with self.subTest(how=how):
                state, runner = self.start(90, 5, [501], [how])
                self.assertEqual(len(runner.calls), 1)
                self.assertEqual(state["spent"]["runs"], 1)
                row = state["rows"][0]
                self.assertEqual(row["status"], idleq.FAILED)
                self.assertEqual([attempt["status"] for attempt in row["attempts"]], [idleq.FAILED])

    def test_failed_attempts_reach_the_run_limit_and_the_next_row_is_not_launched(self) -> None:
        state, runner = self.start(90, 2, [501, 502, 503], ["failed", "raise"])
        self.assertEqual(len(runner.calls), 2)
        self.assertEqual(state["spent"]["runs"], 2)
        self.assertEqual(state["spent"]["seconds"], 2 * runner.seconds)
        self.assertEqual(state["ended"], "the run limit was reached")
        self.assertEqual([row["status"] for row in state["rows"]], [idleq.FAILED, idleq.FAILED, idleq.WAITING])
        self.assertEqual(state["rows"][2]["attempts"], [])

    def test_a_resume_keeps_the_count_and_a_second_try_spends_its_own_run(self) -> None:
        state, runner = self.start(90, 3, [501, 502], ["failed", "ok"])
        self.assertEqual(state["spent"]["runs"], 2)
        self.assertEqual(state["spent"]["seconds"], 2 * runner.seconds)
        state, runner = self.resume([501, 502], ["ok"])
        self.assertEqual(len(runner.calls), 1)
        self.assertEqual(state["spent"]["runs"], 3)
        self.assertEqual(state["spent"]["seconds"], 3 * runner.seconds)
        first, second = state["rows"]
        self.assertEqual([attempt["n"] for attempt in first["attempts"]], [1, 3])
        self.assertEqual([attempt["status"] for attempt in first["attempts"]], [idleq.FAILED, idleq.DONE])
        self.assertEqual([attempt["n"] for attempt in second["attempts"]], [2])
        self.assertEqual(second["status"], idleq.DONE)

    def test_a_resume_after_a_batch_cut_short_mid_run_charges_that_run(self) -> None:
        kept = self.root / "cut-short.json"
        runner = Runs(self.clock, ["timeout"])
        runner.during = lambda: shutil.copyfile(idleq.home() / idleq.STATE, kept)
        self.start(90, 2, [501], runner)
        # The machine restarted while the run was active: what was saved then is all that is kept.
        shutil.copyfile(kept, idleq.home() / idleq.STATE)
        cut = idleq.load()
        self.assertEqual(cut["spent"]["runs"], 1)
        self.assertEqual(cut["rows"][0]["attempts"][0]["status"], idleq.RUNNING)
        granted = cut["rows"][0]["attempts"][0]["granted"]
        state, runner = self.resume([501], ["ok"])
        self.assertEqual(len(runner.calls), 1)
        self.assertEqual(state["spent"]["runs"], 2)
        self.assertEqual(state["spent"]["seconds"], cut["spent"]["seconds"] + granted + runner.seconds)
        first, second = state["rows"][0]["attempts"]
        self.assertEqual((first["n"], first["status"]), (1, idleq.FAILED))
        self.assertEqual(first["why"], "the batch was cut short while it ran")
        self.assertEqual((second["n"], second["status"]), (2, idleq.DONE))

    def test_a_batch_whose_runs_are_spent_starts_nothing_on_resume(self) -> None:
        state, _ = self.start(90, 1, [501, 502], ["failed"])
        self.assertEqual(state["ended"], "the run limit was reached")
        seconds = state["spent"]["seconds"]
        for _ in range(2):
            state, runner = self.resume([501, 502], [])
            self.assertEqual(runner.calls, [])
            self.assertEqual(state["spent"]["runs"], 1)
            self.assertEqual(state["spent"]["seconds"], seconds)
            self.assertEqual(state["ended"], "the run limit was reached")
            self.assertEqual([len(row["attempts"]) for row in state["rows"]], [1, 0])

    def test_a_batch_whose_time_is_spent_starts_nothing_on_resume(self) -> None:
        runner = Runs(self.clock, ["failed"], seconds=2 * 60 - idleq.LEAST + 1)
        state, _ = self.start(2, 5, [501, 502], runner)
        self.assertEqual(len(runner.calls), 1)
        self.assertEqual(state["ended"], "the time limit was reached")
        self.assertLessEqual(runner.calls[0]["timeout"], 2 * 60)
        state, runner = self.resume([501, 502], [])
        self.assertEqual(runner.calls, [])
        self.assertEqual(state["spent"]["runs"], 1)
        self.assertEqual(state["spent"]["seconds"], 2 * 60 - idleq.LEAST + 1)
        self.assertEqual(state["ended"], "the time limit was reached")


class Wait(unittest.TestCase):
    """`--wait` against a made-up session log and a stand-in wall clock, its due mark kept in a temporary folder."""

    SESSION = "the-session"
    START = 100_000.0

    def due_at(self, records: list[dict]) -> float:
        """The wall-clock time `--wait` finds a start due, waiting from START on a session that made `records`."""
        clock = Clock()
        clock.now = self.START

        def sleep(seconds: float) -> None:
            clock.now += seconds

        means = idleq.Means(clock=clock, run=unreachable, asked=unreachable, tree=unreachable, wall=clock, sleep=sleep)
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        with (
            mock.patch.object(idleq, "period_home", lambda: home),
            mock.patch.object(idleq, "switched_on", lambda: "Minutes: 60\nRuns: 5\n"),
            mock.patch.object(idleq.gatelog, "who", lambda: {"tool": "claude", "session": self.SESSION}),
            mock.patch.object(idleq.gatelog, "entries", lambda *_: records),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(idleq.wait(means), 0)
        at, by = (home / idleq.DUE).read_text(encoding="utf-8").split()
        self.assertEqual(by, self.SESSION)
        return float(at)

    def test_the_quiet_counts_from_a_message_made_after_the_last_call(self) -> None:
        call = {"kind": "tool", "phase": "end", "session": self.SESSION, "t": self.START}
        before = self.due_at([call])
        self.assertEqual(before, self.START + idleq.IDLE_AFTER)
        for after in (10 * 60, idleq.IDLE_AFTER - 10 * 60):
            with self.subTest(minutes_after_the_call=after // 60):
                prompt = {"kind": "prompt", "session": self.SESSION, "agent": "", "t": self.START + after}
                self.assertEqual(self.due_at([call, prompt]), before + after)

    def test_another_sessions_message_moves_nothing(self) -> None:
        call = {"kind": "tool", "phase": "end", "session": self.SESSION, "t": self.START}
        prompt = {"kind": "prompt", "session": "another", "agent": "", "t": self.START + 20 * 60}
        self.assertEqual(self.due_at([call, prompt]), self.START + idleq.IDLE_AFTER)


class Spent(unittest.TestCase):
    """The period's run limit counts a run that ended and is held, from its stub, and counts it once released."""

    def test_a_held_run_counts_as_it_ends_and_once_after_its_record_is_written(self) -> None:
        logs = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, logs, True)
        start = 1_800_000_000.0
        period = {"spans": [(start, None)]}
        at = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(start + 60))
        stub = {"at": at, "dispatch_id": "held-1", "kind": "review", "vendor": "chatgpt", "seconds": 30.0}
        before = {**stub, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(start - 3600))}
        with (
            mock.patch.object(idleq.gatelog, "log_dir", return_value=logs),
            mock.patch.object(idleq.gatelog, "entries", lambda *_: []),
        ):
            self.assertEqual(idleq.runs_spent(period, start + 120), 0)
            held = logs / dispatch.STUBS.format(month="2027-01")
            lines = [json.dumps(stub), json.dumps({**before, "dispatch_id": "earlier"})]
            held.write_text("\n".join(lines) + "\n", encoding="utf-8")
            self.assertEqual(idleq.runs_spent(period, start + 120), 1)
            # Released: its record is in the run log, with the same id and time, and the run is counted once.
            record = json.dumps({**stub, "output": "it"}) + "\n"
            (logs / dispatch.NAME.format(month="2027-01")).write_text(record, encoding="utf-8")
            self.assertEqual(idleq.runs_spent(period, start + 120), 1)


if __name__ == "__main__":
    unittest.main()
