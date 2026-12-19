"""The tests of tools/dispatch.py's held runs, the line that tells a worker its limit, the Codex worker's profile,
agy's saved conversation, and the usage report for one issue (`--issue NN`), read from logs written by hand.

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
        verbs = ("list", "find", "name", "about")
        self.assertEqual(arguments[start : start + 4], [f"Bash(python {look} {verb} *)" for verb in verbs])
        self.assertFalse([word for word in arguments if word.startswith("Read(") or word == "Read"])
        self.assertNotIn("--dangerously-skip-permissions", arguments)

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
            # This checkout's lookup is not the run's: the rule names the copy's alone.
            self.assertIsNone(re.fullmatch(pattern, f"python {dispatch.LOOK} find word"))
        else:
            self.assertNotIn("allow", rules)

    def test_codex_keeps_its_read_profile(self) -> None:
        arguments = self.command("chatgpt")
        self.assertEqual(arguments[1 : 1 + len(dispatch._profile())], dispatch._profile())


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

    def report(self) -> str:
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(dispatch.issue_usage(["7"]), 0)
        return said.getvalue()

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
