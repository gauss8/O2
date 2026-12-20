"""The tests of tools/council.py: the quick council, and --show and --tally over either form.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests -p test_council.py

A stand-in takes dispatch.run's place: it answers each seat as the test says, at once, and writes the record
dispatch would write into a run log in a temporary folder, which stands for the git directory. council.py reads
that log back through dispatch's own reader. No model run is spent.
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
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
    whether the log held any record as it answered."""

    def __init__(self, logs: Path, status=None, barrier=None) -> None:
        self.logs, self.status, self.barrier = logs, status or {}, barrier
        self.calls: list[dict] = []
        self.lock = threading.Lock()

    def run(self, vendor, name, prompt, *, kind, effort="", tags=None, timeout=0, held=False, **_):
        if self.barrier is not None:
            self.barrier.wait()
        status = self.status.get(vendor, "ok")
        step = tags["step"]
        output = {"vote": "RANKING: A > B > C\nREASON: r", "discuss": "STANCE: hold\nPOSITION: p"}.get(
            step, f"POSITION: the answer of {vendor}"
        )
        with self.lock:
            number = len(self.calls)
            logged = any(log.read_text(encoding="utf-8").strip() for log in self.logs.glob("o2-runs*.jsonl"))
            self.calls.append({"vendor": vendor, "prompt": prompt, "tags": dict(tags), "held": held, "logged": logged})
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
                return dataclasses.replace(done, record=entry)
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
            with contextlib.redirect_stderr(io.StringIO()):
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
    """An ordinary council still sits its three rounds, and retries a failed run once."""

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
