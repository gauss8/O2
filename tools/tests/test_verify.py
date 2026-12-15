"""The tests of tools/verify.py: the tooltest step finds the tools' tests by name, not by a list, and a run that
finds none fails verify; the five Rust steps are skipped when no Rust-owned path changed; and --if-changed checks
a tree the record holds no further than its commits.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

The tooltest step's own command runs for real, through verify's own _commands(), on a scratch folder of tests in
place of tools/tests: one holding a test file, and one holding none. The skips are tried on a scratch repository
in a temporary folder, with an origin/main, where each step's commands are stood in for and named as they run.
Output is captured, so the suite's stays clean.
"""

from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gatelog  # noqa: E402
import verify  # noqa: E402

# Each step whose run the stand-ins name; the record step is seen by the record it writes.
EVERY = ["pins", *(name for name, _ in verify.STEPS)]
NO_RUST = [name for name in EVERY if name not in verify.RUST]
BASE = {".gitignore": "/local/\n", "README.md": "# Sample\n", "tools/sample.py": "A = 1\n", "Cargo.toml": "[x]\n"}

A_TEST = """import unittest


class Found(unittest.TestCase):
    def test_found(self) -> None:
        pass
"""


def tooltest_on(folder: Path) -> list[str]:
    """verify's tooltest command, with `folder` in place of tools/tests."""
    (commands,) = [commands for name, commands in verify.STEPS if name == verify.TOOLTEST]
    (command,) = commands
    start = command.index("-s") + 1
    return [*command[:start], str(folder), *command[start + 1 :]]


def run_step(command: list[str]) -> tuple[int, str, str]:
    """What verify's _commands() returns for the tooltest step, what it printed, and what the command printed."""
    ran: list[subprocess.CompletedProcess[str]] = []
    real = subprocess.run

    def captured(*args: object, **given: object) -> subprocess.CompletedProcess[str]:
        done = real(*args, **given, capture_output=True, text=True)
        ran.append(done)
        return done

    out = io.StringIO()
    with mock.patch.object(verify.subprocess, "run", captured), contextlib.redirect_stdout(out):
        code = verify._commands(verify.TOOLTEST, [command], verify.pins.environment())
    child = "".join(done.stdout + done.stderr for done in ran)
    return code, out.getvalue(), child


class Tooltest(unittest.TestCase):
    def test_a_test_file_is_found_by_its_name_and_counted(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "test_found.py").write_text(A_TEST, encoding="utf-8")
            code, said, child = run_step(tooltest_on(Path(folder)))
        self.assertEqual((code, said), (0, ""))
        self.assertIn("Ran 1 test", child)

    def test_a_run_that_finds_no_test_fails_and_says_so(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "found_by_no_name.py").write_text(A_TEST, encoding="utf-8")
            code, said, child = run_step(tooltest_on(Path(folder)))
        self.assertEqual(code, verify.NO_TESTS_RAN)
        self.assertIn("NO TESTS RAN", child)
        self.assertIn(f"FAILED: {verify.TOOLTEST} (exit {verify.NO_TESTS_RAN})", said)
        self.assertIn("it found no test", said)

    def test_a_python_whose_unittest_passes_an_empty_run_is_refused_before_it_runs(self) -> None:
        out = io.StringIO()
        with (
            mock.patch.object(verify, "FINDS_NONE", (sys.version_info.major + 1, 0)),
            mock.patch.object(verify.subprocess, "run") as run,
            contextlib.redirect_stdout(out),
        ):
            code = verify._commands(verify.TOOLTEST, [["python", "-m", "unittest"]], {"PATH": ""})
        self.assertEqual(code, 1)
        run.assert_not_called()
        self.assertIn("passes a run that found no test", out.getvalue())

    def test_another_step_s_exit_5_is_not_read_as_no_test(self) -> None:
        out = io.StringIO()
        done = subprocess.CompletedProcess(["cargo"], verify.NO_TESTS_RAN)
        with mock.patch.object(verify.subprocess, "run", return_value=done), contextlib.redirect_stdout(out):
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


class Skips(unittest.TestCase):
    """verify's run on a scratch repository: which steps run, by name, and what it printed."""

    def setUp(self) -> None:
        held = {key: os.environ.pop(key) for key in list(os.environ) if key.startswith("GIT_")}
        self.addCleanup(os.environ.update, held)
        held_out = (("GIT_CONFIG_GLOBAL", os.devnull), ("GIT_CONFIG_NOSYSTEM", "1"), ("GIT_ATTR_NOSYSTEM", "1"))
        for key, value in held_out:
            os.environ[key] = value
            self.addCleanup(os.environ.pop, key, None)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        self.root = folder / "repo"
        self.root.mkdir()
        self.enterContext(mock.patch.object(verify, "ROOT", self.root))
        self.enterContext(mock.patch.object(gatelog, "log_dir", return_value=folder))
        self.ran: list[str] = []
        self.enterContext(mock.patch.object(verify, "_pins", side_effect=lambda: self.ran.append("pins") or 0))
        self.enterContext(mock.patch.object(verify, "_commands", side_effect=self.steps(0)))
        self.git("init", "-q", "-b", "main")
        # git reads a per-user ignore file and attributes file with no global configuration: empty ones stand in.
        for name in ("excludesFile", "attributesFile"):
            (folder / name).touch()
            self.git("config", f"core.{name}", (folder / name).as_posix())
        self.put(BASE)
        self.commit("the base")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("switch", "-q", "-c", "162-sample")

    def steps(self, code: int) -> object:
        """A stand-in for verify's _commands(): it names the step it runs, which exits `code`."""
        return lambda name, *_: self.ran.append(name) or code

    def git(self, *args: str) -> str:
        who = ["-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "core.autocrlf=false"]
        return subprocess.run(["git", *who, *args], cwd=self.root, capture_output=True, text=True, check=True).stdout

    def put(self, files: dict[str, str]) -> None:
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text, encoding="utf-8")

    def commit(self, subject: str) -> None:
        self.git("add", "--all")
        self.git("commit", "-q", "-m", subject)

    def verify(self, *args: str) -> tuple[int, list[str], str]:
        """verify's exit code, the steps it ran, and what it printed."""
        self.ran.clear()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = verify.main(list(args))
        return code, list(self.ran), out.getvalue()

    def test_a_change_with_no_rust_owned_path_runs_no_rust_step(self) -> None:
        self.put({"tools/sample.py": "A = 2\n", "docs/a.md": "# A\n"})
        code, ran, said = self.verify()
        self.assertEqual((code, ran), (0, NO_RUST), said)
        self.assertIn("== fmt, clippy, docs, test, deps skipped: no Rust-owned path differs from where the", said)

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
        self.assertEqual((code, ran), (0, NO_RUST), said)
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
        self.put({"crates/a/src/lib.rs": "// one\n"})
        for case, text in {"not UTF-8": b"\xff\xfe not a record\n", "no object id": b"a\0b head time\n"}.items():
            with self.subTest(case=case):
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
        self.assertEqual(self.verify()[1], NO_RUST)

    def test_an_unknown_argument_is_refused(self) -> None:
        code, ran, said = self.verify("--all")
        self.assertEqual((code, ran), (2, []))
        self.assertIn("usage:", said)


if __name__ == "__main__":
    unittest.main()
