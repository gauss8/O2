"""The tests of tools/check/launch.py, the one way a tool starts a program, and of tools/check/launches.py, the
check that holds every tool to it.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

`subprocess.run` and `subprocess.Popen` are stand-ins in all but one test, which starts Python once on this system
as a tool would; `launch.WINDOWS` is set by each test, so both systems are tried on either.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import launch  # noqa: E402
import launches  # noqa: E402

ARGS = ["git", "status"]
CAUGHT = {"capture_output": True, "text": True}


# The Ctrl+C test's process. It turns Ctrl+C on for itself, which a parent may have turned off, and starts three
# sleepers through the shared way: one waited for on a pool's thread as tools/review.py waits for a reviewer, one
# verify's step, which prints nothing, and one in a process group of its own. A second in, it sends its own console
# a Ctrl+C, and says what ended.
TRIED = """
import ctypes, json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
sys.path[:0] = [{tools!r}, {tools!r} + "/check"]
import dispatch, launch, verify
kernel32 = ctypes.WinDLL("kernel32")
kernel32.SetConsoleCtrlHandler(None, False)
asleep = [sys.executable, "-c", "import time; time.sleep(60)"]
quiet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
waited = launch.start(asleep, **quiet)
apart = launch.start(asleep, creationflags=launch.CREATE_NEW_PROCESS_GROUP, **quiet)
started = time.monotonic()
threading.Timer(1, kernel32.GenerateConsoleCtrlEvent, (0, 0)).start()
interrupted = False
with ThreadPoolExecutor(1) as threads:
    run = threads.submit(dispatch._wait, waited, 120, None)
    try:
        verify._run(asleep, dict(os.environ))
    except KeyboardInterrupt:
        interrupted = True
seconds = time.monotonic() - started
alive = {{"waited": waited.poll() is None, "apart": apart.poll() is None}}
launch.stop(apart)
print(json.dumps({{"interrupted": interrupted, "seconds": seconds, "waited": run.result(), "alive": alive}}))
"""


class Windowless(unittest.TestCase):
    def started(self, windows: bool, how: str, **given: object) -> mock.Mock:
        """The stand-in `how` names, once launch.run or launch.start has called it with `given`."""
        with (
            mock.patch.object(launch, "WINDOWS", windows),
            mock.patch.object(launch.subprocess, "run") as run,
            mock.patch.object(launch.subprocess, "Popen") as popen,
        ):
            (launch.run if how == "run" else launch.start)(ARGS, **given)
        stand_in, other = (run, popen) if how == "run" else (popen, run)
        stand_in.assert_called_once()
        other.assert_not_called()
        self.assertEqual(stand_in.call_args.args, (ARGS,))
        return stand_in

    def test_on_windows_a_run_and_a_popen_are_given_no_window(self) -> None:
        piped = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
        for how, given in (("run", CAUGHT), ("start", piped)):
            with self.subTest(how=how):
                kwargs = self.started(True, how, **given).call_args.kwargs
                self.assertEqual(kwargs, {**given, "creationflags": launch.CREATE_NO_WINDOW})

    def test_a_flag_the_caller_gives_is_kept_beside_it(self) -> None:
        given = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        kwargs = self.started(True, "start", creationflags=launch.CREATE_NEW_PROCESS_GROUP, **given).call_args.kwargs
        self.assertEqual(kwargs["creationflags"], launch.CREATE_NEW_PROCESS_GROUP | launch.CREATE_NO_WINDOW)

    def test_off_windows_nothing_is_added_or_refused(self) -> None:
        for how in ("run", "start"):
            for given in (CAUGHT, {}, {"creationflags": 0}) if how == "run" else ({}, {"creationflags": 0}):
                with self.subTest(how=how, given=given):
                    self.assertEqual(self.started(False, how, **given).call_args.kwargs, given)

    def test_a_flag_that_brings_a_window_back_is_refused_on_windows(self) -> None:
        for flag in (launch.DETACHED_PROCESS, launch.CREATE_NEW_CONSOLE):
            for how in (launch.run, launch.start):
                with (
                    self.subTest(flag=flag, how=how.__name__),
                    mock.patch.object(launch, "WINDOWS", True),
                    mock.patch.object(launch.subprocess, "run") as run,
                    mock.patch.object(launch.subprocess, "Popen") as popen,
                ):
                    with self.assertRaisesRegex(ValueError, "window back"):
                        how(ARGS, creationflags=flag | launch.CREATE_NEW_PROCESS_GROUP, **CAUGHT)
                    run.assert_not_called()
                    popen.assert_not_called()

    def test_a_stream_left_to_the_caller_is_refused_on_windows(self) -> None:
        for given in ({}, {"stdout": subprocess.PIPE}, {"stderr": subprocess.STDOUT}, {"input": "x"}):
            with (
                self.subTest(given=given),
                mock.patch.object(launch, "WINDOWS", True),
                mock.patch.object(launch.subprocess, "run") as run,
            ):
                with self.assertRaisesRegex(ValueError, "where no one reads"):
                    launch.run(ARGS, **given)
                run.assert_not_called()
        for given in ({"capture_output": True}, {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}):
            with self.subTest(given=given):
                self.started(True, "run", **given)

    def test_stop_kills_the_tree_on_windows_and_the_process_alone_elsewhere(self) -> None:
        for windows in (True, False):
            process = mock.Mock(pid=42)
            with (
                self.subTest(windows=windows),
                mock.patch.object(launch, "WINDOWS", windows),
                mock.patch.object(launch.subprocess, "run") as run,
            ):
                launch.stop(process)
                if windows:
                    self.assertEqual(run.call_args.args[0], ["taskkill", "/F", "/T", "/PID", "42"])
                    self.assertEqual(run.call_args.kwargs["creationflags"], launch.CREATE_NO_WINDOW)
                else:
                    run.assert_not_called()
            self.assertEqual([call[0] for call in process.method_calls], ["kill", "wait"])

    def test_a_taskkill_that_cannot_start_still_kills_the_program(self) -> None:
        process = mock.Mock(pid=42)
        with (
            mock.patch.object(launch, "WINDOWS", True),
            mock.patch.object(launch.subprocess, "run", side_effect=OSError("no taskkill")),
        ):
            launch.stop(process)
        self.assertEqual([call[0] for call in process.method_calls], ["kill", "wait"])

    def test_capture_output_counts_for_run_alone(self) -> None:
        with (
            mock.patch.object(launch, "WINDOWS", True),
            mock.patch.object(launch.subprocess, "Popen") as popen,
        ):
            with self.assertRaisesRegex(ValueError, "capture_output to run"):
                launch.start(ARGS, capture_output=True)
            popen.assert_not_called()

    def test_a_started_program_is_held_for_a_ctrl_c_unless_its_group_is_its_own(self) -> None:
        piped = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
        cases = ((True, 0, True), (True, launch.CREATE_NEW_PROCESS_GROUP, False), (False, 0, False))
        for windows, flags, held in cases:
            with (
                self.subTest(windows=windows, flags=flags),
                mock.patch.object(launch, "WINDOWS", windows),
                mock.patch.object(launch, "_LIVE", set()),
                mock.patch.object(launch, "_HANDLER", ["set up"]),
                mock.patch.object(launch.subprocess, "Popen") as popen,
            ):
                launch.start(ARGS, creationflags=flags, **piped)
                self.assertEqual(launch._LIVE, {popen.return_value} if held else set())

    def test_the_handler_is_set_up_and_the_program_held_before_a_key_can_look_for_it(self) -> None:
        piped = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
        seen: list[tuple[bool, list[object]]] = []

        def popen(*_: object, **__: object) -> mock.Mock:
            seen.append((launch._HELD.locked(), list(launch._HANDLER)))
            return mock.Mock()

        with (
            mock.patch.object(launch, "WINDOWS", True),
            mock.patch.object(launch, "_LIVE", set()),
            mock.patch.object(launch, "_HANDLER", []),
            mock.patch.object(launch, "_handled", return_value="handler"),
            mock.patch.object(launch.subprocess, "Popen", side_effect=popen),
        ):
            launch.start(ARGS, **piped)
        self.assertEqual(seen, [(True, ["handler"])])

    def test_a_handler_windows_refuses_or_another_system_is_tried_again(self) -> None:
        piped = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
        with (
            mock.patch.object(launch, "WINDOWS", True),
            mock.patch.object(launch, "_LIVE", set()),
            mock.patch.object(launch, "_HANDLER", []),
            mock.patch.object(launch, "_handled", return_value=None) as handled,
            mock.patch.object(launch.subprocess, "Popen"),
        ):
            launch.start(ARGS, **piped)
            launch.start(ARGS, **piped)
            self.assertEqual((handled.call_count, launch._HANDLER), (2, []))
        with mock.patch.object(launch.sys, "platform", "linux"):
            self.assertIsNone(launch._handled())

    @unittest.skipUnless(sys.platform == "win32", "the console handler is Windows' own")
    def test_a_handler_windows_refuses_is_none(self) -> None:
        refusing = mock.Mock()
        refusing.return_value.SetConsoleCtrlHandler.return_value = 0
        with mock.patch("ctypes.WinDLL", refusing):
            self.assertIsNone(launch._handled())

    def test_a_ctrl_c_or_a_break_ends_each_running_program_and_passes_the_key_on(self) -> None:
        running, ended = mock.Mock(pid=1), mock.Mock(pid=2)
        running.poll.return_value, ended.poll.return_value = None, 0
        for kind in (launch.CTRL_C_EVENT, launch.CTRL_BREAK_EVENT, 2):
            stopped = threading.Event()
            with (
                self.subTest(kind=kind),
                mock.patch.object(launch, "_LIVE", {running, ended}),
                mock.patch.object(launch, "stop", side_effect=lambda _, done=stopped: done.set()) as stop,
            ):
                self.assertIs(launch.ended(kind), False)
                # A Ctrl+C's kill is made on a thread of its own; a Ctrl+Break's before ended() returns.
                if kind == launch.CTRL_BREAK_EVENT:
                    self.assertTrue(stopped.is_set())
                stopped.wait(5 if kind == launch.CTRL_C_EVENT else 0.5)
                self.assertEqual(stop.call_args_list, [mock.call(running)] if kind != 2 else [])

    @unittest.skipUnless(sys.platform == "win32", "a console's Ctrl+C is Windows' own")
    def test_a_real_ctrl_c_ends_what_was_started_and_leaves_a_group_of_its_own(self) -> None:
        # A Python with a console of its own, which no window shows, sends that console a Ctrl+C a second in.
        done = launch.run([sys.executable, "-c", TRIED.format(tools=str(TOOLS))], capture_output=True, text=True,
            timeout=120)  # fmt: skip
        said = json.loads(done.stdout.strip().splitlines()[-1]) if done.stdout.strip() else {}
        self.assertIs(said.get("interrupted"), True, done.stdout + done.stderr)
        self.assertLess(said["seconds"], 30)
        # A run waiting on another thread, as a reviewer's is, ended with its CLI; so did verify's silent step.
        self.assertNotIn(said["waited"], (None, 0))
        self.assertEqual(said["alive"], {"waited": False, "apart": True})

    def test_a_program_started_on_this_system_still_answers(self) -> None:
        done = launch.run([sys.executable, "-c", "print('here')"], capture_output=True, text=True, check=True)
        self.assertEqual(done.stdout.strip(), "here")


def found(text: str) -> list[str]:
    return [f"{hit.line} {hit.message}" for hit in launches.hits("tools/sample.py", text)]


class OneLaunch(unittest.TestCase):
    def test_each_launcher_named_through_subprocess_is_a_hit(self) -> None:
        for name in sorted(launches.LAUNCHERS):
            with self.subTest(name=name):
                self.assertEqual(found(f"import subprocess\nsubprocess.{name}(['git'])\n"), [f"2 `subprocess.{name}`"])

    def test_an_alias_a_kept_launcher_and_a_from_import_are_hits(self) -> None:
        self.assertEqual(found("import subprocess as sp\nsp.Popen(['git'])\n"), ["2 `sp.Popen`"])
        self.assertEqual(found("import subprocess\nrunner = subprocess.run\nrunner(['git'])\n"), ["2 `subprocess.run`"])
        self.assertEqual(found("from subprocess import check_output\n"), ["1 `from subprocess import check_output`"])
        self.assertEqual(found("from subprocess import *\n"), ["1 `from subprocess import *`"])
        late = "def f():\n    import subprocess\n    return subprocess.call(['git'])\n"
        self.assertEqual(found(late), ["3 `subprocess.call`"])

    def test_os_starts_are_hits(self) -> None:
        for name in ("system", "popen", "startfile", "spawnv", "execvp", "posix_spawn"):
            with self.subTest(name=name):
                self.assertEqual(found(f"import os\nos.{name}('git')\n"), [f"2 `os.{name}`"])
        self.assertEqual(found("from os import system\n"), ["1 `from os import system`"])
        self.assertEqual(found("import os.path\nos.system('git')\n"), ["2 `os.system`"])

    def test_what_starts_nothing_is_no_hit(self) -> None:
        quiet = (
            "import os\nimport subprocess\n"
            "def stop(process: subprocess.Popen) -> subprocess.CompletedProcess[str]:\n"
            "    held: subprocess.Popen | None = None\n"
            "    os.environ.get('A'); os.path.join('a')\n"
            "    raise subprocess.CalledProcessError(1, 'git')\n"
            "launch.run(['git'], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)\n"
            "text = 'subprocess.run(\"git\")'\n"
            "other.run(['git'])\n"
            "from subprocess import DEVNULL, CalledProcessError\n"
        )
        self.assertEqual(found(quiet), [])

    def test_a_file_that_does_not_parse_is_a_hit(self) -> None:
        self.assertEqual(len(found("def (:\n")), 1)
        self.assertIn("does not parse", found("def (:\n")[0])

    def test_a_name_bound_to_subprocess_in_one_scope_and_to_another_module_in_another_still_hits(self) -> None:
        both = "import subprocess as proc\nproc.run(['git'])\ndef f():\n    import os as proc\n    return proc.name\n"
        self.assertEqual(found(both), ["2 `proc.run`"])

    def test_subprocess_reached_through_another_module_hits(self) -> None:
        self.assertEqual(found("import launch\nlaunch.subprocess.run(['git'])\n"), ["2 `launch.subprocess.run`"])
        self.assertEqual(found("import launch\nlaunch.os.system('git')\n"), ["2 `launch.os.system`"])
        self.assertEqual(found("from launch import subprocess\nsubprocess.run(['git'])\n"), ["2 `subprocess.run`"])
        qualified = "import tools.check.launch\ntools.check.launch.subprocess.run(['git'])\n"
        self.assertEqual(found(qualified), ["2 `tools.check.launch.subprocess.run`"])
        self.assertEqual(found("from launch import os as o\no.system('git')\n"), ["2 `o.system`"])

    def test_the_module_under_an_assigned_name_hits(self) -> None:
        self.assertEqual(found("import subprocess\nsp = subprocess\nsp.run(['git'])\n"), ["3 `sp.run`"])
        chained = "import launch\na = launch.subprocess\nb = a\nb.Popen(['git'])\n"
        self.assertEqual(found(chained), ["4 `b.Popen`"])
        self.assertEqual(found("import subprocess\nsp = subprocess\nsp.DEVNULL\n"), [])
        annotated = "import subprocess\nfrom types import ModuleType\nsp: ModuleType = subprocess\nsp.run(['git'])\n"
        self.assertEqual(found(annotated), ["4 `sp.run`"])

    def test_a_stand_ins_attribute_named_subprocess_is_no_hit(self) -> None:
        fake = "from unittest.mock import Mock\nfake = Mock()\nfake.subprocess.run.assert_not_called()\n"
        self.assertEqual(found(fake), [])
        self.assertEqual(found("import fixtures\nfixtures.fake.subprocess.run.assert_not_called()\n"), [])

    def test_a_call_inside_an_annotation_hits_and_a_type_does_not(self) -> None:
        called = "import subprocess\nx: type(subprocess.run(['git'])) = 1\ny: subprocess.Popen | None = None\n"
        self.assertEqual(found(called), ["2 `subprocess.run`"])

    def test_the_tools_are_read_and_the_shared_way_is_not(self) -> None:
        # The files are stand-ins: the tree as it stands is the check's own run, through verify's harness step.
        direct = "import subprocess\nsubprocess.run(['git'])\n"
        tree = {launches.SHARED: direct, "tools/a.py": direct, "tools/b.py": "import launch\n", "docs/c.py": direct}
        tree["tools/d.pyw"] = tree["tools/e.PYW"] = direct
        with (
            mock.patch.object(launches, "files", return_value=sorted(tree)),
            mock.patch.object(launches, "read", side_effect=tree.__getitem__),
        ):
            hit = [(hit.path, hit.line) for hit in launches.launches()]
        self.assertEqual(hit, [("tools/a.py", 2), ("tools/d.pyw", 2), ("tools/e.PYW", 2)])


if __name__ == "__main__":
    unittest.main()
