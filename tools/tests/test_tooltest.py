"""The tests of tools/tooltest.py: a run of the tools' tests side by side ends as `python -m unittest` does, a
failing test failing it under its own name, and each file runs in a process of its own, or each of its tests does
when its hook says so.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test writes a scratch folder of test files in a temporary folder and runs tooltest's own main() on it, in this
process, which starts the processes the files run in. Their modules have names no other test gives, so this
process imports none twice. What the run printed is captured, so the suite's output stays clean.
"""

from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import launch  # noqa: E402
import tooltest  # noqa: E402

# A test file's own lines: it notes the process each of its tests ran in, by writing a file named for it.
HEAD = """import os
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def noted(name):
    (HERE / f"{name}.{os.getpid()}.pid").touch()
"""


class Run(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        # The scratch files' modules are named for this test, so no other test's run imports one of the same name.
        self.prefix = f"test_{self.id().rsplit('.', 1)[-1]}_"
        held = set(sys.modules)
        self.addCleanup(lambda: [sys.modules.pop(name) for name in set(sys.modules) - held])
        path = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), path))

    def file(self, name: str, body: str) -> str:
        """Write a test file named for this test, and return its module's name."""
        module = f"{self.prefix}{name}"
        (self.folder / f"{module}.py").write_text(HEAD + body, encoding="utf-8")
        return module

    def run_it(self) -> tuple[int, str]:
        """tooltest's exit code on the scratch folder, and what it printed."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = tooltest.main(["-s", str(self.folder), "-p", f"{self.prefix}*.py"])
        return code, out.getvalue()

    def processes(self, name: str) -> set[str]:
        """The processes the tests of a file named `name` noted they ran in."""
        return {path.name.split(".")[1] for path in self.folder.glob(f"{name}*.pid")}

    def test_a_passing_run_counts_each_test_and_ends_ok(self) -> None:
        self.file(
            "a",
            """
class A(unittest.TestCase):
    def test_one(self):
        noted("a")

    def test_two(self):
        noted("a")

    @unittest.skip("not here")
    def test_skipped(self):
        pass

    @unittest.expectedFailure
    def test_known(self):
        self.fail("known")
""",
        )
        code, said = self.run_it()
        self.assertEqual(code, 0, said)
        self.assertIn("Ran 4 tests in ", said)
        self.assertIn("OK (skipped=1, expected failures=1)", said)

    def test_a_failing_test_fails_the_run_under_its_own_name_with_what_its_process_printed(self) -> None:
        module = self.file(
            "b",
            """
class B(unittest.TestCase):
    def test_passes(self):
        pass

    def test_fails(self):
        print("printed by the failing test")
        self.assertEqual(1, 2, "the planted failure")

    def test_errs(self):
        raise RuntimeError("the planted error")

    def test_a_subtest_fails(self):
        for number in (1, 2):
            with self.subTest(number=number):
                self.assertEqual(number, 1)
""",
        )
        code, said = self.run_it()
        self.assertEqual(code, 1, said)
        self.assertIn(f"FAIL: test_fails ({module}.B.test_fails)", said)
        self.assertIn("AssertionError: 1 != 2 : the planted failure", said)
        self.assertIn("printed by the failing test", said)
        self.assertIn(f"ERROR: test_errs ({module}.B.test_errs)", said)
        self.assertIn("RuntimeError: the planted error", said)
        self.assertIn(f"FAIL: test_a_subtest_fails ({module}.B.test_a_subtest_fails)", said)
        self.assertIn("(number=2)", said)
        self.assertIn("Ran 4 tests in ", said)
        self.assertIn("FAILED (failures=2, errors=1)", said)

    def test_each_file_runs_in_a_process_of_its_own_and_each_test_of_a_file_run_alone_in_one_of_its_own(self) -> None:
        together = """
class T(unittest.TestCase):
    def test_one(self):
        noted(__name__)

    def test_two(self):
        noted(__name__)

    def test_three(self):
        noted(__name__)
"""
        first, second = self.file("first", together), self.file("second", together)
        apart = self.file("apart", together + "\n\nimport tooltest\nload_tests = tooltest.alone(__name__)\n")
        code, said = self.run_it()
        self.assertEqual(code, 0, said)
        self.assertIn("Ran 9 tests in ", said)
        self.assertEqual(len(self.processes(first)), 1)
        self.assertEqual(len(self.processes(second)), 1)
        self.assertNotEqual(self.processes(first), self.processes(second))
        self.assertEqual(len(self.processes(apart)), 3)

    def test_run_as_a_script_it_still_runs_each_test_of_a_file_run_alone_in_a_process_of_its_own(self) -> None:
        # As verify runs it: the script is __main__, and the test file's hook imports it as tooltest.
        apart = self.file(
            "apart",
            """
class T(unittest.TestCase):
    def test_one(self):
        noted(__name__)

    def test_two(self):
        noted(__name__)

import sys
sys.path.insert(0, %r)
import tooltest
load_tests = tooltest.alone(__name__)
"""
            % str(TOOLS),
        )
        command = [sys.executable, str(TOOLS / "tooltest.py"), "-s", str(self.folder), "-p", f"{apart}.py"]
        done = launch.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Ran 2 tests in ", done.stderr)
        self.assertEqual(len(self.processes(apart)), 2, done.stderr)

    def test_a_file_run_alone_by_unittest_still_runs_each_test_in_a_process_of_its_own(self) -> None:
        apart = self.file(
            "apart",
            """
class T(unittest.TestCase):
    def test_one(self):
        noted(__name__)

    def test_two(self):
        self.fail("the planted failure")

import tooltest
load_tests = tooltest.alone(__name__)
""",
        )
        out = io.StringIO()
        suite = unittest.TestLoader().discover(str(self.folder), f"{apart}.py")
        result = unittest.TextTestRunner(stream=out).run(suite)
        self.assertEqual((result.testsRun, len(result.failures)), (2, 1), out.getvalue())
        self.assertIn("the planted failure", out.getvalue())
        self.assertEqual(len(self.processes(apart)), 1)
        self.assertNotIn(str(__import__("os").getpid()), self.processes(apart))

    def test_a_file_that_cannot_be_imported_fails_the_run_and_the_rest_runs(self) -> None:
        broken = self.file("broken", "import no_such_module_anywhere\n")
        self.file("fine", "\nclass F(unittest.TestCase):\n    def test_fine(self):\n        pass\n")
        code, said = self.run_it()
        self.assertEqual(code, 1, said)
        self.assertIn(broken, said)
        self.assertIn("no_such_module_anywhere", said)
        self.assertIn("Ran 2 tests in ", said)

    def test_a_failed_set_up_class_is_given_in_place_of_its_tests(self) -> None:
        self.file(
            "c",
            """
class C(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise RuntimeError("the planted setUpClass")

    def test_never(self):
        pass
""",
        )
        code, said = self.run_it()
        self.assertEqual(code, 1, said)
        self.assertIn("ERROR: setUpClass", said)
        self.assertIn("the planted setUpClass", said)

    def test_a_process_that_dies_or_runs_too_long_fails_its_tests_and_says_why(self) -> None:
        died = self.file(
            "died",
            """
class D(unittest.TestCase):
    def test_dies(self):
        print("last words", flush=True)
        os._exit(3)
""",
        )
        slow = self.file(
            "slow",
            """
class S(unittest.TestCase):
    def test_sleeps(self):
        time.sleep(60)
""",
        )
        with mock.patch.object(tooltest, "CHILD_TIMEOUT", 5):
            code, said = self.run_it()
        self.assertEqual(code, 1, said)
        self.assertIn(f"ERROR: test_dies ({died}.D.test_dies)", said)
        self.assertIn("exit 3", said)
        self.assertIn("last words", said)
        self.assertIn(f"ERROR: test_sleeps ({slow}.S.test_sleeps)", said)
        self.assertIn("ran past 5 s", said)

    def test_a_process_that_ends_badly_after_every_test_passed_still_fails_the_run(self) -> None:
        self.file(
            "late",
            """
class L(unittest.TestCase):
    def test_passes(self):
        pass

    @classmethod
    def tearDownClass(cls):
        print("leaving early", flush=True)
        os._exit(7)
""",
        )
        code, said = self.run_it()
        self.assertEqual(code, 1, said)
        self.assertIn("ended with exit 7 before it noted its end", said)
        self.assertIn("leaving early", said)

    def test_a_test_its_process_cannot_make_from_its_id_fails_the_run(self) -> None:
        # A hook that adds a test made at load time: the process, which makes each test from its id, cannot.
        self.file(
            "made",
            """
class M(unittest.TestCase):
    def test_kept(self):
        pass


def load_tests(loader, tests, pattern):
    M.test_made_at_load = lambda self: None
    tests.addTest(M("test_made_at_load"))
    return tests
""",
        )
        code, said = self.run_it()
        self.assertEqual(code, 1, said)
        self.assertIn("ERROR: unittest.loader._FailedTest.test_made_at_load", said)
        self.assertIn("type object 'M' has no attribute 'test_made_at_load'", said)

    def test_a_skipped_subtest_overlapping_patterns_and_a_method_named_test_case_are_each_given_once(self) -> None:
        self.file(
            "odd",
            """
class O(unittest.TestCase):
    def test_a_subtest_skips(self):
        with self.subTest(n=1):
            self.skipTest("not here")
        with self.subTest(n=2):
            pass

    def test_case(self):
        pass

    def test_holds_a_test_as_test_case(self):
        self.test_case = unittest.TestCase()
""",
        )
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = tooltest.main(["-s", str(self.folder), "-p", f"{self.prefix}*.py", "-p", f"{self.prefix}odd.py"])
        said = out.getvalue()
        self.assertEqual(code, 0, said)
        self.assertIn("Ran 3 tests in ", said)
        self.assertIn("OK (skipped=1)", said)

    def test_tests_that_run_here_are_each_given_though_they_share_an_id(self) -> None:
        # A hook's FunctionTestCase is unittest's own type, so it runs here; its id is its function's name.
        for name, body in (("first", "pass"), ("second", "raise AssertionError('the planted failure')")):
            self.file(
                name,
                f"""
def check():
    {body}


def load_tests(loader, tests, pattern):
    tests.addTest(unittest.FunctionTestCase(check))
    return tests
""",
            )
        code, said = self.run_it()
        self.assertEqual(code, 1, said)
        self.assertIn("the planted failure", said)
        self.assertIn("Ran 2 tests in ", said)

    def test_a_folder_with_no_test_ends_as_unittest_does(self) -> None:
        (self.folder / "found_by_no_name.py").write_text("X = 1\n", encoding="utf-8")
        code, said = self.run_it()
        self.assertEqual(code, tooltest.NO_TESTS_RAN, said)
        self.assertIn("NO TESTS RAN", said)

    def test_tests_side_by_side_share_one_seed_and_none_sees_another_s_files_index_or_refs(self) -> None:
        # Two tests run alone, side by side, each in a repository seeded() gives it. Each waits for the other to have
        # its copy before it changes its own, and for the other's changes before it looks (#319).
        apart = self.file("apart", SEEDED + "\n\nimport tooltest\nload_tests = tooltest.alone(__name__)\n")
        # Two at once, however few cores this machine has: one at a time, each would wait out the other.
        with mock.patch.object(os, "cpu_count", return_value=2):
            code, said = self.run_it()
        self.assertEqual(code, 0, said)
        self.assertIn("Ran 2 tests in ", said)
        self.assertEqual(len(self.processes(apart)), 2)
        self.assertEqual(len(self.processes("built")), 1, "one process built the seed; the other copied it")


# A test file whose two tests change a seeded repository each, side by side: its file, its index and its refs.
SEEDED = '''
import subprocess
import tempfile
import tooltest


def git(root, *args):
    clear = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    # No configuration or attributes of the machine's, nor the per-user ignore and attributes files git reads with
    # none.
    env = {**clear, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_ATTR_NOSYSTEM": "1",
           "XDG_CONFIG_HOME": str(HERE)}
    who = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
    done = subprocess.run(["git", *who, *args], cwd=root, env=env, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def met(name):
    """Note `name` for this process, then wait until the other test's process has noted it too."""
    noted(name)
    end = time.monotonic() + 60
    while len(list(HERE.glob(f"{name}.*.pid"))) < 2:
        if time.monotonic() > end:
            raise AssertionError(f"the other test never noted {name}")
        time.sleep(0.05)


class Seeded(unittest.TestCase):
    def build(self):
        noted("built")
        git(self.root, "init", "-q", "-b", "main")
        (self.root / "a.txt").write_text("a\\n", encoding="utf-8")
        git(self.root, "add", "a.txt")
        git(self.root, "commit", "-q", "-m", "the base")

    def seed(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))) / "repo"
        self.root.mkdir()
        tooltest.seeded(self.root, self.build)
        return self.root

    def changes(self, mine):
        root = self.seed()
        base = git(root, "rev-parse", "HEAD")
        met("copied")
        # A file, the index and a ref, each its own: a.txt staged as `mine`, b.txt new, and a branch named `mine`.
        (root / "a.txt").write_text(f"{mine}\\n", encoding="utf-8")
        git(root, "add", "a.txt")
        (root / "b.txt").write_text(f"{mine}\\n", encoding="utf-8")
        git(root, "update-ref", f"refs/heads/{mine}", "HEAD")
        met("changed")
        self.assertEqual((root / "b.txt").read_text(encoding="utf-8"), f"{mine}\\n")
        self.assertEqual(git(root, "show", ":a.txt"), mine)
        self.assertEqual(git(root, "status", "--porcelain", "--untracked-files=all"), "M  a.txt\\n?? b.txt")
        self.assertEqual(git(root, "for-each-ref", "--format=%(refname)"), f"refs/heads/main\\nrefs/heads/{mine}")
        self.assertEqual(git(root, "rev-parse", "HEAD"), base)
        # The seed is as it was built: a copy made now holds neither test's changes.
        fresh = self.seed()
        self.assertEqual(git(fresh, "status", "--porcelain", "--untracked-files=all"), "")
        self.assertEqual(git(fresh, "for-each-ref", "--format=%(refname)"), "refs/heads/main")
        self.assertEqual(git(fresh, "rev-parse", "HEAD"), base)

    def test_one(self):
        noted(__name__)
        self.changes("one")

    def test_two(self):
        noted(__name__)
        self.changes("two")
'''


class Seeds(unittest.TestCase):
    """seeded() out of a run, and with a seed another process never gives."""

    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        self.built: list[Path] = []

    def build_in(self, root: Path) -> None:
        root.mkdir()
        tooltest.seeded(root, lambda: self.built.append(root) or (root / "made").touch())

    def test_out_of_a_run_each_test_builds_its_own(self) -> None:
        with mock.patch.dict("os.environ", {tooltest.SEEDS: ""}):
            self.build_in(self.folder / "one")
            self.build_in(self.folder / "two")
        self.assertEqual(self.built, [self.folder / "one", self.folder / "two"])

    def test_a_seed_another_process_never_gives_is_built_here(self) -> None:
        seeds = self.folder / "seeds"
        seeds.mkdir()
        with mock.patch.dict("os.environ", {tooltest.SEEDS: str(seeds)}), mock.patch.object(tooltest, "SEED_WAIT", 0.2):
            self.build_in(self.folder / "first")
            self.build_in(self.folder / "copied")
            self.assertEqual(self.built, [self.folder / "first"])
            self.assertTrue((self.folder / "copied" / "made").is_file())
            # Another build's claim is held, and no seed comes: it is built here, and no seed is put for it.

            def other() -> None:
                self.built.append(self.folder / "held")

            (seeds / f"{tooltest.seed_name(other)}.building").mkdir()
            (self.folder / "held").mkdir()
            tooltest.seeded(self.folder / "held", other)
        self.assertEqual(self.built, [self.folder / "first", self.folder / "held"])
        self.assertFalse((seeds / tooltest.seed_name(other)).exists())


if __name__ == "__main__":
    unittest.main()
