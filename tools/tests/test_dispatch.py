"""The tests of tools/dispatch.py's held runs, the Codex worker's profile and agy's saved conversation.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

The CLI is stood in for at `_attempt`, so `run()`, its record, its stub and `release()` are dispatch's own; the logs
are kept in a temporary folder that stands for the git directory. No model run is spent, no CLI is started, and
agy is never asked to delete anything: its call is stood in for.
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS)]

import dispatch  # noqa: E402
import gatelog  # noqa: E402

ANSWER = "the answer that must stay out of reach"
SAVED = "0b1e2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"


class Held(unittest.TestCase):
    """A held run is logged only when released, a stub of it counts at once, and its record is a run's record."""

    def setUp(self) -> None:
        held = os.environ.pop(dispatch.INSIDE, None)
        self.addCleanup(lambda: held is not None and os.environ.update({dispatch.INSIDE: held}))
        self.logs = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.enterContext(mock.patch.object(gatelog, "log_dir", return_value=self.logs))
        self.enterContext(mock.patch.object(dispatch, "_version", return_value="stand-in 1.0"))
        self.saved = ""
        self.enterContext(mock.patch.object(dispatch, "_attempt", side_effect=self.attempt))
        self.forgot: list[str] = []
        # Each call notes the id, and how many runs the count of runs spent held at that moment.
        self.counted: list[int] = []

        def forget(found: str) -> str:
            self.forgot.append(found)
            self.counted.append(len(dispatch.ended()))
            return "yes"

        self.enterContext(mock.patch.object(dispatch, "_forget", side_effect=forget))

    def attempt(self, *_: object) -> tuple[str, str, str, dict, str]:
        return "ok", ANSWER, "", {"total_tokens": 5}, self.saved

    def logged(self) -> list[dict]:
        return dispatch.entries()

    def run_one(self, vendor: str, held: bool) -> dispatch.Run:
        name = next(iter(dispatch.models()[vendor]))
        return dispatch.run(vendor, name, "the prompt", kind="review", tags={"review": "r1"}, held=held)

    def test_a_held_run_reaches_the_log_only_when_released_and_its_stub_counts_at_once(self) -> None:
        done = self.run_one("chatgpt", held=True)
        self.assertEqual(done.output, ANSWER)
        # Nothing of the answer is written anywhere in the log's folder while it is held.
        for path in self.logs.rglob("*"):
            self.assertNotIn(ANSWER, path.read_text(encoding="utf-8"), path.name)
        self.assertEqual(self.logged(), [])
        (stub,) = dispatch.ended()
        self.assertEqual(set(stub), set(dispatch.STUB_KEYS))
        self.assertEqual(stub["dispatch_id"], done.dispatch_id)
        dispatch.release([done])
        (record,) = self.logged()
        self.assertEqual(record["output"], ANSWER)
        self.assertEqual(record["prompt"], "the prompt")
        self.assertEqual(record["at"], stub["at"])
        # Once released, the run is counted once: by its record, and its stub no more.
        self.assertEqual([entry["dispatch_id"] for entry in dispatch.ended()], [done.dispatch_id])
        self.assertNotIn("prompt", stub)

    def test_a_held_record_is_the_record_a_run_not_held_writes(self) -> None:
        dispatch.release([self.run_one("chatgpt", held=True)])
        self.run_one("chatgpt", held=False)
        held, free = self.logged()
        self.assertEqual(list(held), list(free))
        for key in ("kind", "vendor", "model", "effort", "cli", "status", "tags", "usage", "prompt", "output", "error"):
            self.assertEqual(held[key], free[key], key)

    def test_a_record_goes_to_the_file_of_the_month_its_run_ended_in_and_a_log_that_fails_raises_nothing(self) -> None:
        done = self.run_one("chatgpt", held=True)
        dispatch.release([dataclasses.replace(done, record={**done.record, "at": "2026-11-30T23:59:59+0000"})])
        (record,) = dispatch.records([self.logs / dispatch.NAME.format(month="2026-11")])
        self.assertEqual(record["dispatch_id"], done.dispatch_id)
        said = io.StringIO()
        with mock.patch.object(gatelog, "log_dir", side_effect=OSError("no git")), contextlib.redirect_stderr(said):
            self.assertEqual(self.run_one("chatgpt", held=False).output, ANSWER)
            dispatch.release([self.run_one("chatgpt", held=True)])
        self.assertIn("the run was not recorded (OSError: no git)", said.getvalue())

    def test_a_run_not_held_is_logged_as_it_ends_and_writes_no_stub(self) -> None:
        self.run_one("chatgpt", held=False)
        self.assertEqual(len(self.logged()), 1)
        self.assertEqual(list(self.logs.glob(dispatch.STUBS.format(month="*"))), [])

    def test_a_held_agy_run_forgets_its_conversation_and_says_so(self) -> None:
        self.saved = SAVED
        done = self.run_one("gemini", held=True)
        self.assertEqual(self.forgot, [SAVED])
        self.assertEqual(done.record["forgotten"], "yes")
        # Its stub was written before agy was asked: the run counted as spent while the clean ran.
        self.assertEqual(self.counted, [1])
        # A run of another CLI, or one not held, has no conversation deleted and no such field.
        self.run_one("gemini", held=False)
        self.assertNotIn("forgotten", self.run_one("chatgpt", held=True).record)
        self.assertEqual(self.forgot, [SAVED])

    def test_the_stubs_of_two_months_and_a_line_that_is_no_record(self) -> None:
        first, second = self.run_one("chatgpt", held=True), self.run_one("claude", held=True)
        (self.logs / dispatch.STUBS.format(month="1999-01")).write_text("not json\n", encoding="utf-8")
        dispatch.release([first])
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            counted = [entry["dispatch_id"] for entry in dispatch.ended()]
        self.assertEqual(counted, [first.dispatch_id, second.dispatch_id])
        self.assertIn("passed over 1 line(s) of o2-held-1999-01.jsonl", said.getvalue())


class Forget(unittest.TestCase):
    """agy is asked to delete one conversation, by an id of agy's shape, and never with none."""

    def test_no_id_or_another_shape_starts_nothing(self) -> None:
        with mock.patch.object(dispatch.subprocess, "run") as started:
            for found in ("", "all", SAVED.upper(), SAVED + " --older-than 0s", SAVED[:-1]):
                with self.subTest(found=found):
                    self.assertTrue(dispatch._forget(found).startswith("no: its output gave no conversation id"))
            started.assert_not_called()

    def test_an_id_is_deleted_alone_and_a_clean_that_fails_or_hangs_is_said(self) -> None:
        def ends(code: int) -> mock.Mock:
            return mock.Mock(return_value=subprocess.CompletedProcess([], code, "", "it went wrong"))

        home = self.enterContext(tempfile.TemporaryDirectory())
        # A home of its own: a clean that succeeds deletes the conversation's folder under it.
        self.enterContext(mock.patch.object(dispatch.Path, "home", return_value=Path(home)))
        with mock.patch.object(dispatch.shutil, "which", return_value="agy"):
            with mock.patch.object(dispatch.subprocess, "run", ends(0)) as started:
                self.assertEqual(dispatch._forget(SAVED), "yes")
            self.assertEqual(started.call_args.args[0], ["agy", "conversations", "clean", "--yes", SAVED])
            self.assertEqual(started.call_args.kwargs["timeout"], dispatch.CLEAN_TIMEOUT)
            with mock.patch.object(dispatch.subprocess, "run", ends(1)):
                self.assertIn("exited 1: it went wrong", dispatch._forget(SAVED))
            hangs = mock.Mock(side_effect=subprocess.TimeoutExpired("agy", dispatch.CLEAN_TIMEOUT))
            with mock.patch.object(dispatch.subprocess, "run", hangs):
                self.assertIn("did not finish (TimeoutExpired)", dispatch._forget(SAVED))

    def test_the_conversations_working_folder_goes_with_it(self) -> None:
        with tempfile.TemporaryDirectory() as home:
            left = Path(home).joinpath(*dispatch.AGY_HOME, "brain", SAVED)
            (left / "logs").mkdir(parents=True)
            (left / "logs" / "transcript.jsonl").write_text(ANSWER, encoding="utf-8")
            other = left.parent / "another"
            other.mkdir()
            ok = mock.Mock(return_value=subprocess.CompletedProcess([], 0, "", ""))
            with (
                mock.patch.object(dispatch.Path, "home", return_value=Path(home)),
                mock.patch.object(dispatch.shutil, "which", return_value="agy"),
                mock.patch.object(dispatch.subprocess, "run", ok),
            ):
                self.assertEqual(dispatch._forget(SAVED), "yes")
            self.assertFalse(left.exists())
            self.assertTrue(other.exists())

    def test_the_id_is_read_from_agys_json_alone(self) -> None:
        self.assertEqual(dispatch._conversation(json.dumps({"conversation_id": SAVED, "status": "SUCCESS"})), SAVED)
        for out in ("", "not json", "[]", json.dumps({"conversation_id": 7})):
            self.assertEqual(dispatch._conversation(out), "")


class Profile(unittest.TestCase):
    """A Codex worker reads under a profile that refuses the CLIs' own folders and the temporary folder."""

    def test_the_flags_name_the_profile_refuse_each_folder_and_write_nothing(self) -> None:
        flags = dispatch._profile()
        self.assertEqual(flags[0::2], ["-c", "-c", "-c"])
        self.assertIn(f'default_permissions="{dispatch.PROFILE}"', flags)
        (table,) = [flag for flag in flags if flag.startswith(f"permissions.{dispatch.PROFILE}.filesystem=")]
        self.assertIn('":root" = "read"', table)
        for folder in dispatch._unread():
            self.assertIn(f'"{folder.as_posix()}" = "none"', table)
        self.assertNotIn('"write"', table)
        self.assertIn(f"permissions.{dispatch.PROFILE}.network.enabled=false", flags)
        arguments, _ = dispatch._command("chatgpt", "model", "low", "a prompt", Path("answer.txt"))
        self.assertNotIn("read-only", arguments)
        self.assertEqual(arguments[1 : 1 + len(flags)], flags)

    def test_each_cli_folder_and_the_temporary_folder_are_refused_unless_they_hold_the_checkout(self) -> None:
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home).resolve()
            with (
                mock.patch.object(dispatch.Path, "home", return_value=folder),
                mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(folder / "claude-config")}),
                mock.patch.object(dispatch.tempfile, "gettempdir", return_value=str(folder / "tmp")),
            ):
                os.environ.pop("CODEX_HOME", None)
                refused = dispatch._unread()
                self.assertEqual(
                    refused, [folder / ".gemini", folder / "claude-config", folder / ".codex", folder / "tmp"]
                )
                # A checkout under the temporary folder, as a scratch clone is, still reads itself, and the runs'
                # own folder, where a run's answer lies as it ends, is still refused.
                with mock.patch.object(dispatch, "ROOT", folder / "tmp" / "clone"):
                    refused = dispatch._unread()
                    self.assertNotIn(folder / "tmp", refused)
                    self.assertIn(folder / "tmp" / dispatch.RUNS, refused)
                    self.assertIn(folder / "tmp" / "claude", refused)

    def test_a_run_folder_is_made_in_the_refused_runs_folder_when_it_can_be(self) -> None:
        self.assertEqual(dispatch._runs_home(), Path(tempfile.gettempdir()) / dispatch.RUNS)
        with tempfile.TemporaryDirectory() as temporary:
            (Path(temporary) / dispatch.RUNS).write_text("a file, not a folder", encoding="utf-8")
            with mock.patch.object(dispatch.tempfile, "gettempdir", return_value=temporary):
                self.assertIsNone(dispatch._runs_home())


if __name__ == "__main__":
    unittest.main()
