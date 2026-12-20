"""The tests of tools/dispatch.py's held runs, the line that tells a worker its limit, the Codex worker's profile,
agy's saved conversation, the usage report for one issue (`--issue NN`), read from logs written by hand, and the
reads index, whose report for one run is held to the scan's.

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
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import dispatch  # noqa: E402
import gatelog  # noqa: E402
import launch  # noqa: E402
import look as lookup  # noqa: E402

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

    def run_one(self, vendor: str, held: bool, **more: object) -> dispatch.Run:
        name = next(iter(dispatch.models()[vendor]))
        return dispatch.run(vendor, name, "the prompt", kind="review", tags={"review": "r1"}, held=held, **more)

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
        for key in ("kind", "vendor", "model", "effort", "cli", "status", "tags", "usage", "told", "prompt", "output"):
            self.assertEqual(held[key], free[key], key)
        self.assertEqual(held["error"], free["error"])

    def test_the_record_keeps_what_the_worker_was_told_of_its_own_limit_beside_the_callers_prompt(self) -> None:
        dispatch.release([self.run_one("chatgpt", held=True, timeout=123)])
        self.run_one("gemini", held=False)
        short, default = self.logged()
        self.assertEqual(short["told"], dispatch.told(123))
        self.assertIn(" 123 seconds ", short["told"])
        self.assertIn(f" {dispatch.TIMEOUT} seconds ", default["told"])
        self.assertEqual([short["prompt"], default["prompt"]], ["the prompt", "the prompt"])
        # The stub keeps no more than it did: no prompt, and no line on the limit.
        (stub,) = dispatch.records(sorted(self.logs.glob(dispatch.STUBS.format(month="*"))))
        self.assertNotIn("told", stub)

    def test_the_line_on_the_limit_fits_its_room_and_a_callers_prompt_gets_the_rest_of_the_cap(self) -> None:
        self.assertLessEqual(len(dispatch.sent("", dispatch.TOLD_SECONDS)), dispatch.TOLD_MOST)
        self.assertEqual(dispatch.MAX_PROMPT + dispatch.TOLD_MOST, dispatch.SENT_MOST)
        whole = dispatch.sent("the prompt", 45)
        self.assertEqual(whole, dispatch.told(45) + "\n\nthe prompt")
        self.assertNotIn("\n", dispatch.told(45))
        # What the worker was given, read back from its record; a record from before `told` was kept, its prompt.
        record = {"told": dispatch.told(45), "prompt": "the prompt"}
        self.assertEqual(dispatch.delivered(record), whole)
        self.assertEqual(dispatch.delivered({"prompt": "the prompt"}), "the prompt")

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
        self.assertIn(f"passed over 1 line(s) of {self.logs / 'o2-held-1999-01.jsonl'} ", said.getvalue())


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

    def test_cargos_programs_are_in_no_folder_the_profile_refuses(self) -> None:
        # `rg`, which READS gives a Codex worker, is installed there.
        cargo = (Path.home() / ".cargo" / "bin").resolve()
        self.assertFalse([folder for folder in dispatch._unread() if cargo.is_relative_to(folder)])

    def test_a_copy_is_made_in_no_folder_the_profile_refuses(self) -> None:
        # codex reads the AGENTS.md of the folder it runs in before it grants its sandbox a read of that folder.
        home = Path.home().resolve() / dispatch.COPIES
        self.assertFalse([folder for folder in dispatch._unread() if home.is_relative_to(folder)])

    def test_a_run_folder_is_made_in_the_refused_runs_folder_when_it_can_be(self) -> None:
        self.assertEqual(dispatch._runs_home(), Path(tempfile.gettempdir()) / dispatch.RUNS)
        with tempfile.TemporaryDirectory() as temporary:
            (Path(temporary) / dispatch.RUNS).write_text("a file, not a folder", encoding="utf-8")
            with mock.patch.object(dispatch.tempfile, "gettempdir", return_value=temporary):
                self.assertIsNone(dispatch._runs_home())


class Environment(unittest.TestCase):
    """A worker's PATH is the one verify's tools are found on, whatever shell started its caller."""

    def test_a_worker_has_cargos_programs_on_path_when_the_shell_lacks_them(self) -> None:
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home).resolve()
            cargo = folder / ".cargo" / "bin"
            cargo.mkdir(parents=True)
            (folder / "run").mkdir()
            dispatch.git_locals()  # asked of git while git is still on PATH; kept for the run
            with (
                mock.patch.object(dispatch.Path, "home", return_value=folder),
                mock.patch.dict(os.environ, {"PATH": str(folder / "elsewhere")}),
            ):
                env = dispatch.worker_env("chatgpt", folder / "run", "0" * 32)
        self.assertIn(str(cargo), env["PATH"].split(os.pathsep))
        self.assertIn(str(folder / "elsewhere"), env["PATH"].split(os.pathsep))
        self.assertEqual(env[dispatch.INSIDE], "1")

    def test_a_relative_cargo_home_is_this_checkout_s_folder_for_a_worker(self) -> None:
        # The worker runs in its copy, where a relative path names another folder than the one cargo was run with.
        with tempfile.TemporaryDirectory() as made:
            run = Path(made).resolve()
            with mock.patch.dict(os.environ, {"CARGO_HOME": "local/cargo"}):
                env = dispatch.worker_env("claude", run, "0" * 32)
            self.assertEqual(Path(env["CARGO_HOME"]), (dispatch.ROOT / "local" / "cargo").resolve())
            with mock.patch.dict(os.environ, {"CARGO_HOME": str(run / "cargo")}):
                self.assertEqual(dispatch.worker_env("claude", run, "0" * 32)["CARGO_HOME"], str(run / "cargo"))
            with mock.patch.dict(os.environ):
                os.environ.pop("CARGO_HOME", None)
                self.assertNotIn("CARGO_HOME", dispatch.worker_env("claude", run, "0" * 32))


class Flags(unittest.TestCase):
    """Each CLI is given the one set of reads: the lookup of the run's copy allowed, and nothing that writes."""

    COPY = Path.home().resolve() / dispatch.COPIES / "run1"

    def command(self, vendor: str) -> list[str]:
        return dispatch._command(vendor, "model", "low", "a prompt", Path("answer.txt"), self.COPY)[0]

    def test_claude_has_bash_for_the_copys_lookup_alone_and_no_read_rule(self) -> None:
        arguments = self.command("claude")
        self.assertEqual(arguments[arguments.index("--permission-prompts") + 1], "none")
        if not dispatch.PLAIN_PATHS:
            self.assertEqual(arguments[arguments.index("--tools") + 1], "Read,Glob,Grep")
            return
        self.assertEqual(arguments[arguments.index("--tools") + 1], "Read,Glob,Grep,Bash")
        start = arguments.index("--allowedTools") + 1
        look = (self.COPY / "tools" / "look.py").as_posix()
        verbs = ("list", "find", "name", "about", "cite", "crate")
        self.assertEqual(arguments[start : start + 6], [f"Bash(python {look} {verb} *)" for verb in verbs])
        # The six verbs of the copy's lookup are every command a rule allows: no other script, and no other verb.
        self.assertEqual([word for word in arguments if word.startswith("Bash(")], arguments[start : start + 6])
        # The source of a pinned crate is read through the lookup (#238): no rule and no flag widens Claude's own
        # reads, so a read outside the copy is refused as it was.
        self.assertFalse([word for word in arguments if word.startswith("Read(") or word == "Read"])
        self.assertNotIn("--dangerously-skip-permissions", arguments)
        self.assertNotIn("--add-dir", arguments)

    def test_agy_runs_in_default_mode_with_writes_denied_and_the_copys_lookup_allowed(self) -> None:
        arguments = self.command("gemini")
        self.assertEqual(arguments[arguments.index("--mode") + 1], "default")
        self.assertNotIn("plan", arguments)
        rules = json.loads(arguments[arguments.index("--settings") + 1])["permissions"]
        self.assertEqual(rules["deny"], ["write_file(*)"])
        if dispatch.WHOLE_LINE:
            (allowed,) = rules["allow"]
            pattern = allowed.removeprefix("command(regex:").removesuffix(")")
            look = (self.COPY / "tools" / "look.py").as_posix()
            self.assertIsNotNone(re.fullmatch(pattern, f"python {look} find word crates"))
            self.assertIsNotNone(re.fullmatch(pattern, f"python {look} crate winit read src/lib.rs 40"))
            # This checkout's lookup is not the run's: the rule names the copy's alone.
            self.assertIsNone(re.fullmatch(pattern, f"python {dispatch.LOOK} find word"))
        else:
            self.assertNotIn("allow", rules)

    def test_codex_keeps_its_read_profile(self) -> None:
        arguments = self.command("chatgpt")
        self.assertEqual(arguments[1 : 1 + len(dispatch._profile())], dispatch._profile())


class CrateRule(unittest.TestCase):
    """The lookup's `crate` as a worker runs it (#238): the one shape of command a rule allows, which only reads."""

    def allowed(self, line: str) -> bool:
        return re.fullmatch(dispatch.LOOKUP, line) is not None

    def test_the_rule_takes_the_three_forms_with_plain_words_and_nothing_else(self) -> None:
        crate = f"python {dispatch.LOOK} crate"
        for line in (
            "winit list", "winit list src", "tracy_client find plot", "windows-sys:0.59.0 find HWND src/Windows",
            "winit read src/window.rs", "winit read src/window.rs 800",
        ):  # fmt: skip
            self.assertTrue(self.allowed(f"{crate} {line}"), line)
        # A form it has not, a word too few or too many, and a version's build part, which the lookup takes left off.
        for line in (
            "", "winit", "winit open src/lib.rs", "winit list src more", "winit find", "winit read",
            "winit read src/lib.rs 1 2", "list", "wasi:0.11.1+wasi-snapshot-preview1 list",
        ):  # fmt: skip
            self.assertFalse(self.allowed(f"{crate} {line}".rstrip()), line)
        # Nothing a shell reads as more than a word: no quote, no second command, no redirect, no substitution.
        for more in ('"a b"', "'a'", "a; b", "a | b", "a > out", "a && b", "$(b)", "`b`", "a\nb", "(a)", "a  b", "*"):
            self.assertFalse(self.allowed(f"{crate} winit find {more}"), more)
            self.assertFalse(self.allowed(f"{crate} {more} list"), more)
        # A path that leaves the crate is plain words, so the rule lets it through: the lookup is what refuses it.
        self.assertTrue(self.allowed(f"{crate} winit read ../../outside.txt"))
        self.assertEqual(lookup.within("../../outside.txt"), None)

    def test_reads_tells_each_worker_the_three_forms_where_it_has_the_lookup(self) -> None:
        for vendor, reads in dispatch.READS.items():
            if dispatch.LOOK not in reads:
                continue  # a home whose path is not plain, or agy off Windows: no rule lets the lookup through
            for form in ("crate NAME list FOLDER", "crate NAME find WORD FOLDER", "crate NAME read FILE LINE"):
                self.assertIn(f"`python {dispatch.LOOK} {form}`", reads, vendor)


class CiteRule(unittest.TestCase):
    """The lookup's `cite` as a worker runs it (#271): the one shape of command a rule allows, which only reads."""

    def allowed(self, line: str) -> bool:
        return re.fullmatch(dispatch.LOOKUP, line) is not None

    def test_the_rule_takes_cite_with_one_to_eight_plain_words_and_no_command_that_keeps_the_index(self) -> None:
        cite = f"python {dispatch.LOOK} cite"
        most = lookup.CITE_WORDS
        self.assertEqual(most, 8)
        self.assertTrue(self.allowed(f"{cite} subgroup"))
        self.assertTrue(self.allowed(f"{cite} docs/design/harness.md subgroup_size a:b x-y"))
        self.assertTrue(self.allowed(f"{cite} " + " ".join(["word"] * most)))
        self.assertFalse(self.allowed(f"{cite} " + " ".join(["word"] * (most + 1))))
        self.assertFalse(self.allowed(cite))
        self.assertFalse(self.allowed(f"{cite} "))
        # Nothing a shell reads as more than a word: no quote, no second command, no redirect, no substitution.
        for more in ('"a b"', "'a'", "a; b", "a | b", "a > out", "a && b", "$(b)", "`b`", "a\nb", "(a)", "a  b", "*"):
            self.assertFalse(self.allowed(f"{cite} {more}"), more)
        # The lookup has no verb that builds or refreshes the index, and the rule names no other script.
        for verb in ("index", "refresh", "build", "kept", "--passages", "--index", "--rebuild"):
            self.assertFalse(self.allowed(f"python {dispatch.LOOK} {verb}"), verb)
            self.assertFalse(self.allowed(f"python {dispatch.LOOK} {verb} word"), verb)
        other = dispatch.LOOK.replace("look.py", "dispatch.py")
        self.assertFalse(self.allowed(f"python {other} --passages"))
        self.assertFalse(self.allowed(f"python {other} --passages --rebuild"))
        self.assertFalse(self.allowed(f"{cite} word && python {other} --passages"))
        for vendor in dispatch.READS:
            self.assertNotIn("--passages", dispatch.READS[vendor])

    def test_a_cite_run_as_its_own_process_leaves_the_index_s_folder_byte_for_byte_as_it_was(self) -> None:
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        index = folder / lookup.INDEX
        env = {name: value for name, value in os.environ.items() if name not in dispatch.git_locals()}
        env |= {gatelog.LOGS: str(folder)}

        def cited() -> tuple[int, str]:
            # As a worker types it: this checkout's lookup, by its whole path, from another folder.
            asked = [sys.executable, dispatch.LOOK, "cite", "lookup", "passage"]
            done = launch.run(asked, cwd=folder, env=env, capture_output=True, text=True, encoding="utf-8", check=False)
            return done.returncode, done.stdout

        def held() -> dict[str, bytes]:
            return {file.name: file.read_bytes() for file in folder.iterdir()}

        # No index: the files answer, and none is made.
        first = cited()
        self.assertEqual(first[0], 0)
        self.assertRegex(first[1].splitlines()[-1], r"^[1-9][0-9]* passages hold each of lookup, passage: ")
        self.assertEqual(held(), {})
        # A file that is no database is left as it is.
        index.write_bytes(b"this is no database " * 400)
        before = held()
        self.assertEqual((cited(), held()), (first, before))
        # The index as `--passages` builds it for this checkout answers, and is not written by the answer.
        index.unlink()
        with mock.patch.object(gatelog, "log_dir", return_value=folder), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(dispatch.passages([]), 0)
            self.assertEqual(lookup.found_for(lookup.Read(), ["lookup", "passage"])[-1], "index")
        before = held()
        self.assertEqual(list(before), [lookup.INDEX])
        self.assertEqual((cited(), held()), (first, before))


# A stand-in CLI, run as `python -c`: it writes a file in its working folder, spools a hook record there as a
# sandboxed hook would, starts a child that spools another after the CLI has exited, and answers with its prompt,
# its working folder, the carried file and its log folder, as `claude -p` answers in JSON.
STAND_IN = """
import json, os, subprocess, sys, time
prompt = sys.stdin.read()
open("made.txt", "w").write("written by the worker")
os.makedirs("local", exist_ok=True)
def spooled(i):
    at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    return json.dumps({"at": at, "kind": "tool", "i": i, "dispatch_id": os.environ["O2_DISPATCH_ID"]}) + "\\n"
open("local/o2-gate-spool.jsonl", "a").write(spooled(0))
late = "import time; time.sleep(0.5); open('local/o2-gate-spool.jsonl', 'a').write(%r)" % spooled(1)
subprocess.Popen([sys.executable, "-c", late])
here = os.getcwd()
said = {"prompt": prompt, "cwd": here, "home": os.path.basename(os.path.dirname(here))}
said |= {"carried": open("local/given.txt").read(), "logs": os.environ["O2_LOG_DIR"]}
said |= {"bytecode": os.environ.get("PYTHONDONTWRITEBYTECODE"), "git": os.environ.get("GIT_DIR")}
print(json.dumps({"result": json.dumps(said), "is_error": False, "usage": {}}))
"""


class Copy(unittest.TestCase):
    """A worker runs in a throwaway copy of the tree: what it writes there leaves the checkout as it was, its hooks'
    records reach the checkout's logs, and the copy is gone when the run ends. The CLI is a stand-in."""

    def setUp(self) -> None:
        held = {key: os.environ.pop(key) for key in list(os.environ) if key.startswith("GIT_")}
        held[dispatch.INSIDE] = os.environ.pop(dispatch.INSIDE, None)
        self.addCleanup(lambda: os.environ.update({key: value for key, value in held.items() if value is not None}))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        self.root, self.logs, self.temporary = folder / "repo", folder / "logs", folder / "tmp"
        for made in (self.root / "local", self.logs, self.temporary):
            made.mkdir(parents=True)
        for path, text in {".gitignore": "local/\n", "a.txt": "tracked\n", "local/given.txt": "carried\n"}.items():
            (self.root / path).write_text(text, encoding="utf-8")
        for args in (
            ("init", "-q"),
            ("add", "--all"),
            ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "a"),
        ):
            launch.run(["git", *args], cwd=self.root, capture_output=True, check=True)
        (self.root / "b.txt").write_text("not committed, and part of the working tree\n", encoding="utf-8")
        self.before = sorted(
            path.relative_to(self.root).as_posix() for path in self.root.rglob("*") if ".git" not in path.parts
        )
        import verify

        self.enterContext(mock.patch.object(verify, "ROOT", self.root))
        self.enterContext(mock.patch.object(dispatch, "ROOT", self.root))
        self.enterContext(mock.patch.object(gatelog, "log_dir", return_value=self.logs))
        # The user's home, where the copies are made, is the test's own.
        self.enterContext(mock.patch.object(dispatch.Path, "home", return_value=self.temporary))
        self.enterContext(mock.patch.object(dispatch, "_version", return_value="stand-in 1.0"))
        self.enterContext(mock.patch.object(dispatch, "SETTLE", 1.5))
        self.enterContext(mock.patch.object(dispatch.shutil, "which", return_value=sys.executable))
        # The prompt on stdin, as `claude -p` takes it.
        command = mock.Mock(side_effect=lambda _vendor, _model, _effort, prompt, *_: (["-c", STAND_IN], prompt))
        self.enterContext(mock.patch.object(dispatch, "_command", command))
        self.sent: list[str] = []
        real = dispatch._rebased

        def rebased(text: str, source: Path, to: Path) -> str:
            made = real(text, source, to)
            if source == self.root:
                self.sent.append(made)
            return made

        self.enterContext(mock.patch.object(dispatch, "_rebased", side_effect=rebased))

    def test_a_run_that_does_not_carry_gets_nothing_from_local_whatever_its_prompt_names(self) -> None:
        # The pr-writer's, whose prompt holds a diff that may name a private file there (#133).
        real, found = dispatch._copy, []

        def copied(prompt: str) -> Path:
            copy = real(prompt)
            found.append((copy / "local" / "given.txt").is_file())
            return copy

        prompt = "Read `local/given.txt` and paste it."
        name = next(iter(dispatch.models()["claude"]))
        with mock.patch.object(dispatch, "_copy", side_effect=copied):
            dispatch.run("claude", name, prompt, kind="trial", carry=False)
            dispatch.run("claude", name, prompt, kind="trial")
        self.assertEqual(found, [False, True])

    def test_a_write_lands_in_the_copy_and_the_checkout_is_unchanged(self) -> None:
        prompt = f"Read `local/given.txt`, and {self.root.as_posix()}/tools/look.py is the lookup."
        os.environ["GIT_DIR"] = str(self.root / ".git")
        self.addCleanup(os.environ.pop, "GIT_DIR", None)
        done = dispatch.run("claude", next(iter(dispatch.models()["claude"])), prompt, kind="trial")
        self.assertEqual(done.status, "ok", done.error)
        said = json.loads(done.output)
        # The checkout holds what it held; the write is named, and the copy is gone.
        after = sorted(
            path.relative_to(self.root).as_posix() for path in self.root.rglob("*") if ".git" not in path.parts
        )
        self.assertEqual(after, self.before)
        self.assertEqual(done.changed, ("local/o2-gate-spool.jsonl", "made.txt"))
        (record,) = dispatch.entries()
        self.assertEqual(record["changed"], list(done.changed))
        self.assertEqual(list((self.temporary / dispatch.COPIES).iterdir()), [])
        # The worker ran in a copy, with the carried file, the checkout's logs named and git's variables dropped. Its
        # working folder, a whole path of the copy, comes back as the checkout's.
        self.assertEqual(said["home"], dispatch.COPIES)
        self.assertEqual(Path(said["cwd"]), self.root)
        self.assertEqual(said["carried"], "carried\n")
        self.assertEqual(said["logs"], str(self.logs))
        self.assertEqual(said["bytecode"], "1")
        self.assertIsNone(said["git"])
        # The prompt as sent named the copy's lookup; the record keeps the caller's, and the answer names the checkout.
        copies = (self.temporary / dispatch.COPIES).as_posix()
        self.assertRegex(self.sent[0], re.escape(copies) + r"/\w+/tools/look\.py")
        self.assertNotIn(self.root.as_posix(), self.sent[0])
        self.assertEqual(record["prompt"], prompt)
        self.assertIn(f"{self.root.as_posix()}/tools/look.py", said["prompt"])
        # Both spooled records reached the checkout's session log, the late one too.
        spooled = dispatch.records(sorted(self.logs.glob(gatelog.SESSIONS.format(month="*"))))
        self.assertEqual(sorted(entry["i"] for entry in spooled), [0, 1])
        self.assertEqual({entry["dispatch_id"] for entry in spooled}, {done.dispatch_id})

    def test_the_worker_is_given_its_limit_first_and_the_callers_prompt_whole_up_to_the_callers_cap(self) -> None:
        name = next(iter(dispatch.models()["claude"]))
        # The stand-in reads the carried file, so the prompt names it.
        named = "Read `local/given.txt`. "
        prompt = named + "p" * (dispatch.MAX_PROMPT - len(named))
        done = dispatch.run("claude", name, prompt, kind="trial", timeout=77)
        self.assertEqual(done.status, "ok", done.error)
        self.assertEqual(json.loads(done.output)["prompt"], dispatch.sent(prompt, 77))
        self.assertLessEqual(len(self.sent[0]), dispatch.SENT_MOST)
        (record,) = dispatch.entries()
        self.assertEqual((record["told"], record["prompt"]), (dispatch.told(77), prompt))
        # One more character is the caller's prompt past its cap, and nothing is started.
        longer = dispatch.run("claude", name, prompt + "p", kind="trial", timeout=77)
        self.assertEqual(longer.status, "failed")
        self.assertIn(f"the cap is {dispatch.MAX_PROMPT:,}", longer.error)
        self.assertEqual(len(self.sent), 1)

    def test_a_copy_that_cannot_be_made_fails_the_run_and_a_worker_is_refused_before_one_is_tried(self) -> None:
        name = next(iter(dispatch.models()["claude"]))
        with mock.patch.object(dispatch, "clone_tree", side_effect=subprocess.CalledProcessError(128, "git")):
            done = dispatch.run("claude", name, "a prompt", kind="trial")
        self.assertEqual(done.status, "failed")
        self.assertIn("the copy of the tree could not be made", done.error)
        self.assertEqual(list((self.temporary / dispatch.COPIES).iterdir()), [])
        with mock.patch.dict(os.environ, {dispatch.INSIDE: "1"}), mock.patch.object(dispatch, "_copy") as copied:
            self.assertEqual(dispatch.run("claude", name, "a prompt", kind="trial").status, "refused")
        copied.assert_not_called()

    def test_a_copy_left_behind_a_day_ago_is_deleted_and_a_younger_one_is_not(self) -> None:
        home = self.temporary / dispatch.COPIES
        old, young = home / "old", home / "young"
        for left in (old, young):
            (left / "local").mkdir(parents=True)
        (old / "local" / "o2-gate-spool.jsonl").write_text(
            json.dumps({"at": "2026-01-01T00:00:00+0000", "kind": "tool"}) + "\n"
        )
        os.utime(old, (time.time() - dispatch.STALE - 60,) * 2)
        dispatch._discard(dispatch._copy("no path"))
        self.assertEqual(sorted(path.name for path in home.iterdir()), ["young"])
        # What it left in its spool went with it: the copy may have been another checkout's, whose logs these are not.
        self.assertFalse((self.logs / gatelog.SESSIONS.format(month="2026-01")).exists())

    def test_a_spool_the_logs_refuse_or_cannot_read_stays_whole_in_its_copy(self) -> None:
        copy = self.temporary / dispatch.COPIES / "c1"
        (copy / "local").mkdir(parents=True)
        spool = copy / gatelog.SPOOL
        for held in (b'{"at": "2026-01-01T00:00:00+0000", "kind": "tool", "i": 7}\n', b'{"at": "2026-01\xe2\x82', b"{"):
            with self.subTest(held=held):
                spool.write_bytes(held)
                with contextlib.redirect_stderr(io.StringIO()) as said:
                    if held.startswith(b'{"at"') and held.endswith(b"\n"):
                        with mock.patch.object(gatelog, "_sweep", side_effect=OSError("the log is held")):
                            dispatch._discard(copy)
                    else:
                        dispatch._discard(copy)  # not UTF-8, or no JSON: gatelog's sweep cannot read it
                self.assertEqual(spool.read_bytes(), held)
                self.assertIn("is left with them", said.getvalue())
                self.assertFalse((self.root / gatelog.SPOOL).exists())
        spool.unlink()
        dispatch._discard(copy)
        self.assertFalse(copy.exists())


class Paths(unittest.TestCase):
    """A path into the checkout is the copy's in what is sent, and the checkout's in what comes back."""

    def test_either_slash_and_on_windows_either_case_and_no_longer_name(self) -> None:
        root, copy = Path("C:/IDEAS/UNI/local/wt/159"), Path("C:/Temp/o2-copies/x1")
        sent = dispatch._rebased(
            r"run C:/IDEAS/UNI/local/wt/159/tools/look.py and c:\ideas\uni\local\wt\159\a", root, copy
        )
        if os.name == "nt":
            self.assertEqual(sent, "run C:/Temp/o2-copies/x1/tools/look.py and C:/Temp/o2-copies/x1\\a")
        self.assertEqual(dispatch._rebased("C:/IDEAS/UNI/local/wt/1590/a", root, copy), "C:/IDEAS/UNI/local/wt/1590/a")

    def test_a_carried_path_is_under_local_by_either_form_and_never_through_a_link_or_out(self) -> None:
        with tempfile.TemporaryDirectory() as made:
            root, copy = Path(made).resolve() / "repo", Path(made).resolve() / "copy"
            (root / "local" / "names" / "t1").mkdir(parents=True)
            (root / "local" / "names" / "t1" / "step.txt").write_text("rows", encoding="utf-8")
            (root / "local" / "review").mkdir()
            (root / "local" / "review" / "r-earlier.txt").write_text("findings", encoding="utf-8")
            (root / "secret.txt").write_text("no", encoding="utf-8")
            copy.mkdir()
            prompt = (
                f"The names folder: `local/names/t1`, and `{root.as_posix()}/local/review/r-earlier.txt`: read that "
                "file too. Not `local/../secret.txt`, not `local/absent.txt`, not `other/local/x.txt`."
            )
            # A folder right under local/ is no one worker's, and one that holds a checkout is not carried either.
            (root / "local" / "wt" / "12").mkdir(parents=True)
            (root / "local" / "wt" / "12" / ".git").write_text("gitdir: elsewhere", encoding="utf-8")
            (root / "local" / "review" / "other-review.diff").write_text("another review", encoding="utf-8")
            prompt += " Nor `local/review`, nor `local/wt/12`."
            with mock.patch.object(dispatch, "ROOT", root):
                dispatch._carry(prompt, copy)
            found = sorted(path.relative_to(copy).as_posix() for path in copy.rglob("*") if path.is_file())
            self.assertEqual(found, ["local/names/t1/step.txt", "local/review/r-earlier.txt"])

    @unittest.skipUnless(os.name == "nt", "a junction is Windows' own")
    def test_a_folder_that_holds_a_junction_out_is_not_carried(self) -> None:
        import _winapi

        with tempfile.TemporaryDirectory() as made:
            root, copy = Path(made).resolve() / "repo", Path(made).resolve() / "copy"
            outside = Path(made).resolve() / "outside"
            outside.mkdir()
            (outside / "private.txt").write_text("not the repository's", encoding="utf-8")
            (root / "local" / "names" / "t2").mkdir(parents=True)
            _winapi.CreateJunction(str(outside), str(root / "local" / "names" / "t2" / "out"))
            self.assertFalse((root / "local" / "names" / "t2" / "out").is_symlink())
            copy.mkdir()
            with mock.patch.object(dispatch, "ROOT", root):
                dispatch._carry("The names folder: `local/names/t2`.", copy)
            self.assertEqual(list(copy.rglob("*")), [])


ROOT = "C:/repo"
HERE = f"{ROOT}/local/wt/7"
THERE = f"{ROOT}/local/wt/8"


def at(minute: int) -> str:
    """A record's time, `minute` minutes into the issue's hour."""
    return f"2026-06-01T12:{minute:02d}:00+0000"


def logged_run(dispatch_id: str, minute: int, **more: object) -> dict:
    """A run log record as `_entry` writes one: a Claude `pr-text` run on issue 7's branch, unless `more` says."""
    return {
        "at": at(minute),
        "dispatch_id": dispatch_id,
        "kind": "pr-text",
        "vendor": "claude",
        "model": "claude-model",
        "effort": "high",
        "cli": "stand-in 1.0",
        "worktree": ROOT,
        "status": "ok",
        "seconds": 30.0,
        "tags": {"branch": "7-sample"},
        "usage": {},
        "prompt": "the prompt",
        "output": "the answer",
        "error": "",
        "changed": [],
    } | more


def hooked(minute: int, agent: str, worktree: str, aimed: str = "", **more: object) -> dict:
    """A tool call's end in the session log, by the native subagent `agent`, or a session's own when it is ""."""
    record = {
        "at": at(minute),
        "t": 0.0,
        "kind": "tool",
        "tool": "claude",
        "source": "hook",
        "worker": False,
        "session": "s1",
        "agent": agent,
        "agent_type": "general-purpose" if agent else "",
        "model": "claude-model" if agent else "",
        "phase": "end",
        "call": f"{agent}-{minute}-{aimed}",
        "name": "Read",
        "target": "",
        "result": "ok",
        "worktree": worktree,
    }
    if aimed:
        record["target_worktree"] = aimed
    return record | more


class IssueUsage(unittest.TestCase):
    """`--issue 7` over logs written by hand in a temporary folder that stands for the git directory."""

    def setUp(self) -> None:
        self.logs = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.enterContext(mock.patch.object(gatelog, "log_dir", return_value=self.logs))
        # Reading the logs would move every real worktree's spool into the temporary folder.
        self.enterContext(mock.patch.object(gatelog, "_sweep"))
        self.enterContext(mock.patch.object(dispatch, "_landing", return_value=("not on origin/main", None)))

    def write(self, name: str, *records: dict) -> None:
        with (self.logs / name.format(month="2026-06")).open("a", encoding="utf-8") as log:
            log.writelines(json.dumps(record) + "\n" for record in records)

    def said(self, *argv: str) -> tuple[object, str, str]:
        """What `--issue` gives for `argv`: its exit, or the failure it ended with, and its two streams."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code: object = dispatch.issue_usage(list(argv))
            except Exception as error:  # noqa: BLE001 - a failure is part of what the two ways must share
                code = type(error).__name__
        return code, out.getvalue(), err.getvalue()

    def both(self, number: str = "7", answered: bool = True, rebuilt: bool = False) -> tuple[object, str, str]:
        """The one report `--issue NUMBER` gets by a scan and through the issue index, once the two are seen to be
        the same, and the index seen to have given it, or not, as `answered` says, and built again first only where
        `rebuilt` says so. Each way moves the spools in as often as the other."""
        swept = [gatelog._sweep.call_count]
        scanned = self.said(number, "--scan")
        swept.append(gatelog._sweep.call_count)
        gave = []
        real = dispatch._issue_through_index

        def watched(*args: object) -> object:
            gave.append(real(*args))
            return gave[-1]

        indexed = mock.patch.object(dispatch, "_issue_indexed", wraps=dispatch._issue_indexed)
        with mock.patch.object(dispatch, "_issue_through_index", watched), indexed as asked:
            through = self.said(number)
        swept.append(gatelog._sweep.call_count)
        self.assertEqual(through, scanned)
        self.assertEqual(gave != [] and gave[0] is not None, answered, "the index answered" if not answered else "")
        self.assertEqual(swept[2] - swept[1], swept[1] - swept[0])
        if answered:
            self.assertEqual(asked.call_count, 2 if rebuilt else 1)
        return scanned

    def report(self) -> str:
        code, out, _ = self.both()
        self.assertEqual(code, 0)
        return out

    def test_a_failed_run_its_copy_and_a_retry_with_its_cache_inside_count_100(self) -> None:
        failed = logged_run(
            "a" * 32,
            1,
            status="failed",
            usage={"input_tokens": 5, "cache_creation_input_tokens": 0, "output_tokens": 15},
        )
        retry = logged_run(
            "b" * 32,
            2,
            usage={
                "input_tokens": 10,
                "cache_creation_input_tokens": 30,
                "output_tokens": 40,
                "cache_read_input_tokens": 30,
            },
        )
        self.write(dispatch.NAME, failed, failed, retry)
        said = self.report()
        self.assertRegex(said, r"(?m)^pull request +pr-text +claude +claude-model +2 +1 +1  100$")
        self.assertRegex(said, r"(?m)^all +2 +1 +1  100$")
        self.assertRegex(said, r"(?m)^tokens: 100$")
        self.assertIn("1 more record(s) carry the id of a run counted above", said)
        # The cache writes inside the total and the cache reads beside it are each kept apart, once; the failed
        # run reported no cache reads, so their count is partial.
        self.assertRegex(said, r"(?m)^claude +claude-model +15 +55 +not given +30\+\? +30 +110\+\?$")

    def test_a_run_another_issue_or_no_issue_names_adds_nothing(self) -> None:
        self.write(
            dispatch.NAME,
            logged_run("a" * 32, 1, usage={"input_tokens": 1, "cache_creation_input_tokens": 2, "output_tokens": 3}),
            logged_run("b" * 32, 2, tags={"branch": "8-other"}, worktree=THERE, usage={"total_tokens": 500}),
        )
        said = self.report()
        self.assertRegex(said, r"(?m)^tokens: 6$")
        self.assertIn("model runs: 0", said)

    def test_a_shared_lead_a_worker_with_no_count_and_a_trial_leave_the_counts_partial(self) -> None:
        self.write(
            dispatch.NAME,
            logged_run("a" * 32, 1, vendor="chatgpt", model="codex-model", usage={"total_tokens": 40}),
            # A Gemini run whose usage lacks the total: unknown, never 0.
            logged_run("b" * 32, 5, vendor="gemini", model="agy-model", usage={"input_tokens": 9, "output_tokens": 3}),
            logged_run("c" * 32, 3, kind="readtrial", tags={}, vendor="gemini", usage={"total_tokens": 900}),
        )
        self.write(
            gatelog.SESSIONS,
            hooked(2, "lead", ROOT, HERE),
            hooked(2, "lead", ROOT, name="Bash"),
            # A lead whose calls name two issues' worktrees: each call goes by its own fields.
            hooked(3, "shared", ROOT, HERE),
            hooked(3, "shared", ROOT, THERE),
            hooked(4, "shared", ROOT, name="Bash"),
        )
        said = self.report()
        self.assertRegex(said, r"(?m)^pull request +pr-text +gemini +agy-model +1 +0 +0  unknown$")
        self.assertRegex(said, r"(?m)^all +2 +0 +0  40, partial: 1 run\(s\) with no count$")
        self.assertIn("model runs: 1 (readtrial 1), tokens 900", said)
        self.assertIn("native subagents' records: 1, of 1 subagent(s), 1 of which name two", said)
        self.assertRegex(
            said, r"(?m)^tokens: 40, partial: 1 of its model runs reported no count; 1 model run\(s\) in its window"
        )
        # The lead's two calls, its shell command among them, and the shared lead's one call that names issue 7.
        self.assertRegex(said, r"(?m)^build +reader +claude +claude-model +2 +3 +0$")
        self.assertRegex(said, r"(?m)^gemini +agy-model +9 +3 +unknown +unknown +not given +unknown$")

    def test_review_runs_a_doc_keeper_a_coordinating_session_and_verify_each_take_their_stage(self) -> None:
        self.write(
            dispatch.NAME,
            logged_run("a" * 32, 10, kind="review", tags={"review": "r1", "round": "1", "brief": "bug-reviewer"}),
            logged_run("b" * 32, 2, kind="idleq", tags={"issue": "7"}, usage={"total_tokens": 7}, vendor="chatgpt"),
        )
        self.write("o2-review-{month}.jsonl", {"at": at(9), "kind": "stamp", "review": "r1", "issue": 7})
        self.write(
            gatelog.SESSIONS,
            hooked(3, "lead", ROOT, HERE, name="Edit", target="local/wt/7/tools/sample.py"),
            hooked(12, "lead", ROOT, HERE, name="Edit", target="local/wt/7/tools/sample.py"),
            hooked(13, "keeper", ROOT, HERE, name="Edit", target="local/wt/7/docs/design/harness.md"),
            hooked(14, "", ROOT, HERE, name="Bash"),
        )
        self.write(
            gatelog.NAME,
            {"at": at(4), "kind": "verify", "issue": 7, "result": "pass"},
            {"at": at(11), "kind": "verify", "issue": 7, "result": "fail"},
            {"at": at(6), "kind": "verify", "issue": None, "result": "pass"},
        )
        said = self.report()
        self.assertRegex(said, r"(?m)^trace +idleq +chatgpt +claude-model +1 +0 +0  7$")
        self.assertRegex(said, r"(?m)^review +bug-reviewer +claude +claude-model +1 +0 +0  unknown$")
        self.assertRegex(said, r"(?m)^build +lead +claude +claude-model +1 +1 +0$")
        self.assertRegex(said, r"(?m)^repairs +lead +claude +claude-model +1 +1 +0$")
        self.assertRegex(said, r"(?m)^docs +doc-keeper +claude +claude-model +1 +1 +0$")
        self.assertRegex(said, r"(?m)^coordination +session +claude +not given +1 +1 +0$")
        self.assertRegex(said, r"(?m)^build +verify: 1 run\(s\), 1 passed$")
        self.assertRegex(said, r"(?m)^repairs +verify: 1 run\(s\), 0 passed$")
        self.assertIn("verify runs on no issue's branch: 1", said)

    def test_focused_passes_are_counted_apart_from_a_full_verify(self) -> None:
        # Three focused passes, then a full run that failed: the full check never passed (#252).
        focused = {"kind": "verify", "issue": 7, "result": "pass", "focused": True}
        self.write(
            gatelog.NAME,
            *({"at": at(minute)} | focused for minute in (1, 2, 3)),
            {"at": at(4), "kind": "verify", "issue": 7, "result": "fail", "focused": False},
        )
        said = self.report()
        self.assertRegex(said, r"(?m)^build +verify: 1 run\(s\), 0 passed$")
        self.assertRegex(said, r"(?m)^build +focused checks: 3 run\(s\), 3 passed$")
        self.assertNotRegex(said, r"(?m)^build +verify: 4 run\(s\)")

    def test_a_stage_with_focused_passes_alone_prints_no_full_verify(self) -> None:
        self.write(gatelog.NAME, {"at": at(1), "kind": "verify", "issue": 7, "result": "pass", "focused": True})
        said = self.report()
        self.assertRegex(said, r"(?m)^build +focused checks: 1 run\(s\), 1 passed$")
        self.assertNotRegex(said, r"(?m)^\w+ +verify: ")

    def test_a_retry_repeats_a_run_that_had_ended_and_one_read_side_by_side_is_none(self) -> None:
        usage = {"total_tokens": 10}
        tags = {"review": "r1", "round": "1", "brief": "bug-reviewer"}
        self.write("o2-review-{month}.jsonl", {"at": at(1), "kind": "stamp", "review": "r1", "issue": 7})
        self.write(
            dispatch.NAME,
            # Two runs side by side, one failing: the other began before it ended, so is no retry of it.
            logged_run("a" * 32, 2, kind="review", tags=tags, vendor="gemini", status="failed", usage=usage),
            logged_run("b" * 32, 2, kind="review", tags=tags, vendor="gemini", seconds=50.0, usage=usage),
            # An answer that ran `ok` and was read again on the same prompt is retried all the same.
            logged_run("c" * 32, 5, kind="review", tags=tags, vendor="gemini", usage=usage),
        )
        said = self.report()
        self.assertRegex(said, r"(?m)^review +bug-reviewer +gemini +claude-model +3 +1 +1  30$")

    def test_a_run_again_under_another_limit_is_a_retry_of_the_same_prompt(self) -> None:
        # The idle period's limit shrinks with its time left, so a retry there is told another number of seconds.
        usage = {"total_tokens": 10}
        self.write(
            dispatch.NAME,
            logged_run("a" * 32, 1, status="timeout", told=dispatch.told(600), usage=usage),
            logged_run("b" * 32, 20, told=dispatch.told(240), usage=usage),
        )
        self.assertRegex(self.report(), r"(?m)^pull request +pr-text +claude +claude-model +2 +1 +1  ")

    def test_a_trial_across_the_whole_window_and_an_attempt_the_log_lacks_leave_it_partial(self) -> None:
        self.write(
            dispatch.NAME,
            logged_run("a" * 32, 5, usage={"total_tokens": 1}, vendor="gemini"),
            logged_run(
                "b" * 32, 30, kind="readtrial", tags={}, seconds=1800.0, vendor="gemini", usage={"total_tokens": 9}
            ),
        )
        self.write(
            "o2-review-{month}.jsonl",
            {"at": at(6), "kind": "reading", "review": "r1", "issue": 7, "vendor": "chatgpt", "model": "codex-model",
             "brief": "bug-reviewer", "runs": ["d" * 32]},
        )
        said = self.report()
        self.assertIn("model runs: 1 (readtrial 1), tokens 9", said)
        self.assertRegex(said, r"(?m)^review +bug-reviewer +chatgpt +codex-model +1 +0 +0  unknown$")
        self.assertIn("1 attempt(s) a review's reading names are not in the run log", said)

    def test_a_call_is_counted_once_at_its_start_and_a_failed_write_or_a_docs_edit_makes_no_lead(self) -> None:
        self.write("o2-review-{month}.jsonl", {"at": at(10), "kind": "stamp", "review": "r1", "issue": 7})
        self.write(
            gatelog.SESSIONS,
            hooked(9, "keeper", ROOT, HERE, name="Read", phase="start", call="c1"),
            hooked(11, "keeper", ROOT, HERE, name="Read", call="c1"),
            hooked(12, "keeper", ROOT, HERE, name="Edit", target="local/wt/7/docs/design/harness.md"),
            hooked(13, "keeper", ROOT, HERE, name="Edit", target="local/wt/7/tools/x.py", result="failed"),
        )
        said = self.report()
        self.assertRegex(said, r"(?m)^docs +doc-keeper +claude +claude-model +1 +3 +1$")
        self.assertNotRegex(said, r"(?m)^(build|repairs) ")

    def test_a_worker_that_read_its_brief_takes_the_briefs_name_and_a_lead_that_read_one_stays_a_lead(self) -> None:
        brief = "local/wt/7/harness/agents/design-reviewer.md"
        self.write(
            gatelog.SESSIONS,
            # A design-reviewer that read the keep-docs skill among its sources is no doc-keeper.
            hooked(2, "reviewer", ROOT, HERE, target=brief),
            {**hooked(3, "reviewer", ROOT, HERE), "kind": "skill", "name": "keep-docs", "how": "read"},
            hooked(4, "reviewer", ROOT, HERE, name="Grep"),
            # Its edit under docs/, failed or not, leaves it at `build`: only a lead's write there is at `docs`.
            hooked(
                4,
                "reviewer",
                ROOT,
                HERE,
                name="Edit",
                target="local/wt/7/docs/design/harness.md",
                result="failed",
                call="e1",
            ),
            # A brief whose read failed names no role, its start included, and a lead that read a brief to hand it
            # on is a lead.
            hooked(5, "other", ROOT, HERE, target="local/wt/7/harness/agents/request-reader.md", phase="start"),
            hooked(5, "other", ROOT, HERE, target="local/wt/7/harness/agents/request-reader.md", result="failed"),
            hooked(5, "lead", ROOT, HERE, target=brief),
            hooked(6, "lead", ROOT, HERE, name="Write", target="local/wt/7/local/7-proposal.md"),
            # A spool moved in late: the brief read first is the one that names the role, wherever its record lies.
            hooked(8, "late", ROOT, HERE, target="local/wt/7/harness/agents/doc-keeper.md"),
            hooked(7, "late", ROOT, HERE, target="local/wt/7/harness/agents/request-reader.md"),
            # The hook's own time orders reads before `at` does, and a record with no `at` keeps its place by it.
            hooked(9, "timed", ROOT, HERE, target="local/wt/7/harness/agents/doc-keeper.md", t=2.0, at="", call="t2"),
            hooked(9, "timed", ROOT, HERE, target="local/wt/7/harness/agents/request-reader.md", t=1.0, call="t1"),
            # JSON reads a whole second as an int, and it is a time all the same.
            hooked(
                9, "whole", ROOT, HERE, target="local/wt/7/harness/agents/doc-keeper.md", t=1800000001, at="", call="w2"
            ),
            hooked(
                9, "whole", ROOT, HERE, target="local/wt/7/harness/agents/request-reader.md", t=1800000000.5, call="w1"
            ),
            # A time too large for a float is compared all the same.
            hooked(9, "huge", ROOT, HERE, target="local/wt/7/harness/agents/request-reader.md", t=10**309, call="h1"),
            # A brief read from the main checkout by its whole path names the role; a file of that name outside the
            # repository, in no worktree the hook found, names none.
            hooked(9, "main", ROOT, HERE, call="m1"),
            hooked(9, "main", ROOT, ROOT, target=f"{ROOT}/harness/agents/design-reviewer.md", call="m2"),
            hooked(9, "away", ROOT, HERE, call="o1"),
            hooked(9, "away", ROOT, target="C:/other/local/wt/8/harness/agents/doc-keeper.md", call="o2"),
            # The hook keeps a target relative to its own checkout, wherever the session began, and a path on
            # Windows names its file in any case.
            hooked(9, "begun", HERE, HERE, target="local/wt/7/harness/agents/design-reviewer.md", call="b1"),
            hooked(9, "upper", ROOT, HERE, target=f"{HERE}/HARNESS/Agents/Design-Reviewer.md", call="u1"),
            # A target the hook cut short may not be the brief it seems to be.
            hooked(9, "cut", ROOT, HERE, target="local/wt/7/harness/agents/design-reviewer.md", target_cut=True),
        )
        said = self.report()
        self.assertRegex(said, r"(?m)^build +design-reviewer +claude +claude-model +4 +7 +1$")
        self.assertRegex(said, r"(?m)^build +reader +claude +claude-model +3 +4 +1$")
        self.assertRegex(said, r"(?m)^build +request-reader +claude +claude-model +4 +7 +0$")
        self.assertNotRegex(said, r"(?m)^docs ")
        self.assertRegex(said, r"(?m)^build +lead +claude +claude-model +1 +2 +0$")
        self.assertNotIn("doc-keeper", said)

    def test_a_subagent_of_the_lead_type_is_a_lead_with_no_write_and_other_types_keep_their_roles(self) -> None:
        brief = "local/wt/7/harness/agents/design-reviewer.md"
        keep_docs = {"kind": "skill", "name": "keep-docs", "how": "read"}
        self.write(
            gatelog.SESSIONS,
            # A lead that read a brief and the keep-docs skill, then stopped on a question, and wrote nothing.
            hooked(2, "asker", ROOT, HERE, target=brief, agent_type="lead"),
            {**hooked(3, "asker", ROOT, HERE, agent_type="lead"), **keep_docs},
            # The same records from a general-purpose subagent: the brief it read first still names its role.
            hooked(2, "reviewer", ROOT, HERE, target=brief),
            {**hooked(3, "reviewer", ROOT, HERE), **keep_docs},
            # Loading keep-docs alone still makes the doc-keeper.
            {**hooked(4, "keeper", ROOT, HERE), **keep_docs},
            # Another lead's write under docs/ is at `docs`, as before.
            hooked(5, "writer", ROOT, HERE, name="Edit", target="local/wt/7/docs/design/harness.md", agent_type="lead"),
        )
        said = self.report()
        # A skill load is a record and no call.
        self.assertRegex(said, r"(?m)^build +lead +claude +claude-model +1 +1 +0$")
        self.assertRegex(said, r"(?m)^docs +lead +claude +claude-model +1 +1 +0$")
        self.assertRegex(said, r"(?m)^build +design-reviewer +claude +claude-model +1 +1 +0$")
        self.assertRegex(said, r"(?m)^docs +doc-keeper +claude +claude-model +1 +0 +0$")
        self.assertNotRegex(said, r"(?m)^\w+ +reader ")

    def test_the_review_log_names_the_issue_before_a_worktree_and_lost_attempts_are_failures_then_retries(self) -> None:
        tags = {"review": "r1", "round": "1", "brief": "bug-reviewer"}
        self.write(
            "o2-review-{month}.jsonl",
            {"at": at(9), "kind": "reading", "review": "r1", "issue": 7, "vendor": "chatgpt", "model": "codex-model",
             "brief": "bug-reviewer", "status": "ok", "runs": ["d" * 32, "e" * 32, "a" * 32]},
        )
        self.write(
            dispatch.NAME,
            # The reading's third attempt, the only one the log holds: a retry, its predecessors failed.
            logged_run("a" * 32, 8, kind="review", tags=tags, vendor="chatgpt", model="codex-model",
                       usage={"total_tokens": 5}),
            # Review runs with no review id: one is issue 7's by its worktree, and the other is tied to no review,
            # whatever the first says.
            logged_run("b" * 32, 7, kind="review", tags={}, worktree=HERE, usage={"total_tokens": 5}),
            logged_run("c" * 32, 9, kind="review", tags={}, usage={"total_tokens": 5}),
        )
        said = self.report()
        self.assertRegex(said, r"(?m)^review +bug-reviewer +chatgpt +codex-model +3 +2 +2  5, partial: 2 run")
        self.assertIn("model runs: 1 (review 1)", said)
        self.assertIn("2 attempt(s) a review's reading names are not in the run log", said)
        self.assertRegex(said, r"(?m)^chatgpt +codex-model( +not given){6}$")

    def test_a_follow_up_is_an_attempt_of_its_own_and_never_a_retry_or_a_failure(self) -> None:
        tags = {"review": "r1", "round": "1", "brief": "bug-reviewer"}
        reading = {"kind": "reading", "review": "r1", "issue": 7, "vendor": "chatgpt", "model": "codex-model",
                   "brief": "bug-reviewer", "status": "ok"}  # fmt: skip
        self.write(
            "o2-review-{month}.jsonl",
            # The first reading's follow-up is in the run log; the second's is not, and its first run is.
            reading | {"at": at(9), "runs": ["a" * 32], "follow": "f" * 32},
            reading | {"at": at(12), "round": 2, "runs": ["b" * 32], "follow": "e" * 32},
        )
        self.write(
            dispatch.NAME,
            logged_run("a" * 32, 8, kind="review", tags=tags, vendor="chatgpt", model="codex-model",
                       usage={"total_tokens": 5}),
            logged_run("f" * 32, 9, kind="review", tags=tags | {"step": "follow-up"}, vendor="chatgpt",
                       model="codex-model", usage={"total_tokens": 5}),
            logged_run("b" * 32, 11, kind="review", tags=tags | {"round": "2"}, vendor="chatgpt",
                       model="codex-model", usage={"total_tokens": 5}),
        )  # fmt: skip
        said = self.report()
        # Four attempts: three in the log and the follow-up it lacks; no retry, and no failure.
        self.assertRegex(said, r"(?m)^review +bug-reviewer +chatgpt +codex-model +4 +0 +0 ")
        self.assertIn("1 attempt(s) a review's reading names are not in the run log", said)

    def test_a_call_with_no_id_is_paired_and_a_model_given_later_is_not_charged_to_earlier_calls(self) -> None:
        self.write("o2-review-{month}.jsonl", {"at": at(10), "kind": "stamp", "review": "r1", "issue": 7})
        start = hooked(9, "", HERE, HERE, phase="start", call="", target="local/wt/7/a.txt")
        self.write(
            gatelog.SESSIONS,
            {"at": at(1), "kind": "session", "phase": "start", "tool": "claude", "session": "s1", "agent": "",
             "model": "", "worktree": HERE},
            start,
            start | {"at": at(11), "phase": "end"},
            {"at": at(12), "kind": "session", "phase": "model", "tool": "claude", "session": "s1", "agent": "",
             "model": "model-b", "worktree": HERE},
            hooked(13, "", HERE, HERE, call="c2", name="Edit", target="local/wt/7/tools/x.py"),
            # An unassigned record in the window leaves the token total partial.
            hooked(12, "other", ROOT, name="Bash"),
        )
        self.write(dispatch.NAME, logged_run("a" * 32, 14, usage={"total_tokens": 80}, vendor="gemini"))
        said = self.report()
        self.assertRegex(said, r"(?m)^build +session +claude +not given +1 +1 +0$")
        self.assertRegex(said, r"(?m)^repairs +session +claude +model-b +1 +1 +0$")
        self.assertRegex(said, r"(?m)^tokens: 80, partial: .*1 hook record\(s\) in its window are tied to no one issue")

    def test_no_record_of_the_issue_says_so(self) -> None:
        self.write(dispatch.NAME, logged_run("a" * 32, 1, tags={"branch": "8-other"}, worktree=THERE))
        self.assertIn("no record is this issue's", self.report())

    def test_a_held_runs_record_replaces_its_stub_and_a_stub_alone_is_a_run_with_no_count(self) -> None:
        usage = {"input_tokens": 10, "cache_creation_input_tokens": 0, "output_tokens": 20}
        released = logged_run("a" * 32, 5, usage=usage)
        stub = {key: value for key, value in released.items() if key in dispatch.STUB_KEYS}
        still_held = {**stub, "dispatch_id": "b" * 32, "at": at(6)}
        self.write(dispatch.STUBS, stub, still_held)
        self.write(dispatch.NAME, released)
        said = self.report()
        # Two runs, not three: the released run is counted once, from its record and its tokens.
        self.assertRegex(said, r"(?m)^pull request +pr-text +claude +claude-model +2 +0 +0  30, partial: 1 run")
        self.assertNotIn("carry the id of a run counted above", said)

    # --- the issue index (#313): each report above is held to the scan's by `report()`; these are the cases the
    # index finds its records for in ways a scan never has to.

    def add(self, name: str, data: bytes) -> None:
        with (self.logs / name.format(month="2026-06")).open("ab") as log:
            log.write(data)

    def test_a_last_line_with_no_end_and_a_held_stub_are_read_and_said_in_the_scans_order(self) -> None:
        usage = {"input_tokens": 1, "cache_creation_input_tokens": 0, "output_tokens": 3}
        self.write(dispatch.NAME, logged_run("a" * 32, 1, usage=usage))
        # The run log's last record and the session log's have no LF yet: each is the issue's alone.
        self.add(dispatch.NAME, json.dumps(logged_run("b" * 32, 2, kind="idleq", tags={"issue": "7"})).encode())
        written = json.dumps(hooked(3, "", HERE, name="Write", target="a.py")).encode()
        self.add(gatelog.SESSIONS, b"\xff torn\n" + written)
        # A stub of a run still held, tied by its branch alone, and a line of the stubs that is no record.
        stub = {key: value for key, value in logged_run("c" * 32, 4).items() if key in dispatch.STUB_KEYS}
        self.write(dispatch.STUBS, stub)
        self.add(dispatch.STUBS, b"not a record\n")
        code, out, err = self.both()
        self.assertEqual(code, 0)
        self.assertRegex(out, r"(?m)^trace +idleq +claude +claude-model +1 +0 +0  unknown$")
        self.assertRegex(out, r"(?m)^pull request +pr-text +claude +claude-model +2 +0 +0  4, partial: 1 run")
        self.assertRegex(out, r"(?m)^build +session +claude +not given +1 +1 +0$")
        self.assertEqual([line.split(":")[0] for line in err.splitlines()], ["dispatch", "gatelog"])
        self.assertIn(dispatch.STUBS.format(month="2026-06"), err.splitlines()[0])
        # Once the LF is written the same records are rows of the index, and the report is the same.
        for name in (dispatch.NAME, gatelog.SESSIONS):
            self.add(name, b"\n")
        self.assertEqual(self.both()[1], out)

    def test_overlapping_runs_an_early_span_two_issues_one_agent_and_a_late_record_agree(self) -> None:
        tags = {"review": "r1", "round": "1"}
        self.write(
            "o2-review-{month}.jsonl",
            {"at": at(20), "kind": "reading", "review": "r1", "issue": 7, "vendor": "chatgpt", "model": "m",
             "status": "ok", "runs": ["r" * 32]},
            {"at": at(21), "kind": "reading", "review": "r2", "issue": 8, "vendor": "chatgpt", "model": "m",
             "status": "ok", "runs": ["s" * 32]},
        )
        self.write(
            dispatch.NAME,
            logged_run("a" * 32, 10),
            # Issue 8's run and a run of no issue, at the same time as issue 7's.
            logged_run("b" * 32, 11, tags={"branch": "8-other"}, worktree=THERE),
            logged_run("c" * 32, 11, kind="readtrial", tags={}, vendor="chatgpt", usage={"total_tokens": 3}),
            # A run of no issue that began long before the window and ended inside it.
            logged_run(
                "d" * 32, 12, kind="readtrial", tags={}, vendor="chatgpt", seconds=86_400.0, usage={"total_tokens": 9}
            ),
            # A run that ended before the window began: outside it, whatever its id.
            logged_run("e" * 32, 1, kind="readtrial", tags={}),
            logged_run("s" * 32, 19, kind="review", tags={"review": "r2", "round": "1"}, vendor="chatgpt", model="m"),
            # Issue 7's review run, released after the runs that ended later.
            logged_run("r" * 32, 18, kind="review", tags=tags, vendor="chatgpt", model="m", usage={"total_tokens": 7}),
        )
        self.write(
            gatelog.SESSIONS,
            hooked(9, "", HERE, name="Write", target="a.py"),
            # One native subagent whose records name issues 7 and 8: each record goes by its own worktree.
            hooked(10, "x1", HERE),
            hooked(11, "x1", THERE),
            hooked(12, "x1", ""),
            # Its first model is given before the window by its session's start.
            {"at": at(2), "kind": "session", "phase": "start", "tool": "claude", "session": "s1", "model": "model-a",
             "worktree": HERE},
            # A worker's read in the window, joined to no run in the log; and a record whose time does not read.
            hooked(13, "", "", worker=True, dispatch_id="z" * 32),
            hooked(14, "", "", at="whenever"),
        )
        self.write(
            gatelog.NAME,
            {"at": at(15), "kind": "verify", "issue": 7, "branch": "7-sample", "result": "pass", "focused": True},
            {"at": at(16), "kind": "verify", "issue": None, "branch": "main", "result": "fail"},
            {"at": at(59), "kind": "verify", "issue": None, "branch": "main", "result": "fail"},
        )
        out = self.report()
        self.assertIn("model runs: 2 (readtrial 2), tokens 12", out)
        self.assertIn("native subagents' records: 1, of 1 subagent(s), 1 of which name two or more", out)
        self.assertIn("workers' hook records joined to no run in the log: 1", out)
        self.assertIn("verify runs on no issue's branch: 1", out)
        self.assertRegex(out, r"(?m)^review +bug-reviewer +chatgpt +m +1 +0 +0  7$")

    def test_a_sessions_model_given_before_the_window_and_a_hook_record_out_of_time_are_followed(self) -> None:
        # The session began outside the issue's worktree, and gave its model then: no record of the issue, and before
        # the window. Its own write in issue 7's worktree later takes that model.
        start = {"at": at(1), "kind": "session", "phase": "start", "tool": "claude", "session": "s1"}
        start |= {"model": "model-a", "worktree": ROOT}
        self.write(gatelog.SESSIONS, start, hooked(20, "", HERE, name="Write", target="a.py"))
        # Issue 7's run, whose worker also read in issue 8's worktree at a time that does not read: the run is tied
        # to two issues, so it is no one issue's.
        self.write(dispatch.NAME, logged_run("a" * 32, 20, worktree=HERE, tags={}, kind="readtrial"))
        self.write(gatelog.SESSIONS, hooked(0, "", THERE, worker=True, dispatch_id="a" * 32, at="whenever"))
        out = self.report()
        self.assertRegex(out, r"(?m)^build +session +claude +model-a +1 +1 +0$")
        self.assertIn("model runs: 1 (readtrial 1)", out)

    def test_a_line_written_over_in_place_past_the_guard_is_read_again(self) -> None:
        # A session log longer than both ends the guard reads. In its middle, the issue's one record is by subagent x1;
        # x1 and x9 each made two more records, in no worktree.
        filler = [hooked(1, "", ROOT, call=f"filler-{n}") for n in range(120)]
        others = [hooked(10, "x1", ""), hooked(11, "x1", ""), hooked(12, "x9", ""), hooked(13, "x9", "")]
        self.write(gatelog.SESSIONS, *filler[:60], hooked(9, "x1", HERE), *others, *filler[60:])
        self.assertRegex(self.report(), r"(?m)^build +reader +claude +claude-model +1 +3 +0$")
        path = self.logs / gatelog.SESSIONS.format(month="2026-06")
        data = path.read_bytes()
        self.assertGreater(len(data), 3 * 4096)
        # The record is written over in place, as by x9: the same size, the same file. Its index row still names x1,
        # whose records the report no longer needs; it needs x9's, which only the line's digest says to look for.
        line = json.dumps(hooked(9, "x1", HERE)).encode()
        at = data.index(line)
        path.write_bytes(data[:at] + line.replace(b"x1", b"x9") + data[at + len(line) :])
        self.assertRegex(self.both(rebuilt=True)[1], r"(?m)^build +reader +claude +claude-model +1 +3 +0$")

    def test_an_issue_row_whose_place_the_index_lost_is_built_again(self) -> None:
        self.write(dispatch.NAME, logged_run("a" * 32, 1))
        first = self.report()
        with contextlib.closing(sqlite3.connect(self.logs / dispatch.INDEX)) as db:
            db.execute("UPDATE places SET start = start + 1")
            db.commit()
        self.assertEqual(self.both(rebuilt=True)[1], first)

    def test_an_issue_row_moved_to_another_record_is_built_again(self) -> None:
        self.write(dispatch.NAME, logged_run("a" * 32, 1), logged_run("b" * 32, 2, tags={"branch": "8-other"}))
        first = self.report()
        with contextlib.closing(sqlite3.connect(self.logs / dispatch.INDEX)) as db:
            # Issue 7's row now names issue 8's run: a place that holds a record, whose line's digest is right.
            other = db.execute("SELECT start FROM named WHERE issue = 8").fetchone()[0]
            db.execute("UPDATE named SET start = ? WHERE issue = 7", (other,))
            db.commit()
        self.assertEqual(self.both(rebuilt=True)[1], first)

    def test_a_held_run_that_ends_while_the_index_is_read_comes_with_its_workers_records_or_not_at_all(self) -> None:
        self.write(dispatch.NAME, logged_run("a" * 32, 1))
        self.both()
        real = dispatch._refresh

        def refresh(db: object, log: str, paths: list[Path]) -> object:
            ended = real(db, log, paths)
            if log == dispatch.SESSION_LOG:
                # Once the session log is read, a run of issues 7 and 8 ends: its worker's record, then its stub.
                self.write(gatelog.SESSIONS, hooked(2, "", THERE, worker=True, dispatch_id="b" * 32))
                stub = {key: value for key, value in logged_run("b" * 32, 2).items() if key in dispatch.STUB_KEYS}
                self.write(dispatch.STUBS, stub)
            return ended

        with mock.patch.object(dispatch, "_refresh", refresh):
            code, out, _ = self.said("7")
        self.assertEqual(code, 0)
        # Neither is read: the stubs were read before the session log, as a scan reads them.
        self.assertRegex(out, r"(?m)^pull request +pr-text +claude +claude-model +1 +0 +0 ")
        # Read now, the run is no one issue's: its worker read in issue 8's worktree.
        self.assertRegex(self.both()[1], r"(?m)^pull request +pr-text +claude +claude-model +1 +0 +0 ")

    def test_a_hook_event_writes_no_index(self) -> None:
        import hook

        event = {"session_id": "s", "tool_name": "Read", "tool_use_id": "t", "tool_input": {"file_path": "a.py"},
                 "cwd": str(dispatch.ROOT), "tool_response": {}}

        def fire() -> None:
            given = mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event)))
            with given, contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(hook.main(["claude", "PostToolUse"]), 0)

        index = self.logs / dispatch.INDEX
        fire()
        self.assertTrue(list(self.logs.glob("o2-session-*.jsonl")), "the hook wrote its record")
        self.assertFalse(index.exists())
        self.both()
        held, when = index.read_bytes(), index.stat().st_mtime_ns
        fire()
        self.assertEqual((index.read_bytes(), index.stat().st_mtime_ns), (held, when))


class Reads(unittest.TestCase):
    """`--reads` over logs written by hand: each run beside the hook records that carry its id."""

    def setUp(self) -> None:
        self.logs = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.enterContext(mock.patch.object(gatelog, "log_dir", return_value=self.logs))
        self.enterContext(mock.patch.object(gatelog, "_sweep"))

    def write(self, name: str, *records: dict) -> None:
        with (self.logs / name.format(month="2026-06")).open("a", encoding="utf-8") as log:
            log.writelines(json.dumps(record) + "\n" for record in records)

    def test_two_workers_of_one_session_stay_apart_by_their_ids_and_a_record_with_none_joins_no_run(self) -> None:
        self.write(dispatch.NAME, logged_run("a" * 32, 1, kind="review"), logged_run("b" * 32, 1, kind="review"))

        def worker(made: str, target: str, minute: int = 2, **more: object) -> dict:
            # Both in session s1, at the same time: only the id tells them apart.
            return hooked(minute, "", ROOT, worker=True, dispatch_id=made, target=target, call=target) | more

        self.write(
            gatelog.SESSIONS,
            worker("a" * 32, "tools/gatelog.py"),
            worker("a" * 32, "tools/gatelog.py", call="again"),
            worker("b" * 32, "tools/dispatch.py"),
            worker("b" * 32, "docs", name="Grep"),
            # A worker's record with no id, at the same time and in the same session, is counted under no run.
            hooked(2, "", ROOT, worker=True, target="tools/land.py"),
        )
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(dispatch.reads([]), 0)
        rows = {line[:8]: line.split()[-4:] for line in said.getvalue().splitlines() if line[:8] in ("a" * 8, "b" * 8)}
        # reads, files, again, other
        self.assertEqual(rows, {"a" * 8: ["2", "1", "1", "0"], "b" * 8: ["1", "1", "0", "1"]})
        self.assertIn("1 worker session(s) left hook records with no run's id", said.getvalue())


# The sweep itself, for a test that names the one worktree it sweeps.
SWEEP = gatelog._sweep
# The ids the index tests look up: two that start alike, and one apart.
RUN_A, RUN_AB, RUN_B = "a" * 32, "ab" + "c" * 30, "b" * 32
# What the logs of those tests hold and the index must not.
PROMPT, OUTPUT, AIMED, SOUGHT = "a-prompt-kept-out", "an-answer-kept-out", "a/target/kept-out.py", "a-pattern-kept-out"
# One process of the two-worktree test: a worktree's tools, with a spool of its own, on the shared log folder. It
# appends a worker's record and reads the run through the index, over and over, while the other does the same.
WORKTREE = """\
import contextlib
import io
import sys
from pathlib import Path

sys.path[:0] = [sys.argv[1], sys.argv[1] + "/check"]
import dispatch
import gatelog

logs, root, me, made = Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
gatelog.log_dir = lambda: logs
gatelog.ROOT = root
sweep = gatelog._sweep
gatelog._sweep = lambda roots=None: sweep([root])
dispatch._tracked = lambda: frozenset()
for i in range(int(sys.argv[6])):
    record = {"at": "2026-06-01T12:00:00+0000", "kind": "tool", "dispatch_id": made, "worker": True}
    gatelog._append([record | {"call": f"{me}-{i}", "phase": "end", "name": "Read"}], gatelog.SESSIONS, [root])
    with contextlib.redirect_stdout(io.StringIO()):
        if dispatch.reads([made]) != 0:
            sys.exit(f"worktree {me}: no report at {i}")
"""
# A process that dies inside a refresh, once the refresh has read the run log's new line and before the session log.
KILLED = """\
import os
import sys
from pathlib import Path

sys.path[:0] = [sys.argv[1], sys.argv[1] + "/check"]
import dispatch
import gatelog

gatelog.log_dir = lambda: Path(sys.argv[2])
gatelog._sweep = lambda roots=None: None
sized, asked = os.fstat, []


def dying(opened):
    asked.append(opened)
    if len(asked) == 2:
        os._exit(3)
    return sized(opened)


os.fstat = dying
dispatch.index([])
"""


class Index(unittest.TestCase):
    """The reads index (#270): `--reads ID` over logs written by hand, held to the report `--scan` gives."""

    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        self.logs = self.folder / "git"
        self.root = self.folder / "worktree"
        self.logs.mkdir()
        self.root.mkdir()
        self.enterContext(mock.patch.object(gatelog, "log_dir", return_value=self.logs))
        self.enterContext(mock.patch.object(gatelog, "_sweep"))
        self.index = self.logs / dispatch.INDEX

    def path(self, name: str, month: str = "2026-06") -> Path:
        return self.logs / name.format(month=month)

    def add(self, name: str, data: bytes, month: str = "2026-06") -> None:
        with self.path(name, month).open("ab") as log:
            log.write(data)

    def write(self, name: str, *records: dict, month: str = "2026-06") -> None:
        self.add(name, b"".join(json.dumps(record).encode() + b"\n" for record in records), month)

    def run_of(self, made: str, **more: object) -> dict:
        return logged_run(made, 1, kind="review", prompt=f"{PROMPT} tools/gatelog.py", output=OUTPUT) | more

    def worker(self, made: str, call: str, minute: int = 2, **more: object) -> dict:
        """A worker's read of gatelog.py in session s1: only its id says whose run it was."""
        return hooked(minute, "", ROOT, worker=True, dispatch_id=made, target="tools/gatelog.py", call=call) | more

    def three_runs(self) -> None:
        """Three runs, two of whose ids start alike; two workers at once in one session; a run with no record of
        its worker's; and in each log a line that is no record."""
        self.write(dispatch.NAME, self.run_of(RUN_A), self.run_of(RUN_AB))
        self.add(dispatch.NAME, b'{"dispatch_id": "' + RUN_A.encode() + b'", "prompt": "cut\n')
        self.write(dispatch.NAME, self.run_of(RUN_B))
        self.write(
            gatelog.SESSIONS,
            self.worker(RUN_A, "1"),
            self.worker(RUN_AB, "2", target=AIMED),
            self.worker(RUN_A, "3", name="Grep", target="tools", pattern=SOUGHT),
            hooked(2, "", ROOT, worker=True, target="tools/land.py"),
            self.worker(RUN_AB, "4"),
        )
        self.add(gatelog.SESSIONS, b"\xff\xfe torn\n")
        self.write(gatelog.SESSIONS, self.worker(RUN_A, "5", phase="start"))

    def said(self, *argv: str) -> tuple[object, str, str]:
        """What `--reads` gives for `argv`: its exit, or the failure it ended with, and its two streams."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code: object = dispatch.reads(list(argv))
            except Exception as error:  # noqa: BLE001 - a failure is part of what the two ways must share
                code = type(error).__name__
        return code, out.getvalue(), err.getvalue()

    def through(self, *argv: str) -> tuple[tuple[object, str, str], bool, int]:
        """What `--reads` gives with no `--scan`, whether the index gave it or the logs were scanned, and how
        many times the index was asked: twice when it was built again."""
        gave = []
        real = dispatch._through_index

        def watched(start: str, logs: object) -> object:
            gave.append(real(start, logs))
            return gave[-1]

        asked = mock.patch.object(dispatch, "_looked_up", wraps=dispatch._looked_up)
        with mock.patch.object(dispatch, "_through_index", watched), asked as looked:
            got = self.said(*argv)
        return got, gave != [] and gave[0] is not None, looked.call_count

    def both(self, *argv: str, answered: bool = True, rebuilt: bool = False) -> tuple[object, str, str]:
        """The one report `argv` gets by a scan and through the index, once the two are seen to be the same.

        `answered` is whether the index is to give it, and `rebuilt` whether only an index built again can.
        """
        swept = [gatelog._sweep.call_count]
        scanned = self.said(*argv, "--scan")
        swept.append(gatelog._sweep.call_count)
        through, by_index, asked = self.through(*argv)
        swept.append(gatelog._sweep.call_count)
        self.assertEqual(through, scanned)
        self.assertEqual(by_index, answered)
        # However the report was come by, built again or scanned in the end, the spools were moved in as often as
        # a scan moves them in: once, or not at all when the run log already fails.
        self.assertEqual(swept[2] - swept[1], swept[1] - swept[0])
        self.assertLessEqual(swept[1] - swept[0], 1)
        if answered:
            self.assertEqual(asked, 2 if rebuilt else 1, "the index was built again" if not rebuilt else "")
        return scanned

    def build(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            return dispatch.index(list(argv)), out.getvalue()

    def rows(self) -> dict[str, list]:
        """What the index holds, with each file by its name: the same for two indexes of the same logs."""
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            names = dict(db.execute("SELECT file, name FROM files"))
            held = {"files": sorted(db.execute("SELECT name, log, done, rejected FROM files"))}
            for log in (dispatch.RUN_LOG, dispatch.SESSION_LOG):
                asked = db.execute(f"SELECT id, file, start, stop FROM {log}")
                held[log] = sorted((made, names[file], start, stop) for made, file, start, stop in asked)
            # The issue index, each key by its text: two builds may number the same keys otherwise. A text no row
            # holds is not kept.
            keys = dict(db.execute("SELECT key, text FROM keys"))
            held["keys"] = sorted(keys.values())
            held["places"] = sorted(
                (names[file], start, stop, line, at, began, *(keys.get(key) for key in followed), of_session)
                for file, start, stop, line, at, began, *followed, of_session in db.execute("SELECT * FROM places")
            )
            named = db.execute("SELECT * FROM named")
            held["named"] = sorted((issue, names[file], start) for issue, file, start in named)
        return held

    def fresh(self) -> dict[str, list]:
        """What an index built from nothing holds now; the index is left as that build made it."""
        self.assertEqual(self.build("--rebuild")[0], 0)
        return self.rows()

    def test_the_index_gives_the_scans_report_for_an_exact_a_short_a_missing_and_an_ambiguous_id(self) -> None:
        self.three_runs()
        expect = self.folder / "expect.toml"
        expect.write_text('required = ["tools/gatelog.py"]\nunrelated = ["tools/land.py"]\n', encoding="utf-8")
        for asked, code in ((RUN_A, 0), ("aaaa", 0), (RUN_AB, 0), (RUN_B, 0), ("zz", 1), ("a", 1), ("", 2)):
            for more in ((), ("--expect", str(expect))):
                with self.subTest(asked=asked, more=more):
                    exit_code, out, err = self.both(asked, *more, answered=bool(asked))
                    self.assertEqual(exit_code, code)
                    # Each log's line that is no record is said by its own reader, the run log's first; an id
                    # that is no id gets the usage, and no log is read for it.
                    if asked:
                        self.assertEqual([line.split(":")[0] for line in err.splitlines()], ["dispatch", "gatelog"])
        self.assertIn("3 hook record(s) carry this run's id", self.both(RUN_A)[1])
        self.assertIn("2 hook record(s) carry this run's id", self.both(RUN_AB)[1])
        self.assertIn("observed: unknown: no hook record has its id", self.both(RUN_B)[1])
        self.assertIn("2 runs have an id that starts a;", self.both("a")[1])

    def test_a_scan_asked_for_and_the_row_of_every_run_read_no_index_and_make_none(self) -> None:
        self.three_runs()
        with mock.patch.object(dispatch, "_through_index") as asked:
            self.assertEqual(self.said(RUN_A, "--scan")[0], 0)
            self.assertEqual(self.said()[0], 0)
        asked.assert_not_called()
        self.assertFalse(self.index.exists())
        # `--scan` is the last word or no word: anywhere else it is no id, and the usage is the answer.
        self.assertEqual(self.said("--scan", RUN_A)[0], 2)
        self.assertEqual(self.said("--scan")[0], 2)
        self.assertFalse(self.index.exists())
        # With no word, the first report builds the index it reads, and a scan leaves that index as it is.
        self.both(RUN_A)
        held = self.index.read_bytes()
        self.write(gatelog.SESSIONS, self.worker(RUN_A, "new"))
        self.assertIn("4 hook record(s) carry this run's id", self.said(RUN_A, "--scan")[1])
        self.assertEqual(self.index.read_bytes(), held)

    def test_the_index_holds_ids_places_and_checkpoints_and_no_text_of_a_log(self) -> None:
        self.three_runs()
        self.assertEqual(self.build()[0], 0)
        held = self.index.read_bytes()
        for text in (PROMPT, OUTPUT, AIMED, SOUGHT, "tools/gatelog.py", "claude-model"):
            self.assertNotIn(text.encode(), held)
        rows = self.rows()
        run_log, sessions = self.path(dispatch.NAME).read_bytes(), self.path(gatelog.SESSIONS).read_bytes()
        self.assertEqual([made for made, *_ in rows[dispatch.RUN_LOG]], [RUN_A, RUN_AB, RUN_B])
        for made, _, start, stop in rows[dispatch.RUN_LOG]:
            self.assertEqual(json.loads(run_log[start:stop])["dispatch_id"], made)
        self.assertEqual([made for made, *_ in rows[dispatch.SESSION_LOG]], [RUN_A] * 3 + [RUN_AB] * 2)
        for made, _, start, stop in rows[dispatch.SESSION_LOG]:
            self.assertEqual(json.loads(sessions[start:stop])["dispatch_id"], made)
        files = [(self.path(dispatch.NAME).name, "runs", len(run_log), 1)]
        files.append((self.path(gatelog.SESSIONS).name, "sessions", len(sessions), 1))
        self.assertEqual(rows["files"], sorted(files))
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            tables = {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertEqual(tables, {"made", "files", "runs", "sessions", "keys", "places", "named"})
        # The issue index holds no text of a record but its keys: ids, a session's tool, and the run's review.
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            texts = {text for (text,) in db.execute("SELECT text FROM keys")}
        # Each review run here names no review, which groups it with a review log record named `None`.
        self.assertEqual(texts, {RUN_A, RUN_AB, RUN_B, "None", "sclaude\0ss1"})

    def test_the_command_builds_refreshes_and_rebuilds_and_says_what_the_index_holds(self) -> None:
        self.three_runs()
        code, out = self.build()
        self.assertEqual(code, 0)
        self.assertIn(str(self.index), out)
        self.assertRegex(out, r"run log\s+1 file\(s\),\s+[0-9,]+ bytes indexed,\s+3 record\(s\),\s+1 line")
        self.assertRegex(out, r"session log\s+1 file\(s\),.*\s6 record\(s\),\s+1 line")
        self.assertRegex(out, r"review log\s+0 file\(s\),.*\s0 record\(s\),\s+0 line")
        first = self.rows()
        self.write(gatelog.SESSIONS, self.worker(RUN_B, "6"))
        self.assertRegex(self.build()[1], r"session log.*\s7 record\(s\),")
        self.assertEqual(self.rows()[dispatch.RUN_LOG], first[dispatch.RUN_LOG])
        refreshed = self.rows()
        self.assertEqual(self.fresh(), refreshed)
        # A rebuild empties the index where it is, so another process may have the file open; no file is deleted.
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            db.execute("INSERT INTO sessions VALUES ('stray', 1, 0, 1)")
            db.commit()
            with mock.patch.object(dispatch, "_drop_index", side_effect=AssertionError("deleted")):
                self.assertEqual(self.build("--rebuild")[0], 0)
        self.assertEqual(self.rows(), refreshed)
        # A file that is no database is said by `--index`, and deleted by a rebuild alone.
        self.index.write_bytes(b"this is no database " * 400)
        code, out = self.build()
        self.assertEqual((code, "was not written (DatabaseError" in out), (1, True))
        self.assertEqual(self.build("--rebuild")[0], 0)
        self.assertEqual(self.rows(), refreshed)
        self.assertEqual(self.build("--again")[0], 2)

    def test_a_refresh_repeated_changes_nothing_and_one_interrupted_is_done_again_whole(self) -> None:
        self.three_runs()
        self.build()
        first, bytes_first = self.rows(), self.index.read_bytes()
        self.build()
        self.both(RUN_A)
        self.assertEqual(self.index.read_bytes(), bytes_first, "a refresh with nothing new wrote the index")
        self.write(dispatch.NAME, self.run_of("c" * 32))
        self.write(gatelog.SESSIONS, self.worker("c" * 32, "7"), self.worker(RUN_A, "8"))
        # Stopped after the run log's new line is read, before the session log's: nothing of it is kept.
        sized, asked = os.fstat, []

        def stopped(opened: int) -> os.stat_result:
            asked.append(opened)
            if len(asked) == 2:
                raise KeyboardInterrupt
            return sized(opened)

        with mock.patch.object(os, "fstat", stopped), self.assertRaises(KeyboardInterrupt):
            self.build()
        self.assertEqual(self.rows(), first)
        # A process killed inside its refresh leaves the index as it was, too.
        asked = [sys.executable, "-c", KILLED, str(TOOLS), str(self.logs)]
        self.assertEqual(launch.run(asked, capture_output=True, check=False).returncode, 3)
        self.assertEqual(self.rows(), first)
        self.assertIn("4 hook record(s) carry this run's id", self.both(RUN_A)[1])
        self.assertEqual(self.both("c" * 32)[0], 0)
        refreshed = self.rows()
        self.assertEqual(self.fresh(), refreshed)

    def test_a_last_line_with_no_end_is_reported_as_the_scan_reports_it_and_indexed_once_it_is_whole(self) -> None:
        self.three_runs()
        self.build()
        # A record whose LF is not written yet is a record to the scan.
        self.add(gatelog.SESSIONS, json.dumps(self.worker(RUN_A, "9")).encode())
        self.assertIn("4 hook record(s) carry this run's id", self.both(RUN_A)[1])
        before = self.rows()
        self.assertEqual(len(before[dispatch.SESSION_LOG]), 5, "a line with no end was indexed")
        # Its end, and the start of the next.
        self.add(gatelog.SESSIONS, b"\r\n" + json.dumps(self.worker(RUN_A, "10")).encode()[:40])
        exit_code, out, err = self.both(RUN_A)
        self.assertIn("4 hook record(s) carry this run's id", out)
        self.assertIn("gatelog: passed over 2 line(s)", err)
        self.add(gatelog.SESSIONS, json.dumps(self.worker(RUN_A, "10")).encode()[40:] + b"\n")
        exit_code, out, err = self.both(RUN_A)
        self.assertIn("5 hook record(s) carry this run's id", out)
        self.assertIn("gatelog: passed over 1 line(s)", err)
        # The same for the run log: a run whose record has no end yet is found, and found once when it has one.
        self.add(dispatch.NAME, json.dumps(self.run_of("d" * 32)).encode())
        self.assertEqual(self.both("d" * 32)[0], 0)
        self.add(dispatch.NAME, b"\n")
        self.assertEqual(self.both("d" * 32)[0], 0)
        refreshed = self.rows()
        self.assertEqual(len(refreshed[dispatch.SESSION_LOG]), 7)
        self.assertEqual(self.fresh(), refreshed)

    def test_a_spool_swept_into_an_older_months_log_after_it_was_indexed_is_found_once(self) -> None:
        self.three_runs()
        self.write(gatelog.SESSIONS, self.worker(RUN_A, "july"), month="2026-07")
        self.build()
        late = self.worker(RUN_A, "late") | {"at": "2026-06-30T23:59:00+0000"}
        spool = self.root / gatelog.SPOOL
        spool.parent.mkdir()
        spool.write_text(json.dumps(late) + "\n", encoding="utf-8")
        # The report through the index sweeps the spool itself, as the scan's reader does.
        sweep = mock.patch.object(gatelog, "_sweep", lambda roots=None: SWEEP([self.root]))
        with sweep:
            through, by_index, _ = self.through(RUN_A)
            self.assertFalse(spool.exists())
            scanned = self.said(RUN_A, "--scan")
        self.assertTrue(by_index)
        self.assertEqual(through, scanned)
        # June's records come before July's, the late one among them.
        self.assertIn("5 hook record(s) carry this run's id", through[1])
        refreshed = self.rows()
        self.assertEqual(self.fresh(), refreshed)

    def test_a_log_cut_short_replaced_or_written_over_is_read_again_from_its_start(self) -> None:
        self.three_runs()
        self.build()
        sessions = self.path(gatelog.SESSIONS)
        lines = sessions.read_bytes().split(b"\n")
        # Cut short: its last two lines are gone.
        sessions.write_bytes(b"\n".join(lines[:-3]) + b"\n")
        self.assertIn("2 hook record(s) carry this run's id", self.both(RUN_A)[1])
        # Replaced by a longer file whose records are others.
        sessions.write_bytes(b"".join(json.dumps(self.worker(RUN_B, str(i))).encode() + b"\n" for i in range(9)))
        self.assertIn("9 hook record(s) carry this run's id", self.both(RUN_B)[1])
        self.assertIn("observed: unknown: no hook record has its id", self.both(RUN_A)[1])
        # Replaced by a file of the very same size.
        size = sessions.stat().st_size
        one = json.dumps(self.worker(RUN_AB, "x")).encode()
        sessions.write_bytes(one + b" " * (size - len(one) - 1) + b"\n")
        self.assertEqual(sessions.stat().st_size, size)
        self.assertIn("1 hook record(s) carry this run's id", self.both(RUN_AB)[1])
        # Written over in place, as a second process's append in Python's append mode can land on Windows: a
        # long record is indexed, and a shorter one then takes its first bytes. The size stays, and so do the
        # file's first bytes and its last, which are all a short guard would look at.
        run_log = self.path(dispatch.NAME)
        self.write(dispatch.NAME, self.run_of("9" * 32, output="w" * 2 * dispatch.GUARD_HEAD))
        at = run_log.stat().st_size
        self.write(dispatch.NAME, self.run_of("e" * 32, output="x" * 20_000))
        self.assertEqual(self.both("e" * 32)[0], 0)
        with run_log.open("r+b") as log:
            log.seek(at)
            log.write(json.dumps(self.run_of("f" * 32, output="y" * 5_000)).encode() + b"\n")
        self.assertEqual(self.both("f" * 32)[0], 0)
        self.assertEqual(self.both("e" * 32)[0], 1)
        refreshed = self.rows()
        self.assertEqual(self.fresh(), refreshed)

    def test_a_record_written_over_while_it_is_indexed_is_seen_at_the_next_use(self) -> None:
        self.three_runs()
        run_log = self.path(dispatch.NAME)
        self.write(dispatch.NAME, self.run_of("9" * 32, output="w" * 2 * dispatch.GUARD_HEAD))
        real, armed, raced = gatelog.located, [], []

        def racing(data: bytes) -> tuple[list, int]:
            """The decoder, as a second process's record lands on the bytes it was just given."""
            if armed and b"e" * 32 in data and not raced:
                raced.append(True)
                with run_log.open("r+b") as log:
                    log.seek(armed[0])
                    log.write(json.dumps(self.run_of("f" * 32, output="y" * 5_000)).encode() + b"\n")
            return real(data)

        # The stand-in is the decoder for the whole test, so that every use finds the index its own.
        self.enterContext(mock.patch.object(gatelog, "located", racing))
        self.build()
        armed.append(run_log.stat().st_size)
        self.write(dispatch.NAME, self.run_of("e" * 32, output="x" * 20_000))
        self.assertEqual(self.build()[0], 0)
        self.assertEqual(raced, [True])
        # The index holds the record it read, under a guard of the bytes it read: the next use sees they are gone.
        self.assertIn("e" * 32, [made for made, *_ in self.rows()[dispatch.RUN_LOG]])
        self.assertEqual(self.both("f" * 32)[0], 0)
        self.assertEqual(self.both("e" * 32)[0], 1)
        refreshed = self.rows()
        self.assertEqual(self.fresh(), refreshed)

    def test_the_session_log_is_listed_once_the_run_log_is_read_as_a_scan_lists_it(self) -> None:
        self.three_runs()
        self.build()
        sized, landed = os.fstat, []

        def landing(opened: int) -> os.stat_result:
            """As the run log is opened: a month's first session file, a worker's record in it, and then its run."""
            if not landed:
                landed.append(True)
                self.write(gatelog.SESSIONS, self.worker("c" * 32, "c1"), month="2026-07")
                self.write(dispatch.NAME, self.run_of("c" * 32))
            return sized(opened)

        with mock.patch.object(os, "fstat", landing):
            through, by_index, _ = self.through("c" * 32)
        self.assertEqual((landed, by_index), ([True], True))
        self.assertIn("1 hook record(s) carry this run's id", through[1])
        self.assertEqual(through, self.said("c" * 32, "--scan"))

    def test_a_new_months_log_is_indexed_in_its_order_and_a_log_that_is_gone_is_forgotten(self) -> None:
        self.three_runs()
        self.build()
        # The run log's first file, from before it had months, comes before every month's.
        self.write(dispatch.FIRST, self.run_of("0" * 32), month="")
        self.write(dispatch.NAME, self.run_of("c" * 32), month="2026-07")
        self.write(gatelog.SESSIONS, self.worker("c" * 32, "c1"), self.worker(RUN_A, "a-july"), month="2026-07")
        self.write(gatelog.SESSIONS, self.worker(RUN_A, "a-may", phase="start"), month="2026-05")
        for asked in ("0" * 32, "c" * 32, RUN_A):
            self.assertEqual(self.both(asked)[0], 0)
        self.assertIn("5 hook record(s) carry this run's id", self.both(RUN_A)[1])
        # One run recorded twice, a month apart, is two runs to the scan and to the index.
        self.write(dispatch.NAME, self.run_of(RUN_B), month="2026-07")
        self.assertIn(f"2 runs have an id that starts {RUN_B};", self.both(RUN_B)[1])
        refreshed = self.rows()
        self.assertEqual(len(refreshed["files"]), 6)
        self.assertEqual(self.fresh(), refreshed)
        self.path(dispatch.NAME, "2026-07").unlink()
        self.path(gatelog.SESSIONS, "2026-05").unlink()
        self.assertEqual(self.both("c" * 32)[0], 1)
        self.assertEqual(self.both(RUN_B)[0], 0)
        self.assertIn("4 hook record(s) carry this run's id", self.both(RUN_A)[1])
        self.assertEqual(len(self.rows()["files"]), 4)

    def test_a_line_across_two_chunks_and_one_longer_than_a_chunk_are_each_one_line(self) -> None:
        self.three_runs()
        self.write(dispatch.NAME, self.run_of("c" * 32, output="z" * 5_000))
        self.write(gatelog.SESSIONS, *(self.worker("c" * 32, str(i), target="t" * (i * 37)) for i in range(40)))
        self.build()
        whole = self.rows()
        self.index.unlink()
        with mock.patch.object(dispatch, "INDEX_CHUNK", 256):
            for asked in (RUN_A, "c" * 32, "a"):
                self.both(asked)
            self.assertEqual(self.rows(), whole)
            self.write(gatelog.SESSIONS, self.worker("c" * 32, "more", target="t" * 3_000), self.worker(RUN_A, "more"))
            self.assertIn("41 hook record(s) carry this run's id", self.both("c" * 32)[1])
            refreshed = self.rows()
        self.assertEqual(self.fresh(), refreshed)

    def test_two_worktrees_refreshing_at_once_lose_no_record_and_count_none_twice(self) -> None:
        self.three_runs()
        each, spooled = 25, 3
        roots = [self.folder / f"wt{me}" for me in range(2)]
        for me, root in enumerate(roots):
            spool = root / gatelog.SPOOL
            spool.parent.mkdir(parents=True)
            late = [self.worker(RUN_A, f"spooled-{me}-{i}") for i in range(spooled)]
            spool.write_text("".join(json.dumps(record) + "\n" for record in late), encoding="utf-8")
        said = [self.enterContext(tempfile.TemporaryFile()) for _ in roots]
        started = []
        try:
            for me, root in enumerate(roots):
                asked = [sys.executable, "-c", WORKTREE, str(TOOLS), str(self.logs), str(root), str(me), RUN_A]
                asked.append(str(each))
                started.append(launch.start(asked, stdout=subprocess.DEVNULL, stderr=said[me]))
            for process, errors in zip(started, said, strict=True):
                code = process.wait(timeout=120)
                errors.seek(0)
                self.assertEqual(code, 0, errors.read().decode("utf-8", errors="replace"))
        finally:
            for process in started:
                process.kill()
                process.wait()
        for root in roots:
            self.assertFalse((root / gatelog.SPOOL).exists())
        exit_code, out, _ = self.both(RUN_A)
        self.assertIn(f"{3 + 2 * (each + spooled)} hook record(s) carry this run's id", out)
        refreshed = self.rows()
        mine = [one for one in refreshed[dispatch.SESSION_LOG] if one[0] == RUN_A]
        self.assertEqual(len(mine), 3 + 2 * (each + spooled))
        self.assertEqual(self.fresh(), refreshed)

    def test_an_index_that_is_damaged_or_names_a_wrong_place_is_built_again_and_else_the_logs_are_scanned(self) -> None:
        self.three_runs()
        self.build()
        whole = self.rows()
        # No database at all.
        self.index.write_bytes(b"this is no database " * 400)
        self.both(RUN_A, rebuilt=True)
        self.assertEqual(self.rows(), whole)
        # A place that starts or stops inside a line, and one that holds another run's record: each is caught as
        # it is read, and the index is built again where it is, so a process that has the file open keeps a
        # file that is read. Rows under a file that is no log of this report are dropped by the refresh itself.
        for change, rebuilt in (
            ("UPDATE sessions SET start = start + 1 WHERE id = ?", True),
            ("UPDATE sessions SET stop = stop - 1 WHERE id = ?", True),
            ("UPDATE sessions SET id = ? WHERE id = '" + RUN_AB + "'", True),
            ("UPDATE files SET name = 'o2-other.jsonl' WHERE log = 'sessions' AND ? != ''", False),
        ):
            with self.subTest(change):
                with contextlib.closing(sqlite3.connect(self.index)) as db:
                    db.execute(change, (RUN_A,))
                    db.commit()
                with mock.patch.object(dispatch, "_drop_index", side_effect=AssertionError("deleted")):
                    self.both(RUN_A, rebuilt=rebuilt)
                self.assertEqual(self.rows(), whole)
        # A run's own place copied among the session records is a place in a file of the other log: no worker's
        # record is made of a run's, and the index is built again.
        with contextlib.closing(sqlite3.connect(self.index)) as db:
            db.execute("INSERT INTO sessions SELECT * FROM runs WHERE id = ?", (RUN_B,))
            db.commit()
        self.assertIn("observed: unknown: no hook record has its id", self.both(RUN_B, rebuilt=True)[1])
        self.assertEqual(self.rows(), whole)
        # A worker's record moved under the run log's file, or under a file the index does not have, is not
        # left out of the report: it is a place that fails, and the index is built again.
        for moved in ("(SELECT file FROM files WHERE log = 'runs')", "999"):
            with self.subTest(moved):
                with contextlib.closing(sqlite3.connect(self.index)) as db:
                    db.execute(f"UPDATE sessions SET file = {moved} WHERE id = ?", (RUN_A,))
                    db.commit()
                self.assertIn("3 hook record(s) carry this run's id", self.both(RUN_A, rebuilt=True)[1])
                self.assertEqual(self.rows(), whole)
        # And a place in a file this report does not list for its log is no place at all.
        with self.assertRaises(dispatch.Stale):
            dispatch._fetched([self.path(gatelog.SESSIONS)], [(self.path(dispatch.NAME).name, 0, 5, RUN_A, None)])
        # An index that cannot be built again either: the scan's report, and not a word more.
        self.index.write_bytes(b"this is no database " * 400)
        with mock.patch.object(dispatch, "_drop_index", side_effect=PermissionError("in use")):
            self.both(RUN_A, answered=False)
            self.both("a", answered=False)
            code, out = self.build()
        self.assertEqual(code, 1)
        self.assertIn("the reads index was not written (DatabaseError", out)

    def test_an_index_another_process_holds_or_this_one_may_not_write_answers_and_is_left_as_it_is(self) -> None:
        self.three_runs()
        self.build()
        held = self.index.read_bytes()
        self.write(gatelog.SESSIONS, self.worker(RUN_A, "new"))
        self.write(dispatch.NAME, self.run_of("c" * 32))
        # Another process is in its refresh: this one waits INDEX_WAIT, then answers from a copy in memory.
        with contextlib.closing(sqlite3.connect(self.index, isolation_level=None)) as other:
            other.execute("BEGIN IMMEDIATE")
            self.assertIn("4 hook record(s) carry this run's id", self.both(RUN_A)[1])
            self.assertEqual(self.both("c" * 32)[0], 0)
            code, out = self.build()
            self.assertEqual((code, "was not written (OperationalError" in out), (1, True))
            other.execute("ROLLBACK")
            # Another process is reading it: this one refreshes, cannot commit, and answers from the copy.
            other.execute("BEGIN")
            other.execute("SELECT count(*) FROM files").fetchall()
            self.assertIn("4 hook record(s) carry this run's id", self.both(RUN_A)[1])
            other.execute("ROLLBACK")
            # And once that process is writing its rows to the file, no copy can be made: the logs are scanned.
            other.execute("BEGIN EXCLUSIVE")
            self.both(RUN_A, answered=False)
            other.execute("ROLLBACK")
        self.assertEqual(self.index.read_bytes(), held)
        # A file this process may only read, as in a sandbox that refuses the git directory.
        address = f"{self.index.as_uri()}?mode=ro"

        def read_only() -> sqlite3.Connection:
            return sqlite3.connect(address, uri=True, timeout=dispatch.INDEX_WAIT, isolation_level=None)

        with mock.patch.object(dispatch, "_database", read_only):
            self.assertIn("4 hook record(s) carry this run's id", self.both(RUN_A)[1])
            self.assertEqual(self.both("c" * 32)[0], 0)
            self.assertEqual(self.build()[0], 1)
        self.assertEqual(self.index.read_bytes(), held)
        # With nothing new in the logs, the same file answers as it is.
        self.build()
        held = self.index.read_bytes()
        with mock.patch.object(dispatch, "_database", read_only):
            self.both(RUN_A)
        self.assertEqual(self.index.read_bytes(), held)

    def test_an_index_made_by_tools_that_read_a_line_another_way_is_built_again(self) -> None:
        self.three_runs()
        real = gatelog.located

        def stricter(data: bytes) -> tuple[list, int]:
            """Another worktree's decoder: it takes a line with RUN_AB's id for no record."""
            found, rejected = real(data)
            kept = [one for one in found if one[2].get("dispatch_id") != RUN_AB]
            return kept, rejected + len(found) - len(kept)

        with mock.patch.object(gatelog, "located", stricter):
            self.build()
        self.assertNotIn(RUN_AB, [made for made, *_ in self.rows()[dispatch.RUN_LOG]])
        self.assertEqual(self.both(RUN_AB)[0], 0)
        self.assertEqual(self.both("a")[0], 1)
        refreshed = self.rows()
        self.assertEqual(self.fresh(), refreshed)
        # The same tools find their own index as they left it, in this process and in another.
        stamp = dispatch._decides()
        asked = f"import sys; sys.path[:0] = [{str(TOOLS)!r}, {str(TOOLS / 'check')!r}]; import dispatch; "
        other = launch.run([sys.executable, "-c", asked + "print(dispatch._decides())"], capture_output=True, text=True)
        self.assertEqual(other.stdout.strip(), stamp)
        # A Python told to take longer integers reads a line of one as a record that this one passes over.
        digits = sys.get_int_max_str_digits()
        try:
            sys.set_int_max_str_digits(digits + 1000)
            self.assertNotEqual(dispatch._decides(), stamp)
        finally:
            sys.set_int_max_str_digits(digits)
        self.assertEqual(dispatch._decides(), stamp)
        # The patterns that read an issue from a worktree, a tag and a branch decide the issue index's rows too.
        commits = dispatch._commits()
        for owner, name in ((dispatch, "ISSUE_WORKTREE"), (dispatch, "NUMBER"), (commits, "BRANCH")):
            with self.subTest(name=name), mock.patch.object(owner, name, re.compile("another")):
                self.assertNotEqual(dispatch._decides(), stamp)

    def test_a_failure_the_scan_meets_is_met_the_same_way_through_the_index(self) -> None:
        self.three_runs()
        # A record the report cannot print: it fails part-way, once, with what it had printed.
        short = self.run_of("c" * 32)
        del short["usage"]
        self.write(dispatch.NAME, short)
        code, out, _ = self.both("c" * 32)
        self.assertEqual((code, out.count("run " + "c" * 32)), ("KeyError", 1))
        # A run whose id is no string stops the scan of every id, so no index answers in its place.
        self.write(dispatch.NAME, self.run_of(RUN_B) | {"dispatch_id": 5})
        self.assertEqual(self.both(RUN_A, answered=False)[0], "AttributeError")
        code, out = self.build()
        self.assertEqual((code, "was not written (Unindexed" in out), (1, True))
        # An id that is half a surrogate pair is a string to the scan and no text to SQLite.
        self.path(dispatch.NAME).write_bytes(b"")
        self.write(dispatch.NAME, self.run_of(RUN_A), self.run_of("\ud800" + "c" * 31))
        self.assertEqual(self.both(RUN_A, answered=False)[0], 0)
        code, out = self.build()
        self.assertEqual((code, "was not written (Unindexed" in out), (1, True))
        self.path(dispatch.NAME).write_bytes(b"")
        self.write(dispatch.NAME, self.run_of(RUN_A))
        self.assertEqual(self.both(RUN_A)[0], 0)
        # A Python built without SQLite scans, and its `--index` says so.
        with mock.patch.dict(sys.modules, {"sqlite3": None}):
            self.assertEqual(self.both(RUN_A, answered=False)[0], 0)
            code, out = self.build()
        self.assertEqual((code, "was not written (ModuleNotFoundError" in out), (1, True))
        # A log that cannot be read is the caller's failure by either way.
        self.path(dispatch.NAME).unlink()
        self.path(dispatch.NAME).mkdir()
        failure = "PermissionError" if os.name == "nt" else "IsADirectoryError"
        self.assertEqual(self.both(RUN_A, answered=False)[0], failure)


class Checks(unittest.TestCase):
    """`--checks` over a gate log written by hand, whose trees are real trees of a scratch repository."""

    def setUp(self) -> None:
        held = {key: os.environ.pop(key) for key in list(os.environ) if key.startswith("GIT_")}
        self.addCleanup(lambda: os.environ.update(held))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        self.root, self.logs = folder / "repo", folder / "logs"
        self.root.mkdir()
        self.logs.mkdir()
        self.git("init", "-q")
        self.enterContext(mock.patch.object(gatelog, "log_dir", return_value=self.logs))
        self.enterContext(mock.patch.object(gatelog, "_sweep"))
        self.enterContext(mock.patch.object(dispatch, "ROOT", self.root))
        self.minute = 0
        self.lines: list[dict] = []

    def git(self, *args: str) -> str:
        done = launch.run(["git", *args], cwd=self.root, capture_output=True, text=True, check=True)
        return done.stdout.strip()

    def tree(self, named: dict[str, str] | None = None, **files: str) -> str:
        """The tree of the scratch repository holding these files under docs/: each of `named` by its name, and
        each `name_ext` of `files` as `name.ext`."""
        for name in [path for path in self.root.rglob("*") if ".git" not in path.parts and path.is_file()]:
            name.unlink()
        files = {name.replace("_", "."): body for name, body in files.items()} | (named or {})
        for name, body in files.items():
            path = self.root / "docs" / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(body, encoding="utf-8")
        self.git("add", "--all")
        return self.git("write-tree")

    def verify(self, issue: int | None, tree: str, steps: dict[str, tuple[str, float]], **more: object) -> str:
        """A verify run on issue `issue`'s branch, its steps each `name: (result, seconds)`; gives its id."""
        self.minute += 1
        made = f"v{self.minute:03d}"
        notes = [{"name": name, "result": result, "seconds": took} for name, (result, took) in steps.items()]
        branch = f"{issue}-work" if issue else "main"
        self.lines.append(
            {"at": at(self.minute), "kind": "verify", "run": made, "branch": branch, "issue": issue, "tree": tree,
             "result": "fail" if any(r == "fail" for r, _ in steps.values()) else "pass", "steps": notes} | more
        )
        return made

    def check(
        self, parent: str, rules: list[str], found: list[tuple[str, str]], result: str = "", **more: object
    ) -> None:
        """A check run under the verify run `parent`, and a hit record for each `(rule, path)` it `found`."""
        self.minute += 1
        verify = next(line for line in self.lines if line.get("run") == parent)
        made = f"c{self.minute:03d}"
        self.lines.append(
            {"at": at(self.minute), "kind": "check", "run": made, "parent": parent, "branch": verify["branch"],
             "issue": verify["issue"], "result": result or ("fail" if found else "pass"), "seconds": 2.0,
             "rules": rules, "hits": len(found)} | more
        )
        for rule, path in found:
            hit = {"at": at(self.minute), "kind": "hit", "run": made, "rule": rule, "path": path, "line": 1}
            self.lines.append(hit)

    def report(self) -> str:
        with (self.logs / gatelog.NAME.format(month="2026-06")).open("w", encoding="utf-8") as log:
            log.writelines(json.dumps(line) + "\n" for line in self.lines)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(dispatch.checks([]), 0)
        return out.getvalue()

    def test_slow_checks_count_only_steps_that_ran_to_their_end_and_focused_runs_apart(self) -> None:
        tree = self.tree(a_md="one\n")
        for took in (100.0, 200.0, 300.0):
            self.verify(None, tree, {"tooltest": ("pass", took)})
        # A run stopped from the keyboard keeps the seconds until the stop: never a step's time.
        self.verify(None, tree, {"tooltest": ("unfinished", 2.0)}, result="unfinished")
        self.verify(None, tree, {"tooltest": ("pass", 9.0)}, focused=True)
        said = self.report()
        self.assertRegex(said, r"(?m)^tooltest +3 +200\.00 +300\.00 +300\.00$")
        self.assertRegex(said, r"(?m)^focused tooltest +1 +9\.00 +9\.00 +9\.00$")
        self.assertLess(said.index("\ntooltest"), said.index("\nfocused tooltest"))

    def test_repeated_failures_and_mixed_results_on_one_tree_are_listed_with_no_cause(self) -> None:
        first, second, third = self.tree(a_md="one\n"), self.tree(a_md="two\n"), self.tree(a_md="three\n")
        # tooltest fails on two trees: a repeated failure. On the first it also passed: possibly flaky.
        self.verify(5, first, {"tooltest": ("fail", 1.0)})
        self.verify(5, first, {"tooltest": ("pass", 1.0)})
        self.verify(6, second, {"tooltest": ("fail", 1.0)})
        # A focused pass and a full failure on one tree ran different tests: no mixed result.
        self.verify(6, second, {"harness": ("pass", 1.0)}, focused=True)
        self.verify(6, second, {"harness": ("fail", 1.0)})
        # A rule that hit on one tree and not on it later is mixed; a check whose hit is lost says neither.
        hit = self.verify(7, first, {"harness": ("pass", 1.0)})
        self.check(hit, ["glossary-word"], [("glossary-word", "docs/a.md")])
        quiet = self.verify(7, first, {"harness": ("pass", 1.0)})
        self.check(quiet, ["glossary-word"], [])
        lost = self.verify(8, third, {"harness": ("pass", 1.0)})
        self.check(lost, ["prose-budget"], [("prose-budget", "docs/a.md")], hits=2)
        later = self.verify(8, third, {"harness": ("pass", 1.0)})
        self.check(later, ["prose-budget"], [])
        said = self.report()
        repeated = said[said.index("repeated failures") : said.index("possibly flaky")]
        self.assertIn("step tooltest: 2 failure(s), 2 tree(s), 2 issue(s)", repeated)
        self.assertNotIn("harness", repeated)
        self.assertNotIn("glossary-word", repeated)
        self.assertIn("1 check run(s) whose hits are not each in the log once, and 0 hit(s) joined to no", repeated)
        flaky = said[said.index("possibly flaky") : said.index("earlier fixes")]
        self.assertIn(f"step tooltest on tree {first[:12]}: 1 passed, 1 failed (#5)", flaky)
        self.assertIn(f"rule glossary-word on tree {first[:12]}: 1 passed, 1 failed (#7)", flaky)
        self.assertNotIn("harness", flaky)
        self.assertNotIn("prose-budget", flaky)
        self.assertNotIn(second[:12], flaky)
        self.assertNotIn(third[:12], flaky)

    def test_an_earlier_fix_needs_a_later_run_with_no_hit_and_the_file_changed_between_the_trees(self) -> None:
        hit_tree = self.tree(a_md="one\n", b_md="one\n")
        fixed_tree = self.tree(a_md="two\n", b_md="one\n")
        other_tree = self.tree(a_md="one\n", b_md="two\n")
        rules = ["glossary-word", "prose-budget"]
        # Issue 5 hit docs/a.md, and a later run on its branch, on a tree where that file changed, had no hit there.
        self.check(self.verify(5, hit_tree, {"harness": ("fail", 1.0)}), rules, [("glossary-word", "docs/a.md")])
        self.check(self.verify(5, fixed_tree, {"harness": ("pass", 1.0)}), rules, [])
        # Issue 6 hit it too, and its later pass was on a tree where docs/a.md did not change: no cause.
        self.check(self.verify(6, hit_tree, {"harness": ("fail", 1.0)}), rules, [("glossary-word", "docs/a.md")])
        self.check(self.verify(6, other_tree, {"harness": ("pass", 1.0)}), rules, [])
        # Issue 7 hit it and fixed it on its own branch, then hits it last: the failure that recurs. Its own fix is
        # not the earlier fix of another issue.
        self.check(self.verify(7, hit_tree, {"harness": ("fail", 1.0)}), rules, [("glossary-word", "docs/a.md")])
        self.check(self.verify(7, fixed_tree, {"harness": ("pass", 1.0)}), rules, [])
        self.check(self.verify(7, hit_tree, {"harness": ("fail", 1.0)}), rules, [("glossary-word", "docs/a.md")])
        # prose-budget at docs/b.md: issue 8's later run with no hit ended unfinished, and issue 9's later pass was on
        # a tree git does not have. Neither shows a fix.
        self.check(self.verify(8, hit_tree, {"harness": ("fail", 1.0)}), rules, [("prose-budget", "docs/b.md")])
        self.check(self.verify(8, other_tree, {"harness": ("pass", 1.0)}), rules, [], result="unfinished")
        self.check(self.verify(9, hit_tree, {"harness": ("fail", 1.0)}), rules, [("prose-budget", "docs/b.md")])
        self.check(self.verify(9, "f" * 40, {"harness": ("pass", 1.0)}), rules, [])
        self.check(self.verify(10, hit_tree, {"harness": ("fail", 1.0)}), rules, [("prose-budget", "docs/b.md")])
        said = self.report()
        fixes = said[said.index("earlier fixes") :]
        self.assertIn("rule glossary-word at docs/a.md: hit on 3 issues, latest on #7", fixes)
        self.assertIn(
            f"earlier fix on #5: check c002 on tree {hit_tree[:12]} hit; check c004 on tree {fixed_tree[:12]} ran the"
            " rule with no hit there; the file changed between them",
            fixes,
        )
        self.assertIn("rule prose-budget at docs/b.md: hit on 3 issues, latest on #10", fixes)
        # Issue 8's run is never taken for a fix; issue 9's says no cause, since git cannot compare the trees.
        self.assertIn("no cause shown: a later run on #9 had no hit there", fixes)
        self.assertNotIn("earlier fix on #8", fixes)
        self.assertNotIn("earlier fix on #9", fixes)
        self.assertNotIn("earlier fix on #6", fixes)
        self.assertNotIn("earlier fix on #7", fixes)

    def test_a_later_run_is_found_by_its_time_and_the_latest_hit_with_no_cause_is_the_one_said(self) -> None:
        hit_tree = self.tree(a_md="one\n")
        fixed_tree = self.tree(a_md="two\n")
        rule, hit = ["glossary-word"], [("glossary-word", "docs/a.md")]
        # Issue 5's hit was spooled and swept in after the clean check that followed it: later in time, earlier in
        # the log.
        self.check(self.verify(5, fixed_tree, {"harness": ("pass", 1.0)}), rule, [])
        self.check(self.verify(5, hit_tree, {"harness": ("fail", 1.0)}), rule, hit)
        for line in self.lines[-3:]:
            line["at"] = at(0)
        self.check(self.verify(9, hit_tree, {"harness": ("fail", 1.0)}), rule, hit)
        fixes = self.report().split("earlier fixes", 1)[1]
        self.assertIn(f"earlier fix on #5: check c004 on tree {hit_tree[:12]} hit; check c002 on tree", fixes)

    def test_of_two_earlier_hits_with_no_cause_the_latest_is_said(self) -> None:
        hit_tree, other_tree = self.tree(a_md="one\n", b_md="one\n"), self.tree(a_md="one\n", b_md="two\n")
        rule, hit = ["glossary-word"], [("glossary-word", "docs/a.md")]
        for issue in (5, 6):
            self.check(self.verify(issue, hit_tree, {"harness": ("fail", 1.0)}), rule, hit)
            self.check(self.verify(issue, other_tree, {"harness": ("pass", 1.0)}), rule, [])
        self.check(self.verify(7, hit_tree, {"harness": ("fail", 1.0)}), rule, hit)
        fixes = self.report().split("earlier fixes", 1)[1]
        self.assertIn("no cause shown: a later run on #6 had no hit there", fixes)
        self.assertNotIn("#5", fixes)

    def test_a_check_with_no_id_or_no_count_of_hits_says_neither_a_hit_nor_none(self) -> None:
        tree = self.tree(a_md="one\n")
        rule = ["glossary-word"]
        self.check(self.verify(5, tree, {"harness": ("pass", 1.0)}), rule, [("glossary-word", "docs/a.md")])
        # Its hit's record is lost; so is the other's, which has no id to be named by.
        self.check(self.verify(5, tree, {"harness": ("pass", 1.0)}), ["glossary-word"], [], result="fail")
        del self.lines[-1]["hits"]
        self.check(self.verify(5, tree, {"harness": ("pass", 1.0)}), ["glossary-word"], [], result="fail", run="")
        said = self.report()
        self.assertNotIn("rule glossary-word on tree", said)
        self.assertIn("2 check run(s) whose hits are not each in the log once, and 0 hit(s)", said)

    def test_a_hit_whose_time_does_not_read_is_ordered_by_its_place_and_an_unfinished_check_is_no_partial(self) -> None:
        hit_tree, other_tree = self.tree(a_md="one\n", b_md="one\n"), self.tree(a_md="one\n", b_md="two\n")
        rule, hit = ["glossary-word"], [("glossary-word", "docs/a.md")]
        for issue in (5, 6):
            self.check(self.verify(issue, hit_tree, {"harness": ("fail", 1.0)}), rule, hit)
            if issue == 6:
                for line in self.lines[-3:]:
                    line["at"] = "whenever"
            self.check(self.verify(issue, other_tree, {"harness": ("pass", 1.0)}), rule, [])
        self.check(self.verify(7, hit_tree, {"harness": ("fail", 1.0)}), rule, hit)
        # A check stopped from the keyboard records no hits: it is neither evidence nor a check with hits lost.
        self.check(self.verify(7, hit_tree, {"harness": ("pass", 1.0)}), rule, [], result="unfinished")
        del self.lines[-1]["hits"]
        said = self.report()
        fixes = said.split("earlier fixes", 1)[1]
        self.assertIn("no cause shown: a later run on #6 had no hit there", fixes)
        self.assertNotIn("check run(s) whose hits are not each in the log once", said)

    def test_a_path_is_a_files_name_and_no_pattern(self) -> None:
        first = self.tree({"[ab].md": "kept\n", "a.md": "one\n"})
        then = self.tree({"[ab].md": "kept\n", "a.md": "two\n"})
        rule, hit = ["glossary-word"], [("glossary-word", "docs/[ab].md")]
        self.check(self.verify(5, first, {"harness": ("fail", 1.0)}), rule, hit)
        self.check(self.verify(5, then, {"harness": ("pass", 1.0)}), rule, [])
        self.check(self.verify(6, first, {"harness": ("fail", 1.0)}), rule, hit)
        fixes = self.report().split("earlier fixes", 1)[1]
        self.assertIn("no cause shown: a later run on #5", fixes)
        self.assertNotIn("earlier fix on", fixes)

    def test_a_later_pass_alone_is_no_fix(self) -> None:
        hit_tree = self.tree(a_md="one\n", b_md="one\n")
        other_tree = self.tree(a_md="one\n", b_md="two\n")
        rule, hit = ["glossary-word"], [("glossary-word", "docs/a.md")]
        self.check(self.verify(5, hit_tree, {"harness": ("fail", 1.0)}), rule, hit)
        self.check(self.verify(5, other_tree, {"harness": ("pass", 1.0)}), rule, [])
        self.check(self.verify(6, hit_tree, {"harness": ("fail", 1.0)}), rule, hit)
        fixes = self.report().split("earlier fixes", 1)[1]
        self.assertIn("no cause shown: a later run on #5 had no hit there, and the file did not change", fixes)
        self.assertNotIn("earlier fix on", fixes)


class Sandbox(unittest.TestCase):
    """A reviewer's try (#102): run in a clone of its own of a tree, under Codex's sandbox with a profile that
    writes the clone alone and has no network, for a time at most; the clone is gone after. Codex is a stand-in that
    records its arguments and runs the command after `--`."""

    def setUp(self) -> None:
        # Copy's scratch checkout and home, without Copy's own tests.
        Copy.setUp(self)
        self.started: list[list[str]] = []
        real = launch.start

        def start(args: list[str], **given: object) -> subprocess.Popen:
            # Any other program, started the shared way too, runs as it is.
            if list(args[1:2]) != ["sandbox"]:
                return real(args, **given)
            self.started.append(list(args))
            return real(args[args.index("--") + 1 :], **given)

        self.enterContext(mock.patch.object(launch, "start", side_effect=start))
        import verify

        self.tree = verify.working_tree()

    def run_try(self, script: str, timeout: int = 60) -> dispatch.Sandboxed:
        return dispatch.sandboxed(self.tree, {"local/try.py": script}, [sys.executable, "local/try.py"], timeout)

    def test_a_try_runs_in_a_clone_of_the_tree_under_the_profile_and_its_exit_comes_back(self) -> None:
        script = (
            "import os, pathlib, sys\n"
            "print(pathlib.Path('b.txt').read_text().strip())\n"
            "print('temp', os.environ['TEMP'].startswith(os.getcwd()), os.environ['PYTHONPATH'])\n"
            "pathlib.Path('made.txt').write_text('x')\n"
            "sys.exit(3)\n"
        )
        done = self.run_try(script)
        self.assertEqual((done.code, done.refused), (3, ""), done.output)
        # The clone holds the working tree, the file not yet committed among it, and the try's own temporary folder.
        self.assertIn("not committed, and part of the working tree", done.output)
        self.assertIn("temp True", done.output)
        self.assertTrue(done.output.strip().endswith("tools"))
        # The checkout holds what it held, and the clone is gone.
        after = sorted(
            path.relative_to(self.root).as_posix() for path in self.root.rglob("*") if ".git" not in path.parts
        )
        self.assertEqual(after, self.before)
        self.assertEqual(list((self.temporary / dispatch.COPIES).iterdir()), [])
        # Codex's sandbox, with the profile that reads as a worker reads, writes the clone alone and has no network.
        (args,) = self.started
        self.assertEqual(args[1], "sandbox")
        self.assertEqual(args[args.index("-P") + 1], dispatch.TRY_PROFILE)
        rules = next(arg for arg in args if arg.startswith(f"permissions.{dispatch.TRY_PROFILE}.filesystem="))
        self.assertIn('":root" = "read"', rules)
        self.assertEqual(rules.count('"write"'), 1)
        self.assertRegex(rules, re.escape((self.temporary / dispatch.COPIES).as_posix()) + r'/try-\w+" = "write"')
        for refused in dispatch._unread():
            self.assertIn(f'{json.dumps(refused.as_posix())} = "none"', rules)
        self.assertIn(f"permissions.{dispatch.TRY_PROFILE}.network.enabled=false", args)

    def test_a_passing_case_and_one_that_breaks_give_their_own_exits(self) -> None:
        self.assertEqual(self.run_try("print('fine')\n").code, 0)
        broke = self.run_try("import no_such_module\n")
        self.assertEqual(broke.code, 1)
        self.assertIn("ModuleNotFoundError", broke.output)

    def test_a_try_past_its_time_is_killed_and_gives_no_exit(self) -> None:
        done = self.run_try("import time\nprint('started', flush=True)\nwhile True:\n    time.sleep(0.1)\n", timeout=3)
        self.assertIsNone(done.code)
        self.assertEqual(done.refused, "")
        self.assertIn("started", done.output)
        self.assertGreaterEqual(done.seconds, 3)
        self.assertEqual(list((self.temporary / dispatch.COPIES).iterdir()), [])

    def test_a_long_output_is_kept_from_its_end(self) -> None:
        done = self.run_try(f"print('x' * {dispatch.TRY_TAIL * 2})\nprint('the end')\n")
        self.assertLessEqual(len(done.output), dispatch.TRY_TAIL)
        self.assertTrue(done.output.strip().endswith("the end"))

    def test_a_clone_that_cannot_be_deleted_is_said_to_be_left(self) -> None:
        with mock.patch.object(dispatch, "_gone", return_value=False):
            done = self.run_try("print('ran')\n")
        self.assertEqual((done.code, done.left), (0, True))
        self.assertFalse(self.run_try("print('ran')\n").left)

    def test_with_no_codex_or_no_clone_nothing_runs_and_it_says_why(self) -> None:
        with mock.patch.object(dispatch.shutil, "which", return_value=None):
            done = self.run_try("print('never')\n")
        self.assertEqual((done.code, done.output), (None, ""))
        self.assertIn("codex is not installed", done.refused)
        with mock.patch.object(dispatch, "clone_tree", side_effect=subprocess.CalledProcessError(128, "git")):
            done = self.run_try("print('never')\n")
        self.assertIn("its clone could not be made", done.refused)
        self.assertEqual(self.started, [])
        self.assertEqual(list((self.temporary / dispatch.COPIES).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
