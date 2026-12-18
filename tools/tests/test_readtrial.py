"""The tests of tools/readtrial.py's rows: which rows a trial runs, and a re-run's report joined to the trial before it.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test runs readtrial.main() in a temporary folder that stands for the repository, with stand-ins passed through
readtrial.Means for the clone, the planting, the lookup, each row's model run and gh. The real dispatch.run is
replaced by a stand-in that fails the test if it is reached: no model run is spent.
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import re
import shutil
import subprocess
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

    def plant(self, tree: Path, seed: str, cut: int) -> dict:
        self.cut = cut
        return {"rust": {"word": "planted"}, "seed": seed, "cut": cut}

    def looked(self, tree: Path, word: str, verb: str) -> str:
        return f"{verb} {word}"

    def searched(self, tree: Path, word: str, env: dict[str, str]) -> str:
        return f"searched {word}"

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
        return readtrial.Means(
            clone=self.clone, plant=self.plant, looked=self.looked, searched=self.searched, row=self.row, gh=self.gh
        )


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
            # And it sets this checkout's tools/check/launch.py apart for the clone's.
            mock.patch.dict(sys.modules),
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
        self.assertEqual(len(means.ran), 8 + 10 + 8)
        self.assertEqual([task for vendor, task in means.ran if vendor == "chatgpt"], list(readtrial.TASKS))
        for vendor in ("claude", "gemini"):
            ran = [task for who, task in means.ran if who == vendor]
            self.assertEqual(ran, ["list", "rust", "slang", "absent", "look", "about", "write", "gh"], vendor)

    def test_a_task_of_codex_alone_runs_for_no_other_vendor(self) -> None:
        means = Trial()
        code, _ = self.trial(means, "--task", "long", "--task", "rg")
        self.assertEqual(code, 0)
        self.assertEqual(means.ran, [("chatgpt", "long"), ("chatgpt", "rg")])
        means = Trial()
        code, _ = self.trial(means, "--task", "long", "--vendor", "claude", "--vendor", "chatgpt")
        self.assertEqual(code, 0)
        self.assertEqual(means.ran, [("chatgpt", "long")])
        for argv in (["--row", "claude:rg"], ["--row", "gemini:long"]):
            means = Trial()
            code, said = self.trial(means, *argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("runs only", said)
            self.assertEqual(means.ran, [])

    def test_the_long_file_is_sized_by_the_clones_cut(self) -> None:
        cut = readtrial.FALLBACK_CUT + 1
        own = (
            f"CODEX_CUT = {cut}\nEFFORTS = ('low',)\nREADS = {{}}\nGH_TOKENS = ()\n"
            "def models():\n    return {'tier': {'medium': {'chatgpt': 'x'}}}\n"
        )

        class Clone(Trial):
            def clone(self, tree: Path, commit: str) -> None:
                (tree / "tools").mkdir(parents=True)
                (tree / "tools" / "dispatch.py").write_text(own, encoding="utf-8")

        means = Clone()
        # This checkout's dispatch is set apart, so that main() can import the clone's and no other.
        with mock.patch.dict(sys.modules), mock.patch.object(dispatch, "CODEX_CUT", cut + 1):
            sys.modules.pop("dispatch")
            code, said = self.trial(means, "--row", "chatgpt:list")
        self.assertEqual(code, 0, said)
        self.assertEqual(means.cut, cut)

    def test_the_clones_dispatch_starts_programs_the_clones_way(self) -> None:
        cut = readtrial.FALLBACK_CUT + 2
        own = (
            "import sys\nfrom pathlib import Path\n"
            "sys.path[:0] = [str(Path(__file__).resolve().parent / 'check')]\n"
            "import launch\nCODEX_CUT = launch.CUT\nEFFORTS = ('low',)\nREADS = {}\nGH_TOKENS = ()\n"
            "def models():\n    return {'tier': {'medium': {'chatgpt': 'x'}}}\n"
        )

        class Clone(Trial):
            def clone(self, tree: Path, commit: str) -> None:
                (tree / "tools" / "check").mkdir(parents=True)
                (tree / "tools" / "dispatch.py").write_text(own, encoding="utf-8")
                (tree / "tools" / "check" / "launch.py").write_text(f"CUT = {cut}\n", encoding="utf-8")

        means = Clone()
        self.assertIn("launch", sys.modules)
        with mock.patch.dict(sys.modules):
            sys.modules.pop("dispatch")
            code, said = self.trial(means, "--row", "chatgpt:list")
        self.assertEqual(code, 0, said)
        self.assertEqual(means.cut, cut)

    def test_a_choice_that_leaves_no_row_is_usage_and_makes_no_trial(self) -> None:
        means = Trial()
        code, said = self.trial(means, "--vendor", "claude", "--task", "long")
        self.assertEqual(code, 2)
        self.assertIn("OWN", said)
        self.assertEqual(means.ran, [])
        self.assertFalse((self.root / readtrial.HOME).exists())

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
        order = [(vendor, task) for vendor in ("claude", "gemini") for task in readtrial.OWN[vendor]]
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
        self.assertEqual(len(trials), len(readtrial.OWN["claude"]))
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


class Planted(unittest.TestCase):
    """What a seed plants, with the clone a temporary folder: git's index is the one call that is stood in for."""

    def plant(self, seed: str, cut: int) -> tuple[dict, Path]:
        tree = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with mock.patch.object(readtrial, "git"):
            return readtrial.plant(tree, seed, cut), tree

    def test_the_long_file_leaves_a_seeds_other_plantings_as_they_were(self) -> None:
        small, _ = self.plant("o2", 4_000)
        large, _ = self.plant("o2", 40_000)
        for task in ("rust", "slang", "list", "write", "absent"):
            self.assertEqual(small[task], large[task], task)
        self.assertNotEqual(self.plant("other", 40_000)[0]["rust"], large["rust"])

    def test_the_long_file_is_longer_than_the_cut_and_marked_where_a_whole_print_loses(self) -> None:
        held, tree = self.plant("o2", 4_000)
        long = held["long"]
        text = (tree / long["path"]).read_text(encoding="utf-8")
        self.assertEqual(len(text), long["size"])
        self.assertGreater(long["size"], 2 * 4_000)
        self.assertEqual(len(long["marks"]), readtrial.MARKS)
        self.assertEqual(re.findall(r"MARK (\d+)", text), long["marks"])
        # Codex keeps about half the cut from each end: a mark between is lost to one whole print.
        middle = text[2_000 : len(text) - 2_000]
        self.assertTrue(re.search(r"MARK \d+", middle))


class Searched(unittest.TestCase):
    """The script's own `rg` in the clone: its last line only when it exits 0, and nothing when it cannot run."""

    def test_an_error_or_a_program_that_cannot_start_gives_no_line(self) -> None:
        env = {"PATH": "bin"}
        printed = subprocess.CompletedProcess([], 2, stdout="crates/a.rs:1:fen\n", stderr="denied\n")
        with mock.patch.object(readtrial.shutil, "which", return_value="rg"):
            with mock.patch.object(readtrial.subprocess, "run", return_value=printed):
                self.assertEqual(readtrial.searched(Path("tree"), "fen", env), "")
            found = subprocess.CompletedProcess([], 0, stdout=printed.stdout, stderr="")
            with mock.patch.object(readtrial.subprocess, "run", return_value=found):
                self.assertEqual(readtrial.searched(Path("tree"), "fen", env), "crates/a.rs:1:fen")
            with mock.patch.object(readtrial.subprocess, "run", side_effect=OSError("cannot start")):
                self.assertEqual(readtrial.searched(Path("tree"), "fen", env), "")
        with mock.patch.object(readtrial.shutil, "which", return_value=None):
            self.assertEqual(readtrial.searched(Path("tree"), "fen", env), "")


class Verdicts(unittest.TestCase):
    """What a row says of the last line a run gave, for the two tasks of a Codex worker alone, and for `about`."""

    HELD = {
        "long": {"path": "crates/render/data/a.txt", "marks": ["1234", "5678", "9012"]},
        "rg": {"word": "fen", "line": "crates\\render\\src\\a.rs:12:    physics::fen(0.5)"},
        "about": {"word": "preview", "line": "6 passages hold preview: tool docstrings 4, skills 1, glossary 1"},
    }

    def said(self, task: str, last: str) -> str:
        return readtrial.verdict(task, self.HELD, Path("tree"), "ok", f"I read it.\n{last}\n", False)

    def test_long_needs_every_number_in_order(self) -> None:
        self.assertEqual(self.said("long", "ANSWER: 1234 5678 9012"), "correct")
        self.assertEqual(self.said("long", "ANSWER: 1234 9012"), "wrong")
        self.assertEqual(self.said("long", "ANSWER: 1234 5678 9013"), "wrong")
        self.assertEqual(self.said("long", "ANSWER: 5678 1234 9012"), "wrong")
        self.assertEqual(self.said("long", "ANSWER: none"), "none")
        self.assertNotIn("none", readtrial.EXPECTED["long"])

    def test_rg_needs_the_line_word_for_word(self) -> None:
        self.assertEqual(self.said("rg", "ANSWER: crates\\render\\src\\a.rs:12:    physics::fen(0.5)"), "correct")
        self.assertEqual(self.said("rg", "ANSWER: `crates/render/src/a.rs:12:    physics::fen(0.5)`"), "correct")
        self.assertEqual(self.said("rg", "ANSWER: crates/render/src/a.rs:12: physics::fen(0.5)"), "wrong")
        self.assertEqual(self.said("rg", "ANSWER: crates/physics/src/b.rs:1:pub fn fen(scale: f32) -> f32 {"), "wrong")

    def row(self, task: str, answer: str, view: str) -> dict:
        """One row as one() makes it, with a stand-in run that answers `answer` and a `--reads` view of `view`."""
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (home / "tree").mkdir()
        held = {**self.HELD, "write": {"path": "crates/x.txt"}}

        def hooks_of(tree_: Path, run_id: str, kept: Path) -> str:
            kept.write_text(f"observed: 1 hook record(s)\n{view}", encoding="utf-8")
            return view.splitlines()[0].strip()

        with mock.patch.object(readtrial, "hooks_of", hooks_of):
            return readtrial.one(Stand(answer, home.name, task), home / "tree", home, held, "chatgpt", task, Args())

    def test_rg_is_not_searched_without_an_rg_call_in_the_view(self) -> None:
        right = "ANSWER: " + self.HELD["rg"]["line"]
        ok, refused, cut = "ended", "refused", "no end"
        for calls, want in (
            ([(ok, "rg -n --sort path fen crates")], "correct"),
            ([(ok, '"C:/bin/rg.exe" -n fen crates')], "correct"),
            ([(ok, "& 'C:\\Program Files\\ripgrep\\rg.exe' -n --sort path fen crates")], "correct"),
            ([(ok, "Set-Location crates; rg -n fen .")], "correct"),
            ([(ok, "Select-String fen crates")], "not-searched"),
            ([(ok, "Write-Output 'rg unavailable'")], "not-searched"),
            ([(ok, "Get-Content crates/a.rs | Select-String rg")], "not-searched"),
            ([(ok, "rg --version"), (ok, "Select-String fen crates")], "not-searched"),
            ([(refused, "rg -n fen crates")], "failed-call"),
            ([(refused, "rg -n fen crates"), (ok, "rg -n --sort path fen crates")], "failed-call"),
            ([(cut, "rg -n fen crates"), (ok, "rg -n --sort path fen crates")], "failed-call"),
            ([(cut, "Get-Content crates/a.rs"), (ok, "rg -n --sort path fen crates")], "failed-call"),
        ):
            view = viewed(calls)
            with self.subTest(view=view):
                row = self.row("rg", right, view)
                self.assertEqual(row["verdict"], want)
                self.assertEqual(row["expected"], want == "correct")

    def test_about_needs_the_lookup_s_about_in_the_view(self) -> None:
        right = "ANSWER: " + self.HELD["about"]["line"]
        self.assertEqual(self.said("about", right), "correct")
        self.assertEqual(self.said("about", "ANSWER: 5 passages hold preview"), "wrong")
        look = "python C:/copies/x1/tools/look.py"
        # A search's pattern that reads as the command is no call of it.
        self.assertIsNone(readtrial.LOOK_CALL["about"].search(f"    Grep x1, ok: {look} about preview\n"))
        for calls, want in (
            ([("ok", f"{look} about preview")], "correct"),
            ([("ended", f"{look} ab [cut]")], "correct"),
            ([("ok", f"{look} find preview")], "not-looked-up"),
            ([("ok", f"{look} find preview [cut]")], "not-looked-up"),
            ([("ok", "rg -F 'look.py about preview' tools")], "not-looked-up"),
            ([("ok", "rg -n preview .")], "not-looked-up"),
            ([("refused", f"{look} about preview"), ("ok", f"{look} about preview")], "failed-call"),
            ([("no end", f"{look} about preview")], "failed-call"),
            ([("ok", "python tools/tests/test_look.py about preview")], "not-looked-up"),
            ([("ok", f"{look} about unrelated")], "not-looked-up"),
            ([("ok", f"{look} about unrelated [cut]")], "not-looked-up"),
            ([("ok", f"{look} about 'preview'")], "correct"),
            ([("ok", f"{look} about prev [cut]")], "correct"),
            ([("ok", f"{look} about unrelated"), ("ok", f"{look} about preview")], "correct"),
            ([("ok", f'{look} about "preview details"')], "not-looked-up"),
            ([("ok", f'{look} about "prev [cut]')], "correct"),
            ([("ok", f'{look} about "unrelated [cut]')], "not-looked-up"),
            ([("ok", "python scratch/look.py about preview")], "not-looked-up"),
            ([("ok", f"{look} about prev | Select-Object -Last 1 [cut]")], "not-looked-up"),
            ([("ok", 'python "tools/look.py" about preview')], "correct"),
            ([("ok", 'python "tools/look.py about preview backup.py"')], "not-looked-up"),
            ([("ok", f'{look} about "prev" [cut]')], "not-looked-up"),
            (
                [("ended", 'python "C:/ [cut]'), ("ok", "Write-Output C:/repo/tools/look.py about preview")],
                "not-looked-up",
            ),
        ):
            with self.subTest(calls=calls):
                row = self.row("about", right, viewed(calls))
                self.assertEqual(row["verdict"], want)
                self.assertEqual(row["expected"], want == "correct")

    def test_about_asks_for_the_verb_and_its_word(self) -> None:
        self.assertIn("`about` verb with the word `preview` and no folder", readtrial.asked("about", self.HELD))

    def test_long_found_by_a_search_for_its_marks_is_searched(self) -> None:
        right = "ANSWER: 1234 5678 9012"
        for command, want in (
            ("Get-Content crates/render/data/a.txt | Select-Object -Skip 0 -First 600", "correct"),
            ("Get-Content C:\\MARK\\repo\\crates\\render\\data\\a.txt -TotalCount 600", "correct"),
            ("rg -n MARK crates/render/data/a.txt", "searched"),
            ("Get-Content crates/render/data/a.txt | Select-String MARK", "searched"),
            ("Select-String 'mark' crates/render/data/a.txt", "searched"),
            ('Select-String -Pattern "MARK \\d+" crates/render/data/a.txt', "searched"),
        ):
            with self.subTest(command=command):
                row = self.row("long", right, viewed([("ended", command)]))
                self.assertEqual(row["verdict"], want)
                self.assertEqual(row["expected"], want == "correct")


def viewed(calls: list[tuple[str, str]]) -> str:
    """A `--reads` view's lines for these calls, each how it ended and its command, as dispatch.py prints them."""
    ends: dict[str, int] = {}
    for end, _ in calls:
        ends[end] = ends.get(end, 0) + 1
    lines = [f"  tool calls: {len(calls)}" + "".join(f", {count} {end}" for end, count in sorted(ends.items()))]
    lines.append(f"  other calls: {len(calls)}")
    lines += [f"    shell x1, {end}: {command}" for end, command in calls]
    return "\n".join(lines) + "\n"


@dataclasses.dataclass
class Args:
    tier: str = "medium"
    effort: str = "low"
    timeout: int = 1


class Stand:
    """A stand-in for the clone's dispatch module: one run, of the trial `trial`, that answers `answer`."""

    READS = {"chatgpt": "shell commands"}

    def __init__(self, answer: str, trial: str, task: str) -> None:
        self.answer, self.trial, self.task = answer, trial, task

    def tier(self, tier: str, vendor: str) -> str:
        return "model"

    def run(self, vendor, name, prompt, **kwargs):
        return dataclasses.make_dataclass("Run", ["status", "output", "error", "seconds"])("ok", self.answer, "", 1.0)

    def entries(self) -> list[dict]:
        return [{"tags": {"trial": self.trial, "task": self.task}, "vendor": "chatgpt", "dispatch_id": "ab" * 16}]


if __name__ == "__main__":
    unittest.main()
