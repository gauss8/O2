"""The tests of tools/gatelog.py's reading and appending: a line of a log that is no record is passed over and said,
each record is found again by the bytes of its line, and records that several processes append at once each land
whole on a line of their own.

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
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import dispatch  # noqa: E402
import doctor  # noqa: E402
import gatelog  # noqa: E402
import land  # noqa: E402
import launch  # noqa: E402
import review  # noqa: E402

MONTH = "2026-06"
AT = f"{MONTH}-01T12:00:00+0000"
# What a damaged line holds, which no reader may print.
SECRET = "the-prompt-that-must-not-be-printed"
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


class Ranges(unittest.TestCase):
    """`located()` (#270): what `parsed()` gives, each record with the bytes of its line, so that a reader which
    keeps two numbers can open one record of a log and no other."""

    # Each line without its LF, and the `i` of the record it holds, or None when it is no record.
    LINES = (
        (b'{"i": 0}', 0),
        (b'{"i": 1}\r', 1),  # a CRLF end: the CR is the line's
        (b"", None),
        (b"[1]", None),
        ('{"i": 2, "target": "a\u2028b"}'.encode(), 2),
        (b"\xff\xfe torn", None),
        (b'{"i":\r3}', 3),
        (b'{"i": 9, "t": NaN}', None),
        (b'{"i": 4, "at": "cut', None),
        (b'{"i": 5}', 5),
    )

    def held(self, data: bytes) -> list[int]:
        """The `i` of each record `located()` finds in `data`, once each range is seen to hold its record alone."""
        found, rejected = gatelog.located(data)
        self.assertEqual(([entry for _, _, entry in found], rejected), gatelog.parsed(data))
        for start, stop, entry in found:
            self.assertEqual(gatelog.parsed(data[start:stop]), ([entry], 0))
            self.assertNotIn(b"\n", data[start:stop])
            self.assertTrue(start == 0 or data[start - 1 : start] == b"\n", "a range starts inside a line")
            self.assertIn(data[stop : stop + 1], (b"\n", b""), "a range stops inside a line")
        self.assertEqual([start for start, _, _ in found], sorted(start for start, _, _ in found))
        return [entry["i"] for _, _, entry in found]

    def test_each_record_is_recovered_by_its_range_in_order_with_the_count_of_lines_that_are_none(self) -> None:
        data = b"".join(line + b"\n" for line, _ in self.LINES)
        self.assertEqual(self.held(data), [0, 1, 2, 3, 5])
        self.assertEqual(gatelog.located(data)[1], 5)
        # The ranges alone, read from a file as a reader that kept them would.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "log.jsonl"
            path.write_bytes(data)
            with path.open("rb") as log:
                for start, stop, entry in gatelog.located(data)[0]:
                    log.seek(start)
                    self.assertEqual(gatelog.parsed(log.read(stop - start)), ([entry], 0))

    def test_a_last_line_with_no_end_is_a_line_and_nothing_after_the_last_lf_is_none(self) -> None:
        whole = b'{"i": 0}\n{"i": 1}'
        self.assertEqual(self.held(whole), [0, 1])
        self.assertEqual(gatelog.located(whole)[0][-1][:2], (9, len(whole)))
        torn = b'{"i": 0}\n{"i": 1, "at": "cu'
        self.assertEqual(self.held(torn), [0])
        self.assertEqual(gatelog.located(torn)[1], 1)
        for data in (b"", b'{"i": 0}\n'):
            with self.subTest(data):
                self.assertEqual(gatelog.located(data)[1], 0)
                self.assertEqual(self.held(data), [0] if data else [])
        # An empty line before the end is a line, and no record.
        self.assertEqual(gatelog.located(b"\n"), ([], 1))


class EveryReader(Logs):
    """The one reader behind each entry point (#232): the same damaged file gives each the same records, in order."""

    def setUp(self) -> None:
        super().setUp()
        self.now = time.time()
        self.month = time.strftime("%Y-%m", time.localtime(self.now))

    def damaged(self) -> bytes:
        """Five good records, one each with an LF end, a CRLF end, U+2028 in a string as it is, a bare CR between
        tokens, and a last one with no end; between them a line that is not UTF-8, a torn line and a line whose NaN is
        no JSON, each holding SECRET, which no diagnostic may print."""

        def good(i: int) -> dict:
            # The fields every reader asks of a record: land.py's, doctor.py's and a session record's.
            return record(i, t=self.now - 60 + i, tool="claude", session=f"s{i}", pr=1, review="r", vendor=f"v{i}")

        def line(i: int, **more: object) -> bytes:
            return json.dumps(good(i) | more, ensure_ascii=False).encode()

        return b"".join(
            [
                line(0) + b"\n",
                line(1) + b"\r\n",
                b'{"secret": "' + SECRET.encode() + b'\xff"}\n',
                line(2, target="a b") + b"\n",
                b'{"i": 3, "secret": "' + SECRET.encode() + b'", "at": "cut\n',
                line(3).replace(b", ", b",\r", 1) + b"\n",
                b'{"i": 9, "t": NaN, "secret": "' + SECRET.encode() + b'"}\n',
                line(4),
            ]
        )

    def through(self, name: str, read: Callable[[], object]) -> tuple[object, str]:
        """What `read` gives with the damaged file at `name` in the log folder, and what it said on stderr."""
        path = self.logs / name
        path.write_bytes(self.damaged())
        said = io.StringIO()
        with mock.patch.object(gatelog, "_sweep"), contextlib.redirect_stderr(said):
            found = read()
        path.unlink()
        self.assertIn(f"passed over 3 line(s) of {path} that are no record", said.getvalue())
        self.assertNotIn(SECRET, said.getvalue())
        return found, said.getvalue()

    def test_each_entry_point_keeps_the_same_records_in_order_and_says_the_file_and_count(self) -> None:
        # Each file, how it is read, and the name its reader says on stderr: review.py reads through dispatch.py.
        names = [
            (gatelog.SESSIONS.format(month=MONTH), lambda: gatelog.entries(gatelog.SESSIONS), "gatelog"),
            (dispatch.NAME.format(month=MONTH), dispatch.entries, "dispatch"),
            (review.LOG.format(month=MONTH), review.entries, "dispatch"),
        ]
        for name, read, reader in names:
            with self.subTest(name):
                found, said = self.through(name, read)
                self.assertEqual([entry["i"] for entry in found], [0, 1, 2, 3, 4])
                self.assertEqual(found[2]["target"], "a b")
                self.assertTrue(said.startswith(f"{reader}: "), said)

    def test_land_keeps_what_it_posted_from_the_same_records(self) -> None:
        found, said = self.through(land.POSTED, land.posted)
        self.assertEqual(found, {(1, "r", f"v{i}") for i in range(5)})
        self.assertTrue(said.startswith("land: "), said)

    def test_doctor_reads_the_same_sessions_from_a_months_log(self) -> None:
        with mock.patch.object(doctor, "worktrees", return_value=[]):
            found, said = self.through(gatelog.SESSIONS.format(month=self.month), lambda: doctor.recent(self.now))
        self.assertEqual(sorted(session for _, session in found), [f"s{i}" for i in range(5)])
        self.assertTrue(said.startswith("doctor: "), said)

    def test_a_file_that_is_not_there_is_none_and_one_that_cannot_be_read_is_the_callers(self) -> None:
        self.assertEqual(gatelog.read([self.logs / "absent.jsonl"], "t"), [])
        with self.assertRaises(OSError):
            gatelog.read([self.logs], "t")  # a folder: read_bytes fails, and not because it is missing


class Linking(unittest.TestCase):
    """Records joined by their ids alone (#232): never by their times, which here are all one."""

    def test_two_workers_of_one_session_stay_apart_and_a_workers_record_with_no_id_joins_none(self) -> None:
        a = record(0, session="s1", worker=True, dispatch_id="a" * 32)
        b = record(1, session="s1", worker=True, dispatch_id="b" * 32)
        lost = record(2, session="s1", worker=True)
        lead = record(3, session="s1", worker=False, agent="x")
        a2 = record(4, session="s1", worker=True, dispatch_id="a" * 32)
        by_id, orphans, rest = gatelog.by_run([a, b, lost, lead, a2])
        self.assertEqual(by_id, {"a" * 32: [a, a2], "b" * 32: [b]})
        self.assertEqual((orphans, rest), ([lost], [lead]))

    def gate_log(self) -> list[dict]:
        def run(kind: str, made: str, **more: object) -> dict:
            facts = {"rules": ["r"]} if kind == "check" else {}
            facts |= {"at": AT, "kind": kind, "run": made, "result": "pass", "tool": "claude", "tree": made}
            return facts | more

        def hit(made: str, line: int = 1) -> dict:
            return {"at": AT, "kind": "hit", "run": made, "rule": "r", "path": "p", "line": line}

        twice = run("check", "c3", parent="v1", hits=1)
        return [
            run("verify", "v1"),
            # Each hit to its own check, and each check to its verify.
            run("check", "c1", parent="v1", result="fail", hits=2),
            hit("c1", 1),
            hit("c1", 2),
            run("check", "c2", parent="v1", hits=0),  # passed: no hit, and still listed
            hit(""),  # names no run, as tools/issue.py logs its hits
            hit("gone"),  # names a run no record has
            twice,
            hit("c3"),
            dict(twice),  # moved in twice by a sweep: one record (Tyler, 2026-12-18)
            run("check", "c4", parent="v1", hits=1),
            run("check", "c4", parent="v1", result="fail", hits=1),  # two that differ: the link is ambiguous
            hit("c4"),
            run("check", "c5", parent="", hits=0),  # from the command line: no parent
            run("check", "c6", parent="v9", hits=0),  # its verify left no record
            run("verify", "v2", result="pass"),
            run("verify", "v2", result="fail"),
            run("check", "c7", parent="v2", hits=0),
            run("check", "c8", parent="v1", result="fail", hits=2),  # one of its hits was lost
            hit("c8"),
        ]

    def test_each_hit_links_to_its_check_and_each_check_to_its_verify_and_each_gap_says_why(self) -> None:
        log = self.gate_log()
        joined = gatelog.links(log)
        made = [check["run"] for check in joined.checks]
        self.assertEqual(made, ["c1", "c2", "c3", "c4", "c4", "c5", "c6", "c7", "c8"])
        hits = {check["run"] + str(place): [hit["line"] for hit in joined.hits_of[place]] for place, check in
                enumerate(joined.checks)}  # fmt: skip
        self.assertEqual(hits["c10"], [1, 2])
        self.assertEqual(hits["c21"], [])
        self.assertEqual(hits["c32"], [1])
        self.assertEqual((hits["c43"], hits["c44"]), ([], []))
        self.assertEqual(hits["c88"], [1])
        pairs = zip(joined.verify_of, joined.unparented, strict=True)
        parents = [verify["run"] if verify else why for verify, why in pairs]
        no, none, two = gatelog.NO_ID, gatelog.NO_RECORD, gatelog.TWO_RECORDS
        self.assertEqual(parents, ["v1", "v1", "v1", "v1", "v1", no, none, two, "v1"])
        self.assertEqual([(hit["run"], why) for hit, why in joined.unlinked], [("", no), ("gone", none), ("c4", two)])
        # c4's two records are ambiguous, so neither is judged short of the hit that names their id.
        self.assertEqual([joined.checks[place]["run"] for place in joined.short], ["c8"])

    def test_the_tally_prints_each_gap_beside_the_rules(self) -> None:
        said = io.StringIO()
        with mock.patch.object(gatelog, "entries", return_value=self.gate_log()), contextlib.redirect_stdout(said):
            self.assertEqual(gatelog.tally(), 0)
        printed = said.getvalue()
        # Nine check runs: c3's record moved in twice counts once.
        self.assertRegex(printed, r"(?m)^r +9 +5 +7  2026-06-01$")
        for line in (
            "1 hit(s) name no run",
            "1 hit(s) name a check run that no record has.",
            "1 hit(s) name a check run that two different records have.",
            "1 check run(s) count a number of hits other than the hits that name them.",
            "1 check run(s) name a verify run that no record has.",
            "1 check run(s) name a verify run that two different records have.",
        ):
            self.assertIn(line, printed)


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
        asked += "print(sorted(name for name in ('subprocess', 'launch', 'dataclasses') if name in sys.modules))"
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
