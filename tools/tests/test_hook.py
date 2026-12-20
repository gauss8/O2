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
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))

import dispatch  # noqa: E402
import gatelog  # noqa: E402
import hook  # noqa: E402
import idleq  # noqa: E402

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


# --- The guard: what a worker a lead starts in Claude Code may change ------------------------------------------

CALLS = Path(__file__).with_name("hook_calls.jsonl")
DENY = "deny"


def asked(data: object, tool: str = "claude", event: str = "PreToolUse") -> tuple[dict | None, list[dict]]:
    """What the adapter answers one event with, None when it prints nothing, and the session records it would
    append. The adapter always exits 0. No gate may be asked for a record of its own: the guard's are these."""
    made: list[dict] = []
    keep = lambda _tool, who, records: made.extend({**who, **one} for one in records)  # noqa: E731
    with (
        mock.patch.object(gatelog, "session_records", keep),
        mock.patch.object(gatelog, "record", side_effect=AssertionError("the hook starts no sweep of the gate log")),
        mock.patch.object(sys, "stdin", io.StringIO(data if isinstance(data, str) else json.dumps(data))),
        contextlib.redirect_stdout(io.StringIO()) as said,
        contextlib.redirect_stderr(io.StringIO()),
    ):
        assert hook.main([tool, event]) == 0, "the adapter must exit 0, whatever it is given"
    return (json.loads(said.getvalue()) if said.getvalue() else None), made


def call(kind: str | None, name: str, given: object, cwd: str = str(ROOT)) -> dict:
    """A Claude Code `PreToolUse` event. `kind` is the agent's type; None is the main agent, whose events name
    no agent."""
    data = {"session_id": "s", "hook_event_name": "PreToolUse", "cwd": cwd, "tool_name": name, "tool_use_id": "t1"}
    data |= {"tool_input": given}
    return data if kind is None else data | {"agent_id": "a1", "agent_type": kind}


def refused(data: object) -> str:
    """Why the guard refused the call, or "" when it let it go on. A refusal is the whole of Claude Code's deny."""
    answer, _ = asked(data)
    if answer is None:
        return ""
    said = answer["hookSpecificOutput"]
    assert (said["hookEventName"], said["permissionDecision"]) == ("PreToolUse", DENY), answer
    return said["permissionDecisionReason"]


def shell(kind: str, command: str, name: str = "Bash") -> str:
    return refused(call(kind, name, {"command": command}))


class Scratch(unittest.TestCase):
    """A scratch repository in a temporary folder, and a folder beside it that is in no repository."""

    def setUp(self) -> None:
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.repo, self.outside = Path(held.name) / "repo", Path(held.name) / "outside"
        for folder in (self.repo / ".git", self.repo / "crates" / "engine", self.repo / "docs", self.outside):
            folder.mkdir(parents=True)

    def write(self, kind: str | None, path: Path | str, name: str = "Write") -> str:
        key = "notebook_path" if name == "NotebookEdit" else "file_path"
        return refused(call(kind, name, {key: str(path), "content": "x"}, cwd=str(self.repo)))


# Every kind of call the guard is wired for, as (tool, input). The paths are filled in from the scratch repository.
READ_COMMAND, WRITE_COMMAND = "git status --short && grep -rn guard tools | head -5", "echo x > notes.txt"


class EachKindOfCall(Scratch):
    def answers(self, kind: str | None) -> dict[str, bool]:
        """Whether each kind of call is refused for an agent of this type."""
        code, doc, other = self.repo / "crates/engine/a.rs", self.repo / "docs/a.md", self.repo / "tools/a.py"
        calls = {
            "write under crates/": ("Write", {"file_path": str(code), "content": ""}),
            "write under docs/": ("Write", {"file_path": str(doc), "content": ""}),
            "write elsewhere in the worktree": ("Write", {"file_path": str(other), "content": ""}),
            "write in no worktree": ("Write", {"file_path": str(self.outside / "a.rs"), "content": ""}),
            "edit under crates/": ("Edit", {"file_path": str(code), "old_string": "a", "new_string": "b"}),
            "edit under docs/": ("Edit", {"file_path": str(doc), "old_string": "a", "new_string": "b"}),
            "notebook under crates/": ("NotebookEdit", {"notebook_path": str(code), "new_source": ""}),
            "a command that reads": ("Bash", {"command": READ_COMMAND}),
            "a command that writes": ("Bash", {"command": WRITE_COMMAND}),
            "git commit": ("Bash", {"command": "git commit -m x"}),
            "a PowerShell command that reads": ("PowerShell", {"command": "Get-Content AGENTS.md | Select-String O2"}),
            "a PowerShell command that writes": ("PowerShell", {"command": "Set-Content notes.txt x"}),
            "a watch that reads": ("Monitor", {"command": "tail -f run.log | grep --line-buffered state:"}),
            "a watch that writes": ("Monitor", {"command": "python train.py 2>&1 | tee run.log"}),
            "an agent started": ("Agent", {"subagent_type": "general-purpose", "prompt": "write it"}),
        }
        return {said: bool(refused(call(kind, *one, cwd=str(self.repo)))) for said, one in calls.items()}

    def test_a_reader_is_refused_every_write_every_command_that_is_not_a_read_and_every_agent(self) -> None:
        reads = {"a command that reads", "a PowerShell command that reads", "a watch that reads"}
        self.assertEqual({said for said, was in self.answers("reader").items() if not was}, reads)

    def test_a_doc_keeper_writes_under_docs_alone_and_runs_only_what_reads(self) -> None:
        allowed = {"write under docs/", "edit under docs/"}
        allowed |= {"a command that reads", "a PowerShell command that reads", "a watch that reads"}
        self.assertEqual({said for said, was in self.answers("doc-keeper").items() if not was}, allowed)

    def test_a_builder_writes_under_crates_alone_and_runs_anything_but_a_git_or_gh_that_changes(self) -> None:
        refusals = {"write under docs/", "write elsewhere in the worktree", "write in no worktree"}
        refusals |= {"edit under docs/", "git commit", "an agent started"}
        self.assertEqual({said for said, was in self.answers("builder").items() if was}, refusals)

    def test_the_main_agent_and_every_type_the_guard_does_not_hold_are_as_they_were(self) -> None:
        for kind in (None, "", "general-purpose", "Explore", "claude-code-guide", "Reader", "builder ", "Lead"):
            with self.subTest(kind=kind):
                self.assertEqual({said for said, was in self.answers(kind).items() if was}, set())

    def test_a_lead_is_as_it_was_but_for_an_agent_it_starts_as_a_type_the_guard_does_not_hold(self) -> None:
        self.assertEqual({said for said, was in self.answers("lead").items() if was}, {"an agent started"})

    def test_a_call_that_is_not_refused_prints_nothing_and_leaves_no_record(self) -> None:
        for kind in (None, "lead", "general-purpose", "builder", "reader", "doc-keeper"):
            with self.subTest(kind=kind):
                event = call(kind, "Bash", {"command": READ_COMMAND}, cwd=str(self.repo))
                self.assertEqual(asked(event), (None, []))


class WhatALeadStarts(Scratch):
    def start(self, given: object) -> str:
        return refused(call("lead", "Agent", given, cwd=str(self.repo)))

    def test_a_lead_starts_a_reader_a_doc_keeper_and_a_builder(self) -> None:
        for kind in ("reader", "doc-keeper", "builder"):
            with self.subTest(starts=kind):
                event = call("lead", "Agent", {"subagent_type": kind, "prompt": "p"}, cwd=str(self.repo))
                self.assertEqual(asked(event), (None, []))

    def test_a_lead_is_refused_every_other_type_and_the_line_names_it(self) -> None:
        others = ("general-purpose", "fork", "lead", "Explore", "Plan", "claude-code-guide", "web-fetch", "claude")
        for kind in (*others, "Reader", "builder ", "doc_keeper"):
            with self.subTest(starts=kind):
                why = self.start({"subagent_type": kind, "prompt": "p", "description": "d"})
                self.assertTrue(why.startswith(hook.RULES["lead"][1] + " Refused: it starts `"), why)
                self.assertIn(f"`{kind}`, a type the guard does not hold", why)

    def test_a_start_that_names_no_type_is_a_general_purpose_agent_and_is_refused(self) -> None:
        for given in ({"prompt": "p"}, {"subagent_type": None, "prompt": "p"}, {"subagent_type": "", "prompt": "p"}):
            with self.subTest(tool_input=given):
                self.assertIn("`general-purpose`, a type the guard does not hold", self.start(given))

    def test_a_start_the_guard_cannot_read_goes_on_and_the_record_says_so(self) -> None:
        cases = {"the call holds no input": (None, "general-purpose", ["reader"]), "the call names no agent type": (
            {"subagent_type": 5}, {"subagent_type": ["reader"]}, {"subagent_type": {"reader": 1}})}
        for why, inputs in cases.items():
            for given in inputs:
                with self.subTest(tool_input=given):
                    answer, (record,) = asked(call("lead", "Agent", given))
                    self.assertIsNone(answer)
                    self.assertEqual((record["gate"], record["why"], record["agent_type"]), ("not placed", why, "lead"))

    def test_a_refused_start_leaves_a_record_under_the_leads_rule(self) -> None:
        answer, (record,) = asked(call("lead", "Agent", {"subagent_type": "general-purpose", "prompt": "p"}))
        self.assertIsNotNone(answer)
        kept = {key: record[key] for key in ("kind", "phase", "name", "agent_type", "gate", "rule", "target")}
        wanted = {"kind": "tool", "phase": "start", "name": "Agent", "agent_type": "lead", "gate": "refused"}
        self.assertEqual(kept, wanted | {"rule": "lead-held", "target": "general-purpose"})

    def test_the_main_agent_starts_any_type_a_lead_included(self) -> None:
        for kind in ("lead", "general-purpose", "fork", "Explore", None):
            with self.subTest(starts=kind):
                given = {"prompt": "p"} if kind is None else {"subagent_type": kind, "prompt": "p"}
                self.assertEqual(asked(call(None, "Agent", given)), (None, []))


class WhereAWriterWrites(Scratch):
    def test_a_builder_writes_under_crates_of_its_worktree_and_is_refused_outside_it(self) -> None:
        self.assertEqual(self.write("builder", self.repo / "crates/engine/src/new.rs"), "")
        why = self.write("builder", self.repo / "Cargo.toml")
        self.assertIn("`builder` writes files only under `crates/`", why)
        self.assertIn("Refused: `Cargo.toml` is not under `crates/` of a worktree.", why)
        # A path in no worktree is named by its end, which tells it, however long the folders above it are.
        far = self.outside / ("deep/" * 30) / "crates" / "a.rs"
        why = self.write("builder", far).replace("\\", "/")
        self.assertIn("Refused: `...", why)
        self.assertIn("deep/crates/a.rs` is not under `crates/` of a worktree.", why)

    def test_a_doc_keeper_writes_under_docs_of_its_worktree_and_is_refused_outside_it(self) -> None:
        self.assertEqual(self.write("doc-keeper", self.repo / "docs/design/harness.md", "Edit"), "")
        why = self.write("doc-keeper", self.repo / "AGENTS.md", "Edit")
        self.assertIn("`doc-keeper` writes files only under `docs/`", why)
        self.assertIn("Refused: `AGENTS.md` is not under `docs/` of a worktree.", why)

    def test_a_writer_is_refused_a_gate_file_wherever_it_is(self) -> None:
        # The names are tools/idleq.py's, which holds a landing to them: this is the hook's copy.
        self.assertEqual(hook.LEADS, idleq.GUARDED)
        for name in sorted(hook.LEADS) + [".cargo/config.toml"]:
            for kind, folder in (("builder", "crates/editor/ui"), ("builder", "crates"), ("doc-keeper", "docs")):
                with self.subTest(kind=kind, path=f"{folder}/{name}"):
                    self.assertTrue(idleq.gate_file(f"{folder}/{name}"))
                    why = self.write(kind, self.repo / folder / name, "Edit")
                    self.assertIn(f"{folder}/{name}` is a gate file, the lead's to change", why)
        for name in ("Cargo.toml.rs", "cargo.rs", "build.rs", "agents.rs", "cargo/config.toml"):
            self.assertFalse(idleq.gate_file(f"crates/engine/{name}"))
            self.assertEqual(self.write("builder", self.repo / "crates/engine" / name), "")
        self.assertEqual(self.write("doc-keeper", self.repo / "docs/design/agents.md"), "")

    def test_the_folder_is_the_worktrees_own_and_no_other_of_that_name(self) -> None:
        for path in ("crates", "cratesmore/a.rs", "tools/crates/a.rs", "docs/crates/a.rs", ".git/crates/a.rs"):
            with self.subTest(path=path):
                self.assertTrue(self.write("builder", self.repo / path))
        self.assertTrue(self.write("builder", self.outside / "crates/a.rs"))
        self.assertTrue(self.write("doc-keeper", self.outside / "docs/a.md"))
        self.assertTrue(self.write("builder", self.repo / "crates/../docs/a.md"))

    def test_a_relative_path_is_taken_from_the_events_working_folder(self) -> None:
        self.assertEqual(self.write("builder", "crates/engine/a.rs"), "")
        self.assertTrue(self.write("builder", "docs/a.md"))
        self.assertEqual(self.write("doc-keeper", "../repo/docs/a.md"), "")

    def test_a_worktree_inside_another_checkout_is_its_own(self) -> None:
        # A lead's worktree is `local/wt/NN` inside the checkout the session started in.
        inner = self.repo / "local/wt/284"
        (inner / "crates").mkdir(parents=True)
        (inner / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
        self.assertEqual(self.write("builder", inner / "crates/a.rs"), "")
        self.assertTrue(self.write("builder", inner / "tools/hook.py"))
        self.assertTrue(self.write("builder", self.repo / "local/crates/a.rs"))


READS = (
    "ls -la tools && cat AGENTS.md | head -40",
    "cd C:/work/o2 && git status --short && git rev-parse --abbrev-ref HEAD && git write-tree",
    "git -C local/wt/9 log --oneline -5; git diff --stat origin/main...HEAD -- tools | tail -3",
    "git show HEAD:tools/hook.py | sed -n '1,40p'",
    "git branch --show-current; git branch -a; git tag -l 'v*'; git stash list; git worktree list; git remote -v",
    "git config --get core.hooksPath",
    "grep -rn \"a\\|b\" tools/*.py 2>/dev/null | wc -l",
    "grep -c $'\\r' crates/engine/src/lib.rs",
    "sed -n 119,128p docs/design/glossary.md; sed -n '/^## Owners/,/^## /p' docs/design/harness.md",
    "export GH_CONFIG_DIR=/x/gh && gh issue view 284 --comments",
    "GH_CONFIG_DIR=/x/gh gh issue list --state open --limit 200 --json number,title",
    "gh api user --jq .login",
    "gh api -X GET search/issues -f q=guard",
    "gh pr view 290 --json files; gh pr diff 290 | head -50; gh search issues guard",
    "python tools/look.py about guard 2>&1 | head -40",
    "python tools/look.py name _worktree tools; python tools/check --list; python tools/gatelog.py --sessions",
    "sed -n -e 5p -e 7p AGENTS.md; awk -F: '{print $1}' names.txt; uniq -c -- names.txt",
    "git branch -vv; git branch --contains HEAD; git tag -n5 -l 'v*'",
    "python tools/doctor.py --no-fetch; python tools/issue.py --ready; python tools/land.py --last",
    f"python {ROOT.as_posix()}/tools/land.py --last",
    f"cd {ROOT.as_posix()} && python tools/look.py about guard | head -5; python tools/check --list",
    "cd tools && python ../tools/look.py list",
    "git config --global --get user.name; git config -l; git remote -v; git stash list --stat",
    "echo $(( (2 + 3) * 4 )); echo $((1 + $(wc -l < AGENTS.md)))",
    "cat <<E\\OF\n$(rm x)\nEOF\nls",
    "sed -n '45,53p;160,172p' docs/design/glossary.md; sed -e 's/we/us/' -e '/new/p' AGENTS.md",
    "python --version; cargo --version; rustc --version; node --version",
    "cargo tree -p o2-engine --locked -e features | head",
    "for f in a b c; do echo $f $(grep -c x $f); done",
    "if [ -f Cargo.toml ]; then wc -l Cargo.toml; else echo none; fi",
    "W=$(ls -d ~/.cargo/registry/src/*/winit-0.30.13); echo $W; grep -n 'pub repeat' $W/src/event.rs | head",
    "git ls-files crates | grep -v node_modules | xargs wc -l | sort -n | tail -5",
    "find tools -name '*.py' -newer AGENTS.md | sort",
    "awk 'length > 110 {print FILENAME\": \"FNR}' tools/hook.py",
    "cat <<'EOF'\nrm -rf everything > file\n$(git stash)\nEOF\necho done",
    "cat <<\\EOF\n$(rm x) `rm y`\nEOF",
    "cat <<EOF\nrm -rf $HOME \"left open; $(git rev-parse HEAD)\nEOF\ngit status",
    "git -C local/wt/9 status --porcelain; git --no-pager diff --stat",
    "sort names.txt | uniq -c -f 1 | sort -rn | head",
    "env -u GIT_DIR git status; command -v git; git status -h; rg -n guard tools",
    "echo \"a > b; rm c\" 'd | tee e' # > f",
    "(cd tools && ls) | wc -l; echo `git rev-parse HEAD` >&2; echo ok > /dev/null 2>&1",
    "cat < AGENTS.md; wc -l <<< \"$(cat AGENTS.md)\"; diff <(git ls-files) <(ls)",
    "until grep -q state: run.log; do grep -c x run.log; done; tail -3 run.log",
    "echo $((1 + 2)); echo ${HOME:-none}; env | grep ^GIT_; env LC_ALL=C sort AGENTS.md | head -1",
)
WRITES = (
    ("echo x > notes.txt", "a redirect writes to `notes.txt`"),
    ("git log >> out.txt", "a redirect writes"),
    ("echo x > /a/folder/that/is/long/enough/to/be/cut/from/the/left/of/its/path/notes.txt", "writes to `..."),
    ("echo x > /a/folder/that/is/long/enough/to/be/cut/from/the/left/of/its/path/notes.txt", "/path/notes.txt`"),
    ("ls &> all.txt", "a redirect writes"),
    ("ls >", "a redirect writes"),
    ("cat a | tee b", "`tee` is not on the read list"),
    ("rm -rf target", "`rm` is not on the read list"),
    ("mkdir -p x && touch x/y", "`mkdir`"),
    ("cp a b; mv b c", "`cp`"),
    ("cd tools && sed -i 's/a/b/' hook.py", "`sed -i` edits a file"),
    ("sed -ni.bak 5p x", "`sed -i` edits a file"),
    ("sed --in-place=.bak s/a/b/ x", "`sed -i` edits a file"),
    ("sort -o out.txt in.txt", "`sort -o` writes a file"),
    ("find . -name '*.orig' -delete", "`find -delete`"),
    ("find . -name '*.rs' -exec rm {} +", "`find -exec`"),
    ("awk '{print $1 > \"out.txt\"}' in.txt", "`awk` program writes"),
    ("awk 'BEGIN{system(\"rm x\")}'", "`awk` program writes"),
    ("python -c 'open(\"x\", \"w\")'", "`python -c`"),
    ("python - <<'EOF'\nprint(1)\nEOF", "`python -`"),
    ("python tools/verify.py --focused", "`python tools/verify.py`"),
    ("python tools/names.py --folder", "`python tools/names.py`"),
    ("python tools/names.py _worktree tools", "`python tools/names.py`"),
    ("python tools/dispatch.py --reads abc", "`python tools/dispatch.py`"),
    ("python tools/doctor.py", "`python tools/doctor.py `"),
    ("python tools/issue.py local/draft.md", "`python tools/issue.py local/draft.md`"),
    ("mode=--clear && python tools/land.py \"$mode\"", "an argument the shell fills in"),
    ("python tools/issue.py --ready $(echo local/draft.md)", "an argument the shell fills in"),
    ("python tools/doctor.py `echo --no-fetch`", "an argument the shell fills in"),
    ("python", "`python (no script)`"),
    ("cargo build --locked", "`cargo build`"),
    ("cargo tree", "`cargo tree`"),
    ("cargo fmt --all", "`cargo fmt`"),
    ("npm --prefix crates/editor/ui ci", "`npm`"),
    ("git add -A", "`git add`"),
    ("git commit -m x", "`git commit`"),
    ("git -C local/wt/9 stash", "`git stash`"),
    ("git stash pop", "`git stash`"),
    ("git checkout -- tools/hook.py", "`git checkout`"),
    ("git reset --hard", "`git reset`"),
    ("git branch -D old", "`git branch`"),
    ("git branch new", "`git branch`"),
    ("git tag v1", "`git tag`"),
    ("git config user.name x", "`git config`"),
    ("git worktree add ../x", "`git worktree`"),
    ("git fetch origin", "`git fetch`"),
    ("git push", "`git push`"),
    ("git diff --output=patch.diff", "`git diff --output` writes a file"),
    ("gh issue comment 284 --body x", "`gh issue comment`"),
    ("gh issue create --title x", "`gh issue create`"),
    ("gh pr merge 290", "`gh pr merge`"),
    ("gh api repos/o/r/issues -f title=x", "`gh api`"),
    ("gh api -X DELETE repos/o/r/labels/x", "`gh api`"),
    ("gh api --method=POST repos/o/r/issues", "`gh api`"),
    ("gh issue view 284 --web", "opens a browser"),
    ("echo $(rm -rf x)", "`rm`"),
    ("echo \"$(git stash)\"", "`git stash`"),
    ("echo `touch x`", "`touch`"),
    ("cat <(curl http://x)", "`curl`"),
    ("ls | xargs rm", "`xargs rm`"),
    ("ls | xargs -n 1 git rm", "`xargs git`"),
    ("echo 'a.txt b.txt' | xargs uniq", "`xargs uniq`"),
    ("echo -- -i | xargs sed s/a/b/", "`xargs sed`"),
    ("cat a | uniq - copy.txt", "`uniq` given two files"),
    ("env FOO=1 rm x", "`rm`"),
    ("command rm x", "`rm`"),
    ("if true; then rm x; fi", "`rm`"),
    ("for f in a b; do rm $f; done", "`rm`"),
    ("f(){ rm x; }; f", "a shell function"),
    ("look(){ python tools/look.py about \"$1\"; }; look guard", "a shell function"),
    ("touch marker.txt; touch() { true; }", "`touch`"),
    ("rm -rf x; rm() { true; }", "`rm`"),
    ("false && ls() { true; }; ls", "a shell function"),
    ("B=target/debug/o2-run.exe; $B run", "`$B`"),
    ("./target/debug/o2-run.exe --steps 2", "o2-run.exe` is not on the read list"),
    ("bash -c 'rm x'", "`bash`"),
    ("eval rm x", "`eval`"),
    ("cat a\nrm b", "`rm`"),
    ("ls; rm b", "`rm`"),
    ("ls & rm b", "`rm`"),
    ("ls || rm b", "`rm`"),
    ("cat <<EOF\n$(git stash)\nEOF", "`git stash`"),
    ("cat <<EOF\nplain `touch x` text\nEOF\nls", "`touch`"),
    ("cat <<-EOF\n\t$(rm x)\n\tEOF", "`rm`"),
    ("git -c core.pager=less log", "`git -c` sets what git runs"),
    ("git -c alias.st='!rm x' st", "`git -c` sets what git runs"),
    ("git --exec-path=/x status", "`git --exec-path` sets what git runs"),
    ("function f { rm x; }; f", "a shell function"),
    ("function f() { rm x; }", "a shell function"),
    ("echo $(( $(touch marker.txt) 1 ))", "`touch`"),
    ("echo $(( 1 + `rm x` ))", "`rm`"),
    ("echo x > '$null'", "a redirect writes to `$null`"),
    ("echo x > $null", "a redirect writes to `$null`"),
    ("cat <<E\\OF\nhi\nEOF\nrm -rf x", "`rm`"),
    ("cat <<E'O'F\nhi\nEOF\nrm x", "`rm`"),
    ("cat <<\"EOF\"\nhi\nEOF\nrm x", "`rm`"),
    ("sed -n '1w copy.txt' README.md", "`sed` script may write"),
    ("sed 's/a/b/w out.txt' in.txt", "`sed` script may write"),
    ("sed '1e touch x' in.txt", "`sed` script may write"),
    ("sed 's/a/b/e' in.txt", "`sed` script may write"),
    ("git config review.mode list", "`git config`"),
    ("git config user.name get", "`git config`"),
    ("git config --global --get user.name --unset", "`git config`"),
    ("git remote -v add evil https://example.com/r.git", "`git remote`"),
    ("git stash show --include-untracked -p stash@{0} --output=x", "--output"),
    ("git worktree list --expire now", "`git worktree`"),
    ("python docs/tools/look.py list", "is not the harness's `tools/look.py`"),
    ("cd docs && python tools/look.py list", "is not the harness's `tools/look.py`"),
    ("cd docs; cd .. | true; python tools/look.py list", "a path the guard cannot place"),
    ("cd docs; (cd ..); python tools/look.py list", "a path the guard cannot place"),
    ("cd \"$PWD\" && python tools/look.py list", "a path the guard cannot place"),
    ("true; cd . && python tools/look.py list", "a path the guard cannot place"),
    ("pushd tools; python look.py list", "`python look.py`"),
    ("env -C docs python tools/look.py list", "a path the guard cannot place"),
    ("if cd docs; then python tools/look.py list; fi", "a path the guard cannot place"),
    ("command cd docs && python tools/look.py list", "a path the guard cannot place"),
    ("X=1 cd docs; python tools/look.py list", "a path the guard cannot place"),
    ("{ cd docs; }; python tools/look.py list", "a path the guard cannot place"),
    ("echo $((rm x); echo)", "cannot be read as shell commands"),
    ("./cat README.md", "a program is named with no folder"),
    ("/usr/local/bin/grep -n x AGENTS.md", "a program is named with no folder"),
    ("echo 'touch copy.txt' | xargs env", "`xargs` with no program on the line"),
    ("ls | xargs", "`xargs` with no program on the line"),
    ("uniq -- README.md -copy.txt", "`uniq` given two files"),
    ("git branch -uorigin/main", "`git branch`"),
    ("git branch -vd old", "`git branch`"),
    ("git tag -dv1", "`git tag`"),
    ("sed -n 's|O2|O2|w copy.txt' README.md", "`sed` script may write"),
    ("sed -f script.sed in.txt", "`sed -f` runs a script"),
    ("awk -f report.awk README.md", "`awk -f` runs a script"),
    ("sort a | uniq -c counted.txt out.txt", "`uniq` given two files"),
    ("rg --pre ./run.sh guard", "`rg --pre` runs a command"),
    ("git grep -Oless guard", "`git grep -O` runs a pager"),
    ("git status --help", "opens a manual page"),
    ("git help status", "`git help`"),
    ("gh auth status --show-token", "prints a token"),
    ("gh auth token", "`gh auth token`"),
    ("./tools/install.sh --help", "install.sh` is not on the read list"),
    ("$B --version", "`$B`"),
    ("env -u HOME rm x", "`rm`"),
    ("tree -o out.txt", "`tree`"),
    ("xxd in out", "`xxd`"),
)
UNREAD = ("echo \"left open", "echo 'left open", "echo $(git log", "cat <<", "echo `git log")


class ReadList(unittest.TestCase):
    def test_each_command_that_only_reads_goes_on(self) -> None:
        for command in READS:
            with self.subTest(command=command):
                self.assertEqual(shell("reader", command), "")
                self.assertEqual(shell("doc-keeper", command), "")

    def test_each_command_that_could_write_is_refused_and_the_line_says_which(self) -> None:
        for command, why in WRITES:
            with self.subTest(command=command):
                said = shell("reader", command)
                self.assertIn("A `reader` changes nothing", said)
                self.assertIn(why, said)
                self.assertTrue(shell("doc-keeper", command))

    def test_a_line_the_splitter_cannot_read_is_not_shown_to_read(self) -> None:
        for command in UNREAD:
            with self.subTest(command=command):
                self.assertIn("cannot be read as shell commands", shell("reader", command))
                self.assertEqual(shell("builder", command), "")

    def test_a_builder_runs_any_command_but_a_git_or_gh_that_is_no_read(self) -> None:
        passes = ("echo x > crates/a.rs", "rm -rf target/tmp", "sed -i s/a/b/ crates/a.rs", "cargo fmt --all")
        passes += ("python - <<'EOF'\nimport subprocess\nsubprocess.run(['git', 'stash'])\ngit stash\nEOF",)
        passes += ("python tools/verify.py --focused > target/v.txt 2>&1; echo $?", "npm --prefix crates/editor/ui ci")
        passes += ("git status --short && git diff -- crates | head", "git write-tree", "gh issue view 284")
        for command in passes:
            with self.subTest(command=command):
                self.assertEqual(shell("builder", command), "")
        held = ("git stash", "cd crates && git checkout -- .", "cargo fmt; git add -A; git commit -m x")
        held += ("cat > crates/a.rs <<EOF\n$(git stash)\nEOF", "git -c core.fsmonitor=x status")
        held += ("function f { git stash; }; f", "f() { git stash; }; f", "echo $(( $(git push) ))")
        held += ("cat <<E\\OF\nhi\nEOF\ngit push", "git config user.name get", "git remote -v add x y")
        held += ("git push", "ls | xargs git rm", "gh issue comment 284 --body x", "for f in a; do git reset; done")
        for command in held:
            with self.subTest(command=command):
                self.assertIn("A `builder` writes files only under `crates/`", shell("builder", command))

    def test_a_harness_tool_is_one_at_a_root_of_this_repository(self) -> None:
        with tempfile.TemporaryDirectory() as held:
            other = Path(held) / "other"
            (other / ".git").mkdir(parents=True)
            (other / "tools").mkdir()
            for command in (f"python {other.as_posix()}/tools/look.py list", "cd other && python tools/look.py list"):
                with self.subTest(command=command):
                    said = refused(call("reader", "Bash", {"command": command}, cwd=held))
                    self.assertIn("is not the harness's `tools/look.py`", said)
        self.assertEqual(shell("reader", f"python {ROOT.as_posix()}/tools/look.py list"), "")
        no_folder = call("reader", "Bash", {"command": "python tools/look.py list"}) | {"cwd": None}
        self.assertIn("a path the guard cannot place", refused(no_folder))
        full = call("reader", "Bash", {"command": f"cd {ROOT.as_posix()} && python tools/look.py list"}) | {"cwd": None}
        self.assertEqual(refused(full), "")

    def test_powershell_is_read_by_its_own_grammar(self) -> None:
        reads = ("Get-ChildItem tools | Select-Object -First 5", "git status; Get-Content AGENTS.md 2>$null")
        reads += ("Select-String -Path tools/*.py -Pattern 'it''s' | Measure-Object", "gc AGENTS.md > $null")
        reads += ("Test-Path tools | Out-Null",)
        for command in reads:
            with self.subTest(command=command):
                self.assertEqual(shell("reader", command, "PowerShell"), "")
        writes = ("Set-Content x y", "Get-Content a | Out-File b", "Remove-Item x", "git status; git stash")
        writes += ("gc a > b.txt", "Get-ChildItem | ForEach-Object { Remove-Item $_ }", "& 'C:/x/tool.exe' run")
        writes += ("gc a > '$null'", "Write-Output x > \"`$null\"", ".\\run.ps1")
        for command in writes:
            with self.subTest(command=command):
                self.assertTrue(shell("reader", command, "PowerShell"))
        self.assertTrue(shell("builder", "cargo fmt; git commit -m x", "PowerShell"))
        self.assertEqual(shell("builder", "Remove-Item target/tmp -Recurse", "PowerShell"), "")


class WhatTheGuardCannotPlace(Scratch):
    def test_an_event_it_does_not_know_gets_no_answer(self) -> None:
        event = call("reader", "Write", {"file_path": str(self.repo / "a"), "content": ""})
        for name in ("PreCompact", "Notification", "PermissionRequest", ""):
            with self.subTest(event=name):
                self.assertEqual(asked(event, event=name), (None, []))

    def test_an_agent_or_a_tool_it_cannot_name_gets_no_answer(self) -> None:
        given = {"file_path": str(self.repo / "tools/a.py"), "content": ""}
        for kind in (5, None, ["reader"], {"reader": 1}, True):
            with self.subTest(agent_type=kind):
                event = call("reader", "Write", given) | {"agent_type": kind}
                self.assertEqual(asked(event), (None, []))
        for name in (None, 5, ["Write"], "", "write", "mcp__docs__update", "Read", "SendMessage"):
            with self.subTest(tool_name=name):
                event = call("reader", "Write", given) | {"tool_name": name}
                self.assertEqual(asked(event), (None, []))
        missing = call("reader", "Write", given)
        del missing["tool_name"]
        self.assertEqual(asked(missing), (None, []))

    def test_a_writers_call_with_no_path_goes_on_and_the_record_says_so(self) -> None:
        for kind in ("builder", "doc-keeper"):
            for given in (None, {}, {"file_path": 5}, {"file_path": ""}, ["a"], "a", {"path": "docs/a.md"}):
                with self.subTest(kind=kind, tool_input=given):
                    answer, (record,) = asked(call(kind, "Write", given))
                    self.assertIsNone(answer)
                    self.assertEqual((record["gate"], record["why"]), ("not placed", "the call names no path"))
                    self.assertEqual((record["kind"], record["phase"], record["agent_type"]), ("tool", "start", kind))

    def test_a_shell_call_with_no_command_goes_on_and_the_record_says_so(self) -> None:
        for kind in ("reader", "doc-keeper", "builder"):
            for given in (None, {}, {"command": 5}, {"command": ["rm", "x"]}, "rm x"):
                with self.subTest(kind=kind, tool_input=given):
                    answer, (record,) = asked(call(kind, "Bash", given))
                    self.assertIsNone(answer)
                    self.assertEqual((record["gate"], record["why"]), ("not placed", "the call holds no command"))

    def test_a_readers_write_is_refused_by_the_tools_name_alone(self) -> None:
        for given in (None, {}, {"file_path": 5}):
            with self.subTest(tool_input=given):
                self.assertIn("`Write` writes a file", refused(call("reader", "Write", given)))

    def test_the_guards_own_failure_lets_the_call_go_on_and_the_record_says_so(self) -> None:
        given = {"file_path": str(self.repo / "tools/a.py"), "content": ""}
        with mock.patch.object(hook, "_refusal", side_effect=RuntimeError("broken")):
            answer, (record,) = asked(call("reader", "Write", given))
        self.assertIsNone(answer)
        self.assertEqual((record["gate"], record["why"]), ("not placed", "RuntimeError: broken"))
        with mock.patch.object(hook, "_guard", side_effect=RuntimeError("broken")):
            self.assertEqual(asked(call("reader", "Write", given)), (None, []))
        with mock.patch.object(hook, "_split", side_effect=RecursionError("deep")):
            answer, (record,) = asked(call("reader", "Bash", {"command": "ls"}))
        self.assertIsNone(answer)
        self.assertEqual((record["gate"], record["why"]), ("not placed", "RecursionError: deep"))

    def test_an_event_is_read_as_the_utf8_it_is_sent_in(self) -> None:
        # Windows' code page has no character for the byte 0x9D, which U+201D holds in UTF-8.
        event = call("reader", "Write", {"file_path": str(self.repo / "a"), "content": "a \u201d quote"})
        piped = mock.Mock(buffer=io.BytesIO(json.dumps(event, ensure_ascii=False).encode("utf-8")))
        with mock.patch.object(sys, "stdin", piped), contextlib.redirect_stdout(io.StringIO()) as said:
            with mock.patch.object(gatelog, "session_records", lambda *_: None):
                self.assertEqual(hook.main(["claude", "PreToolUse"]), 0)
        self.assertEqual(json.loads(said.getvalue())["hookSpecificOutput"]["permissionDecision"], DENY)
        broken = mock.Mock(buffer=io.BytesIO(b'{"agent_type": "reader", "tool_name": "Write", "x": "\xff"}'))
        with (
            mock.patch.object(sys, "stdin", broken),
            contextlib.redirect_stdout(io.StringIO()) as said,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(hook.main(["claude", "PreToolUse"]), 0)
        self.assertEqual(said.getvalue(), "")

    def test_an_event_that_is_no_json_object_gets_no_answer(self) -> None:
        for text in ("", "not json", "[1, 2]", "null", '"reader"', "{"):
            with self.subTest(stdin=text):
                self.assertEqual(asked(text), (None, []))

    def test_a_refusal_stands_when_its_record_cannot_be_kept(self) -> None:
        event = call("reader", "Write", {"file_path": str(self.repo / "a"), "content": ""})
        with (
            mock.patch.object(gatelog, "session_records", side_effect=OSError("full")),
            mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))),
            contextlib.redirect_stdout(io.StringIO()) as said,
            contextlib.redirect_stderr(io.StringIO()) as errors,
        ):
            self.assertEqual(hook.main(["claude", "PreToolUse"]), 0)
        self.assertEqual(json.loads(said.getvalue())["hookSpecificOutput"]["permissionDecision"], DENY)
        self.assertIn("hook: not recorded", errors.getvalue())


class ARefusal(Scratch):
    def test_it_is_claude_codes_deny_with_the_rule_and_the_reason(self) -> None:
        event = call("builder", "Write", {"file_path": str(self.repo / "tools/hook.py"), "content": ""})
        answer, _ = asked(event)
        self.assertEqual(set(answer), {"hookSpecificOutput"})
        said = answer["hookSpecificOutput"]
        self.assertEqual(set(said), {"hookEventName", "permissionDecision", "permissionDecisionReason"})
        rule, sentence = hook.RULES["builder"]
        self.assertEqual(rule, "builder-held")
        self.assertTrue(said["permissionDecisionReason"].startswith(sentence + " Refused: `"))

    def test_it_leaves_a_start_record_under_the_rules_id_and_the_sessions_tally_counts_it(self) -> None:
        path = self.repo / "tools/hook.py"
        answer, (record,) = asked(call("doc-keeper", "Edit", {"file_path": str(path)}, cwd=str(self.repo)))
        self.assertIsNotNone(answer)
        kept = {key: record[key] for key in ("kind", "phase", "call", "name", "agent", "agent_type", "gate", "rule")}
        wanted = {"kind": "tool", "phase": "start", "call": "t1", "name": "Edit", "agent": "a1"}
        self.assertEqual(kept, wanted | {"agent_type": "doc-keeper", "gate": "refused", "rule": "doc-keeper-held"})
        self.assertIn("is not under `docs/` of a worktree", record["why"])
        self.assertNotIn("result", record)
        _, (unplaced,) = asked(call("builder", "Write", {}) | {"tool_use_id": "t2"})
        logged = [{"tool": "claude", "session": "s"} | one for one in (record, unplaced)]
        with mock.patch.object(gatelog, "entries", return_value=logged):
            with contextlib.redirect_stdout(io.StringIO()) as said:
                gatelog.sessions()
        lines = [" ".join(line.split()) for line in said.getvalue().splitlines()]
        self.assertIn("guard refused: doc-keeper-held 1", lines)
        self.assertIn("guard not placed: Write 1", lines)
        self.assertIn("call Edit 1 failed 1", lines)

    def test_each_held_type_has_a_rule_and_an_agent_definition_of_its_name(self) -> None:
        self.assertEqual(set(hook.RULES), set(hook.HELD) | {hook.LEAD})
        self.assertEqual(len({rule for rule, _ in hook.RULES.values()}), len(hook.RULES))
        for kind in hook.RULES:
            with self.subTest(kind=kind):
                text = (ROOT / ".claude" / "agents" / f"{kind}.md").read_text(encoding="utf-8")
                self.assertIn(f"\nname: {kind}\n", text.split("\n---\n")[0] + "\n")

    def test_the_wiring_sends_the_guard_each_tool_it_holds_and_waits_for_its_answer(self) -> None:
        wiring = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
        (entry,) = wiring["PreToolUse"]
        self.assertEqual(set(entry["matcher"].split("|")), set(hook.WRITES) | set(hook.SHELLS) | set(hook.STARTS))
        (handler,) = entry["hooks"]
        # `|| exit 1`: no way the adapter fails to start may exit 2, on which Claude Code blocks the call.
        self.assertEqual(handler["command"], 'python "$CLAUDE_PROJECT_DIR/tools/hook.py" claude PreToolUse || exit 1')
        self.assertNotIn("async", handler)
        self.assertLessEqual(handler["timeout"], 10)
        for tool in ("claude", "chatgpt", "gemini"):
            self.assertTrue(callable(hook.READERS[tool]))
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual([hook.main(argv) for argv in ([], ["claude"], ["codex", "PreToolUse"])], [1, 1, 1])

    def test_the_other_clis_get_the_answer_they_got(self) -> None:
        given = {"file_path": str(self.repo / "tools/a.py"), "content": ""}
        codex = call("reader", "Write", given)
        with (
            mock.patch.object(gatelog, "session_records", lambda *_: None),
            mock.patch.object(sys, "stdin", io.StringIO(json.dumps(codex))),
            contextlib.redirect_stdout(io.StringIO()) as said,
        ):
            hook.main(["chatgpt", "PreToolUse"])
        self.assertEqual(said.getvalue(), "")
        gemini = {"conversationId": "c", "toolCall": {"name": "write_file", "id": "w", "args": {"Path": "a"}}}
        with (
            mock.patch.object(gatelog, "session_records", lambda *_: None),
            mock.patch.object(sys, "stdin", io.StringIO(json.dumps(gemini))),
            contextlib.redirect_stdout(io.StringIO()) as said,
        ):
            hook.main(["gemini", "PreToolUse"])
        self.assertEqual(said.getvalue(), '{"decision": "allow"}')


# --- A wait: every agent's foreground sleep, in a loop or over 10 s (Tyler, 2026-12-20, issue #301) -----------------

# The waits of past builds, from the session log: the #209 lead's loop first, then the others, and a retry loop.
LOOPS = (
    "cd /repo/local/wt/209 && for i in $(seq 1 17); do sleep 10; done; git status --short | head -30",
    'until grep -q "^exit " local/focused.log 2>/dev/null; do sleep 5; done; tail -15 local/focused.log',
    "for i in $(seq 1 32); do [ -f local/out/review.txt ] && break; sleep 5; done",
    "end=$(( $(date +%s)+150 )); until [ $(date +%s) -ge $end ]; do sleep 5; done; ls",
    "for i in 1 2 3; do gh pr view 290 && break; sleep 2; done",
    'until [ "$(sleep 10; cat state.txt)" = done ]; do :; done',
    'while :; do case "$(cat state)" in\ndone) break ;;\n*) sleep 2 ;;\nesac; done',
    "(while true; do sleep 1; done)",
    'while :; do case "$state" in\ndone|failed) break ;; *) sleep 2 ;; esac; done',
    "for i in 1 2; do command python -c 'import time; time.sleep(2)' -v; done",
    'for i in 1 2; do python -c "import time; time.sleep($i)"; done',
)
# Single sleeps over 10 s, each with the seconds its refusal names.
LONG = (
    ("sleep 170; tail -5 out.txt", 170),
    ('cd /repo/local/wt/207 && python -c "import time; time.sleep(165)"; git status --short', 165),
    ("sleep 1m", 60),
    ("sleep 8; cat x; sleep 8", 16),
    ("sleep 11", 11),
    ("N=1; sleep 30 $N", 30),
    ('python -c "import time; n=1; time.sleep(n); time.sleep(30)"', 30),
    ('python -u -c "import time; time.sleep(15); time.sleep(x)"', 15),
    ("python -uc 'import time; time.sleep(30)'", 30),
)
PS_WAITS = (
    ("while (-not (Test-Path x)) { Start-Sleep 5 }", "in a loop"),
    ("while (-not (Test-Path x))\n{\n Start-Sleep 5\n}", "in a loop"),
    ("do\n{\n Start-Sleep 5\n} until (Test-Path x)", "in a loop"),
    ("do { Start-Sleep 5; } until (Test-Path x)", "in a loop"),
    ("1..10 | % { Start-Sleep 1 }", "in a loop"),
    ("while ($true) { [System.Threading.Thread]::Sleep(1000) }", "in a loop"),
    ("Start-Sleep -Seconds 20; Get-Date", "20 s, over 10"),
    ("Start-Sleep -Milliseconds 15000", "15 s, over 10"),
    ("timeout /t 30", "30 s, over 10"),
    ("timeout /T 30 /NOBREAK", "30 s, over 10"),
    ("Start-Sleep -Seconds:30", "30 s, over 10"),
    ("[System.Threading.Thread]::Sleep(30000)", "30 s, over 10"),
    ("$samples = foreach ($i in 1..30) { Start-Sleep 2; Get-Date }", "in a loop"),
    ("1..30 | ForEach-Object -Begin { $n = 0 } -Process { Start-Sleep 2; $n++ }", "in a loop"),
    ("while (-not (Test-Path ready)) { $null = Start-Sleep 2 }", "in a loop"),
    ("$samples=foreach ($i in 1..30) { Start-Sleep 2 }", "in a loop"),
    ("while ($true) { $null=Start-Sleep 2 }", "in a loop"),
    ("1..30 | ForEach-Object -Begin { if ($true) { $n = 0 } } -Process { Start-Sleep 2 }", "in a loop"),
    ("1..30 | ForEach-Object { $n = 0 } { Start-Sleep 2 } { $n }", "in a loop"),
    ("Start-Sleep -Seconds:30 -ErrorAction Stop", "30 s, over 10"),
    ("[System.Threading.Thread]::Sleep(-1)", "without end"),
)
# Nearby lines that are no such wait, each as (tool, command).
NO_WAITS = (
    ("Bash", "sleep 10; cat x"),
    ("Bash", "sleep 1; cat x"),
    ("PowerShell", "taskkill /IM x.exe | Out-Null; Start-Sleep 8"),
    ("Bash", "sleep $N; cat x"),
    ("Bash", "for f in a b; do echo $f; done; sleep 1"),
    ("Bash", "while read l; do echo $l; done < f"),
    ("PowerShell", "foreach ($f in ls) { $f.Name }; Start-Sleep 1"),
    ("PowerShell", "if ($x) { Start-Sleep 1 }"),
    ("PowerShell", "Get-Date }; Start-Sleep 1"),
    ("Bash", "timeout 30 ls"),
    ("Bash", 'echo "left open; sleep 60'),
    ("Bash", 'case "$x" in\ndone) echo d ;;\nesac; sleep 1'),
    ("Bash", "for i in 1 2; do command -v sleep; done"),
    ("Bash", "python -c \"print('time.sleep(30)')\""),
    ("Bash", 'python tools/example.py -c "sleep(60)"'),
    ("PowerShell", "1..3 | ForEach-Object -Begin { $n = 0 } -End { $n }; Start-Sleep 1"),
    ("PowerShell", "[System.Threading.Thread]::Sleep(5000)"),
    ("PowerShell", "1..3 | ForEach-Object -Process { $_ } -End { Start-Sleep 1 }"),
    ("PowerShell", "if ($x) { Get-Date } else { Start-Sleep 1 }"),
    ("Bash", "for i in 1 2; do command -pv sleep; done"),
)
# The main agent, a lead, the held types and a type the guard does not hold.
EVERY = (None, "lead", "reader", "doc-keeper", "builder", "general-purpose")


class AWait(unittest.TestCase):
    def test_a_foreground_sleep_in_a_loop_is_refused_for_every_agent_with_the_way_to_wait(self) -> None:
        for kind in EVERY:
            for command in LOOPS:
                with self.subTest(kind=kind, command=command):
                    said = shell(kind, command)
                    self.assertTrue(said.startswith(hook.SLEPT[1] + " Refused: it sleeps in a loop."), said)
                    self.assertIn("`run_in_background`", said)
                    self.assertIn('"Waiting" in the work-issue skill\'s build.md', said)

    def test_single_sleeps_over_ten_seconds_are_refused_and_the_line_names_their_sum(self) -> None:
        for kind in EVERY:
            for command, seconds in LONG:
                with self.subTest(kind=kind, command=command):
                    self.assertTrue(shell(kind, command).endswith(f"Refused: it sleeps {seconds} s, over 10."))

    def test_powershell_waits_are_read_by_its_own_grammar(self) -> None:
        for kind in (None, "lead", "builder"):
            for command, why in PS_WAITS:
                with self.subTest(kind=kind, command=command):
                    self.assertTrue(shell(kind, command, "PowerShell").endswith(f"Refused: it sleeps {why}."))

    def test_a_call_in_the_background_and_a_watch_go_on(self) -> None:
        for kind in (None, "lead", "builder"):
            for command in (*LOOPS, *(line for line, _ in LONG)):
                with self.subTest(kind=kind, command=command):
                    background = call(kind, "Bash", {"command": command, "run_in_background": True})
                    self.assertEqual(asked(background), (None, []))
                    self.assertEqual(asked(call(kind, "Monitor", {"command": command})), (None, []))
        # Only `true` is the background: any other value is a foreground call.
        self.assertTrue(refused(call(None, "Bash", {"command": "sleep 60", "run_in_background": "true"})))

    def test_nearby_lines_go_on_for_the_main_agent_and_a_lead_with_no_record(self) -> None:
        for kind in (None, "lead"):
            for name, command in NO_WAITS:
                with self.subTest(kind=kind, command=command):
                    self.assertEqual(asked(call(kind, name, {"command": command})), (None, []))

    def test_a_readers_line_that_moves_into_tools_in_a_block_still_reads(self) -> None:
        reads = call("reader", "PowerShell", {"command": "& { cd tools; python ../tools/look.py list }"})
        self.assertEqual(refused(reads), "")

    def test_a_held_workers_wait_is_refused_under_the_wait_and_its_other_lines_as_before(self) -> None:
        self.assertIn("Refused: it sleeps in a loop", shell("reader", LOOPS[0]))
        self.assertIn("A `reader` changes nothing", shell("reader", "sleep 5; rm x"))
        self.assertEqual(shell("reader", "sleep 5; cat x"), "")

    def test_it_leaves_a_start_record_under_its_own_rule_and_the_sessions_tally_counts_it(self) -> None:
        answer, (record,) = asked(call(None, "Bash", {"command": LOOPS[0]}))
        self.assertEqual(answer["hookSpecificOutput"]["permissionDecision"], DENY)
        kept = {key: record[key] for key in ("kind", "phase", "name", "agent_type", "gate", "rule", "why")}
        wanted = {"kind": "tool", "phase": "start", "name": "Bash", "agent_type": ""}
        self.assertEqual(kept, wanted | {"gate": "refused", "rule": "foreground-sleep", "why": "it sleeps in a loop"})
        with mock.patch.object(gatelog, "entries", return_value=[{"tool": "claude", "session": "s"} | record]):
            with contextlib.redirect_stdout(io.StringIO()) as said:
                gatelog.sessions()
        lines = [" ".join(line.split()) for line in said.getvalue().splitlines()]
        self.assertIn("guard refused: foreground-sleep 1", lines)

    def test_a_wait_the_guard_cannot_judge_goes_on_with_no_record(self) -> None:
        for given in (None, "sleep 60", {"command": ["sleep", "60"]}, {}):
            with self.subTest(tool_input=given):
                self.assertEqual(asked(call(None, "Bash", given)), (None, []))
        with mock.patch.object(hook, "_split", side_effect=RecursionError("deep")):
            self.assertEqual(asked(call("lead", "Bash", {"command": "sleep 60"})), (None, []))
        self.assertNotIn(hook.SLEPT[0], {rule for rule, _ in hook.RULES.values()})


class APastBuild(Scratch):
    """The calls the session log holds for the build of #209, by its lead, its builder and its doc-keeper, and
    the shell commands of the ten readers of #157's build. Each is given to the guard as the agent type the
    lead's instructions now start that worker as, and each of the lead's two starts as the type it now starts
    that worker as, and each must go on: none of them changed anything its kind may not.

    The log keeps a command's first 120 characters alone, so a command it cut is not in the file: 364 of the
    441 shell commands of the builder and the readers. A cut command cannot be judged, and a test that judged
    its start would show nothing of the call that ran. A lead's command is not kept either, since the guard
    reads nothing of a lead's call. A path that names a user or a session's folder is rewritten, and the
    checkout is `/repo`.
    """

    def setUp(self) -> None:
        super().setUp()
        # The build's worktrees stand for worktrees of this repository: their checkout is not on this machine.
        ours = lambda root: root.as_posix().endswith(("/repo/local/wt/157", "/repo/local/wt/209"))  # noqa: E731
        patched = mock.patch.object(hook, "_ours", ours)
        patched.start()
        self.addCleanup(patched.stop)

    def rows(self) -> list[dict]:
        return [json.loads(line) for line in CALLS.read_text(encoding="utf-8").splitlines() if line.strip()]

    def event(self, row: dict) -> dict:
        if row["name"] in hook.SHELLS:
            given: dict = {"command": row.get("command", "")}
        elif "starts" in row:
            given = {"subagent_type": row["starts_as"], "prompt": ""}
        else:
            place = self.outside / "a.txt" if row.get("outside") else self.repo / row["inside"]
            given = {hook.WRITES[row["name"]]: str(place)}
        return call(row["as"] or None, row["name"], given, cwd=str(self.repo))

    def test_the_file_holds_the_build_it_says(self) -> None:
        rows = self.rows()
        agents = {row["agent"] for row in rows}
        self.assertEqual(agents, {"lead", "builder", "doc-keeper"} | {f"reader-{n}" for n in range(1, 11)})
        self.assertEqual({row["was"] for row in rows}, {"lead", "general-purpose"})
        wired = set(hook.WRITES) | set(hook.SHELLS) | set(hook.STARTS)
        self.assertLessEqual({row["name"] for row in rows}, wired)
        self.assertFalse([row for row in rows if "command" in row and not row["command"]])
        kept = [row["agent"].split("-")[0] for row in rows if "command" in row]
        self.assertEqual((kept.count("reader"), kept.count("builder"), kept.count("lead")), (65, 12, 0))
        writes = [row for row in rows if row["name"] in hook.WRITES]
        self.assertTrue(any(row["agent"] == "builder" for row in writes))
        self.assertTrue(any(row["agent"] == "doc-keeper" for row in writes))
        # No path that names a user: the file is tracked, and the repository is public.
        names_a_user = re.compile(r"(?i)[a-z]:[\\/]+users[\\/]|/home/\w|/users/\w")
        self.assertIsNone(names_a_user.search(CALLS.read_text(encoding="utf-8")))

    def test_each_call_of_the_build_goes_on_under_the_type_it_is_now_started_as(self) -> None:
        for number, row in enumerate(self.rows(), 1):
            with self.subTest(line=number, agent=row["agent"], name=row["name"]):
                self.assertEqual(asked(self.event(row)), (None, []))

    def test_the_same_calls_from_a_reader_show_what_the_rule_stops(self) -> None:
        # The builder's and the doc-keeper's writes, and the builder's commands that change a file, are what a
        # reader may not do: the guard tells the kinds apart on the same calls.
        rows = [row for row in self.rows() if row["agent"] in ("builder", "doc-keeper")]
        stopped = [row for row in rows if refused(self.event(row | {"as": "reader"}))]
        self.assertEqual({row["name"] for row in stopped}, {"Write", "Edit", "Bash"})
        self.assertEqual(len([row for row in stopped if row["name"] == "Bash"]), 2)
        written = [row for row in rows if "inside" in row]
        self.assertEqual([row for row in stopped if row["name"] != "Bash"], written)

    def test_the_leads_starts_as_they_were_made_are_refused(self) -> None:
        # The lead of #209 started its builder and its doc-keeper as `general-purpose`, which held neither.
        starts = [row for row in self.rows() if "starts" in row]
        self.assertEqual([(row["starts"], row["starts_as"]) for row in starts], [
            ("general-purpose", "builder"), ("general-purpose", "doc-keeper")])
        for row in starts:
            with self.subTest(starts_as=row["starts_as"]):
                self.assertIn("`general-purpose`, a type the guard does not hold", refused(
                    call("lead", "Agent", {"subagent_type": row["starts"], "prompt": ""})))


if __name__ == "__main__":
    unittest.main()
