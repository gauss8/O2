"""The tests of tools/doctor.py's parallel view (#318): what it shows of two worktrees, what a refresh marks and
clears, and how it reads a cache that is busy, missing, damaged or shared by two runs at once.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test builds a scratch repository with two worktrees, `local/wt/1` and `local/wt/2`, whose origin/main is a ref
set by hand: nothing is fetched. Its logs and the cache are in a temporary folder that stands for the git
directory, and GitHub is stood in for by a mock of doctor.github(). The real logs, the real cache and GitHub are
never read or written.

Each test runs in a process of its own (`tooltest.alone()`): it builds its own repository, with worktrees whose
`.git` files name it by its whole path, so no seed can be copied for it, and nearly all its time is git's start-up.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import doctor  # noqa: E402
import gatelog  # noqa: E402
import launch  # noqa: E402
import tooltest  # noqa: E402

LOG = gatelog.SESSIONS.format(month="2026-12")
OPEN = {"state": "OPEN", "blocked_by": [[5, "OPEN"]]}
# One run of the view in a process of its own, pointed at the scratch repository and logs it is given.
RUNNER = textwrap.dedent(
    """\
    import sys
    from pathlib import Path

    sys.path[:0] = [sys.argv[1], sys.argv[1] + "/check"]
    import doctor
    import gatelog

    gatelog.log_dir = lambda: Path(sys.argv[3])
    doctor.ROOT = Path(sys.argv[2])
    doctor.github = lambda number: None
    sys.exit(doctor.parallel(False, now=float(sys.argv[4])))
    """
)


def run_git(cwd: Path, *args: str) -> str:
    done = launch.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=True)
    return done.stdout


def body(output: str) -> list[str]:
    """The view's lines but its first, which gives the time git was read, and its last, which says how it read; and
    each blocker line without the time GitHub answered, which differs between two runs that each asked it."""
    return [line.split(", as GitHub said")[0] for line in output.splitlines()[1:-1]]


class View(unittest.TestCase):
    def setUp(self) -> None:
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        self.repo, self.logs = folder / "repo", folder / "logs"
        self.repo.mkdir()
        self.logs.mkdir()
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.enterContext(mock.patch.dict(os.environ, env, clear=True))
        run_git(self.repo, "init", "-q", "-b", "main")
        run_git(self.repo, "config", "user.email", "test@example.invalid")
        run_git(self.repo, "config", "user.name", "test")
        (self.repo / ".gitignore").write_text("local/\n", encoding="utf-8")
        for name in ("a.txt", "b.txt", "c.txt"):
            (self.repo / name).write_text("".join(f"line {n}\n" for n in range(1, 201)), encoding="utf-8")
        run_git(self.repo, "add", "-A")
        run_git(self.repo, "commit", "-q", "-m", "start")
        run_git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.wt = {}
        for number in (1, 2):
            run_git(self.repo, "worktree", "add", "-q", f"local/wt/{number}", "-b", f"{number}-work", "--no-track",
                    "origin/main")
            self.wt[number] = self.repo / "local" / "wt" / str(number)
        self.now = time.time() + 1
        # The worktrees were made before any record a test writes.
        for tree in self.wt.values():
            os.utime(tree / ".git", (self.now - 100_000, self.now - 100_000))
        self.enterContext(mock.patch.object(doctor, "ROOT", self.repo))
        self.enterContext(mock.patch.object(gatelog, "log_dir", lambda: self.logs))
        self.github = self.enterContext(mock.patch.object(doctor, "github", return_value=OPEN))

    def edit(self, number: int, name: str, line: int, text: str = "changed") -> None:
        path = self.wt[number] / name
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        lines[line - 1] = f"{text}\n"
        path.write_text("".join(lines), encoding="utf-8")

    def record(self, at: float, **fields: object) -> dict:
        entry = {"t": at, "source": "hook", "tool": "claude", "worker": False, "session": "S", "agent": "",
                 "agent_type": "", "model": "", "kind": "tool", "phase": "end", "worktree": str(self.repo)}
        return entry | fields

    def log(self, *entries: dict, name: str = LOG, end: str = "\n") -> None:
        with (self.logs / name).open("a", encoding="utf-8", newline="") as file:
            file.write("".join(json.dumps(entry) + "\n" for entry in entries).removesuffix("\n") + end)

    def lead(self, number: int, at: float, agent: str = "L1", **fields: object) -> dict:
        return self.record(at, agent=agent, agent_type="lead", model="m", target_worktree=str(self.wt[number]),
                           **fields)

    def view(self, network: bool = True, now: float | None = None, direct: bool = False) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = doctor.parallel(network, now=self.now if now is None else now, direct=direct)
        return code, out.getvalue()

    def cache(self) -> sqlite3.Connection:
        return contextlib.closing(sqlite3.connect(self.logs / doctor.PARALLEL))

    def block(self, output: str, title: str) -> list[str]:
        lines = output.splitlines()
        start = lines.index(f"== {title}") + 1
        stop = next(at for at in range(start, len(lines)) if lines[at].startswith("=="))
        return lines[start:stop]


class Shows(View):
    def test_two_worktrees(self) -> None:
        """Each block has its issue, branch, agent, blockers, claims and touched paths, with when each was observed;
        a shared path is disjoint or overlapping by its lines, and a path one worktree touches is not shared."""
        self.edit(1, "a.txt", 10)
        self.edit(2, "a.txt", 150)
        self.edit(1, "b.txt", 20, "one")
        self.edit(2, "b.txt", 20, "two")
        self.edit(1, "c.txt", 5)
        (self.wt[1] / "new.txt").write_text("x\n", encoding="utf-8")
        (self.wt[2] / "new.txt").write_text("y\n", encoding="utf-8")
        self.log(self.lead(1, self.now - 60), self.lead(2, self.now - 30, agent="L2"))
        code, output = self.view()
        self.assertEqual(code, 0)
        self.assertNotIn("!!", output)
        one = self.block(output, "#1 local/wt/1")
        self.assertRegex(one[0], r"^   branch: 1-work, which left origin/main at [0-9a-f]{7}$")
        self.assertEqual(one[1], f"   agent: claude lead (m), live, last seen {doctor.clock(self.now - 60)}")
        self.assertRegex(one[2], r"^   blocked by: #5 \(open\), as GitHub said at \d{4}-\d\d-\d\d \d\d:\d\d$")
        self.assertEqual(one[3], "   claims: none recorded (no claim store yet: #106)")
        self.assertEqual(one[4], "   touched: 4 paths: a.txt (M), b.txt (M), c.txt (M), new.txt (?)")
        self.assertRegex(output.splitlines()[0], r"^== parallel: git read at \d{4}-\d\d-\d\d \d\d:\d\d$")
        shared = self.block(output, "shared paths")
        self.assertEqual(
            shared,
            [
                "   a.txt: disjoint edits in #1 local/wt/1 and #2 local/wt/2",
                "-- b.txt: overlapping, or not known to be disjoint, in #1 local/wt/1 and #2 local/wt/2",
                "-- new.txt: overlapping, or not known to be disjoint, in #1 local/wt/1 and #2 local/wt/2",
            ],
        )
        self.assertEqual(self.github.call_count, 2)

    def test_lines_that_touch(self) -> None:
        """Lines a line apart touch, an insertion touches the lines either side, and a deletion is read by the
        fork's own line numbers: none of those is disjoint."""
        self.assertTrue(doctor.apart([(10, 10)], [(150, 150)]))
        self.assertFalse(doctor.apart([(10, 10)], [(11, 11)]))
        self.assertFalse(doctor.apart([(10.5, 10.5)], [(10.5, 10.5)]))
        self.assertFalse(doctor.apart([(10.5, 10.5)], [(11, 11)]))
        self.assertTrue(doctor.apart([(10.5, 10.5)], [(13, 13)]))
        path = self.wt[1] / "a.txt"
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        path.write_text("".join(lines[50:99] + ["changed\n"] + lines[100:]), encoding="utf-8")
        self.edit(2, "a.txt", 100)
        _, output = self.view(network=False)
        self.assertIn("-- a.txt: overlapping, or not known to be disjoint", output)
        fork = run_git(self.repo, "rev-parse", "HEAD").strip()
        self.assertEqual(doctor.hunks(self.wt[1], fork, "a.txt"), [(1, 50), (100, 100)])

    def test_a_path_git_would_quote(self) -> None:
        """A path with a letter git quotes is read whole, and its edits in two worktrees at one line overlap."""
        for number in (1, 2):
            (self.wt[number] / "é.txt").write_text(f"{number}\n", encoding="utf-8")
        run_git(self.wt[1], "add", "é.txt")
        _, output = self.view(network=False)
        self.assertIn("-- é.txt: overlapping, or not known to be disjoint", output)
        self.assertIn("é.txt (A)", output)

    def test_main_worktree_by_aimed_calls(self) -> None:
        """Every agent works from the main worktree, so it lists only an agent whose call aimed at a path there."""
        self.log(self.lead(1, self.now - 10), self.record(self.now - 5, session="M"))
        _, output = self.view(network=False)
        self.assertEqual(
            self.block(output, "the main worktree")[1],
            "-- no agent observed: no record names this worktree since it was made",
        )
        self.log(self.record(self.now - 4, session="M", target_worktree=str(self.repo)))
        _, output = self.view(network=False)
        self.assertIn("   agent: claude session, live", "\n".join(self.block(output, "the main worktree")))

    def test_type_from_another_record(self) -> None:
        """An agent's type is taken from any record of it, as from a subagent's start that names no worktree of
        its own."""
        start = self.record(self.now - 20, tool="gemini", agent="A", agent_type="builder", kind="subagent",
                            phase="start")
        call = self.record(self.now - 10, tool="gemini", agent="A", target_worktree=str(self.wt[1]))
        self.log(start, call)
        _, output = self.view(network=False)
        self.assertIn("   agent: gemini builder, live", output)

    def test_a_worktree_made_again(self) -> None:
        """Records older than a linked worktree's `.git` are of a worktree that had its folder before."""
        self.log(self.lead(1, self.now - 100))
        os.utime(self.wt[1] / ".git", (self.now - 50, self.now - 50))
        _, output = self.view(network=False)
        self.assertIn("-- no agent observed", "\n".join(self.block(output, "#1 local/wt/1")))


class Marks(View):
    def test_an_ended_or_quiet_agent_keeps_the_assignment(self) -> None:
        """A session's end ends it and its subagents; a quiet one is quiet; neither frees the issue or its paths."""
        self.edit(1, "a.txt", 10)
        self.edit(2, "a.txt", 11)
        end = self.record(self.now - 30, kind="session", phase="end")
        self.log(self.lead(1, self.now - 60), self.lead(2, self.now - 1000, agent="L2", session="T"), end)
        _, output = self.view(network=False)
        one, two = self.block(output, "#1 local/wt/1"), self.block(output, "#2 local/wt/2")
        self.assertEqual(one[1], f"-- agent: claude lead (m), ended with its session at {doctor.clock(self.now - 30)}")
        self.assertEqual(two[1], f"-- agent: claude lead (m), quiet since {doctor.clock(self.now - 1000)}")
        self.assertIn("   touched: 1 path: a.txt (M)", one)
        self.assertIn("   touched: 1 path: a.txt (M)", two)
        self.assertIn("-- a.txt: overlapping", output)
        # A subagent's own end, and its start again after it: a lead that returned and was resumed is live.
        self.log(
            self.lead(2, self.now - 20, agent="L2", session="T", kind="subagent", phase="end"),
            self.lead(2, self.now - 10, agent="L2", session="T", kind="subagent", phase="start"),
        )
        _, output = self.view(network=False)
        self.assertIn("live", self.block(output, "#2 local/wt/2")[1])

    def test_a_removed_worktree_is_cleared(self) -> None:
        self.log(self.lead(1, self.now - 60), self.lead(2, self.now - 60, agent="L2"))
        self.view()
        run_git(self.repo, "worktree", "remove", "--force", "local/wt/2")
        _, output = self.view()
        self.assertNotIn("local/wt/2", output)
        self.assertIn("== #1 local/wt/1", output)
        with self.cache() as db:
            folders = {row[0] for row in db.execute("SELECT worktree FROM seen")}
            issues = {row[0] for row in db.execute("SELECT issue FROM blockers")}
        self.assertNotIn(doctor.folder_key(str(self.wt[2])), folders)
        self.assertIn(doctor.folder_key(str(self.wt[1])), folders)
        self.assertEqual(issues, {1})

    def test_a_failed_listing_clears_nothing(self) -> None:
        self.log(self.lead(1, self.now - 60))
        self.view()
        real = doctor.git

        def refusing(*args: str, cwd: Path | None = None) -> str | None:
            return None if args[:2] == ("worktree", "list") else real(*args, cwd=cwd)

        with mock.patch.object(doctor, "git", refusing):
            code, output = self.view()
        self.assertEqual(code, 0)
        self.assertIn("-- git could not list the worktrees", output)
        _, output = self.view()
        self.assertIn("   agent: claude lead (m), live", output)

    def test_stale_and_unknown_github(self) -> None:
        self.view()
        with self.cache() as db:
            db.execute(f"UPDATE blockers SET fetched = fetched - {2 * doctor.LIVE}")
            db.commit()
        self.github.return_value = None
        _, output = self.view()
        self.assertRegex(output, r"-- blocked by: #5 \(open\), as GitHub said at [^\n]*: stale")
        (self.logs / doctor.PARALLEL).unlink()
        _, output = self.view()
        self.assertIn("-- blocked by: unknown, GitHub has not answered", output)
        self.github.reset_mock()
        _, output = self.view(network=False)
        self.github.assert_not_called()
        self.assertIn("-- blocked by: unknown, GitHub was not asked: --no-fetch", output)

    def test_a_closed_issue_is_said(self) -> None:
        self.github.return_value = {"state": "CLOSED", "blocked_by": []}
        _, output = self.view()
        self.assertIn("   blocked by: none, as GitHub said at", output)
        self.assertIn("-- #1 is closed on GitHub", output)


class Cache(View):
    def test_new_lines_and_a_rewritten_log(self) -> None:
        """An appended line is read on the next run, a last line with no LF is read and not kept, and a log written
        over is read again from its start."""
        self.log(self.lead(1, self.now - 60))
        self.view(network=False)
        self.log(self.lead(2, self.now - 50, agent="L2"), end="")
        _, output = self.view(network=False)
        self.assertIn("live", self.block(output, "#2 local/wt/2")[1])
        with self.cache() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM agents WHERE agent = 'L2'").fetchone()[0], 0)
        (self.logs / LOG).write_text(json.dumps(self.lead(2, self.now - 40, agent="L3")) + "\n", encoding="utf-8")
        _, output = self.view(network=False)
        self.assertIn("-- no agent observed", "\n".join(self.block(output, "#1 local/wt/1")))

    def test_a_spool_is_read_and_left(self) -> None:
        spool = self.wt[1] / gatelog.SPOOL
        spool.parent.mkdir(parents=True, exist_ok=True)
        spool.write_text(json.dumps(self.lead(1, self.now - 5)) + "\n", encoding="utf-8")
        _, output = self.view(network=False)
        self.assertIn("   agent: claude lead (m), live", output)
        self.assertTrue(spool.read_text(encoding="utf-8"))

    def test_busy_missing_and_damaged(self) -> None:
        """A cache another run holds, a deleted one and one that is no database give the same lines, and the held
        one keeps what GitHub last said."""
        self.log(self.lead(1, self.now - 60))
        _, first = self.view()
        holder = sqlite3.connect(self.logs / doctor.PARALLEL, isolation_level=None)
        holder.execute("BEGIN IMMEDIATE")
        try:
            _, held = self.view(network=False)
        finally:
            holder.execute("ROLLBACK")
            holder.close()
        self.assertEqual(body(held), body(first))
        self.assertTrue(held.splitlines()[-1].endswith("read directly: another run held the cache"))
        (self.logs / doctor.PARALLEL).unlink()
        _, missing = self.view()
        self.assertEqual(body(missing), body(first))
        (self.logs / doctor.PARALLEL).write_bytes(b"no database " * 1000)
        _, damaged = self.view()
        self.assertEqual(body(damaged), body(first))
        self.assertTrue(damaged.splitlines()[-1].endswith("; read through the cache"))
        _, direct = self.view(direct=True)
        self.assertEqual(body(direct), body(first))
        self.assertTrue(direct.splitlines()[-1].endswith("; read directly"))

    def test_another_stamp_is_made_again(self) -> None:
        self.view(network=False)
        with self.cache() as db:
            db.execute("UPDATE made SET stamp = 'other'")
            db.commit()
        self.view(network=False)
        with self.cache() as db:
            self.assertEqual(db.execute("SELECT stamp FROM made").fetchall(), [(doctor._parallel_stamp(),)])

    def test_two_runs_at_once(self) -> None:
        self.edit(1, "a.txt", 10)
        # Enough lines that one run's refresh is still under way when the other begins.
        self.log(*(self.lead(1, self.now - 60 + n / 100, agent=f"A{n}") for n in range(2000)))
        args = [sys.executable, "-c", RUNNER, str(TOOLS), str(self.repo), str(self.logs), str(self.now)]
        piped = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True, "encoding": "utf-8"}
        runs = [launch.start(args, **piped) for _ in range(2)]
        outputs = [run.communicate(timeout=120)[0] for run in runs]
        self.assertEqual([run.returncode for run in runs], [0, 0])
        self.assertEqual(body(outputs[0]), body(outputs[1]))
        self.assertIn("   touched: 1 path: a.txt (M)", outputs[0])


class Repairs(View):
    """The review's findings on the first build, a case each, as the build report names them."""

    def test_a_log_written_over_at_its_own_length(self) -> None:
        """Findings 1 and 3: a log written over with other records of the same length is read again and kept."""
        self.log(self.lead(1, self.now - 60, agent="A1"))
        self.view(network=False)
        # Finding 31: bytes, so that no newline is translated and the length is the file's own.
        same = (json.dumps(self.lead(2, self.now - 60, agent="A2")) + "\n").encode("utf-8")
        self.assertEqual(len(same), (self.logs / LOG).stat().st_size)
        (self.logs / LOG).write_bytes(same)
        self.assertEqual(len(same), (self.logs / LOG).stat().st_size)
        _, output = self.view(network=False)
        self.assertIn("live", self.block(output, "#2 local/wt/2")[1])
        _, again = self.view(network=False)
        self.assertIn("live", self.block(again, "#2 local/wt/2")[1])

    def test_answers_under_another_stamp_are_asked_again(self) -> None:
        """Findings 2 and 13: a fresh answer in a cache made by other code does not stop GitHub being asked."""
        self.view()
        with self.cache() as db:
            db.execute("UPDATE made SET stamp = 'other'")
            db.commit()
        self.github.reset_mock()
        _, output = self.view()
        self.assertEqual(self.github.call_count, 2)
        self.assertNotIn("unknown", output)

    def test_a_worktree_made_after_the_listing(self) -> None:
        """Finding 4: a worktree recorded after git listed the worktrees keeps its rows, though the listing lacked
        it; one recorded only before the listing loses them."""
        self.log(self.lead(2, self.now - 60, agent="old"))
        entries = doctor.worktrees()
        main = Path(entries[0]["worktree"]).resolve()
        listed = [doctor.Worktree(entry, main) for entry in entries if not entry["worktree"].endswith("wt/2")]
        doctor.observe(listed, False, listed_at=self.now - 30)
        self.log(self.lead(2, self.now - 10, agent="new"))
        doctor.observe(listed, False, listed_at=self.now - 30)
        with self.cache() as db:
            agents = {row[0] for row in db.execute("SELECT agent FROM seen WHERE worktree = ?",
                                                   (doctor.folder_key(str(self.wt[2])),))}
        self.assertEqual(agents, {"new"})

    def test_a_staged_change_undone_in_the_file(self) -> None:
        """Finding 5: a change staged and then undone in the file is still touched."""
        self.edit(1, "a.txt", 10)
        run_git(self.wt[1], "add", "a.txt")
        (self.wt[1] / "a.txt").write_bytes((self.repo / "a.txt").read_bytes())
        self.assertEqual(run_git(self.wt[1], "diff", "--name-only", "HEAD"), "")
        self.edit(2, "a.txt", 10)
        _, output = self.view(network=False)
        self.assertIn("-- a.txt: overlapping", output)

    def test_paths_git_cannot_give(self) -> None:
        """Finding 7: when git cannot say what differs in a worktree, no line says that no path is shared."""
        real = doctor.touched
        def unknown(folder: Path, fork: str) -> dict[str, str] | None:
            return None if "wt" in Path(folder).parts else real(folder, fork)

        with mock.patch.object(doctor, "touched", unknown):
            _, output = self.view(network=False)
        self.assertNotIn("no path is touched in two worktrees", output)
        self.assertIn("-- not known for #1 local/wt/1, #2 local/wt/2: git could not say what differs there", output)

    def test_the_later_answer_stays(self) -> None:
        """Findings 14 and 15: each answer keeps the time it came, and an older one never replaces a newer."""
        self.view()
        with self.cache() as db:
            kept = dict(db.execute("SELECT issue, fetched FROM blockers").fetchall())
        stamp = doctor._parallel_stamp()
        with mock.patch.object(doctor, "_cached_fetches", return_value={}), \
             mock.patch.object(doctor, "_asked", return_value=({"state": "CLOSED", "blocked_by": []}, 1.0)):
            self.view()
        with self.cache() as db:
            self.assertEqual(dict(db.execute("SELECT issue, fetched FROM blockers").fetchall()), kept)
            self.assertEqual(db.execute("SELECT stamp FROM made").fetchall(), [(stamp,)])

    def test_a_session_that_went_on(self) -> None:
        """Finding 16: a session with records past its end has not ended, so its subagent has not ended with it."""
        end = self.record(self.now - 30, kind="session", phase="end")
        self.log(self.lead(1, self.now - 60), end, self.record(self.now - 5))
        _, output = self.view(network=False)
        self.assertIn("   agent: claude lead (m), live", output)
        self.log(self.lead(1, self.now - 2000), name="o2-session-2026-11.jsonl")
        _, quiet = self.view(network=False, now=self.now + 2 * doctor.LIVE)
        self.assertIn("-- agent: claude lead (m), quiet since", quiet)

    def test_the_newest_are_listed(self) -> None:
        """Finding 17: of the agents neither live nor counted, the newest are listed, whatever their type."""
        old = [self.lead(1, self.now - 3000 + n, agent=f"old{n}") for n in range(3)]
        builder = self.record(self.now - 1000, agent="B", agent_type="builder", target_worktree=str(self.wt[1]))
        self.log(*old, builder)
        _, output = self.view(network=False)
        self.assertEqual(self.block(output, "#1 local/wt/1")[1].split(",")[0], "-- agent: claude builder")

    def test_an_answer_that_does_not_read(self) -> None:
        """Finding 18: a kept answer that is no JSON is no answer."""
        self.view()
        with self.cache() as db:
            db.execute("UPDATE blockers SET answer = 'not json'")
            db.commit()
        with mock.patch.object(doctor, "_cached_fetches", return_value={1: self.now, 2: self.now}):
            code, output = self.view()
        self.assertEqual(code, 0)
        self.assertIn("-- blocked by: unknown", output)

    def test_a_time_no_calendar_holds(self) -> None:
        """Finding 19: a record's time past any calendar is printed as seconds, and the view goes on."""
        self.assertEqual(doctor.clock(1e100), f"{1e100:.0f} s after the epoch")
        self.log(self.lead(1, 1e100))
        code, _ = self.view(network=False)
        self.assertEqual(code, 0)


class SecondReading(View):
    """The review's findings on its second reading, a case each, as the build report names them."""

    def test_a_staged_edit_beside_a_working_one(self) -> None:
        """Finding 20: the index's edit counts beside the working tree's when edits are compared."""
        self.edit(1, "a.txt", 10)
        run_git(self.wt[1], "add", "a.txt")
        (self.wt[1] / "a.txt").write_bytes((self.repo / "a.txt").read_bytes())
        self.edit(1, "a.txt", 150)
        self.edit(2, "a.txt", 10)
        _, output = self.view(network=False)
        self.assertIn("-- a.txt: overlapping", output)

    def test_a_failed_listing_claims_no_sharing(self) -> None:
        """Finding 21: with no listing, no line says that no path is shared."""
        real = doctor.git

        def refusing(*args: str, cwd: Path | None = None) -> str | None:
            return None if args[:2] == ("worktree", "list") else real(*args, cwd=cwd)

        with mock.patch.object(doctor, "git", refusing):
            _, output = self.view()
        self.assertNotIn("no path is touched in two worktrees", output)
        self.assertIn("-- not known: git could not list the worktrees", output)

    def test_an_answer_fetched_after_the_listing_stays(self) -> None:
        """Finding 23: an older listing deletes only answers fetched before it."""
        self.view()
        entries = doctor.worktrees()
        main = Path(entries[0]["worktree"]).resolve()
        listed = [doctor.Worktree(entry, main) for entry in entries if not entry["worktree"].endswith("wt/2")]
        doctor.observe(listed, False, listed_at=time.time() - 3600)
        with self.cache() as db:
            self.assertEqual({row[0] for row in db.execute("SELECT issue FROM blockers")}, {1, 2})
        doctor.observe(listed, False, listed_at=time.time() + 1)
        with self.cache() as db:
            self.assertEqual({row[0] for row in db.execute("SELECT issue FROM blockers")}, {1})

    def test_kept_answers_that_do_not_read(self) -> None:
        """Findings 24 and 25: an answer with a part that does not read, or with no time, is no answer."""
        self.assertIsNone(doctor._answer('{"state": "OPEN", "blocked_by": [[5, null]]}', 1.0))
        self.assertIsNone(doctor._answer('{"state": "OPEN", "blocked_by": [{}]}', 1.0))
        self.assertIsNone(doctor._answer('{"state": "OPEN", "blocked_by": []}', None))
        self.assertIsNone(doctor._answer('{"state": "OPEN", "blocked_by": []}', "soon"))
        self.assertEqual(doctor._answer('{"state": "OPEN", "blocked_by": [[5, "OPEN"]]}', 2.0),
                         ({"state": "OPEN", "blocked_by": [[5, "OPEN"]]}, 2.0))
        self.view()
        with self.cache() as db:
            db.execute("UPDATE blockers SET fetched = NULL")
            db.commit()
        self.github.return_value = None
        code, output = self.view()
        self.assertEqual(code, 0)
        self.assertIn("-- blocked by: unknown, GitHub has not answered", output)

    def test_a_log_that_cannot_be_read(self) -> None:
        """Findings 28 and 29: a log that fails as it is read keeps what the cache held of it, and a line says so."""
        self.log(self.lead(1, self.now - 60))
        self.view(network=False)
        self.log(self.lead(1, self.now - 30, kind="session", phase="end", agent=""))
        real = Path.open

        def failing(path: Path, *args: object, **kwargs: object) -> object:
            if path.name == LOG:
                raise PermissionError("held by another program")
            return real(path, *args, **kwargs)

        with mock.patch.object(Path, "open", failing):
            code, output = self.view(network=False)
        self.assertEqual(code, 0)
        self.assertIn(f"-- the session log {LOG} could not be read", output)
        self.assertIn("   agent: claude lead (m), live", output)
        _, later = self.view(network=False)
        self.assertIn("ended with its session", later)


class Arguments(unittest.TestCase):
    def test_the_order_is_held(self) -> None:
        """`--no-fetch --parallel` is refused, so that a reader the guard lets run `doctor.py --no-fetch` writes no
        cache."""
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(gatelog, "log_dir", lambda: Path(folder)):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(doctor.main(["--no-fetch", "--parallel"]), 2)
                self.assertEqual(doctor.main(["--parallel", "--parallel"]), 2)
            self.assertIn("Usage", out.getvalue())
            self.assertFalse((Path(folder) / doctor.PARALLEL).exists())


load_tests = tooltest.alone(__name__)

if __name__ == "__main__":
    unittest.main()
