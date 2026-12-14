"""The tests of tools/hook.py's targets: a search given a folder keeps its pattern beside it, a relative path is kept
as the repo names it whatever folder the adapter runs in, and tools/dispatch.py's `--reads` shows the pattern. And of
its prompt record: a message leaves its session and time and no text, and a task's end alone leaves none.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test hands the adapter a made-up event and catches the records it would append, so the real logs are never
read or written.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import dispatch  # noqa: E402
import gatelog  # noqa: E402
import hook  # noqa: E402

ROOT = TOOLS.parent


def recorded(tool: str, event: str, data: dict, folder: Path = ROOT) -> list[dict]:
    """The records the adapter makes of one event, run with `folder` as its working folder."""
    made: list[dict] = []
    keep = lambda _tool, _who, records: made.extend(records)  # noqa: E731
    before = Path.cwd()
    os.chdir(folder)
    try:
        with (
            mock.patch.object(gatelog, "session_records", keep),
            mock.patch.object(sys, "stdin", io.StringIO(json.dumps(data))),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            hook.main([tool, event])
    finally:
        os.chdir(before)
    return [record for record in made if record["kind"] == "tool"]


def claude_search(given: dict) -> list[dict]:
    """A Claude Code search's end, from a session started at the repo root."""
    data = {"session_id": "s", "tool_name": "Grep", "tool_use_id": "t", "tool_input": given, "cwd": str(ROOT)}
    return recorded("claude", "PostToolUse", data)


def gemini_read(path: str, cwd: str) -> list[dict]:
    """An Antigravity read's start, run from .agents/ as its wiring runs the adapter."""
    data = {"conversationId": "c", "cwd": cwd, "toolCall": {"name": "read_file", "id": "r", "args": {"Path": path}}}
    return recorded("gemini", "PreToolUse", data, ROOT / ".agents")


class Search(unittest.TestCase):
    def test_a_search_given_a_folder_keeps_its_pattern_beside_it(self) -> None:
        (record,) = claude_search({"pattern": "def _target", "path": str(ROOT / "tools")})
        self.assertEqual(record["target"], "tools")
        self.assertEqual((record["pattern"], record["pattern_cut"]), ("def _target", False))

    def test_a_long_pattern_is_cut_as_a_target_is(self) -> None:
        (record,) = claude_search({"pattern": "x" * (hook.CUT + 5), "path": "tools"})
        self.assertEqual((record["pattern"], record["pattern_cut"]), ("x" * hook.CUT, True))

    def test_a_search_given_an_empty_folder_keeps_its_pattern(self) -> None:
        (record,) = claude_search({"pattern": "def _target", "path": ""})
        self.assertEqual((record["target"], record["pattern"]), (".", "def _target"))

    def test_a_search_given_no_folder_is_aimed_at_its_pattern_alone(self) -> None:
        (record,) = claude_search({"pattern": "def _target"})
        self.assertEqual(record["target"], "def _target")
        self.assertNotIn("pattern", record)


class RelativePath(unittest.TestCase):
    def test_a_relative_path_with_no_working_folder_is_taken_from_the_repo_root(self) -> None:
        (record,) = gemini_read("tools/hook.py", "")
        self.assertEqual(record["target"], "tools/hook.py")

    def test_a_relative_path_is_taken_from_the_working_folder_the_event_names(self) -> None:
        (record,) = gemini_read("hook.py", str(ROOT / "tools"))
        self.assertEqual(record["target"], "tools/hook.py")

    def test_a_full_path_is_kept_as_the_repo_names_it(self) -> None:
        (record,) = gemini_read(str(ROOT / "tools" / "hook.py"), "")
        self.assertEqual(record["target"], "tools/hook.py")

    def test_a_relative_path_outside_the_repo_is_kept_whole(self) -> None:
        # The drive's root holds no checkout, and the full path is short enough not to be cut.
        outside = Path(ROOT.anchor)
        (record,) = gemini_read("o2-nowhere/hook.py", str(outside))
        whole = str(outside.resolve() / "o2-nowhere" / "hook.py")
        self.assertEqual((record["target"], record["target_cut"]), (whole, False))


class Reads(unittest.TestCase):
    def shown(self, given: dict) -> str:
        (call,) = dispatch._calls(claude_search(given))
        return dispatch._shown(call)

    def test_a_runs_view_shows_each_searchs_pattern(self) -> None:
        shown = self.shown({"pattern": "a\tb  c", "path": "tools", "glob": "*.py"})
        self.assertEqual(shown, 'tools, pattern "a\\tb  c"')

    def test_two_patterns_that_differ_are_never_shown_alike(self) -> None:
        tab, slash_t = self.shown({"pattern": "\t", "path": "tools"}), self.shown({"pattern": "\\t", "path": "tools"})
        self.assertNotEqual(tab, slash_t)
        self.assertEqual(self.shown({"pattern": "a\u2028b", "path": "tools"}), 'tools, pattern "a\\u2028b"')
        self.assertEqual(self.shown({"pattern": "", "path": "tools"}), 'tools, pattern ""')


# A prompt's text that no record may hold: a word no path or field of a record would hold by chance.
SAID = "zqxv-said-7f3a"
NOTICE = "<task-notification>\n<task-id>b1</task-id>\n<status>completed</status>\n</task-notification>"


def appended(data: dict) -> list[dict]:
    """Every line one Claude Code `UserPromptSubmit` event would append to the session log, as written."""
    lines: list[dict] = []
    keep = lambda made, *_: lines.extend(made)  # noqa: E731
    with (
        mock.patch.object(gatelog, "_append", keep),
        mock.patch.object(sys, "stdin", io.StringIO(json.dumps(data))),
        contextlib.redirect_stdout(io.StringIO()) as said,
    ):
        hook.main(["claude", "UserPromptSubmit"])
    assert said.getvalue() == "", "the adapter printed what Claude Code would add to the model's context"
    return lines


class Prompt(unittest.TestCase):
    def event(self, prompt: object) -> dict:
        return {"session_id": "s", "hook_event_name": "UserPromptSubmit", "cwd": str(ROOT), "prompt": prompt}

    def test_a_message_leaves_its_session_and_time_and_none_of_its_text(self) -> None:
        (line,) = appended(self.event(SAID))
        self.assertEqual((line["kind"], line["session"], line["tool"], line["agent"]), ("prompt", "s", "claude", ""))
        self.assertIsInstance(line["t"], float)
        self.assertNotIn(SAID, json.dumps({key: value for key, value in line.items() if key != "worktree"}))
        held = {"at", "t", "source", "tool", "worker", "dispatch_id", "session", "model", "agent", "agent_type"}
        self.assertLessEqual(set(line), held | {"kind", "worktree"})

    def test_a_prompt_of_task_notifications_alone_leaves_nothing(self) -> None:
        for prompt in (NOTICE, f"  {NOTICE}\n\n{NOTICE}\n"):
            with self.subTest(prompt=prompt):
                self.assertEqual(appended(self.event(prompt)), [])

    def test_a_message_beside_a_notification_and_any_other_prompt_leave_one_record(self) -> None:
        between = f"{NOTICE}\n{SAID}\n{NOTICE}"
        cut = "<task-notification>cut short"
        for prompt in (f"{NOTICE}\n\n{SAID}", f"{SAID}\n{NOTICE}", between, "", cut, None, [NOTICE]):
            with self.subTest(prompt=prompt):
                self.assertEqual([line["kind"] for line in appended(self.event(prompt))], ["prompt"])

    def test_each_block_of_a_long_run_is_read_as_one_and_none_spans_two(self) -> None:
        self.assertEqual(len(hook.NOTICE.findall(f"{NOTICE}{SAID}" * 200)), 200)
        self.assertEqual(len(appended(self.event(NOTICE * 200 + SAID))), 1)
        self.assertEqual(appended(self.event(NOTICE * 200)), [])


if __name__ == "__main__":
    unittest.main()
