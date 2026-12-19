"""The tests of tools/review.py's tally and the lead's records: distinct defects, credit, attempts and time.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test writes a review log and a run log by hand in a temporary folder, which stands for the git directory,
and reads them through review.py's own functions and main(). No model run is spent and no repository is made:
every record command here names its review with --review.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import dispatch  # noqa: E402
import gatelog  # noqa: E402
import review  # noqa: E402

DAY = "2026-06-01T12:00:{:02d}+0000"
PATH = "tools/sample.py"


def finding(review_id: str, n: int, vendor: str, line: int, claim: str, path: str = PATH, round_: int = 1) -> dict:
    """A `finding` record of the review log, as review.read() writes one."""
    return {
        "at": DAY.format(0),
        "kind": "finding",
        "review": review_id,
        "author": "claude",
        "n": n,
        "path": path,
        "line": line,
        "claim": claim,
        "fails": "it fails",
        "vendor": vendor,
        "model": f"{vendor}-model",
        "brief": review.BUG,
        "round": round_,
        "seconds": 1.0,
    }


def reading(
    review_id: str, vendor: str, status: str = "ok", round_: int = 1, runs: list[str] | None = None, findings: int = 0
) -> dict:
    """A `reading` record; with `runs` None it is an older one, written before readings named their attempts.

    It gives no seconds, so an older one is joined to its attempt by its reader, round and status alone.
    """
    record = {
        "at": DAY.format(0),
        "kind": "reading",
        "review": review_id,
        "author": "claude",
        "vendor": vendor,
        "model": f"{vendor}-model",
        "brief": review.BUG,
        "round": round_,
        "status": status,
        "findings": findings,
    }
    if runs is not None:
        record |= {"runs": runs, "issue": 7, "branch": "7-sample"}
    return record


def outcome(review_id: str, n: int, ended: str) -> dict:
    return {"at": DAY.format(0), "kind": "outcome", "review": review_id, "author": "claude", "n": n, "outcome": ended}


def run(review_id: str, vendor: str, start: int, end: int, status: str = "ok", prompt: str = "p", **more: str) -> dict:
    """A run of the run log, tagged as review.read() tags one: it ran from `start` to `end` seconds past noon."""
    return {
        "at": DAY.format(end),
        "kind": "review",
        "vendor": vendor,
        "model": f"{vendor}-model",
        "status": status,
        "seconds": float(end - start),
        "tags": {"review": review_id, "round": more.pop("round", "1"), "brief": review.BUG},
        "prompt": prompt,
        **more,
    }


class Tally(unittest.TestCase):
    """A review log and a run log in a temporary folder, read by review.py."""

    def setUp(self) -> None:
        self.logs = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.enterContext(mock.patch.object(gatelog, "log_dir", return_value=self.logs))

    def write(self, reviews: list[dict], runs: list[dict], extra: str = "") -> None:
        lines = [json.dumps(record) for record in reviews]
        (self.logs / "o2-review-2026-06.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
        lines = [json.dumps(record) for record in runs]
        (self.logs / "o2-runs-2026-06.jsonl").write_text("\n".join(lines) + "\n" + extra, encoding="utf-8")

    def main(self, *args: str) -> tuple[int, str]:
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="\n")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = review.main(list(args))
        out.flush()
        return code, out.buffer.getvalue().decode("utf-8")

    def tallied(self, review_id: str) -> dict:
        records = [record for record in review.entries() if record.get("review") == review_id]
        runs = [entry for entry in dispatch.entries() if entry.get("tags", {}).get("review") == review_id]
        return review.tallied(review_id, records, runs)


class Defects(Tally):
    """Two reports of one failure and a different failure on the same line are two defects."""

    def setUp(self) -> None:
        super().setUp()
        self.write(
            [
                reading("R1", "chatgpt", runs=["a"], findings=1),
                reading("R1", "gemini", runs=["b"], findings=2),
                finding("R1", 1, "chatgpt", 10, "area() drops the sign"),
                finding("R1", 2, "gemini", 10, "the sign of area() is lost"),
                finding("R1", 3, "gemini", 10, "area() of a string raises"),
                outcome("R1", 1, "fixed"),
                outcome("R1", 2, "dismissed"),
                outcome("R1", 3, "dismissed"),
            ],
            [run("R1", "chatgpt", 0, 10, dispatch_id="a"), run("R1", "gemini", 0, 20, dispatch_id="b")],
        )

    def test_unjoined_findings_at_one_line_are_ambiguous_and_listed(self) -> None:
        held = self.tallied("R1")
        self.assertEqual(held["open"], [(1, 2), (1, 3), (2, 3)])
        self.assertEqual(len(held["defects"]), 3)
        code, out = self.main("--tally", "R1")
        self.assertEqual(code, 0, out)
        self.assertIn("3 finding(s), 3 defect(s)", out)
        self.assertIn("3 pair(s) are open, each counted as two defects: there may be fewer", out)
        self.assertIn("1 and 2: --same 1 2", out)
        # Each attempt names the reading it made.
        self.assertIn("input: first; reading 1, ok", out)

    def test_the_leads_records_give_two_defects_and_credit_both_discoverers(self) -> None:
        self.assertEqual(self.main("--same", "1", "2", "--review", "R1")[0], 0)
        self.assertEqual(self.main("--apart", "1", "3", "--review", "R1")[0], 0)
        held = self.tallied("R1")
        self.assertEqual(held["open"], [])
        self.assertEqual(sorted(defect["findings"] for defect in held["defects"]), [[1, 2], [3]])
        counts = review.counted(held["defects"])
        self.assertEqual((counts["defects"], counts["shared"], counts["fixed"], counts["dismissed"]), (2, 1, 1, 1))
        code, out = self.main("--tally")
        self.assertEqual(code, 0, out)
        rows = {line.split()[0]: line.split() for line in out.splitlines() if line.startswith(("chatgpt", "gemini"))}
        # vendor brief model readings findings defects fixed dismissed confirmed unresolved unique shared ...
        self.assertEqual(rows["chatgpt"][4:12], ["1", "1", "1", "0", "0", "0", "0", "1"])
        self.assertEqual(rows["gemini"][4:12], ["2", "2", "1", "1", "0", "0", "1", "1"])

    def test_a_record_that_contradicts_the_ones_before_it_is_refused(self) -> None:
        self.assertEqual(self.main("--same", "1", "2", "--review", "R1")[0], 0)
        self.assertEqual(self.main("--same", "2", "3", "--review", "R1")[0], 0)
        code, out = self.main("--apart", "1", "3", "--review", "R1")
        self.assertEqual(code, 1, out)
        self.assertIn("one defect of two findings the lead keeps apart", out)
        # A pair joined directly is parted by a later record on that pair.
        self.assertEqual(self.main("--apart", "2", "3", "--review", "R1")[0], 0)
        self.assertEqual(sorted(defect["findings"] for defect in self.tallied("R1")["defects"]), [[1, 2], [3]])

    def test_only_the_record_not_applied_is_marked_so_though_an_earlier_one_reads_the_same(self) -> None:
        same = {"kind": "same", "review": "R1", "author": "claude", "numbers": [1, 2], "at": DAY.format(0)}
        seq = [same, {**same, "kind": "apart"}, {**same, "numbers": [2, 3]}]
        seq.append({**same, "kind": "apart", "numbers": [1, 3]})
        with (self.logs / "o2-review-2026-06.jsonl").open("a", encoding="utf-8") as log:
            log.write("".join(json.dumps(record) + "\n" for record in [*seq, dict(same)]))
        lines = [line for line in self.main("--tally", "R1")[1].splitlines() if "lead:" in line]
        self.assertEqual(["not applied" in line for line in lines], [False, False, False, False, True])

    def test_a_record_that_cannot_be_written_is_not_said_to_be_recorded(self) -> None:
        with mock.patch.object(review, "append", side_effect=OSError("the disk is full")):
            code, out = self.main("--same", "1", "2", "--review", "R1")
        self.assertEqual(code, 1, out)
        self.assertIn("nothing is recorded", out)

    def test_review_names_a_lead_record_and_nothing_else(self) -> None:
        with self.assertRaises(SystemExit) as raised, contextlib.redirect_stderr(io.StringIO()):
            review.main(["--review", "R1", "--dismiss", "1", "a reason of words"])
        self.assertEqual(raised.exception.code, 2)

    def test_the_hint_is_given_up_and_the_review_shown_when_the_log_cannot_be_read(self) -> None:
        state = {"id": "R1", "author": "claude", "reviewers": {}, "findings": []}
        out = io.StringIO()
        denied = mock.patch.object(review, "entries", side_effect=PermissionError("denied"))
        with denied, contextlib.redirect_stdout(out):
            review.show(state)
        self.assertIn("could not be read", out.getvalue())

    def test_a_contradiction_in_the_log_is_not_applied(self) -> None:
        lead = [{"kind": kind, "numbers": numbers} for kind, numbers in (("same", [1, 2]), ("apart", [1, 2]))]
        lead.append({"kind": "same", "numbers": [2, 3]})
        lead.append({"kind": "apart", "numbers": [1, 3]})
        lead.append({"kind": "same", "numbers": [1, 2]})
        held, refused = review.verdicts({1, 2, 3}, lead)
        self.assertEqual(refused, [lead[4]])
        self.assertEqual(held[frozenset((1, 2))], "apart")

    def test_a_number_the_review_never_raised_is_refused(self) -> None:
        code, out = self.main("--same", "1", "9", "--review", "R1")
        self.assertEqual(code, 1, out)
        self.assertIn("has no finding 9", out)
        self.assertEqual(self.main("--same", "1", "1", "--review", "R1")[0], 2)

    def test_a_confirmation_wants_how_and_counts_once_per_defect(self) -> None:
        code, out = self.main("--confirmed", "1", "reproduced", "--review", "R1")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.main("--confirmed", "1", "area(-2, 3) gave 6 before the fix", "--review", "R1")[0], 0)
        self.assertEqual(self.main("--confirmed", "2", "the same test failed first", "--review", "R1")[0], 0)
        self.assertEqual(self.main("--same", "1", "2", "--review", "R1")[0], 0)
        held = self.tallied("R1")
        self.assertTrue(held["recorded"])
        self.assertEqual(review.counted(held["defects"])["confirmed"], 1)


class Places(Tally):
    """Which findings are candidates: one round, one file however spelled, lines near, and the lead's apart."""

    def test_a_chain_of_ambiguous_pairs_never_joins_two_findings_kept_apart(self) -> None:
        records = [finding("R", n, "gemini", line, f"claim {n}") for n, line in ((1, 10), (2, 11), (3, 12))]
        self.write([*records, {"kind": "apart", "review": "R", "author": "claude", "numbers": [1, 3]}], [])
        held = self.tallied("R")
        self.assertEqual(held["open"], [(1, 2), (2, 3)])
        self.assertEqual(len(held["defects"]), 3)

    def test_a_path_spelled_another_way_is_the_same_file(self) -> None:
        self.write(
            [
                finding("R", 1, "chatgpt", 30, "one", path="tools/sample.py"),
                finding("R", 2, "gemini", 31, "two", path="./tools\\sample.py"),
                finding("R", 3, "gemini", 30 + review.WINDOW + 2, "three"),
                finding("R", 4, "gemini", 30, "four", round_=2),
            ],
            [],
        )
        self.assertEqual(self.tallied("R")["open"], [(1, 2)])

    def test_an_older_review_has_confirmed_unknown_and_a_lead_record_adds_no_branch(self) -> None:
        old = [reading("OLD", "chatgpt", findings=1), finding("OLD", 1, "chatgpt", 3, "one")]
        self.write(old, [run("OLD", "chatgpt", 0, 4)])
        code, out = self.main("--tally", "OLD")
        self.assertEqual(code, 0, out)
        self.assertIn("0? confirmed", out)
        self.assertEqual(self.main("--confirmed", "1", "a test failed before the fix", "--review", "OLD")[0], 0)
        last = review.entries()[-1]
        self.assertEqual(last["kind"], "confirmed")
        self.assertNotIn("branch", last)
        self.assertIn("1? confirmed", self.main("--tally", "OLD")[1])


class Unknown(Tally):
    """Evidence that is missing makes a count unknown, for the reviewer it is missing for and no other."""

    def test_a_missing_attempt_makes_its_own_readers_time_unknown_and_no_one_elses(self) -> None:
        self.write(
            [reading("U", "chatgpt", runs=["gone"]), reading("U", "gemini", runs=["g"])],
            [run("U", "gemini", 0, 10, dispatch_id="g")],
        )
        rows = {line.split()[0]: line.split() for line in self.main("--tally")[1].splitlines() if line.strip()}
        # ... attempts failed worker s, the last three columns
        self.assertEqual(rows["chatgpt"][-3:], ["0?", "0?", "0?"])
        self.assertEqual(rows["gemini"][-3:], ["1", "0", "10"])

    def test_an_older_reading_that_failed_joins_its_one_failed_attempt(self) -> None:
        self.write([reading("U", "gemini", status="failed")], [run("U", "gemini", 0, 5, status="failed")])
        held = self.tallied("U")
        self.assertEqual((held["unjoined"], held["missing"]), ([], []))

    def test_an_older_reading_whose_own_attempt_is_missing_leaves_the_time_unknown(self) -> None:
        self.write([reading("U", "gemini")], [run("U", "gemini", 0, 5, status="failed")])
        held = self.tallied("U")
        self.assertEqual(len(held["missing"]), 1)
        self.assertFalse(held["timed"])

    def test_a_run_in_the_log_twice_is_one_attempt(self) -> None:
        twice = run("U", "gemini", 0, 5, dispatch_id="g")
        self.write([reading("U", "gemini", runs=["g"])], [twice])
        (self.logs / "o2-runs.jsonl").write_text(json.dumps(twice) + "\n", encoding="utf-8")
        row = next(line.split() for line in self.main("--tally")[1].splitlines() if line.startswith("U "))
        self.assertEqual(row[-4:], ["1", "0", "5", "5"])

    def test_a_run_with_no_seconds_or_no_prompt_is_unknown_not_nothing(self) -> None:
        first, second = run("U", "gemini", 0, 5, dispatch_id="a"), run("U", "gemini", 6, 9, dispatch_id="b")
        del first["seconds"], first["prompt"], second["prompt"]
        self.write([reading("U", "gemini", runs=["a", "b"])], [first, second])
        held = self.tallied("U")
        self.assertFalse(held["timed"])
        self.assertEqual([made["input"] for made in held["attempts"]], ["first", "unknown"])

    def test_findings_a_reading_counted_and_the_log_lacks_make_the_count_unknown(self) -> None:
        self.write(
            [
                reading("U", "gemini", runs=[], findings=2),
                reading("U", "chatgpt", runs=[], findings=1),
                finding("U", 1, "gemini", 3, "one"),
                finding("U", 2, "chatgpt", 9, "two"),
            ],
            [],
        )
        self.assertEqual(self.tallied("U")["short"], {("gemini", review.BUG)})
        out = self.main("--tally")[1]
        self.assertIn("2? finding(s)", self.main("--tally", "U")[1])
        rows = {line.split()[0]: line.split() for line in out.splitlines() if line.strip()}
        # The reader whose finding is missing is unknown, and the other is not.
        self.assertEqual((rows["gemini"][4], rows["chatgpt"][4]), ("1?", "1"))

    def test_findings_from_two_readers_that_cancel_out_are_still_unknown(self) -> None:
        # gemini counted one finding the log lacks; chatgpt's finding is held, though its reading is not.
        self.write([reading("U", "gemini", runs=[], findings=1), finding("U", 1, "chatgpt", 3, "one")], [])
        self.assertEqual(len(self.tallied("U")["short"]), 2)

    def test_a_review_that_spans_the_older_records_has_confirmed_unknown(self) -> None:
        self.write(
            [
                reading("U", "gemini", findings=1),
                finding("U", 1, "gemini", 3, "one"),
                reading("U", "chatgpt", runs=["x"], findings=1),
                finding("U", 2, "chatgpt", 30, "two"),
            ],
            [],
        )
        held = self.tallied("U")
        self.assertFalse(held["recorded"])
        # The finding raised once readings named their runs has its confirmation known.
        self.assertEqual([defect["known"] for defect in held["defects"]], [False, True])

    def test_an_older_reading_joins_the_attempt_that_took_its_seconds_and_no_other_reading_took(self) -> None:
        first = {**reading("U", "gemini", status="failed"), "seconds": 20.0}
        second = {**reading("U", "gemini", status="failed"), "seconds": 3.0}
        self.write([first], [run("U", "gemini", 0, 3, status="failed")])
        self.assertEqual(len(self.tallied("U")["missing"]), 1)
        self.write([second, dict(second)], [run("U", "gemini", 0, 3, status="failed")])
        held = self.tallied("U")
        self.assertEqual((len(held["missing"]), len(held["unjoined"])), (0, 1))

    def test_an_attempt_after_a_named_attempt_the_log_lacks_has_its_input_unknown(self) -> None:
        self.write([reading("U", "gemini", runs=["gone", "b"])], [run("U", "gemini", 0, 3, dispatch_id="b")])
        self.assertEqual(self.tallied("U")["attempts"][0]["input"], "unknown")

    def test_a_record_cut_short_is_never_joined_to_the_next(self) -> None:
        self.write([reading("U", "gemini", runs=[], findings=2), finding("U", 1, "gemini", 3, "one")], [])
        with (self.logs / "o2-review-2026-06.jsonl").open("a", encoding="utf-8") as log:
            log.write('{"kind": "finding", "cut')
        with mock.patch.object(review, "time", mock.Mock(strftime=lambda shape: "2026-06")):
            self.assertEqual(self.main("--confirmed", "1", "a test failed before the fix", "--review", "U")[0], 0)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(review.entries()[-1]["kind"], "confirmed")

    def test_a_lead_record_with_another_command_is_refused(self) -> None:
        with self.assertRaises(SystemExit) as raised, contextlib.redirect_stderr(io.StringIO()):
            review.main(["--review", "R1", "--same", "1", "2", "--status"])
        self.assertEqual(raised.exception.code, 2)

    def test_a_line_that_is_not_utf8_costs_that_line_alone(self) -> None:
        self.write([reading("U", "gemini", runs=["g"])], [run("U", "gemini", 0, 5, dispatch_id="g")])
        with (self.logs / "o2-runs-2026-06.jsonl").open("ab") as log:
            log.write(b'{"at": "\xff\xfe"}\n')
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(len(dispatch.entries()), 1)
        self.assertIn("passed over 1 line(s)", said.getvalue())


class Time(Tally):
    """Overlapping runs, a retry and a changed input: elapsed time is not summed time, and each attempt counts once."""

    def test_elapsed_and_summed_time_and_each_attempt_once(self) -> None:
        self.write(
            [
                reading("T", "chatgpt", runs=["a"]),
                # gemini's first try failed and its retry, on the same prompt, ended after the tree moved.
                reading("T", "gemini", status="moved", runs=["b", "c"]),
                reading("T", "gemini", runs=["d"]),
            ],
            [
                run("T", "chatgpt", 0, 10, prompt="pa", dispatch_id="a"),
                run("T", "gemini", 2, 5, status="failed", prompt="pb", dispatch_id="b"),
                run("T", "gemini", 6, 12, prompt="pb", dispatch_id="c"),
                run("T", "gemini", 20, 30, prompt="pc", dispatch_id="d"),
                {"at": DAY.format(40), "kind": "council", "vendor": "gemini", "seconds": 9.0, "tags": {}},
            ],
            extra='{"at": "cut short\n',
        )
        with contextlib.redirect_stderr(io.StringIO()):
            held = self.tallied("T")
        self.assertTrue(held["timed"])
        self.assertEqual([made["input"] for made in held["attempts"]], ["first", "first", "same", "new"])
        self.assertEqual(sum(made["seconds"] for made in held["attempts"]), 29.0)
        self.assertEqual(review.elapsed([made["span"] for made in held["attempts"]]), 22.0)
        code, out = self.main("--tally")
        self.assertEqual(code, 0, out)
        row = next(line.split() for line in out.splitlines() if line.startswith("T "))
        # ... shared attempts failed worker s elapsed s
        self.assertEqual(row[-4:], ["4", "1", "29", "22"])
        self.assertIn("1 run(s) of the run log are not review work, and are in no column: council 1", out)
        self.assertIn(f"passed over 1 line(s) of {self.logs / 'o2-runs-2026-06.jsonl'} ", out)

    def test_an_attempt_missing_from_the_run_log_makes_the_time_unknown(self) -> None:
        self.write([reading("T", "gemini", runs=["gone", "d"])], [run("T", "gemini", 0, 10, dispatch_id="d")])
        self.assertFalse(self.tallied("T")["timed"])
        row = next(line.split() for line in self.main("--tally")[1].splitlines() if line.startswith("T "))
        self.assertEqual(row[-4:], ["1?", "0?", "10?", "10?"])

    def test_an_older_reading_joins_its_one_ok_attempt_or_is_unknown(self) -> None:
        self.write(
            [reading("A", "gemini", round_=2), reading("B", "gemini", round_=2)],
            [
                run("A", "gemini", 0, 3, status="failed", round="2"),
                run("A", "gemini", 4, 9, round="2"),
                run("B", "gemini", 0, 3, round="2"),
                run("B", "gemini", 4, 9, round="2"),
            ],
        )
        self.assertEqual((self.tallied("A")["unjoined"], self.tallied("A")["missing"]), ([], []))
        self.assertEqual(len(self.tallied("B")["unjoined"]), 1)
        self.assertIn("joins no one attempt", self.main("--tally", "B")[1])

    def test_a_review_with_no_attempt_has_no_time_rather_than_none(self) -> None:
        self.write([reading("N", "chatgpt"), finding("N", 1, "chatgpt", 3, "one")], [])
        held = self.tallied("N")
        self.assertFalse(held["timed"])
        self.assertIn("the time is unknown, not nothing", self.main("--tally", "N")[1])


class Tries(Tally):
    """A reading with tries (#102): its follow-up is an attempt of its own, never a retry, and the time its tries
    ran is in the review's elapsed time though no model ran then."""

    def test_a_follow_up_is_its_own_input_and_the_tries_count_in_elapsed_time(self) -> None:
        tried = {"at": DAY.format(16), "kind": "try", "review": "Y", "author": "claude", "vendor": "gemini",
                 "brief": review.BUG, "round": 1, "n": 1, "outcome": "failed", "exit": 3, "seconds": 6.0}  # fmt: skip
        followed = run("Y", "gemini", 16, 20, prompt="pf", dispatch_id="f")
        followed["tags"]["step"] = review.FOLLOW_UP
        self.write(
            [reading("Y", "chatgpt", runs=["a"]), reading("Y", "gemini", runs=["b"]) | {"follow": "f"}, tried],
            [
                run("Y", "chatgpt", 0, 10, prompt="pa", dispatch_id="a"),
                run("Y", "gemini", 0, 8, prompt="pb", dispatch_id="b"),
                # From 10 s to 16 s the one try ran; then the follow-up, on a new prompt.
                followed,
            ],
        )
        held = self.tallied("Y")
        self.assertEqual([made["input"] for made in held["attempts"]], ["first", "first", review.FOLLOW_UP])
        self.assertTrue(all(made["reading"] is not None for made in held["attempts"]))
        self.assertEqual(held["missing"], [])
        # Worker time is the models' alone; elapsed runs from 0 s to 20 s, the try's 6 s among it.
        self.assertEqual(sum(made["seconds"] for made in held["attempts"]), 22.0)
        self.assertEqual(review.elapsed(held["spans"]), 20.0)
        self.assertEqual(review.elapsed([made["span"] for made in held["attempts"]]), 14.0)
        out = self.main("--tally", "Y")[1]
        self.assertIn("try 1: failed, exit 3, 6.0 s", out)
        self.assertIn("worker time 22 s, elapsed 20 s", out)

    def test_a_try_the_reading_names_and_the_log_lacks_makes_the_time_unknown(self) -> None:
        tries = [{"n": 1, "outcome": "timed out"}]
        reviews = [reading("X", "gemini", runs=["b"]) | {"tries": tries}]
        self.write(reviews, [run("X", "gemini", 0, 8, dispatch_id="b")])
        held = self.tallied("X")
        # The models' time is known; the elapsed time, which holds the tries', is not.
        self.assertEqual((held["timed"], held["tries_lost"], held["missing"]), (True, True, []))
        self.assertIn("worker time 8 s, elapsed 8? s", self.main("--tally", "X")[1])

    def test_two_readings_of_one_round_cannot_share_one_logged_try(self) -> None:
        tried = {"at": DAY.format(9), "kind": "try", "review": "W", "author": "claude", "vendor": "gemini",
                 "brief": review.BUG, "round": 1, "n": 1, "outcome": "failed", "exit": 3, "seconds": 1.0}  # fmt: skip
        tries = [{"n": 1, "outcome": "failed"}]
        moved = reading("W", "gemini", status="moved", runs=["a"]) | {"tries": tries}
        again = reading("W", "gemini", runs=["b"]) | {"tries": tries}
        self.write([moved, again, tried], [run("W", "gemini", 0, 8, dispatch_id="a"), run("W", "gemini", 10, 18,
                   dispatch_id="b")])  # fmt: skip
        self.assertTrue(self.tallied("W")["tries_lost"])

    def test_a_follow_up_the_run_log_lacks_makes_the_time_unknown(self) -> None:
        reviews = [reading("Z", "gemini", runs=["b"]) | {"follow": "gone"}]
        self.write(reviews, [run("Z", "gemini", 0, 8, dispatch_id="b")])
        self.assertEqual(len(self.tallied("Z")["missing"]), 1)


if __name__ == "__main__":
    unittest.main()
