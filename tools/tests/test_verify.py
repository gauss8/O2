"""The tests of tools/verify.py: the tooltest step finds the tools' tests by name, not by a list, and a run that
finds none fails verify; the six Rust steps are skipped when no Rust-owned path changed; --if-changed checks
a tree the record holds no further than its commits; a focused pass's touched step runs the test files that reach
what the change touches; and a run ends with its counts or what failed, then the state line and the full output
file's path.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

The tooltest step's own command runs for real, through verify's own _commands(), on a scratch folder of tests in
place of tools/tests: one holding a test file, and one holding none. The skips are tried on a scratch repository
in a temporary folder, with an origin/main, where each step's commands are stood in for and named as they run.
Output is captured, so the suite's stays clean.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import gatelog  # noqa: E402
import launch  # noqa: E402
import review  # noqa: E402
import tooltest  # noqa: E402
import verify  # noqa: E402

# Each step whose run the stand-ins name; the record step is seen by the record it writes.
EVERY = ["pins", *(name for name, _ in verify.STEPS)]
NO_RUST = [name for name in EVERY if name not in verify.RUST]
# What runs on a tree that differs from one whose tests passed only under docs/.
NO_TESTS = [name for name in NO_RUST if name != verify.TOOLTEST]
PYTHON_TESTS = "python -m unittest"
# Every name gatelog.who() reads an agent by: each CLI's mark and session, and what tools/dispatch.py sets.
AGENT_MARKS = {*(name for _, *names in gatelog.MARKS for name in names), "O2_AGENT", "O2_DISPATCHED"}
# The mark each CLI sets in a command it runs, and the name tools/dispatch.py gives a worker it starts; the tool
# gatelog.who() names for each.
AGENTS = {
    "Claude Code": {"CLAUDECODE": "1"},
    "Codex": {"CODEX_THREAD_ID": "thread"},
    "Antigravity": {"ANTIGRAVITY_CONVERSATION_ID": "conversation"},
    "a worker dispatch.py starts": {"O2_AGENT": "gemini", "O2_DISPATCHED": "1"},
}
NAMED = {"Claude Code": "claude", "Codex": "chatgpt", "Antigravity": "gemini", "a worker dispatch.py starts": "gemini"}
BASE = {".gitignore": "/local/\n", "README.md": "# Sample\n", "tools/sample.py": "A = 1\n", "Cargo.toml": "[x]\n"}

A_TEST = """import unittest


class Found(unittest.TestCase):
    def test_found(self) -> None:
        pass
"""

# A test that fails when a variable the pre-push hook's git exports reaches it.
CLEAR_OF_GIT = """import os
import unittest


class Clear(unittest.TestCase):
    def test_no_git_variable_of_the_hook_is_here(self) -> None:
        self.assertEqual([key for key in ("GIT_DIR", "GIT_WORK_TREE") if key in os.environ], [])
"""


def tooltest_on(folder: Path) -> list[str]:
    """verify's tooltest command, with `folder` in place of tools/tests."""
    (commands,) = [commands for name, commands in verify.STEPS if name == verify.TOOLTEST]
    (command,) = commands
    start = command.index("-s") + 1
    return [*command[:start], str(folder), *command[start + 1 :]]


def run_step(command: list[str], env: dict[str, str] | None = None) -> tuple[int, str]:
    """What verify's _commands() returns for the tooltest step, and what it printed, the command's output with it.
    It is given `env`, or verify's own environment."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = verify._commands(verify.TOOLTEST, [command], verify.pins.environment() if env is None else env)
    return code, out.getvalue()


class Tooltest(unittest.TestCase):
    def test_a_test_file_is_found_by_its_name_and_counted(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "test_found.py").write_text(A_TEST, encoding="utf-8")
            code, said = run_step(tooltest_on(Path(folder)))
        self.assertEqual(code, 0, said)
        self.assertIn("Ran 1 test", said)
        self.assertNotIn("FAILED", said)

    def test_a_run_that_finds_no_test_fails_and_says_so(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "found_by_no_name.py").write_text(A_TEST, encoding="utf-8")
            code, said = run_step(tooltest_on(Path(folder)))
        self.assertEqual(code, verify.NO_TESTS_RAN)
        self.assertIn("NO TESTS RAN", said)
        self.assertIn(f"FAILED: {verify.TOOLTEST} (exit {verify.NO_TESTS_RAN})", said)
        self.assertIn("it found no test", said)

    def test_a_git_dir_in_verify_s_environment_does_not_reach_the_tests(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "test_clear.py").write_text(CLEAR_OF_GIT, encoding="utf-8")
            hook = {"GIT_DIR": str(Path(folder, ".git")), "GIT_WORK_TREE": folder}
            with mock.patch.dict(os.environ, hook):
                env = verify.pins.environment()
            with contextlib.redirect_stdout(io.StringIO()):
                # The same tests run straight in that environment fail: the variables were there to drop.
                self.assertNotEqual(verify._run(tooltest_on(Path(folder)), env), 0)
            code, said = run_step(tooltest_on(Path(folder)), env)
        self.assertEqual(code, 0, said)
        self.assertIn("Ran 1 test", said)

    def test_a_python_whose_unittest_passes_an_empty_run_is_refused_before_it_runs(self) -> None:
        out = io.StringIO()
        with (
            mock.patch.object(verify, "FINDS_NONE", (sys.version_info.major + 1, 0)),
            mock.patch.object(verify, "_run") as run,
            contextlib.redirect_stdout(out),
        ):
            code = verify._commands(verify.TOOLTEST, [["python", "-m", "unittest"]], {"PATH": ""})
        self.assertEqual(code, 1)
        run.assert_not_called()
        self.assertIn("passes a run that found no test", out.getvalue())

    def test_another_step_s_exit_5_is_not_read_as_no_test(self) -> None:
        out = io.StringIO()
        with mock.patch.object(verify, "_run", return_value=verify.NO_TESTS_RAN), contextlib.redirect_stdout(out):
            code = verify._commands("fmt", [["cargo", "fmt"]], {"PATH": ""})
        self.assertEqual(code, verify.NO_TESTS_RAN)
        self.assertNotIn("found no test", out.getvalue())


class Owned(unittest.TestCase):
    def test_each_path_the_docstring_lists_is_rust_owned_and_no_other(self) -> None:
        owned = [
            "crates/engine/src/lib.rs",
            "build.rs",
            "Cargo.toml",
            "crates/engine/Cargo.toml",
            "Cargo.lock",
            "rust-toolchain.toml",
            "clippy.toml",
            ".clippy.toml",
            "deny.toml",
            "rustfmt.toml",
            ".rustfmt.toml",
            ".cargo/config.toml",
            ".config/nextest.toml",
            "crates/engine/shaders/a.slang",
            "tools/verify.py",
            "tools/pins.py",
            "tools/pins.toml",
        ]
        others = ["tools/review.py", "docs/design/harness.md", "README.md", "ruff.toml", "tools/check/core.py"]
        self.assertEqual([path for path in owned if not verify.rust_owned(path)], [])
        self.assertEqual([path for path in others if verify.rust_owned(path)], [])


def held_to(folder: Path) -> str:
    """A global git configuration for a scratch repository, written in `folder`: git reads a per-user ignore file and
    attributes file with none, so empty ones stand in; and a commit starts no maintenance in a process of its own.
    The repository's own configuration names nothing outside it, so a copy of it, as seeded() makes, is whole."""
    lines = ["[core]"]
    for name in ("excludesFile", "attributesFile"):
        (folder / name).touch()
        # Quoted, so that a `#` or `;` in the folder's path starts no comment, and a `\` or `"` in it escaped.
        path = (folder / name).as_posix().replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'\t{name} = "{path}"')
    (folder / "gitconfig").write_text("\n".join([*lines, "[maintenance]", "\tauto = false", ""]), encoding="utf-8")
    return str(folder / "gitconfig")


class Scratch(unittest.TestCase):
    """A scratch repository with an origin/main and a branch for an issue, which verify's steps run on as stand-ins
    that name each step as it runs. build() makes it, by seeded()."""

    def setUp(self) -> None:
        # The pre-push hook's O2_SOURCE too, which changes the next step the state line names, and each agent's mark,
        # so a run here is the dev's own terminal's, as a full run must be outside the hook (#309).
        cleared = {gatelog.SOURCE, *AGENT_MARKS}
        held = {key: os.environ.pop(key) for key in list(os.environ) if key.startswith("GIT_") or key in cleared}
        self.addCleanup(os.environ.update, held)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        held_out = (("GIT_CONFIG_GLOBAL", held_to(folder)), ("GIT_CONFIG_NOSYSTEM", "1"), ("GIT_ATTR_NOSYSTEM", "1"))
        for key, value in held_out:
            os.environ[key] = value
            self.addCleanup(os.environ.pop, key, None)
        self.root = folder / "repo"
        self.root.mkdir()
        self.enterContext(mock.patch.object(verify, "ROOT", self.root))
        self.enterContext(mock.patch.object(gatelog, "log_dir", return_value=folder))
        # And the worktrees whose spools a run's record sweeps: this repository's alone, never the checkout's, whose
        # spools another test's run, side by side with this one, may be sweeping too.
        self.enterContext(mock.patch.object(gatelog, "ROOT", self.root))
        self.ran: list[str] = []
        self.enterContext(mock.patch.object(verify, "_pins", side_effect=lambda: self.ran.append("pins") or 0))
        self.enterContext(mock.patch.object(verify, "_commands", side_effect=self.steps(0)))
        self.stand_in()
        tooltest.seeded(self.root, self.build)

    def stand_in(self) -> None:
        """What a subclass stands in for that its build needs, once self.root is named and before the build."""

    def build(self) -> None:
        """The repository: the base, on main and origin/main, and the issue's branch from it."""
        self.git("init", "-q", "-b", "main")
        self.put(BASE)
        self.commit("the base")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("switch", "-q", "-c", "162-sample")

    def steps(self, code: int) -> object:
        """A stand-in for verify's _commands(): it names the step it runs, which exits `code`."""
        return lambda name, *_: self.ran.append(name) or code

    def failing(self, step: str, code: int) -> object:
        """A stand-in for verify's _commands(): it names the step it runs, which passes, but `step` exits `code`."""
        return lambda name, *_: self.ran.append(name) or code * (name == step)

    def git(self, *args: str) -> str:
        who = ["-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "core.autocrlf=false"]
        return launch.run(["git", *who, *args], cwd=self.root, capture_output=True, text=True, check=True).stdout

    def put(self, files: dict[str, str]) -> None:
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text, encoding="utf-8")

    def commit(self, subject: str) -> None:
        self.git("add", "--all")
        self.git("commit", "-q", "-m", subject)

    def verify(self, *args: str) -> tuple[int, list[str], str]:
        """verify's exit code, the steps it ran, and what it printed in full: its full output file. What reached
        the terminal is kept in self.console."""
        self.ran.clear()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = verify.main(list(args))
        self.console = out.getvalue()
        full = self.root / verify.OUT / "verify.txt"
        return code, list(self.ran), full.read_text(encoding="utf-8") if full.exists() else ""


class Skips(Scratch):
    """verify's run on a scratch repository: which steps run, by name, and what it printed."""

    def test_focused_pass_admits_review_but_push_still_runs_every_step(self) -> None:
        self.put({"crates/a/src/lib.rs": "// changed\n"})
        code, ran, said = self.verify(verify.FOCUSED)
        self.assertEqual((code, ran), (0, ["pins", "tools", "harness"]), said)
        self.assertIn("focused checks passed", self.console)
        tree = verify.working_tree()
        self.assertIn(tree, verify.review_trees())
        self.assertIsNone(verify.recorded())
        self.assertIsNone(verify.passed_output(tree))
        self.assertIn("Deferred to pre-push", verify.passed_output(tree, verify.FOCUS_OUTPUT))
        self.commit("the change")
        with mock.patch.dict(os.environ, {gatelog.SOURCE: "pre-push"}):
            with mock.patch.object(verify, "_commands", side_effect=lambda name, *_: int(name == verify.TOOLTEST)):
                self.assertEqual(self.verify(verify.AGAIN)[0], 1)
                self.assertIsNone(verify.recorded())
            code, ran, said = self.verify(verify.AGAIN)
        self.assertEqual((code, ran), (0, EVERY), said)
        self.assertEqual(verify.recorded()[:2], (tree, self.git("rev-parse", "HEAD").strip()))

    def test_focused_failure_or_edit_cannot_admit_a_new_tree_or_replace_a_full_pass(self) -> None:
        self.assertEqual(self.verify()[0], 0)
        full = verify.recorded()
        self.put({"tools/sample.py": "A = 2\n"})
        self.assertEqual(self.verify(verify.FOCUSED)[0], 0)
        self.put({"tools/sample.py": "A = 3\n"})
        with mock.patch.object(verify, "_commands", side_effect=self.steps(1)):
            self.assertEqual(self.verify(verify.FOCUSED)[0], 1)
        self.assertNotIn(verify.working_tree(), verify.review_trees())
        self.assertIn("python tools/verify.py --focused", self.console)
        self.assertEqual(verify.recorded(), full)

    def test_a_change_with_no_rust_owned_path_runs_no_rust_step(self) -> None:
        self.put({"tools/sample.py": "A = 2\n", "docs/a.md": "# A\n"})
        code, ran, said = self.verify()
        self.assertEqual((code, ran), (0, NO_RUST), said)
        self.assertIn("== fmt, clippy, docs, test, deps, shear skipped: no Rust-owned path differs from where", said)

    def test_a_file_rewritten_in_the_second_the_index_was_written_is_hashed_as_it_stands(self) -> None:
        # What made the test above fail now and then (#171). git trusts an index entry whose size and modification
        # time match the file unless the file is no older than the index itself, and here it compares whole seconds.
        # `A = 1` became `A = 2`, at the same size and in the same second as the index was written. A scratch index
        # copied with a new time then trusted the stale entry and kept the old blob; one copied in that same second
        # did not, so verify's two hashes of one tree differed. Here the file and the index share a past second.
        # git also compares ctime, which off Windows a rewrite moves: it is set aside, so the case holds there too.
        self.git("config", "core.trustctime", "false")
        sample = self.root / "tools" / "sample.py"
        past = int(time.time()) - 100
        os.utime(sample, (past, past))
        self.git("add", "tools/sample.py")
        self.put({"tools/sample.py": "A = 2\n"})
        os.utime(sample, (past, past))
        os.utime(verify.git_path("index"), (past, past))
        hashed = self.git("rev-parse", f"{verify.working_tree()}:tools/sample.py").strip()
        self.assertEqual(hashed, self.git("hash-object", "tools/sample.py").strip())

    def test_a_change_to_any_rust_owned_path_runs_every_step(self) -> None:
        for path in ("crates/a/src/lib.rs", "Cargo.lock", ".cargo/config.toml", "tools/pins.toml"):
            with self.subTest(path=path):
                self.put({path: f"// {path}\n"})
                code, ran, said = self.verify()
                self.assertEqual((code, ran), (0, EVERY), said)
                self.assertNotIn("skipped", said)
                (self.root / path).unlink()

    def test_a_rust_owned_file_moved_away_counts_by_the_path_it_left(self) -> None:
        (self.root / "Cargo.toml").rename(self.root / "tools" / "Moved.txt")
        self.git("add", "--all")
        self.assertEqual(self.verify()[1], EVERY)

    def test_a_later_docs_edit_after_a_rust_change_passed_skips_the_rust_steps(self) -> None:
        self.put({"crates/a/src/lib.rs": "// one\n"})
        self.assertEqual(self.verify()[1], EVERY)
        self.put({"docs/a.md": "# A\n"})
        code, ran, said = self.verify()
        self.assertEqual((code, ran), (0, NO_TESTS), said)
        self.assertIn("no Rust-owned path differs from the tree verify last passed here", said)
        # A Rust edit after that differs from both trees, and runs them again.
        self.put({"crates/a/src/lib.rs": "// two\n"})
        self.assertEqual(self.verify()[1], EVERY)

    def test_a_failed_run_is_no_tree_to_measure_from(self) -> None:
        self.put({"crates/a/src/lib.rs": "// one\n"})
        with mock.patch.object(verify, "_commands", side_effect=self.steps(1)):
            self.assertEqual(self.verify()[0], 1)
        self.put({"docs/a.md": "# A\n"})
        self.assertEqual(self.verify()[1], EVERY)

    def test_a_local_branch_named_origin_main_is_not_taken_for_origin_s(self) -> None:
        self.put({"crates/a/src/lib.rs": "// one\n"})
        self.commit("a Rust change")
        self.git("branch", "origin/main", "HEAD")
        self.assertEqual(self.verify()[1], EVERY)
        # Nor is one named by the remote-tracking ref's full name, once that ref is gone.
        verify.record_path().unlink()
        verify.shared_path(verify.TOOLTEST_RECORD).unlink()
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.git("branch", "refs/remotes/origin/main", "HEAD")
        self.assertEqual(self.verify()[1], EVERY)

    def test_a_path_in_any_script_is_read_whatever_the_locale(self) -> None:
        try:
            "\u4e01\u00e9".encode(sys.getfilesystemencoding())
        except UnicodeEncodeError:
            self.skipTest(f"this file system's encoding, {sys.getfilesystemencoding()}, names no such file")
        self.put({"docs/\u4e01.md": "# A\n", "tools/\u00e9.py": "B = 1\n"})
        code, ran, said = self.verify()
        self.assertEqual((code, ran), (0, NO_RUST), said)

    def test_a_record_that_cannot_be_read_is_no_tree_to_measure_from(self) -> None:
        for case, text in {"not UTF-8": b"\xff\xfe not a record\n", "no object id": b"a\0b head time\n"}.items():
            with self.subTest(case=case):
                # A tree of its own, which no run has passed the tools' tests on.
                self.put({"crates/a/src/lib.rs": f"// {case}\n"})
                verify.record_path().write_bytes(text)
                code, ran, said = self.verify(verify.AGAIN)
                self.assertEqual((code, ran), (0, EVERY), said)
                self.assertEqual(verify.recorded()[0], verify.working_tree())

    def test_with_no_origin_main_and_no_record_every_step_runs(self) -> None:
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.put({"tools/sample.py": "A = 2\n"})
        self.assertEqual(self.verify()[1], EVERY)

    def test_if_changed_checks_a_recorded_tree_by_its_commits_alone_and_notes_the_new_commit(self) -> None:
        self.put({"crates/a/src/lib.rs": "// one\n"})
        self.assertEqual(self.verify(verify.AGAIN)[1], EVERY)
        self.commit("the change")
        code, ran, said = self.verify(verify.AGAIN)
        self.assertEqual((code, ran), (0, [verify.HARNESS]), said)
        self.assertIn("passed here at", said)
        # The record names the commit now checked out, which the push agent merges only when it does.
        tree, head, _ = verify.recorded()
        committed = (self.git("rev-parse", "HEAD^{tree}").strip(), self.git("rev-parse", "HEAD").strip())
        self.assertEqual((tree, head), committed)
        # A failing harness step fails it all the same.
        with mock.patch.object(verify, "_commands", side_effect=self.steps(1)):
            self.assertEqual(self.verify(verify.AGAIN)[:2], (1, [verify.HARNESS]))

    def test_if_changed_checks_any_other_tree_as_ever(self) -> None:
        self.put({"crates/a/src/lib.rs": "// one\n"})
        self.assertEqual(self.verify()[1], EVERY)
        self.put({"crates/a/src/lib.rs": "// two\n"})
        code, ran, said = self.verify(verify.AGAIN)
        self.assertEqual((code, ran), (0, EVERY), said)
        self.assertNotIn("passed here at", said)

    def test_without_the_flag_a_recorded_tree_is_checked_again(self) -> None:
        self.put({"crates/a/src/lib.rs": "// one\n"})
        self.assertEqual(self.verify()[1], EVERY)
        self.assertEqual(self.verify()[1], NO_TESTS)

    def test_a_pass_prints_its_counts_the_state_line_and_the_path_alone(self) -> None:
        def step(name: str, *_: object) -> int:
            self.ran.append(name)
            # A test may print a count of its own: unittest's is the last.
            print(f"{name} said this\n" + ("Ran 1 test\nRan 7 tests in 0.5s\n\nOK" if name == verify.TOOLTEST else ""))
            return 0

        self.put({"tools/sample.py": "A = 2\n", "tools/new.py": "B = 1\n"})
        self.git("add", "tools/new.py")
        with mock.patch.object(verify, "_commands", side_effect=step):
            code, ran, full = self.verify()
        self.assertEqual((code, ran), (0, NO_RUST), self.console)
        tree = verify.recorded()[0]
        counts, state, path = self.console.splitlines()
        self.assertRegex(counts, r"^verify passed: 5 steps \(pins, tools, tooltest, harness, record\), 6 skipped "
                         r"\(fmt, clippy, docs, test, deps, shear\), 7 tests, \d+ s$")
        self.assertEqual(
            state,
            f"state: branch 162-sample; tree {tree[:12]}; staged: tools/new.py; not staged: tools/sample.py; next: "
            "python tools/review.py, which says if no review is owed or its stamp stands",
        )
        self.assertEqual(path, "full output: local/out/verify.txt")
        # The full output file holds what the terminal did not: each step's heading and what it printed.
        for name in NO_RUST:
            self.assertIn(f"== {name}\n", full)
        self.assertIn("tools said this", full)
        self.assertIn("no Rust-owned path differs", full)
        # Run by the pre-push hook, the next step is the push.
        with mock.patch.dict(os.environ, {gatelog.SOURCE: "pre-push"}):
            self.verify(verify.AGAIN)
        self.assertTrue(self.console.splitlines()[1].endswith("; next: the push goes on"), self.console)

    def test_a_failure_prints_the_failing_step_in_full_and_no_other(self) -> None:
        def step(name: str, *_: object) -> int:
            self.ran.append(name)
            print(f"{name} said this")
            if name == verify.TOOLTEST:
                print(f"line two of {name}\nFAILED: {name} (exit 3): {PYTHON_TESTS}")
                return 3
            return 0

        self.put({"tools/sample.py": "A = 2\n"})
        with mock.patch.object(verify, "_commands", side_effect=step):
            code, ran, full = self.verify()
        self.assertEqual((code, ran), (3, ["pins", "tools", verify.TOOLTEST]), self.console)
        *failed, state, path = self.console.splitlines()
        self.assertEqual(
            failed,
            ["== tooltest", "tooltest said this", "line two of tooltest", f"FAILED: tooltest (exit 3): {PYTHON_TESTS}"],
        )
        self.assertEqual(state.split("; next: ")[1], "fix the tooltest step, then python tools/verify.py")
        self.assertIn("; not staged: tools/sample.py;", state)
        self.assertEqual(path, "full output: local/out/verify.txt")
        self.assertIn("tools said this", full)

    def test_a_full_output_file_another_run_holds_open_leaves_this_run_one_of_its_own(self) -> None:
        self.put({"tools/sample.py": "A = 2\n"})
        with mock.patch.object(Path, "unlink", side_effect=PermissionError("held open by another run")):
            code, _, _ = self.verify()
        self.assertEqual(code, 0, self.console)
        own = f"local/out/verify-{os.getpid()}.txt"
        self.assertEqual(self.console.splitlines()[-1], f"full output: {own}")
        self.assertIn("== harness", (self.root / own).read_text(encoding="utf-8"))

    def test_the_state_line_names_each_path_staged_and_not_and_counts_past_its_limit(self) -> None:
        self.git("mv", "README.md", "READ.md")
        self.put({"tools/sample.py": "A = 2\n"})
        self.git("add", "tools/sample.py")
        self.put({"tools/sample.py": "A = 3\n", "docs/new.md": "# New\n"})
        state = verify.state_line(self.root, "a" * 40, "the next one")
        self.assertEqual(
            state,
            f"state: branch 162-sample; tree {'a' * 12}; staged: READ.md, README.md, tools/sample.py; "
            "not staged: tools/sample.py, docs/new.md; next: the next one",
        )
        self.put({f"docs/{index:02}.md": "# A\n" for index in range(verify.LISTED + 2)})
        state = verify.state_line(self.root, "", "the next one")
        self.assertIn("; tree not read; ", state)
        self.assertIn("docs/08.md and 4 more; next:", state)
        self.git("switch", "-q", "--detach")
        self.assertTrue(verify.state_line(self.root, "", "x").startswith("state: branch (detached); "))
        # A path with a control character is quoted, and reads otherwise than a path that spells its escape.
        listed = "A  a\nb\0A  a\\nb\0"
        with mock.patch.object(verify, "_out", side_effect=["main\n", listed]):
            state = verify.state_line(self.root, "", "x")
        self.assertIn('staged: "a\\nb", a\\nb; not staged: none', state)
        # With no git to ask, the line still ends the run.
        with mock.patch.object(verify.subprocess, "run", side_effect=FileNotFoundError("no git")):
            state = verify.state_line(self.root, "", "x")
        self.assertTrue(state.startswith("state: branch not read (no git); tree not read; git status failed"), state)

    def test_an_unknown_argument_is_refused(self) -> None:
        code, ran, _ = self.verify("--all")
        self.assertEqual((code, ran), (2, []))
        self.assertIn("usage:", self.console)


class AtPush(Scratch):
    """An agent's full run is the pre-push hook's (#309): outside it the run is refused before anything runs or is
    written, while the focused checks, the evidence record, the dev's terminal and the hook's own run go on."""

    def kept(self) -> list[bytes | None]:
        """What each record and kept output of a run holds, None for one that is not there."""
        out = self.root / verify.OUT
        paths = [
            verify.record_path(),
            verify.git_path(verify.FOCUS_RECORD),
            verify.shared_path(verify.TOOLTEST_RECORD),
            out / verify.PASSED,
            out / verify.FOCUS_OUTPUT,
            out / "verify.txt",
        ]
        return [path.read_bytes() if path.exists() else None for path in paths]

    def test_an_agent_s_full_run_outside_the_hook_is_refused_before_anything_runs(self) -> None:
        # A full pass and a focused pass, so each record holds a tree, then a tree neither has checked.
        self.put({"tools/sample.py": "A = 2\n"})
        self.assertEqual(self.verify()[0], 0)
        self.assertEqual(self.verify(verify.FOCUSED)[0], 0)
        self.put({"tools/sample.py": "A = 3\n"})
        before = self.kept()
        for agent, marks in AGENTS.items():
            for args in ([], [verify.AGAIN]):
                with self.subTest(agent=agent, args=args), mock.patch.dict(os.environ, marks):
                    code, ran, _ = self.verify(*args)
                    self.assertEqual((code, ran), (verify.REFUSED, []), self.console)
                    self.assertTrue(self.console.startswith(f"verify: refused [{verify.AT_PUSH}]: {NAMED[agent]} "))
                    self.assertTrue(self.console.rstrip().endswith("Run python tools/verify.py --focused"))
                    self.assertEqual(self.kept(), before)
        # Each refusal is a hit of its rule in the gate log, by the agent that ran it.
        hits = [entry for entry in gatelog.entries() if entry.get("kind") == "hit"]
        self.assertEqual([(hit["rule"], hit["tool"]) for hit in hits], [
            (verify.AT_PUSH, NAMED[agent]) for agent in AGENTS for _ in range(2)
        ])

    def test_an_agent_still_runs_the_focused_checks_and_the_evidence_record(self) -> None:
        self.enterContext(mock.patch.object(review, "ROOT", self.root))
        (self.root / "local").mkdir()
        lines = self.root / "local" / "lines.md"
        lines.write_text("tools/sample.py: sets A\n", encoding="utf-8")
        for number, (agent, marks) in enumerate(AGENTS.items()):
            with self.subTest(agent=agent), mock.patch.dict(os.environ, marks):
                self.put({"tools/sample.py": f"A = {number + 2}\n"})
                code, ran, said = self.verify(verify.FOCUSED)
                self.assertEqual((code, ran), (0, ["pins", "tools", "harness"]), said)
                code, ran, _ = self.verify(verify.SHOW, str(lines))
                self.assertEqual((code, ran), (0, []), self.console)
                self.assertIn("focused checks passed on this tree", self.console)

    def test_the_dev_s_terminal_runs_the_full_check(self) -> None:
        self.assertEqual(verify.agent(), "")
        self.put({"tools/sample.py": "A = 2\n"})
        code, ran, said = self.verify()
        self.assertEqual((code, ran), (0, NO_RUST), said)
        self.assertEqual(verify.recorded()[0], verify.working_tree())

    def test_an_agent_s_push_runs_the_full_check_after_a_focused_pass_and_reuses_a_full_pass(self) -> None:
        for number, (agent, marks) in enumerate(AGENTS.items()):
            with self.subTest(agent=agent), mock.patch.dict(os.environ, marks):
                self.put({"crates/a/src/lib.rs": f"// {number}\n"})
                self.assertEqual(self.verify(verify.FOCUSED)[0], 0)
                tree = verify.working_tree()
                self.commit(f"change {number}")
                with mock.patch.dict(os.environ, {gatelog.SOURCE: verify.PRE_PUSH}):
                    # A failing step fails the push with its own code, and its next step leads back to the push.
                    with mock.patch.object(verify, "_commands", side_effect=self.failing(verify.TOOLTEST, 3)):
                        code, ran, _ = self.verify(verify.AGAIN)
                    self.assertEqual((code, ran), (3, ["pins", "tools", verify.TOOLTEST]), self.console)
                    self.assertNotEqual((verify.recorded() or ("",))[0], tree)
                    self.assertIn(
                        "; next: fix the tooltest step, then python tools/verify.py --focused, the review and the "
                        "commit, then push again: pre-push runs the full check\n",
                        self.console,
                    )
                    code, ran, said = self.verify(verify.AGAIN)
                    self.assertEqual((code, ran), (0, EVERY), said)
                    self.assertEqual(verify.recorded()[0], tree)
                    # The same tree pushed again reuses that full pass.
                    code, ran, said = self.verify(verify.AGAIN)
                    self.assertEqual((code, ran), (0, [verify.HARNESS]), said)
                    self.assertIn("passed here at", said)


REAL_COMMANDS = verify._commands
# Tools and their tests for the touched step: beta reaches alpha through an import inside a function, a script in a
# string imports alpha, and a data file is named in quotes.
TOOLS_AND_TESTS = {
    # A test file run for real leaves its bytecode, which the repository ignores as this one does.
    ".gitignore": "/local/\n__pycache__/\n",
    "tools/alpha.py": "A = 1\n",
    "tools/check/beta.py": "def b() -> int:\n    import alpha\n\n    return alpha.A\n",
    "tools/tests/calls.jsonl": "{}\n",
    "tools/tests/test_alpha.py": "import alpha\n",
    "tools/tests/test_beta.py": "import os, beta as b\n",
    "tools/tests/test_script.py": 'SCRIPT = """\nimport sys\nfrom alpha import A\n"""\n',
    "tools/tests/test_data.py": 'CALLS = "calls.jsonl"\n',
    "tools/tests/test_other.py": "import os\n",
    # A dotted import, a module imported by a `from` line over lines, a tool that quotes a data file a test reaches
    # through it, and an entry point a test loads by its quoted path, which imports beta.
    "tools/tests/test_dotted.py": "from tools.alpha import A\n",
    "tools/tests/test_from.py": "from check import (\n    os,\n    beta,\n)\n",
    "tools/check/__main__.py": "import beta\n",
    "tools/tests/test_entry.py": 'ENTRY = "tools/check/__main__.py"\n',
    "tools/gamma.py": 'FILE = "tools/hooks/pre-push"\n',
    "tools/hooks/pre-push": "#!/bin/sh\n",
    "tools/tests/test_gamma.py": "import gamma\n",
}
# A test file that the touched step selects for a change to alpha, by a script in a string, and that runs alone.
PASSING = '''import unittest

SCRIPT = """
import alpha
"""


class A(unittest.TestCase):
    def test_a(self) -> None:
        pass
'''


class Touched(Scratch):
    """The focused pass's touched step: which test files a change selects, and how they run (#299)."""

    def setUp(self) -> None:
        super().setUp()
        self.put(TOOLS_AND_TESTS)
        # The runner the touched step calls, and the module it imports, as the repository holds them.
        for path in ("tools/tooltest.py", "tools/check/launch.py"):
            self.put({path: (TOOLS.parent / path).read_text(encoding="utf-8")})
        self.commit("the tools")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def selected(self, files: dict[str, str]) -> list[str] | None:
        self.put(files)
        return verify.touched_tests(verify.working_tree())

    def test_a_change_selects_the_tests_that_reach_it_and_no_other(self) -> None:
        cases = {
            "a tool": (
                {"tools/alpha.py": "A = 2\n"},
                ["test_alpha.py", "test_beta.py", "test_dotted.py", "test_entry.py", "test_from.py", "test_script.py"],
            ),
            "a test file": ({"tools/tests/test_other.py": "import sys\n"}, ["test_other.py"]),
            "a file named in quotes": ({"tools/tests/calls.jsonl": "[]\n"}, ["test_data.py"]),
            "a file a tool quotes": ({"tools/hooks/pre-push": "#!/bin/sh\nexit 1\n"}, ["test_gamma.py"]),
            "an entry point's import": (
                {"tools/check/beta.py": "B = 1\n"},
                ["test_beta.py", "test_entry.py", "test_from.py"],
            ),
            "outside tools": ({"docs/a.md": "# A\n", "crates/a/src/lib.rs": "// a\n"}, []),
        }
        for case, (files, expected) in cases.items():
            with self.subTest(case=case):
                self.assertEqual(self.selected(files), expected)
                self.git("checkout", "-q", "--", ".")
                self.git("clean", "-qfd", "--", "docs", "crates")

    def test_with_no_remote_tracking_ref_every_file_runs_and_no_local_branch_stands_in(self) -> None:
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.git("branch", "refs/remotes/origin/main", "HEAD")
        self.assertIsNone(self.selected({"docs/a.md": "# A\n"}))
        self.assertEqual(verify._touched_commands(None), dict(verify.STEPS)[verify.TOOLTEST])

    def test_the_selected_files_run_side_by_side_and_a_failing_test_fails_the_run_by_its_id(self) -> None:
        def step(name: str, commands: list[list[str]], env: dict[str, str]) -> int:
            self.ran.append(name)
            return REAL_COMMANDS(name, commands, env) if name == verify.TOUCHED else 0

        failing = PASSING.replace("pass\n", "self.fail('alpha broke')\n")
        self.put({"tools/alpha.py": "A = 2\n", "tools/tests/test_alpha.py": failing})
        self.put({f"tools/tests/test_{name}.py": PASSING for name in ("beta", "dotted", "entry", "from")})
        with mock.patch.object(verify, "_commands", side_effect=step):
            code, ran, full = self.verify(verify.FOCUSED)
            self.assertEqual((code, ran), (1, ["pins", "tools", verify.TOUCHED]), self.console)
            # One tooltest run, a `-p` for each file chosen, test_script.py among them though it holds no test.
            chosen = ("alpha", "beta", "dotted", "entry", "from", "script")
            self.assertIn(" ".join(f"-p test_{name}.py" for name in chosen), self.console)
            self.assertIn("FAILED: touched (exit 1): ", self.console)
            self.assertIn("test_alpha.A.test_a", self.console)
            self.assertIn("alpha broke", self.console)
            # The rest ran beside the failing test.
            self.assertRegex(full, r"Ran 5 tests in [\d.]+s\n\nFAILED")
            self.assertNotIn(verify.working_tree(), verify.review_trees())
            self.put({"tools/tests/test_alpha.py": PASSING, "tools/tests/test_script.py": PASSING})
            code, ran, _ = self.verify(verify.FOCUSED)
        self.assertEqual((code, ran), (0, ["pins", "tools", verify.TOUCHED, verify.HARNESS]), self.console)
        self.assertRegex(self.console.splitlines()[0], r"^focused checks passed: 5 steps \(pins, tools, touched, "
                         r"harness, record\), .*, 6 tests, \d+ s$")
        # A touched pass is a part of the tests: no run, here or in another worktree, may skip tooltest for it.
        self.assertIsNone(verify.tooltest_passed(verify.working_tree()))

    def test_nothing_selected_skips_the_step_and_says_so(self) -> None:
        self.put({"docs/a.md": "# A\n"})
        code, ran, full = self.verify(verify.FOCUSED)
        self.assertEqual((code, ran), (0, ["pins", "tools", "harness"]), full)
        self.assertIn("== touched skipped: no tool the change touches has a test file", full)
        self.assertIn("touched)", self.console.splitlines()[0])

    def test_a_python_whose_unittest_passes_an_empty_run_runs_no_touched_file(self) -> None:
        with (
            mock.patch.object(verify, "FINDS_NONE", (sys.version_info.major + 1, 0)),
            mock.patch.object(verify, "_run") as run,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(REAL_COMMANDS(verify.TOUCHED, verify._touched_commands(["test_alpha.py"]), {}), 1)
        run.assert_not_called()


class TestsPassed(Scratch):
    """The tooltest step is skipped on a full run when nothing but docs/ differs from a tree whose whole step passed,
    in any worktree of the repository (#298)."""

    def test_a_docs_edit_after_the_tests_passed_skips_them_here_and_in_another_worktree(self) -> None:
        self.put({"tools/sample.py": "A = 2\n"})
        self.assertEqual(self.verify()[1], NO_RUST)
        passed = verify.working_tree()
        self.put({"docs/a.md": "# A\n"})
        code, ran, said = self.verify()
        self.assertEqual((code, ran), (0, NO_TESTS), said)
        skipped = "== tooltest skipped: nothing but docs/ differs from the tree tooltest passed on branch 162-sample"
        self.assertIn(skipped, said)
        self.assertIn(f", {passed[:12]}\n", said)
        # Another worktree of the repository, on a branch of its own, reads the same record.
        self.commit("the change")
        other = self.root.parent / "other"
        self.git("worktree", "add", "-q", "-b", "163-other", str(other), "HEAD")
        self.root = other
        self.enterContext(mock.patch.object(verify, "ROOT", other))
        self.put({"docs/b.md": "# B\n"})
        code, ran, said = self.verify()
        self.assertEqual((code, ran), (0, NO_TESTS), said)
        self.assertIn("nothing but docs/ differs from the tree tooltest passed on branch 162-sample at ", said)
        # A change there outside docs/ runs them, and its pass is noted for its own branch.
        self.put({"tools/sample.py": "A = 3\n"})
        self.assertEqual(self.verify()[1], NO_RUST)
        self.put({"docs/c.md": "# C\n"})
        self.assertIn("passed on branch 163-other at ", self.verify()[2])

    def test_a_branch_that_changes_only_docs_skips_them_from_where_it_left_origin_main(self) -> None:
        self.put({"docs/a.md": "# A\n", "docs/design/b.md": "# B\n"})
        code, ran, said = self.verify()
        self.assertEqual((code, ran), (0, NO_TESTS), said)
        self.assertIn("== tooltest skipped: nothing but docs/ differs from where the branch left origin/main, ", said)
        # A file named for docs/ elsewhere is no file under it, and the glossary is read by a tool as it runs.
        for path in ("tools/docs/a.md", "docs.md", "README.md", "docs/design/glossary.md"):
            with self.subTest(path=path):
                self.put({path: "# changed\n"})
                self.assertIn(verify.TOOLTEST, self.verify()[1])
                self.git("checkout", "-q", "--", ".")
                if not self.git("ls-files", path).strip():
                    (self.root / path).unlink()

    def test_no_pass_is_noted_for_a_failed_step_a_focused_run_or_a_tree_edited_while_it_ran(self) -> None:
        self.put({"tools/sample.py": "A = 2\n"})
        with mock.patch.object(verify, "_commands", side_effect=lambda name, *_: int(name == verify.TOOLTEST)):
            self.assertEqual(self.verify()[0], 1)
        self.assertEqual(self.verify(verify.FOCUSED)[0], 0)

        def edits(name: str, *_: object) -> int:
            self.ran.append(name)
            if name == verify.TOOLTEST:
                self.put({"tools/sample.py": "A = 3\n"})
            return 0

        with mock.patch.object(verify, "_commands", side_effect=edits):
            self.assertEqual(self.verify()[0], 1)
        self.assertIn("the tree changed while verify ran", self.console)
        self.assertEqual(verify._tooltest_record(), [])
        self.put({"tools/sample.py": "A = 2\n", "docs/a.md": "# A\n"})
        code, ran, said = self.verify()
        self.assertEqual((code, ran), (0, NO_RUST), said)
        self.assertNotIn("tooltest skipped", said)

    def test_the_record_is_read_from_its_end_and_a_line_cut_or_spoiled_costs_no_other(self) -> None:
        record = verify.shared_path(verify.TOOLTEST_RECORD)
        # A record a run cut short: no line, no newline, a byte that is not UTF-8.
        record.write_bytes(b"not a line of the record\n\xff\xfe " + b"a" * 40)
        trees = []
        for number in range(4):
            self.put({"tools/sample.py": f"A = {number + 2}\n"})
            self.assertEqual(self.verify()[1], NO_RUST)
            trees.append(verify.working_tree())
        self.assertEqual([row[0] for row in verify._tooltest_record()], trees)
        # Read from its last bytes alone, the newest passes are found and the line cut where the read began is not.
        size = len(record.read_bytes())
        with mock.patch.object(verify, "TOOLTEST_READ", size // 2):
            held = [row[0] for row in verify._tooltest_record()]
        self.assertEqual(held, trees[len(trees) - len(held) :])
        self.assertTrue(0 < len(held) < len(trees), held)
        self.put({"docs/a.md": "# A\n"})
        self.assertEqual(self.verify()[1], NO_TESTS)


class Evidence(Scratch):
    """The evidence record on the scratch repository: the lead's lines kept against each path's content, and
    every way a line stops being one the block, or the pushed commit, can use."""

    def setUp(self) -> None:
        super().setUp()
        # The block's review line is review.py's, read from the same scratch repository.
        self.enterContext(mock.patch.object(review, "ROOT", self.root))

    def give(self, text: str) -> tuple[int, str]:
        """`--evidence FILE`, FILE holding `text`: the exit code and what it printed."""
        file = self.root / "local" / "lines.md"
        file.parent.mkdir(exist_ok=True)
        file.write_text(text, encoding="utf-8")
        code, ran, _ = self.verify(verify.SHOW, str(file))
        self.assertEqual(ran, [], "no step runs for the record")
        return code, self.console

    def show(self) -> tuple[int, str]:
        code, _, _ = self.verify(verify.SHOW)
        return code, self.console

    def test_the_lead_s_lines_are_kept_and_the_block_needs_verify_s_pass_on_this_tree(self) -> None:
        self.put({"tools/sample.py": "A = 2\n", "docs/a.md": "# A\n"})
        code, said = self.give("- `tools/sample.py`: sets A to 2\n\ndocs/a.md: says what A is\n")
        self.assertEqual(code, 1, said)
        self.assertIn("verify: has not passed on this tree", said)
        self.assertIn("next: python tools/verify.py --focused, then", said)
        self.assertEqual(self.verify(verify.FOCUSED)[0], 0)
        code, said = self.show()
        self.assertEqual(code, 0, said)
        self.assertIn("Full verification pending at pre-push", said)
        self.assertNotIn("verify: passed", said)
        self.verify()
        code, said = self.show()
        self.assertEqual(code, 0, said)
        lines = said.splitlines()
        self.assertTrue(lines[0].startswith("evidence: #162, branch 162-sample, from origin/main at "), said)
        self.assertEqual(lines[1:3], ["- `docs/a.md`: says what A is", "- `tools/sample.py`: sets A to 2"])
        self.assertTrue(lines[3].startswith("verify: passed on this tree at "), said)
        self.assertTrue(lines[4].startswith("review: the stamp does not stand"), said)
        self.assertNotIn("next:", said)
        held = verify.read_evidence()
        blob = self.git("hash-object", "tools/sample.py").strip()
        self.assertEqual(held["lines"]["tools/sample.py"]["blob"], f"100644 {blob}")
        # The full output file and the gate log are verify's checks' alone: the record writes to neither.
        self.assertNotIn("evidence:", (self.root / verify.OUT / "verify.txt").read_text(encoding="utf-8"))

    def test_a_path_with_no_line_or_changed_since_is_marked_and_fails(self) -> None:
        self.put({"tools/sample.py": "A = 2\n"})
        self.give("tools/sample.py: sets A to 2\n")
        # The doc-keeper writes a docs file, and a fix moves the code after its line was given.
        self.put({"docs/a.md": "# A\n", "tools/sample.py": "A = 3\n"})
        self.verify()
        code, said = self.show()
        self.assertEqual(code, 1, said)
        self.assertIn("!! `docs/a.md`: no line given for it", said)
        self.assertIn("!! `tools/sample.py`: changed since its line was given", said)
        self.assertIn(f"next: give a line for each path marked !!: python tools/verify.py {verify.SHOW} FILE", said)
        # Given again, both are used, and the line given before for the code is replaced.
        code, said = self.give("docs/a.md: says what A is\ntools/sample.py: sets A to 3\n")
        self.assertIn("- `tools/sample.py`: sets A to 3", said)
        self.assertNotIn("!!", said)

    def test_a_line_for_a_path_the_change_no_longer_holds_is_marked_and_dropped_by_the_next_file(self) -> None:
        self.put({"tools/sample.py": "A = 2\n", "tools/other.py": "B = 1\n"})
        self.give("tools/sample.py: sets A to 2\ntools/other.py: adds B\n")
        self.put({"tools/sample.py": BASE["tools/sample.py"]})
        self.verify()
        code, said = self.show()
        self.assertEqual(code, 1, said)
        self.assertIn("!! `tools/sample.py`: the change does not hold it", said)
        code, said = self.give("tools/other.py: adds B\n")
        self.assertEqual(code, 0, said)
        self.assertNotIn("tools/sample.py", said)
        self.assertNotIn("tools/sample.py", verify.read_evidence()["lines"])

    def test_a_path_that_holds_a_backtick_is_given_bare(self) -> None:
        self.put({"docs/a`b.md": "# A\n", "docs/!!notes.md": "# Notes\n"})
        code, said = self.give("docs/a`b.md: a file whose name holds a backtick\n!!notes.md: names that open so\n")
        self.assertIn("line 2 names `!!notes.md`", said)  # a name, read as one and not as a status
        code, said = self.give("docs/a`b.md: a file whose name holds a backtick\ndocs/!!notes.md: notes\n")
        self.assertNotIn("!!", said.replace("docs/!!notes.md", ""))
        self.assertEqual(set(verify.read_evidence()["lines"]), {"docs/a`b.md", "docs/!!notes.md"})

    def test_a_rename_is_its_two_paths(self) -> None:
        self.git("mv", "README.md", "READ.md")
        code, said = self.give("READ.md: the readme, renamed\n")
        self.assertIn("!! `README.md`: no line given for it", said)
        self.give("README.md: renamed to READ.md\n")
        self.assertEqual(verify.read_evidence()["lines"]["README.md"]["blob"], "")

    def test_a_file_with_a_fault_stores_nothing(self) -> None:
        self.put({"tools/sample.py": "A = 2\n"})
        refused = {
            "no colon": ("tools/sample.py sets A\n", "line 1 is not `PATH: what it now does`"),
            "given twice": ("tools/sample.py: one\ntools/sample.py: two\n", "line 2 gives `tools/sample.py` a second"),
            "not in the change": ("README.md: the readme\n", "line 1 names `README.md`, which the change does not"),
            # A status line of the block, copied back, is not the lead's words.
            "a status": ("!! `tools/sample.py`: no line given for it\n", "line 1 is a status the block printed"),
        }
        for case, (text, fault) in refused.items():
            with self.subTest(case=case):
                code, said = self.give(text)
                self.assertEqual(code, 1, said)
                self.assertIn(f"evidence: {fault}", said)
                self.assertIn("evidence: nothing was stored from", said)
                self.assertIsNone(verify.read_evidence())

    def test_another_issue_s_or_base_s_record_or_one_unreadable_is_set_aside(self) -> None:
        self.put({"tools/sample.py": "A = 2\n"})
        self.give("tools/sample.py: sets A to 2\n")
        self.verify()
        whole = verify.read_evidence()
        cases = {
            "another issue": (json.dumps({**whole, "issue": 7}), "the record is #7's"),
            "another base": (json.dumps({**whole, "base": "f" * 40}), f"from main at {'f' * 12}: its lines"),
            "cut short": ('{"issue": 162, "lines": {', "the record could not be read"),
            "not one": (json.dumps({"issue": 162}), "the record could not be read"),
            "a line that is no words": (
                json.dumps({**whole, "lines": {"tools/sample.py": {"blob": "x", "does": None}}}),
                "the record could not be read",
            ),
            "a line of two lines": (
                json.dumps({**whole, "lines": {"tools/sample.py": {"blob": "x", "does": "one\ntwo"}}}),
                "the record could not be read",
            ),
            "a path given twice": (
                '{"issue": 162, "base": "b", "lines": {"a": {"blob": "", "does": "x"}, "a": {"blob": "", "does": ""}}}',
                "gives a key twice",
            ),
        }
        for case, (text, said_first) in cases.items():
            with self.subTest(case=case):
                verify.git_path(verify.EVIDENCE).write_text(text, encoding="utf-8")
                code, said = self.show()
                self.assertEqual(code, 1, said)
                self.assertIn(said_first, said.splitlines()[0])
                self.assertIn("!! `tools/sample.py`: no line given for it", said)

    def test_a_commit_s_lines_are_given_only_when_the_record_matches_it(self) -> None:
        self.put({"tools/sample.py": "A = 2\n", "docs/a.md": "# A\n"})
        self.give("tools/sample.py: sets A to 2\ndocs/a.md: says what A is\n")
        self.commit("Issue #162: the change")
        head = self.git("rev-parse", "HEAD").strip()
        lines = [("docs/a.md", "says what A is"), ("tools/sample.py", "sets A to 2")]
        self.assertEqual(verify.evidence_for(162, head), (lines, ""))
        self.assertEqual(verify.evidence_for(163, head), ([], "it is issue #162's"))
        # A line for a file the lead never committed: the push does not hold it.
        self.put({"tools/loose.py": "C = 1\n"})
        self.give("tools/loose.py: adds C\n")
        self.assertEqual(verify.evidence_for(162, head), ([], "`tools/loose.py`: the change does not hold it"))
        (self.root / "tools" / "loose.py").unlink()
        self.give("tools/sample.py: sets A to 2\n")
        self.assertEqual(verify.evidence_for(162, head)[0], lines)
        # A commit made after the lines were given, which changes a path they describe.
        self.put({"tools/sample.py": "A = 5\n"})
        self.commit("Issue #162: a fix")
        later = self.git("rev-parse", "HEAD").strip()
        self.assertEqual(verify.evidence_for(162, later), ([], "`tools/sample.py`: changed since its line was given"))
        # A file whose executable bit moved, its content the same, is not the file its line was given for.
        self.give("tools/sample.py: sets A to 5\n")
        self.git("update-index", "--chmod=+x", "tools/sample.py")
        self.git("commit", "-q", "-m", "Issue #162: run it")
        run = self.git("rev-parse", "HEAD").strip()
        self.assertEqual(verify.evidence_for(162, run), ([], "`tools/sample.py`: changed since its line was given"))
        verify.git_path(verify.EVIDENCE).write_text("not JSON", encoding="utf-8")
        self.assertEqual(verify.evidence_for(162, head)[0], [])
        self.assertIn("it could not be read", verify.evidence_for(162, head)[1])
        verify.git_path(verify.EVIDENCE).unlink()
        self.assertEqual(verify.evidence_for(162, head), ([], "this checkout holds none"))

    def test_off_an_issue_s_branch_nothing_is_kept(self) -> None:
        self.git("switch", "-q", "-c", "sample")
        code, said = self.give("tools/sample.py: sets A\n")
        self.assertEqual(code, 1)
        self.assertIn("so it is no issue's", said)
        self.assertIsNone(verify.read_evidence())


class Passed(Scratch):
    """The results of a pass, kept for a reviewer of that tree alone (#102)."""

    def test_a_pass_keeps_its_output_for_its_tree_and_no_other(self) -> None:
        self.put({"tools/a.py": "one = 1\n"})
        code, _, said = self.verify()
        self.assertEqual(code, 0, said)
        tree = verify.working_tree()
        kept = verify.passed_output(tree)
        self.assertIsNotNone(kept)
        # The run's own output as it stood at the record step: every step it ran, the record's line among them.
        self.assertIn("== tooltest", kept)
        self.assertIn(f"  tree {tree[:12]}", kept)
        first = (self.root / verify.OUT / verify.PASSED).read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(first, f"tree {tree}")
        # Another tree, the record's or not, is given nothing: its results were never kept.
        self.put({"tools/a.py": "one = 2\n"})
        self.assertIsNone(verify.passed_output(verify.working_tree()))
        self.assertIsNone(verify.passed_output(tree[:12]))

    def test_a_failed_run_leaves_the_pass_before_it_and_names_no_other_tree(self) -> None:
        self.put({"tools/a.py": "one = 1\n"})
        self.verify()
        passed = verify.working_tree()
        self.put({"tools/a.py": "one = 2\n"})
        with mock.patch.object(verify, "_commands", side_effect=self.steps(1)):
            self.assertEqual(self.verify()[0], 1)
        self.assertIsNone(verify.passed_output(verify.working_tree()))
        self.assertIsNotNone(verify.passed_output(passed))

    def test_if_changed_on_a_recorded_tree_keeps_the_full_pass_s_output(self) -> None:
        self.put({"tools/a.py": "one = 1\n"})
        self.verify()
        tree = verify.working_tree()
        whole = verify.passed_output(tree)
        code, ran, _ = self.verify(verify.AGAIN)
        self.assertEqual((code, ran), (0, [verify.HARNESS]))
        # The short run checks the commits alone: the full pass's results stand for the tree.
        self.assertEqual(verify.passed_output(tree), whole)

    def test_a_copy_that_cannot_be_written_costs_the_pass_nothing_and_is_never_stale(self) -> None:
        self.put({"tools/a.py": "one = 1\n"})
        self.verify()
        self.put({"tools/a.py": "one = 2\n"})
        real = Path.replace

        def refused(path: Path, target: Path) -> Path:
            if Path(target).name == verify.PASSED:
                raise PermissionError("held open")
            return real(path, target)

        with mock.patch.object(Path, "replace", refused):
            code, _, said = self.verify()
        self.assertEqual(code, 0, said)
        self.assertIn("were not kept for a reviewer", said)
        self.assertFalse((self.root / verify.OUT / verify.PASSED).exists())


# Each test in a process of its own: nearly all of this file's time is git's process start-up (#298).
load_tests = tooltest.alone(__name__)


if __name__ == "__main__":
    unittest.main()
