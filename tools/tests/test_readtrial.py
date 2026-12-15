"""The tests of tools/readtrial.py's rows: which rows a trial runs, and a re-run's report joined to the trial before it.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test runs readtrial.main() in a temporary folder that stands for the repository, with stand-ins passed through
readtrial.Means for the clone, the planting, the lookup, each row's model run and gh. The real dispatch.run is
replaced by a stand-in that fails the test if it is reached: no model run is spent.
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import dispatch  # noqa: E402
import readtrial  # noqa: E402


class Trial:
    """Stand-ins for what a trial works with: each row's run is counted, and its verdict is the one set for it."""

    def __init__(self, unexpected: tuple[tuple[str, str], ...] = ()) -> None:
        self.ran: list[tuple[str, str]] = []
        self.unexpected = unexpected

    def clone(self, tree: Path, commit: str) -> None:
        tree.mkdir(parents=True)

    def plant(self, tree: Path, seed: str) -> dict:
        return {"rust": {"word": "planted"}, "seed": seed}

    def looked(self, tree: Path, word: str) -> str:
        return f"found {word}"

    def row(self, dispatch_, tree: Path, home: Path, held: dict, vendor: str, task: str, args) -> dict:
        self.ran.append((vendor, task))
        expected = (vendor, task) not in self.unexpected
        return {
            "vendor": vendor, "task": task, "run": "abcd1234", "status": "ok",
            "verdict": "correct" if expected else "wrong", "expected": expected, "hooks": "tool calls: 1",
            "seconds": 1.0,
        }  # fmt: skip

    def gh(self, dispatch_, home: Path, vendor: str) -> tuple[bool, str]:
        return True, f"{vendor}: signed out"

    def means(self) -> readtrial.Means:
        return readtrial.Means(clone=self.clone, plant=self.plant, looked=self.looked, row=self.row, gh=self.gh)


def unreached(*args, **kwargs):
    raise AssertionError("a model run was started")


class Rows(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        for patch in (
            mock.patch.object(readtrial, "ROOT", self.root),
            mock.patch.object(dispatch, "run", unreached),
            # main() puts the clone's tools/ first on the path; the stand-in clone has none, so dispatch stays this one.
            mock.patch.object(sys, "path", list(sys.path)),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def trial(self, means: Trial, *argv: str) -> tuple[int, str]:
        """Run main() with these stand-ins; its exit code and what it printed."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = readtrial.main(list(argv), means.means())
            except SystemExit as stop:  # argparse's usage error
                code = stop.code
        return code, out.getvalue()

    def folders(self) -> list[Path]:
        return sorted((self.root / readtrial.HOME).iterdir())

    def kept(self, folder: Path) -> dict:
        return json.loads((folder / readtrial.ROWS).read_text(encoding="utf-8"))

    def test_rows_run_only_those_named(self) -> None:
        means = Trial()
        code, _ = self.trial(means, "--row", "gemini:look", "--row", "claude:gh", "--row", "gemini:look")
        self.assertEqual(code, 0)
        self.assertEqual(means.ran, [("gemini", "look"), ("claude", "gh")])
        rows = self.kept(self.folders()[0])["rows"]
        self.assertEqual([(row["vendor"], row["task"]) for row in rows], [("claude", "gh"), ("gemini", "look")])

    def test_vendor_and_task_run_each_with_each(self) -> None:
        means = Trial()
        code, _ = self.trial(means, "--vendor", "chatgpt", "--task", "list", "--task", "gh")
        self.assertEqual(code, 0)
        self.assertEqual(means.ran, [("chatgpt", "list"), ("chatgpt", "gh")])

    def test_none_named_runs_every_row(self) -> None:
        means = Trial()
        self.trial(means)
        self.assertEqual(len(means.ran), len(readtrial.VENDORS) * len(readtrial.TASKS))

    def test_a_row_that_is_not_one_is_usage(self) -> None:
        for argv in (["--row", "claude"], ["--row", "claude:fly"], ["--row", "codex:look"]):
            means = Trial()
            code, said = self.trial(means, *argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("VENDOR:TASK", said)
            self.assertEqual(means.ran, [])

    def test_a_row_with_vendor_or_task_is_usage(self) -> None:
        for argv in (["--row", "claude:look", "--vendor", "claude"], ["--row", "claude:look", "--task", "gh"]):
            means = Trial()
            code, _ = self.trial(means, *argv)
            self.assertEqual(code, 2, argv)
            self.assertEqual(means.ran, [])

    def test_a_rerun_shows_its_rows_beside_the_earlier_others(self) -> None:
        self.assertEqual(self.trial(Trial(), "--vendor", "claude", "--vendor", "gemini")[0], 0)
        (first,) = self.folders()
        means = Trial()
        code, said = self.trial(means, "--after", first.name, "--row", "gemini:look", "--row", "claude:write")
        self.assertEqual(code, 0)
        self.assertEqual(means.ran, [("gemini", "look"), ("claude", "write")])
        second = next(folder for folder in self.folders() if folder != first)
        rows = self.kept(second)["rows"]
        order = [(vendor, task) for vendor in ("claude", "gemini") for task in readtrial.TASKS]
        self.assertEqual([(row["vendor"], row["task"]) for row in rows], order)
        again = {("gemini", "look"), ("claude", "write")}
        for row in rows:
            want = second.name if (row["vendor"], row["task"]) in again else first.name
            self.assertEqual(row["trial"], want, row)
        report = (second / "report.txt").read_text(encoding="utf-8")
        self.assertEqual(report.count(second.name), 2)
        self.assertEqual(report.count(first.name), len(order) - 2)
        self.assertIn("claude: signed out", report)
        self.assertIn("gemini: signed out", report)
        self.assertIn(f"{len(order) - 2} of its rows kept", said)

    def test_a_rerun_of_a_rerun_keeps_the_whole_trial(self) -> None:
        self.trial(Trial(), "--vendor", "claude")
        (first,) = self.folders()
        self.trial(Trial(), "--after", first.name, "--row", "claude:look")
        second = next(folder for folder in self.folders() if folder != first)
        self.trial(Trial(), "--after", str(second), "--row", "claude:gh")
        third = next(folder for folder in self.folders() if folder not in (first, second))
        trials = {row["task"]: row["trial"] for row in self.kept(third)["rows"]}
        self.assertEqual(len(trials), len(readtrial.TASKS))
        self.assertEqual(trials["look"], second.name)
        self.assertEqual(trials["gh"], third.name)
        self.assertEqual(trials["list"], first.name)

    def test_the_exit_code_is_the_whole_trials(self) -> None:
        self.trial(Trial(unexpected=(("claude", "list"),)), "--vendor", "claude")
        (first,) = self.folders()
        code, _ = self.trial(Trial(), "--after", first.name, "--row", "claude:look")
        self.assertEqual(code, 1, "a row of the earlier pass that was not as expected and not run again")
        code, _ = self.trial(Trial(), "--after", first.name, "--row", "claude:list")
        self.assertEqual(code, 0, "the row that was not as expected, run again and now as expected")

    def test_another_seed_tier_or_effort_is_not_joined(self) -> None:
        self.trial(Trial(), "--vendor", "claude")
        (first,) = self.folders()
        for argv in (["--seed", "other"], ["--tier", "large"], ["--effort", "high"]):
            means = Trial()
            code, said = self.trial(means, "--after", first.name, "--row", "claude:look", *argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("give the same to join it", said)
            self.assertEqual(means.ran, [])

    def test_a_trial_that_kept_no_rows_whole_is_not_joined(self) -> None:
        self.trial(Trial(), "--vendor", "claude")
        (first,) = self.folders()
        whole = self.kept(first)
        broken = {
            "old": None,
            "torn": '{"seed": "o2", "rows": [',
            "not-rows": json.dumps({**whole, "rows": {}}),
            "no-task": json.dumps({**whole, "rows": [{k: v for k, v in whole["rows"][0].items() if k != "task"}]}),
            "no-hooks": json.dumps({**whole, "rows": [{k: v for k, v in whole["rows"][0].items() if k != "hooks"}]}),
            "no-vendor": json.dumps({**whole, "rows": [{**whole["rows"][0], "vendor": "codex"}]}),
            "no-seconds": json.dumps({**whole, "rows": [{**whole["rows"][0], "seconds": None}]}),
            "true-seconds": json.dumps({**whole, "rows": [{**whole["rows"][0], "seconds": True}]}),
            "said-expected": json.dumps({**whole, "rows": [{**whole["rows"][0], "expected": "false"}]}),
            "empty": json.dumps({**whole, "rows": []}),
            "twice": json.dumps({**whole, "rows": [whole["rows"][0], whole["rows"][0]]}),
            "deep": '{"rows": ' + "[" * 100000 + "]" * 100000 + "}",
        }
        for name, text in broken.items():
            (self.root / readtrial.HOME / name).mkdir(parents=True)
            (self.root / readtrial.HOME / name / "report.txt").write_text("rows\n", encoding="utf-8")
            if text is not None:
                (self.root / readtrial.HOME / name / readtrial.ROWS).write_text(text, encoding="utf-8")
        for name in (*broken, "missing"):
            means = Trial()
            code, said = self.trial(means, "--after", name, "--row", "claude:look")
            self.assertEqual(code, 2, name)
            self.assertIn(readtrial.ROWS, said)
            self.assertEqual(means.ran, [])


if __name__ == "__main__":
    unittest.main()
