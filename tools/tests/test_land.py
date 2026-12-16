"""The tests of tools/land.py's reading of the evidence record: the `pr-writer` is given the lead's lines only when
the record matches the pushed commit, a record that does not falls back to the prompt as it was, and the plain
title still stands when the model cannot run.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test runs on test_verify.py's scratch repository, with land's git run there. The model and gh are stood in
for: no model run is spent and nothing reaches GitHub.
"""

from __future__ import annotations

import contextlib
import io
import subprocess
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check"), str(Path(__file__).resolve().parent)]

import dispatch  # noqa: E402
import issue  # noqa: E402
import land  # noqa: E402
import launch  # noqa: E402
import review  # noqa: E402
import verify  # noqa: E402
from test_verify import Scratch  # noqa: E402

NUMBER = 162
BRANCH = f"{NUMBER}-sample"
LINES = "docs/a.md: says what A is\ntools/sample.py: sets A to 2\n"
ANSWER = f"Title: Issue #{NUMBER}: set A to 2\n\nA is now 2.\n\nFault: none"


class Evidence(Scratch):
    def setUp(self) -> None:
        super().setUp()
        self.enterContext(mock.patch.object(review, "ROOT", self.root))
        self.enterContext(mock.patch.object(land, "git", side_effect=self.land_git))
        self.put({"tools/sample.py": "A = 2\n", "docs/a.md": "# A\n"})
        self.give(LINES)
        self.commit(f"Issue #{NUMBER}: set A to 2")
        self.sha = self.git("rev-parse", "HEAD").strip()

    def land_git(self, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        """land's git, run in the scratch repository."""
        return launch.run(["git", *args], cwd=self.root, capture_output=True, text=True, encoding="utf-8")

    def give(self, text: str) -> None:
        file = self.root / "local" / "lines.md"
        file.parent.mkdir(exist_ok=True)
        file.write_text(text, encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            verify.main([verify.SHOW, str(file)])

    def prompt(self, given: str, body: str = "the brief") -> str:
        prompt, kept = land.prompt_for(body, BRANCH, NUMBER, self.sha, given)
        self.assertEqual(kept, given in prompt and bool(given))
        return prompt

    def test_a_matching_record_puts_the_lead_s_lines_before_the_diff(self) -> None:
        given, said = land.evidence_of(NUMBER, self.sha)
        self.assertEqual(said, "the pr-writer was given the lead's evidence record: a line for each of 2 path(s)")
        prompt = self.prompt(given)
        lines = prompt.index("- `docs/a.md`: says what A is\n- `tools/sample.py`: sets A to 2")
        self.assertLess(prompt.index("Files changed:"), lines)
        self.assertLess(lines, prompt.index("The diff:"))
        self.assertIn("+A = 2", prompt)  # the diff is still given
        # Lines that would take the prompt past what dispatch takes, with the rest of it, are left out.
        long = self.prompt(given, body="b" * (land.dispatch.MAX_PROMPT - 300))
        self.assertNotIn("in the lead's words", long)
        self.assertLessEqual(len(long), land.dispatch.MAX_PROMPT)

    def test_a_record_that_does_not_match_falls_back_to_the_prompt_as_it_was(self) -> None:
        plain = self.prompt("")
        # A path whose bytes are not UTF-8 is held as surrogates; the report, written as UTF-8, gets `?` for them.
        with mock.patch.object(verify, "evidence_for", return_value=([], "`a\udcffb.md`: no line given for it")):
            self.assertEqual(land.evidence_of(NUMBER, self.sha)[1], "the evidence record was not used: `a?b.md`: no "
                             "line given for it")
        self.assertNotIn("in the lead's words", plain)
        self.put({"tools/sample.py": "A = 3\n"})
        self.commit(f"Issue #{NUMBER}: a fix")
        self.sha = self.git("rev-parse", "HEAD").strip()
        cases = {
            "a path changed since its line": lambda: None,
            "another issue's": lambda: verify.git_path(verify.EVIDENCE).write_text(
                verify.git_path(verify.EVIDENCE).read_text(encoding="utf-8").replace('"issue": 162', '"issue": 7'),
                encoding="utf-8",
            ),
            "cut short": lambda: verify.git_path(verify.EVIDENCE).write_text('{"issue": 162', encoding="utf-8"),
            "none": lambda: verify.git_path(verify.EVIDENCE).unlink(),
        }
        for case, spoil in cases.items():
            with self.subTest(case=case):
                spoil()
                given, said = land.evidence_of(NUMBER, self.sha)
                self.assertEqual(given, "")
                self.assertTrue(said.startswith("the evidence record was not used: "), said)
        # Lines too long to leave the diff its room are not given.
        with mock.patch.object(verify, "evidence_for", return_value=([("tools/sample.py", "x" * 20_000)], "")):
            given, said = land.evidence_of(NUMBER, self.sha)
        self.assertEqual(given, "")
        self.assertIn("characters, more than 10,000", said)
        # Whatever else goes wrong in reading it, the writer still runs on the prompt as it was.
        with mock.patch.object(verify, "evidence_for", side_effect=RuntimeError("a fault of its own")):
            self.assertEqual(land.evidence_of(NUMBER, self.sha)[0], "")

    def open(self, run: object) -> tuple[int | None, list[str], list[str], str]:
        """open_pull_request() with the model stood in for by `run` and gh by a stand-in that opens #9: the number,
        the arguments gh was given, the report's lines, and the body gh was given."""
        opened = subprocess.CompletedProcess([], 0, stdout="https://github.com/o/r/pull/9\n", stderr="")
        report = land.Report()
        with (
            mock.patch.object(dispatch, "run", side_effect=run),
            mock.patch.object(dispatch, "tier", return_value="stand-in-model"),
            mock.patch.object(issue, "gh", return_value=opened) as gh,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            number = land.open_pull_request(BRANCH, NUMBER, self.sha, report)
        return number, list(gh.call_args.args), report.lines, gh.call_args.kwargs["body"]

    def test_the_writer_is_given_the_lines_and_its_text_is_used(self) -> None:
        prompts: list[str] = []

        def run(*args: object, **_: object) -> types.SimpleNamespace:
            prompts.append(str(args[2]))
            return types.SimpleNamespace(status="ok", output=ANSWER, error="")

        number, args, lines, body = self.open(run)
        self.assertEqual(number, 9)
        self.assertIn("- `tools/sample.py`: sets A to 2", prompts[0])
        self.assertEqual(args[args.index("--title") + 1], f"Issue #{NUMBER}: set A to 2")
        self.assertEqual(body, f"A is now 2.\n\nCloses #{NUMBER}\n")
        used = "the pr-writer was given the lead's evidence record: a line for each of 2 path(s)"
        self.assertIn(f"   {BRANCH}: {used}", lines)

    def test_the_plain_title_stands_when_the_model_cannot_run_with_a_record_given(self) -> None:
        number, args, lines, body = self.open(RuntimeError("no model"))
        self.assertEqual(number, 9)
        self.assertEqual(args[args.index("--title") + 1], land.plain_title(BRANCH, NUMBER, self.sha))
        self.assertEqual(body, f"Closes #{NUMBER}\n")
        self.assertTrue(any(line.startswith("-- #9 has the plain title") for line in lines), lines)


class HandOn(unittest.TestCase):
    """The process that removes a landed worktree starts in a process group of its own, with no window on Windows
    and no DETACHED_PROCESS, its streams at nothing; and hand_on() returns without waiting for it. Popen is a
    stand-in, so nothing is started."""

    JOB = {"branch": BRANCH, "tip": "0" * 40, "pr": {"number": 9}, "path": "/a/wt", "main": "/a", "at": "now"}

    def started(self, windows: bool) -> tuple[dict, mock.Mock, list[str]]:
        report = land.Report()
        report.later.append(dict(self.JOB))
        process = mock.Mock()
        with (
            # The environment it is given is git's question, and not this test's.
            mock.patch.object(land, "apart", return_value={}),
            mock.patch.object(launch, "WINDOWS", windows),
            mock.patch.object(launch.subprocess, "Popen", return_value=process) as popen,
        ):
            land.hand_on(report)
        popen.assert_called_once()
        self.assertEqual(popen.call_args.args[0][-2], "--after")
        self.assertEqual(report.later, [])
        return popen.call_args.kwargs, process, report.lines

    def test_on_windows_its_own_group_and_no_window(self) -> None:
        given, process, lines = self.started(windows=True)
        self.assertEqual(given["creationflags"], launch.CREATE_NEW_PROCESS_GROUP | launch.CREATE_NO_WINDOW)
        self.assertFalse(given["creationflags"] & launch.DETACHED_PROCESS)
        self.assertNotIn("start_new_session", given)
        self.assertEqual([given[name] for name in ("stdin", "stdout", "stderr")], [subprocess.DEVNULL] * 3)
        # Nothing waits on it: the push that started this run returns as this run ends.
        self.assertEqual(process.method_calls, [])
        self.assertEqual(lines, [])

    def test_off_windows_a_session_of_its_own_and_no_flag(self) -> None:
        given, process, lines = self.started(windows=False)
        self.assertNotIn("creationflags", given)
        self.assertIs(given["start_new_session"], True)
        self.assertEqual([given[name] for name in ("stdin", "stdout", "stderr")], [subprocess.DEVNULL] * 3)
        self.assertEqual(process.method_calls, [])
        self.assertEqual(lines, [])


if __name__ == "__main__":
    unittest.main()
