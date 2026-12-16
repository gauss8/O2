"""The tests of tools/gatelog.py's reading and appending: a line of a log that is no record is passed over and said,
and records that several processes append at once each land whole on a line of their own.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test keeps its logs and its spool in a temporary folder that stands for the git directory and the worktree:
gatelog.log_dir and gatelog.ROOT are pointed there, and the sweep of every worktree's spool, which would start git
and move this checkout's spools, is stood in for where a test does not name the folder it sweeps. The real logs
are never read or written.
"""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import gatelog  # noqa: E402
import launch  # noqa: E402

MONTH = "2026-06"
# The processes that append at once, and the records each appends.
WRITERS, EACH = 8, 150
# One writer's process: it points the log at the folder it is given and appends its records one call at a time,
# each of a length of its own, as hook events of different sizes are.
WRITER = textwrap.dedent(
    """\
    import sys
    from pathlib import Path

    sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
    import gatelog
    from test_gatelog import written

    folder, me, each = Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
    # The spool too: a record the log refused must not reach this checkout's. No spool is swept, so one that
    # was refused is still there when the test looks.
    gatelog.log_dir = lambda: folder
    gatelog.ROOT = folder
    for i in range(each):
        gatelog._append([written(me, i)], gatelog.SESSIONS, [])
    """
)


def written(me: int, i: int) -> dict:
    """The record writer `me` appends `i`th, and the test expects to read back."""
    return {"at": "", "kind": "tool", "writer": me, "i": i, "pad": "x" * (200 + 37 * me + i % 50)}


def record(i: int, **more: object) -> dict:
    return {"at": f"{MONTH}-01T12:00:00+0000", "kind": "tool", "i": i, **more}


class Logs(unittest.TestCase):
    """A log folder and a worktree root of the test's own."""

    def setUp(self) -> None:
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        self.logs = self.folder / "git"
        self.root = self.folder / "worktree"
        self.logs.mkdir()
        self.root.mkdir()
        self.enterContext(mock.patch.object(gatelog, "log_dir", return_value=self.logs))
        self.enterContext(mock.patch.object(gatelog, "ROOT", self.root))

    def sessions(self) -> Path:
        return self.logs / gatelog.SESSIONS.format(month=MONTH)

    def read(self, name: str = gatelog.SESSIONS) -> tuple[list[dict], str]:
        """What entries() gives of one log, and what it said on stderr; no spool is swept."""
        said = io.StringIO()
        with mock.patch.object(gatelog, "_sweep"), contextlib.redirect_stderr(said):
            found = gatelog.entries(name)
        return found, said.getvalue()


class Reading(Logs):
    def test_a_torn_line_is_passed_over_and_said_with_its_file(self) -> None:
        # The shape of 2026-12-14's: the tail of a record alone on its line, among whole ones, with CRLF ends.
        lines = [json.dumps(record(0)), 'S/UNI/local/wt/85"}', json.dumps(record(1))]
        self.sessions().write_bytes("".join(line + "\r\n" for line in lines).encode())
        found, said = self.read()
        self.assertEqual([entry["i"] for entry in found], [0, 1])
        self.assertIn("passed over 1 line(s)", said)
        self.assertIn(str(self.sessions()), said)

    def test_a_line_of_json_that_is_no_record_is_passed_over_too(self) -> None:
        # A tail can parse, as a number or a string does, and is still no record a reader can ask a field of.
        lines = [json.dumps(record(0)), "85", '"85"', "[]", json.dumps(record(1))]
        self.sessions().write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        found, said = self.read()
        self.assertEqual([entry["i"] for entry in found], [0, 1])
        self.assertIn("passed over 3 line(s)", said)

    def test_a_blank_line_a_byte_that_is_not_utf8_and_a_nesting_too_deep_are_each_passed_over(self) -> None:
        bad = json.dumps(record(9, session="ab")).encode().replace(b'"ab"', b'"a\xffb"')
        lines = [json.dumps(record(0)).encode(), b"   ", bad, b"[" * 100_000, json.dumps(record(1)).encode()]
        self.sessions().write_bytes(b"".join(line + b"\n" for line in lines))
        found, said = self.read()
        self.assertEqual([entry["i"] for entry in found], [0, 1])
        self.assertIn("passed over 3 line(s)", said)

    def test_a_record_holding_a_unicode_line_separator_or_a_bare_cr_is_read_whole(self) -> None:
        # json.dumps writes neither, but a record written by another hand may hold U+2028 in a string as it is,
        # and a CR between tokens, which JSON allows.
        line = json.dumps(record(0, target="a b"), ensure_ascii=False).encode()
        self.sessions().write_bytes(line + b"\r\n" + b'{"i":\r1}\n')
        found, said = self.read()
        self.assertEqual([entry["i"] for entry in found], [0, 1])
        self.assertEqual(found[0]["target"], "a b")
        self.assertEqual(said, "")

    def test_each_file_says_its_own_count(self) -> None:
        later = self.logs / gatelog.SESSIONS.format(month="2026-07")
        self.sessions().write_text(json.dumps(record(0)) + "\n{\n", encoding="utf-8")
        later.write_bytes(b"\xff\xfe torn\n" + json.dumps(record(1)).encode() + b"\n")
        found, said = self.read()
        self.assertEqual([entry["i"] for entry in found], [0, 1])
        self.assertEqual(said.count("passed over 1 line(s)"), 2)
        self.assertIn(str(self.sessions()), said)
        self.assertIn(str(later), said)

    def test_a_whole_log_is_read_with_nothing_said(self) -> None:
        self.sessions().write_text("".join(json.dumps(record(i)) + "\n" for i in range(3)), encoding="utf-8")
        found, said = self.read()
        self.assertEqual(len(found), 3)
        self.assertEqual(said, "")


class Appending(Logs):
    def test_records_appended_at_once_by_several_processes_each_land_whole(self) -> None:
        writers = []
        # Each writer's errors go to a file of its own, read once it ends: on Windows a stream left to the writer
        # goes to a console no one sees, and a pipe read only after the end could fill and hold the writer.
        said = [self.enterContext(tempfile.TemporaryFile()) for _ in range(WRITERS)]
        try:
            for me in range(WRITERS):
                command = [sys.executable, "-c", WRITER, str(TOOLS), str(self.logs), str(me), str(EACH)]
                writers.append(launch.start(command, stdout=subprocess.DEVNULL, stderr=said[me]))
            for writer, errors in zip(writers, said, strict=False):
                code = writer.wait(timeout=120)
                errors.seek(0)
                self.assertEqual(code, 0, errors.read().decode("utf-8", errors="replace"))
        finally:
            # A writer that failed or hung must not go on writing into a folder the test is removing.
            for writer in writers:
                writer.kill()
                writer.wait()
        found, said = self.read()
        self.assertEqual(said, "", "a line was torn")
        self.assertFalse((self.logs / gatelog.SPOOL).exists(), "a record was refused by the log")
        landed = sorted(found, key=lambda entry: (entry["writer"], entry["i"]))
        self.assertEqual(landed, [written(me, i) for me in range(WRITERS) for i in range(EACH)])

    def test_a_record_the_log_refuses_waits_whole_in_the_spool_and_is_moved_in_whole(self) -> None:
        refused = self.folder / "gone"
        with mock.patch.object(gatelog, "log_dir", return_value=refused):
            gatelog._append([record(0), record(1, kind="verify")], gatelog.SESSIONS, [self.root])
        spool = self.root / gatelog.SPOOL
        self.assertEqual([json.loads(line)["i"] for line in spool.read_text(encoding="utf-8").splitlines()], [0, 1])
        gatelog._sweep([self.root])
        self.assertFalse(spool.exists())
        self.assertEqual([entry["i"] for entry in self.read()[0]], [0])
        self.assertEqual([entry["i"] for entry in self.read(gatelog.NAME)[0]], [1])


class Elsewhere(unittest.TestCase):
    """A worker's copy of a checkout logs to the folder dispatch.py names, and a process with none to its own."""

    def test_the_named_log_folder_wins_and_with_none_the_git_directory_is_the_log_folder(self) -> None:
        unwrapped = gatelog.log_dir.__wrapped__
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict("os.environ", {gatelog.LOGS: folder}):
            self.assertEqual(unwrapped(), Path(folder))
        with mock.patch.dict("os.environ", {gatelog.LOGS: ""}):
            self.assertEqual(unwrapped(), gatelog.common_dir(gatelog.ROOT))



class Light(unittest.TestCase):
    def test_a_hook_event_loads_neither_subprocess_nor_the_shared_way(self) -> None:
        # tools/hook.py's import of this module, in a process of its own, as a hook event makes it.
        asked = f"import sys; sys.path.insert(0, {str(TOOLS)!r}); import gatelog; "
        asked += "print(sorted(name for name in ('subprocess', 'launch') if name in sys.modules))"
        done = launch.run([sys.executable, "-c", asked], capture_output=True, text=True, check=True)
        self.assertEqual(done.stdout.strip(), "[]")



class Shared(unittest.TestCase):
    def test_the_shared_way_is_this_checkouts_whatever_else_is_on_the_path(self) -> None:
        # A module of the same name earlier on the path, as one installed elsewhere would be.
        other = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (other / "launch.py").write_text("WHOSE = 'another'\n", encoding="utf-8")
        with mock.patch.dict(sys.modules), mock.patch.object(sys, "path", [str(other), *sys.path]):
            sys.modules.pop("launch", None)
            found = gatelog._launch()
        self.assertEqual(Path(found.__file__).resolve(), TOOLS / "check" / "launch.py")


if __name__ == "__main__":
    unittest.main()
