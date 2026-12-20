"""The tests of tools/council.py: the quick council, the full council's held rounds, and --show and --tally over
either form.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests -p test_council.py

A stand-in takes dispatch.run's place: it answers each seat as the test says, at once, and writes the record
dispatch would write into a run log in a temporary folder, which stands for the git directory. council.py reads
that log back through dispatch's own reader. No model run is spent.
"""

from __future__ import annotations

import concurrent.futures
import contextlib
import dataclasses
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import council  # noqa: E402
import dispatch  # noqa: E402
import gatelog  # noqa: E402

PICKS = {"claude": ("opus", "high"), "chatgpt": ("astra", "high"), "gemini": ("carbon", "medium")}
LOG = "o2-runs-2026-12.jsonl"
AT = "2026-12-20T10:{:02d}:{:02d}+0000"


def record(council_id: str, step: str, seat: str, vendor: str, output: str, *, status: str = "ok", end: int = 0):
    """A council run's record, as dispatch writes one: it ends `end` seconds past 10:00 and took 30 s."""
    return {
        "at": AT.format(end // 60, end % 60),
        "dispatch_id": f"{council_id}-{step}-{seat}",
        "kind": council.KIND,
        "vendor": vendor,
        "model": PICKS[vendor][0],
        "effort": PICKS[vendor][1],
        "status": status,
        "output": output if status == "ok" else "",
        "error": "" if status == "ok" else f"{status} here",
        "seconds": 30.0,
        "tags": {"council": council_id, "topic": "Which solver?", "step": step, "seat": seat},
    }


class Stand:
    """dispatch.run's stand-in. `status` maps a vendor to how its run ends, ok when unnamed; `barrier`, when
    given, is met by every call before it answers, so the test fails unless the calls run at the same time. A
    held run's record rides on the Run, as dispatch's does, for dispatch.release() to write; each call notes
    the steps of which the log held a record as it answered, an empty set when it held none, and what the lead
    had been told on stderr by then. `gate`, when given, holds the calls of seat `gated` until it is set."""

    def __init__(self, logs: Path, status=None, barrier=None, gate=None, gated="") -> None:
        self.logs, self.status, self.barrier = logs, status or {}, barrier
        self.gate, self.gated = gate, gated
        self.calls: list[dict] = []
        self.lock = threading.Lock()
        self.err = io.StringIO()

    def run(self, vendor, name, prompt, *, kind, effort="", tags=None, timeout=0, held=False, blind=False, **_):
        if self.barrier is not None:
            self.barrier.wait()
        if self.gate is not None and tags["seat"] == self.gated:
            self.gate.wait(10)
        status = self.status.get(vendor, "ok")
        step = tags["step"]
        output = {"vote": "RANKING: A > B > C\nREASON: r", "discuss": "STANCE: hold\nPOSITION: p"}.get(
            step, f"POSITION: the answer of {vendor}"
        )
        with self.lock:
            number = len(self.calls)
            logged = {
                json.loads(line)["tags"]["step"]
                for log in self.logs.glob("o2-runs*.jsonl")
                for line in log.read_text(encoding="utf-8").splitlines()
                if line.strip()
            }
            said = self.err.getvalue()
            call = {"vendor": vendor, "prompt": prompt, "tags": dict(tags), "held": held, "blind": blind}
            self.calls.append(call | {"logged": logged, "said": said})
            done = dispatch.Run(
                vendor,
                name,
                effort,
                status,
                output if status == "ok" else "",
                "" if status == "ok" else f"no answer in {timeout} s",
                12.5,
                f"run-{number}",
            )
            entry = {
                "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "dispatch_id": done.dispatch_id,
                "kind": kind,
                "vendor": vendor,
                "model": name,
                "effort": effort,
                "status": status,
                "output": done.output,
                "error": done.error,
                "seconds": done.seconds,
                "tags": dict(tags),
            }
            if held:
                done = dataclasses.replace(done, record=entry)
            else:
                with (self.logs / LOG).open("a", encoding="utf-8") as log:
                    log.write(json.dumps(entry) + "\n")
        return done


class Council(unittest.TestCase):
    """A run log in a temporary folder, and dispatch.run stood in for."""

    def setUp(self) -> None:
        self.logs = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.enterContext(mock.patch.object(gatelog, "log_dir", return_value=self.logs))

    def convene(self, stand: Stand, *, fast: bool = True) -> tuple[int, str]:
        out = io.StringIO()
        with mock.patch.object(dispatch, "run", stand.run), contextlib.redirect_stdout(out):
            with contextlib.redirect_stderr(stand.err):
                code = council.convene("Which solver?", "", PICKS, 5, fast=fast)
        return code, out.getvalue()

    def main(self, *args: str) -> tuple[int, str]:
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="\n")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = council.main(list(args))
            except SystemExit as stop:
                code = stop.code
        out.flush()
        return code, out.buffer.getvalue().decode("utf-8")

    def write(self, records: list[dict], name: str = LOG) -> None:
        with (self.logs / name).open("a", encoding="utf-8") as log:
            log.writelines(json.dumps(entry) + "\n" for entry in records)

    def full(self, council_id: str) -> list[dict]:
        """A full council's nine records, as a council before the quick form wrote them."""
        seats = council.drawn(council_id)
        outputs = {"propose": "POSITION: p", "discuss": "STANCE: revise\nPOSITION: q", "vote": "RANKING: B > A > C"}
        return [
            record(council_id, step, seat, vendor, outputs[step], end=60 * number + ord(seat))
            for number, step in enumerate(council.STEPS)
            for seat, vendor in seats.items()
        ]

    def quick(self, council_id: str, failed: tuple[str, ...] = ()) -> list[dict]:
        """A quick council's three records; the seats in `failed` timed out."""
        return [
            record(council_id, council.QUICK, seat, vendor, f"POSITION: {seat}'s", status=status, end=end)
            for end, (seat, vendor) in zip((40, 95, 70), council.drawn(council_id).items(), strict=True)
            for status in ["timeout" if seat in failed else "ok"]
        ]


class Quick(Council):
    """A quick council asks each vendor once, at once, and reports the answers it has."""

    def test_asks_one_seat_per_vendor_at_once_and_once_only(self) -> None:
        stand = Stand(self.logs, barrier=threading.Barrier(3, timeout=10))
        code, out = self.convene(stand)
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(call["vendor"] for call in stand.calls), sorted(council.VENDORS))
        self.assertEqual({call["tags"]["step"] for call in stand.calls}, {council.QUICK})
        self.assertEqual(sorted(call["tags"]["seat"] for call in stand.calls), list(council.SEATS))
        self.assertIn("3 of 3 seats answered", out)
        self.assertTrue(all(call["held"] for call in stand.calls))
        self.assertFalse(any(call["logged"] for call in stand.calls))
        self.assertEqual(len(dispatch.entries()), 3)

    def test_no_seat_sees_another_answer(self) -> None:
        stand = Stand(self.logs)
        self.convene(stand)
        for call in stand.calls:
            self.assertNotIn("the answer of", call["prompt"])
            self.assertNotIn("### Seat", call["prompt"])
            self.assertIn("ASSUMES:", call["prompt"])
            self.assertNotIn("then a vote", call["prompt"])

    def test_a_failed_seat_is_not_asked_again(self) -> None:
        stand = Stand(self.logs, status={"gemini": "failed"})
        code, out = self.convene(stand)
        self.assertEqual(len(stand.calls), 3)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"- NO ANSWER: Seat [ABC], gemini carbon at medium: failed: no answer in 5 s")

    def test_a_timed_out_seat_is_named_and_two_answers_are_used(self) -> None:
        stand = Stand(self.logs, status={"chatgpt": "timeout"})
        code, out = self.convene(stand)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(stand.calls), 3)
        self.assertRegex(out, r"- NO ANSWER: Seat [ABC], chatgpt astra at high: timeout: no answer in 5 s")
        self.assertIn("the answer of claude", out)
        self.assertIn("the answer of gemini", out)
        self.assertRegex(out, r"2 of 3 seats answered in 0 min \d+ s, 3 runs\.")
        self.assertNotIn("No quorum", out)

    def test_fewer_than_two_answers_is_no_quorum_and_starts_nothing(self) -> None:
        stand = Stand(self.logs, status={"chatgpt": "timeout", "gemini": "failed"})
        code, out = self.convene(stand)
        self.assertEqual(code, 1, out)
        self.assertEqual(len(stand.calls), 3)
        self.assertEqual({call["tags"]["step"] for call in stand.calls}, {council.QUICK})
        self.assertIn("1 of 3 seats answered", out)
        self.assertIn("No quorum", out)
        self.assertIn("No full council was started", out)

    def test_the_report_does_not_rest_on_the_log(self) -> None:
        stand = Stand(self.logs, status={"gemini": "timeout"})
        with mock.patch.object(dispatch, "release"), mock.patch.object(dispatch, "entries", side_effect=OSError):
            code, out = self.convene(stand)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"NO ANSWER: Seat [ABC], gemini carbon at medium: timeout: no answer in 5 s")
        self.assertRegex(out, r"2 of 3 seats answered in 0 min \d+ s, 3 runs\.")

    def test_a_round_cut_short_still_logs_the_answers_in_hand(self) -> None:
        # Every seat meets the barrier first, so each has begun before one is cut: a seat not yet begun when the
        # round ends is never asked, and has no record to keep.
        stand = Stand(self.logs, barrier=threading.Barrier(3, timeout=10))
        answer = stand.run

        def cut(vendor, *args, **kwargs):
            if vendor == "gemini":
                stand.barrier.wait()
                raise KeyboardInterrupt
            return answer(vendor, *args, **kwargs)

        stand.run = cut
        with self.assertRaises(KeyboardInterrupt):
            self.convene(stand)
        self.assertEqual(sorted(entry["vendor"] for entry in dispatch.entries()), ["chatgpt", "claude"])

    def test_no_answer_at_all_is_no_quorum(self) -> None:
        stand = Stand(self.logs, status=dict.fromkeys(council.VENDORS, "timeout"))
        with mock.patch.object(dispatch, "release"):
            code, out = self.convene(stand)
        self.assertEqual(code, 1, out)
        self.assertIn("0 of 3 seats answered", out)
        self.assertIn("No quorum", out)

    def test_quick_with_show_or_tally_is_refused(self) -> None:
        self.assertEqual(self.main("--quick", "--tally")[0], 2)
        self.assertEqual(self.main("--quick", "--show")[0], 2)


class Full(Council):
    """An ordinary council still sits its three rounds, and retries a failed run once; each round is held."""

    def test_three_rounds_and_one_retry(self) -> None:
        stand = Stand(self.logs)
        code, out = self.convene(stand, fast=False)
        self.assertEqual(code, 0, out)
        steps = [call["tags"]["step"] for call in stand.calls]
        self.assertEqual(sorted(steps), sorted(list(council.STEPS) * 3))
        self.assertIn("then a vote", stand.calls[0]["prompt"])
        self.assertIn("## Count", out)
        self.assertIn("9 runs.", out)
        stand = Stand(self.logs, status={"gemini": "failed"})
        self.convene(stand, fast=False)
        self.assertEqual([call["vendor"] for call in stand.calls].count("gemini"), 2)

    def test_two_councils_in_one_second_are_two(self) -> None:
        with mock.patch.object(council.time, "strftime", return_value="20261220-100000"):
            self.convene(Stand(self.logs), fast=False)
            self.convene(Stand(self.logs))
        held = council.councils()
        self.assertEqual(len(held), 2)
        self.assertEqual(sorted(council.quick(runs) for runs in held.values()), [False, True])

    def test_both_runs_of_a_retried_seat_are_logged(self) -> None:
        stand = Stand(self.logs, status={"gemini": "failed"})
        self.convene(stand, fast=False)
        logged = dispatch.entries()
        # Both of gemini's openings failed, so it sat out the reply and the vote: 4 + 2 + 2 runs.
        self.assertEqual(len(logged), len(stand.calls))
        self.assertEqual(len(logged), 8)
        self.assertEqual([(e["vendor"], e["status"]) for e in logged].count(("gemini", "failed")), 2)

    def test_no_seat_finds_a_record_of_its_council_in_the_log(self) -> None:
        stand = Stand(self.logs, barrier=threading.Barrier(3, timeout=10))
        code, out = self.convene(stand, fast=False)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(stand.calls), 9)
        self.assertTrue(all(call["held"] and call["blind"] for call in stand.calls))
        for call in stand.calls:
            # No round finds a record of its council: the vote cannot read which vendor holds a seat.
            self.assertEqual(call["logged"], set(), call["tags"])
        self.assertEqual(len(dispatch.entries()), 9)

    def test_the_lead_is_told_no_vendor_and_no_id_while_the_council_sits(self) -> None:
        stand = Stand(self.logs)
        self.convene(stand, fast=False)
        council_id = stand.calls[0]["tags"]["council"]
        for call in stand.calls:
            self.assertIn("seats A, B, C", call["said"])
            for name in (council_id, *council.VENDORS):
                self.assertNotIn(name, call["said"], call["tags"])
        # Once it has sat, the lead has the id and each seat's vendor.
        said = stand.err.getvalue()
        self.assertIn(f"council {council_id}: ", said)
        for seat, vendor in council.drawn(council_id).items():
            self.assertIn(f"{seat} {vendor} ", said)

    def test_a_council_that_did_not_sit_still_logs_its_runs(self) -> None:
        stand = Stand(self.logs, status={"chatgpt": "failed", "gemini": "timeout"})
        code, out = self.convene(stand, fast=False)
        self.assertEqual(code, 1, out)
        self.assertIn("did not sit", out)
        # chatgpt was asked twice; the timed-out gemini once.
        self.assertEqual(len(dispatch.entries()), len(stand.calls))
        self.assertEqual(len(stand.calls), 4)

    def test_a_blind_held_runs_stub_names_no_vendor_council_or_seat(self) -> None:
        # Through dispatch's own run(), its CLI stood in for at _attempt, as tests/test_dispatch.py does.
        inside = os.environ.pop(dispatch.INSIDE, None)
        self.addCleanup(lambda: inside is not None and os.environ.update({dispatch.INSIDE: inside}))
        answered = ("ok", "POSITION: p", "", {"total_tokens": 5}, "")
        with mock.patch.object(dispatch, "_version", return_value="stand-in 1.0"):
            with mock.patch.object(dispatch, "_attempt", return_value=answered):
                name = next(iter(dispatch.models()["chatgpt"]))
                tags = {"council": "20261220-100000-ab12", "topic": "Which solver?", "step": "vote", "seat": "B"}
                done = dispatch.run("chatgpt", name, "the prompt", kind=council.KIND, tags=tags, held=True, blind=True)
        (stub,) = dispatch.ended()
        self.assertEqual(set(stub), set(dispatch.STUB_KEYS))
        self.assertEqual((stub["vendor"], stub["model"], stub["status"], stub["tags"]), ("", "", "", {}))
        stubs = "".join(path.read_text(encoding="utf-8") for path in self.logs.glob("o2-held-*.jsonl"))
        for named in ("chatgpt", name, "20261220-100000-ab12", '"seat"'):
            self.assertNotIn(named, stubs)
        dispatch.release([done])
        (record,) = dispatch.entries()
        self.assertEqual((record["vendor"], record["tags"]), ("chatgpt", tags))

    def test_a_full_council_sat_now_reads_back_as_before(self) -> None:
        self.convene(Stand(self.logs), fast=False)
        code, out = self.main("--show")
        self.assertEqual(code, 0, out)
        self.assertNotIn("# Quick council", out)
        self.assertIn("## Opening positions", out)
        self.assertIn("(3 ballots counted)", out)
        self.assertRegex(out, r"The council sat in .*, 9 runs\.")
        code, out = self.main("--tally")
        self.assertEqual(code, 0, out)
        self.assertIn("ballots", out)
        self.assertNotIn("quick councils", out)

    def test_a_full_round_cut_short_logs_the_runs_in_hand(self) -> None:
        # Cut in the reply round, once every seat of it has begun: the openings and two replies are kept.
        stand = Stand(self.logs, barrier=threading.Barrier(3, timeout=10))
        answer = stand.run

        def cut(vendor, *args, **kwargs):
            if vendor == "gemini" and kwargs["tags"]["step"] == "discuss":
                stand.barrier.wait()
                raise KeyboardInterrupt
            return answer(vendor, *args, **kwargs)

        stand.run = cut
        with self.assertRaises(KeyboardInterrupt):
            self.convene(stand, fast=False)
        steps = sorted(entry["tags"]["step"] for entry in dispatch.entries())
        self.assertEqual(steps, ["discuss"] * 2 + ["propose"] * 3)

    def cut(self, when: str, putting: bool) -> None:
        """Sit a full council whose first round is cut, seat C still answering, once seats A and B have ended:
        while the seats are put to, the third one started, when `putting`; else in the wait for the last seat,
        as a second Ctrl+C cuts it. The log is checked by `when` at the cut, then once seat C has ended."""
        gate = threading.Event()
        stand = Stand(self.logs, gate=gate, gated="C")
        pools, put = [], []

        class Cut(council.ThreadPoolExecutor):
            def submit(self, fn, *args, **kwargs):
                future = super().submit(fn, *args, **kwargs)
                pools[:] = [self]
                put.append(future)
                if len(put) < 3:
                    return future
                deadline = time.monotonic() + 10
                while sum(one.done() for one in put) < 2 and time.monotonic() < deadline:
                    waiting = [one for one in put if not one.done()]
                    concurrent.futures.wait(waiting, timeout=1, return_when=concurrent.futures.FIRST_COMPLETED)
                if putting:
                    raise KeyboardInterrupt
                future.result = mock.Mock(side_effect=KeyboardInterrupt)
                return future

            def __exit__(self, *exc):
                self.shutdown(wait=False)
                return False

        # The outer stand-in outlives convene's own, so seat C's call never reaches dispatch.
        with mock.patch.object(dispatch, "run", stand.run):
            try:
                with mock.patch.object(council, "ThreadPoolExecutor", Cut), self.assertRaises(KeyboardInterrupt):
                    self.convene(stand, fast=False)
                self.assertEqual(sorted(entry["tags"]["seat"] for entry in dispatch.entries()), list(when))
            finally:
                gate.set()
                # Joining the pool's threads waits for each seat's done-callback too, which may release the round.
                pools[0].shutdown(wait=True)
        self.assertEqual(sorted(entry["tags"]["seat"] for entry in dispatch.entries()), ["A", "B", "C"])

    def test_a_round_whose_wait_is_cut_is_released_once_its_last_seat_has_ended(self) -> None:
        self.cut("", putting=False)

    def test_a_round_cut_while_its_seats_are_put_to_loses_no_record(self) -> None:
        # Seat C was started but never counted: A and B are released once they have ended, and C writes its own.
        self.cut("AB", putting=True)


class Show(Council):
    """--show reads either form back from the log, the records written before the quick form among them."""

    def test_a_full_council_reads_as_before(self) -> None:
        self.write(self.full("20261206-180943"))
        code, out = self.main("--show", "20261206-180943")
        self.assertEqual(code, 0, out)
        self.assertIn("# Council 20261206-180943", out)
        self.assertIn("## Opening positions", out)
        self.assertIn("First: Seat B", out)
        self.assertIn("(3 ballots counted)", out)
        self.assertIn("The council sat in 2 min 32 s, 9 runs.", out)

    def test_a_quick_council_reads_back(self) -> None:
        self.write(self.full("20261206-180943"))
        self.write(self.quick("20261220-100000-ab12", failed=("C",)))
        code, out = self.main("--show", "20261220-100000-ab12")
        self.assertEqual(code, 0, out)
        self.assertIn("# Quick council 20261220-100000-ab12", out)
        self.assertRegex(out, r"- NO ANSWER: Seat C, \w+ \w+ at \w+: timeout: timeout here")
        self.assertIn("2 of 3 seats answered in 1 min 25 s, 3 runs.", out)
        self.assertNotIn("## Count", out)
        self.assertEqual(self.main("--show")[1], out)

    def test_a_seat_with_no_record_is_named_by_its_drawn_vendor(self) -> None:
        records = self.quick("20261220-100000-ab12")[:2]
        self.write(records)
        _, out = self.main("--show", "20261220-100000-ab12")
        vendor = council.drawn("20261220-100000-ab12")["C"]
        self.assertIn(f"- NO ANSWER: Seat C, {vendor}: no run of it is in the log", out)
        self.assertIn("2 of 3 seats answered in 1 min 25 s, 2 runs, by the runs the log holds: none of seat C.", out)

    def test_a_record_in_two_files_is_one_run(self) -> None:
        records = self.quick("20261220-100000-ab12", failed=("C",))
        self.write(records)
        self.write(records[2:], name="o2-runs.jsonl")
        _, out = self.main("--show", "20261220-100000-ab12")
        self.assertIn(", 3 runs.", out)
        self.assertEqual(out.count("NO ANSWER"), 1)


class Tally(Council):
    """--tally keeps a quick council out of every ballot, stance and count figure."""

    def test_quick_runs_have_a_line_of_their_own(self) -> None:
        self.write(self.full("20261206-180943"))
        _, before = self.main("--tally")
        self.write(self.quick("20261220-100000-ab12", failed=("C",)))
        code, after = self.main("--tally")
        self.assertEqual(code, 0, after)
        quick = [line for line in after.splitlines() if "quick councils" in line]
        self.assertEqual(len(quick), 3)
        self.assertEqual([line for line in after.splitlines() if "quick councils" not in line], before.splitlines())
        failed = council.drawn("20261220-100000-ab12")["C"]
        lines = after.splitlines()
        for number, line in enumerate(lines):
            if "quick councils" in line:
                header = next(lines[up] for up in range(number, -1, -1) if not lines[up].startswith(" "))
                runs = "runs 1, failed 1" if header.startswith(f"{failed} ") else "runs 1, failed 0"
                self.assertIn(f"quick councils 1, {runs}", line)

    def test_a_log_of_quick_councils_alone(self) -> None:
        self.write(self.quick("20261220-100000-ab12"))
        code, out = self.main("--tally")
        self.assertEqual(code, 0, out)
        self.assertNotIn("no council has sat yet", out)
        self.assertNotIn("ballots", out)
        self.assertNotIn("count:", out)
        self.assertEqual(out.count("quick councils 1, runs 1, failed 0"), 3)


if __name__ == "__main__":
    unittest.main()
