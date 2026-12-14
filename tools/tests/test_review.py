"""The tests of tools/review.py's report and stamp: a report in the brief's shape is taken and earns the stamp,
and a report that is not in that shape, or a stamp record that is not one, stands for no review.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test runs review.py's own main() in a scratch repository made in a temporary folder, which stands for this
one: an origin/main, a branch for an issue, a change in the working tree, and verify's record for that tree; where
a test asks origin itself, as the push check does, origin is a bare repository in the same folder. The
model runs, gh and the clock are stood in for. A stand-in reviewer opens the diff file its prompt names and reads
the word on its last line, as a reviewer that read the diff does, and answers as its test scripts it. No model run
is spent and no credential is used, and the review, the stamp, the logs and the diffs are all kept in the
temporary folder.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
# tools/check too, as review.py puts it: the push check is read there.
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import core  # noqa: E402
import dispatch  # noqa: E402
import gatelog  # noqa: E402
import issue  # noqa: E402
import look  # noqa: E402
import names  # noqa: E402
import review  # noqa: E402
import reviewed  # noqa: E402
import verify  # noqa: E402

DEV = "dev"
AUTHOR = "claude"
NUMBER = 501
BRANCH = f"{NUMBER}-sample"
# The two vendors that review what AUTHOR wrote, and the one whose report each malformed case stands for.
OTHERS = tuple(vendor for vendor in review.VENDORS if vendor != AUTHOR)
TESTED = OTHERS[0]
MODEL = "stand-in-model"
# One instant for every time review.py asks for, so that nothing a test sees depends on the wall clock.
INSTANT = time.strptime("2026-06-01 12:00:00", "%Y-%m-%d %H:%M:%S")
# The scratch repository's origin/main; the change every review here reads; and one under crates/ that owes a
# house review besides. local/ is ignored, as it is here: review.py writes its diffs and lists there.
BEFORE = {
    ".gitignore": "/local/\n",
    "README.md": "# Sample\n",
    "tools/sample.py": "def area(w, h):\n    return w * h\n",
}
AFTER = {"tools/sample.py": 'def area(w, h):\n    """The area of a rectangle."""\n    return abs(w * h)\n'}
HOUSED = {"crates/sample/src/lib.rs": "pub fn one() -> u32 {\n    2\n}\n"}
# A report in the bug-reviewer brief's shape with no finding, and one with a finding; `{word}` is the diff's.
GOOD = "I read the diff.\n\n```text\nDiff end: {word}\n\nFindings: none\n\nUnread: none\n\nFault: none\n```"
FOUND = """\
```text
Diff end: {word}

Finding: tools/sample.py:3
Claim: area() takes the absolute value, so a signed area is lost.
Fails: area(-2, 3) returns 6 where a caller that wants the sign gets no -6.

Unread: none

Fault: none
```"""
# Other reports that count: the brief's fields in bold and bulleted, a fence of tildes, and a file left unread.
SHAPES = {
    "bold and bulleted": "```text\n- **Diff end:** `{word}`\n\n- **Findings:** none\n\n- **Unread:** none\n```",
    "tildes": "~~~\nDiff end: {word}\n\nFindings: none.\n\nUnread: README.md, as the change leaves it alone\n~~~",
}


def report(*lines: str, before: str = "I read the diff.", after: str = "") -> str:
    """An answer whose report block holds `lines`, with `before` above the block and `after` below it."""
    return "\n".join([before, "", "```text", *lines, "```", after]).strip()


def template() -> str:
    """The report block of the bug-reviewer brief as it stands, every slot left unfilled."""
    _, body = review.brief(review.BUG)
    return body[body.rindex("```text") :]


NONE = ("Findings: none", "", "Unread: none")
CLAIM = "Claim: area() loses the sign."
FAILS = "Fails: area(-2, 3) gives 6."
# Each report that does not count, and what review.py says of it. A function of the diff's word, or None for a
# run that never finished.
MALFORMED: dict[str, tuple[Callable[[str], str | None], str]] = {
    "no report block": (lambda word: f"Diff end: {word}\n\nFindings: none\n\nUnread: none", "no fenced report block"),
    "a block cut short": (lambda word: GOOD.format(word=word).removesuffix("```"), "no fenced report block"),
    "words after the block": (
        lambda word: report(f"Diff end: {word}", "", *NONE, after="Tell me if you want more."),
        "goes on after its report block",
    ),
    # A word of the same shape as the diff's, and not the diff's: a check of the shape alone would take it.
    "another word": (
        lambda word: report(f"Diff end: {(int(word, 16) + 1) % 16 ** len(word):0{len(word)}x}", "", *NONE),
        "does not give the word",
    ),
    "no diff end": (lambda word: report(*NONE), "does not give the word"),
    "the brief's template": (lambda word: template(), "does not give the word"),
    "no unread line": (lambda word: report(f"Diff end: {word}", "", "Findings: none"), "no `Unread:` line"),
    "two unread lines": (
        lambda word: report(f"Diff end: {word}", "", *NONE, "", "Unread: none"),
        "two `Unread:` lines",
    ),
    "an empty unread line": (
        lambda word: report(f"Diff end: {word}", "", "Findings: none", "", "Unread:"),
        "`Unread:` line is empty or the brief's own text",
    ),
    "the brief's unread line": (
        lambda word: report(f"Diff end: {word}", "", "Findings: none", "", "Unread: <each changed file; or none>"),
        "`Unread:` line is empty or the brief's own text",
    ),
    "neither a finding nor none": (
        lambda word: report(f"Diff end: {word}", "", "Unread: none"),
        "gives neither a finding nor `Findings: none`",
    ),
    "a findings line that says more": (
        lambda word: report(f"Diff end: {word}", "", "Findings: none that matter", "", "Unread: none"),
        "is not `Findings: none` alone",
    ),
    "none beside a finding": (
        lambda word: report(f"Diff end: {word}", "", "Finding: tools/sample.py:3", CLAIM, FAILS, "", *NONE),
        "is not `Findings: none` alone",
    ),
    "a finding without its line": (
        lambda word: report(f"Diff end: {word}", "", "Finding: tools/sample.py", CLAIM, FAILS, "", "Unread: none"),
        "is not `path:line`",
    ),
    "a finding without how it fails": (
        lambda word: report(f"Diff end: {word}", "", "Finding: tools/sample.py:3", CLAIM, "", "Unread: none"),
        "does not give both its claim and how it fails",
    ),
    "a finding's claim as the brief has it": (
        lambda word: report(
            f"Diff end: {word}", "", "Finding: tools/sample.py:3", "Claim: <what is wrong>", FAILS, "", "Unread: none"
        ),
        "does not give both its claim and how it fails",
    ),
    "a claim of no finding": (
        lambda word: report(f"Diff end: {word}", "", CLAIM, "", *NONE),
        "belongs to no finding",
    ),
    "a run that never finished": (lambda word: None, "its run was timeout"),
}


def scripted(text: str) -> Callable[[str], str]:
    """A reviewer's answer that is `text` with the diff's word put in."""
    return lambda word: text.format(word=word)


def desk(*args: str, **_: object) -> subprocess.CompletedProcess[str]:
    """A stand-in for gh: the issue under review, filed by the dev's account, and that account."""
    if list(args[:3]) == ["issue", "view", str(NUMBER)]:
        out = json.dumps({"author": {"login": DEV}, "title": "A sample", "body": "Give area() a docstring."})
    elif list(args) == ["api", "user", "--jq", ".login"]:
        out = f"{DEV}\n"
    else:
        raise AssertionError(f"the stand-in gh was asked something it does not answer: {args}")
    return subprocess.CompletedProcess(["gh", *args], 0, out, "")


class Reviewers:
    """A stand-in for dispatch.run: each vendor answers from its script, in order, and each call is recorded.

    A script's entry is a function of the word the diff file its prompt names ends on, which gives the answer,
    or None for a run that timed out. `during` is called inside each run, before it answers.
    """

    def __init__(self, root: Path) -> None:
        self.root = root
        self.scripts: dict[str, list[Callable[[str], str | None]]] = {}
        self.calls: list[dict] = []
        self.during = lambda: None

    def script(self, vendor: str, *answers: Callable[[str], str | None]) -> None:
        self.scripts.setdefault(vendor, []).extend(answers)

    def __call__(self, vendor: str, name: str, prompt: str, **given: object) -> dispatch.Run:
        tags = given.get("tags") or {}
        self.calls.append({"vendor": vendor, "kind": given.get("kind"), "brief": tags.get("brief"), "prompt": prompt})
        if not self.scripts.get(vendor):
            raise AssertionError(f"{vendor} was run, and the test did not expect it to be")
        self.during()
        path = re.search(r"^The diff: `([^`]+)`", prompt, re.MULTILINE)
        if path is None:
            raise AssertionError("the prompt names no diff file")
        last = (self.root / path[1]).read_text(encoding="utf-8").splitlines()[-1]
        answer = self.scripts[vendor].pop(0)(last.removeprefix(review.ENDING.format(word="")))
        if answer is None:
            return dispatch.Run(vendor, MODEL, "high", "timeout", "", "it did not finish", 1.0)
        return dispatch.Run(vendor, MODEL, "high", "ok", answer, "", 1.0)


class Review(unittest.TestCase):
    """A review run against stand-ins, in a scratch repository that git is held to."""

    def setUp(self) -> None:
        held = {key: os.environ.pop(key) for key in list(os.environ) if key.startswith("GIT_")}
        held[dispatch.INSIDE] = os.environ.pop(dispatch.INSIDE, None)
        self.addCleanup(lambda: os.environ.update({key: value for key, value in held.items() if value is not None}))
        # No configuration and no attributes of the machine's: the system's attributes file has a switch of its own.
        held_out = (("GIT_CONFIG_GLOBAL", os.devnull), ("GIT_CONFIG_NOSYSTEM", "1"), ("GIT_ATTR_NOSYSTEM", "1"))
        for key, value in held_out:
            os.environ[key] = value
            self.addCleanup(os.environ.pop, key, None)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        self.root = self.folder / "repo"
        self.logs = self.folder / "logs"
        self.logs.mkdir()
        for module in (review, verify, names, look):
            self.enterContext(mock.patch.object(module, "ROOT", self.root))
        self.enterContext(mock.patch.object(gatelog, "log_dir", return_value=self.logs))
        clock = types.SimpleNamespace(strftime=lambda shape: time.strftime(shape, INSTANT))
        self.enterContext(mock.patch.object(review, "time", clock))
        self.enterContext(mock.patch.object(issue, "gh", side_effect=desk))
        self.runs = Reviewers(self.root)
        self.enterContext(mock.patch.object(dispatch, "run", side_effect=self.runs))
        self.root.mkdir()
        self.git("init", "-q", "-b", BRANCH)
        # git reads a per-user ignore file and attributes file without a global configuration: the repository
        # names empty ones in their place, so that no pattern of the machine's hides or changes a file here.
        for name in ("excludesFile", "attributesFile"):
            empty = self.folder / name
            empty.touch()
            self.git("config", f"core.{name}", empty.as_posix())
        self.put(BEFORE)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", "Sample: the base")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        for kept in (review.kept(review.STATE), review.kept(review.STAMP), verify.record_path()):
            self.assertTrue(kept.is_relative_to(self.root))

    def git(self, *args: str) -> str:
        who = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
        done = subprocess.run(["git", *who, *args], cwd=self.root, capture_output=True, text=True, check=True)
        return done.stdout.strip()

    def put(self, files: dict[str, str]) -> None:
        for path, text in files.items():
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(text.encode())

    def change(self, files: dict[str, str]) -> None:
        """Put `files` in the working tree, and record that verify passed the tree that makes."""
        self.put(files)
        record = f"{verify.working_tree()} {self.git('rev-parse', 'HEAD')} 0\n"
        verify.record_path().write_text(record, encoding="utf-8")

    def main(self, *args: str) -> tuple[int, str]:
        """What review.py's main() returns for `args`, and what it printed."""
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="\n")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = review.main(list(args))
        out.flush()
        return code, out.buffer.getvalue().decode("utf-8")

    def step(self, *args: str) -> tuple[int, str]:
        """The review's next step, for a change AUTHOR wrote for the issue NUMBER."""
        return self.main("--author", AUTHOR, "--issue", str(NUMBER), *args)

    def stamp(self) -> dict | None:
        path = review.kept(review.STAMP)
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def assert_unstamped(self) -> None:
        self.assertIsNone(self.stamp())
        code, out = self.main("--status")
        self.assertEqual(code, 1, out)
        self.assertIn("this tree has no stamp", out)

    def assert_stamped(self, out: str) -> dict:
        self.assertIn("== reviewed: tree", out)
        held = self.stamp()
        self.assertIsNotNone(held)
        code, said = self.main("--status")
        self.assertEqual(code, 0, said)
        self.assertIn("the stamp is for this tree", said)
        return held

    def logged(self) -> list[dict]:
        """The review log's records: the one file of the month INSTANT is in."""
        path = self.logs / review.LOG.format(month=time.strftime("%Y-%m", INSTANT))
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class Report(Review):
    """What review.py takes for a review, and what it refuses."""

    def test_a_report_in_the_briefs_shape_earns_the_stamp(self) -> None:
        self.change(AFTER)
        self.runs.script(OTHERS[0], scripted(GOOD))
        self.runs.script(OTHERS[1], scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual(sorted(row["vendor"] for row in held["reviewers"]), sorted(OTHERS))
        self.assertEqual({row["brief"] for row in held["reviewers"]}, {review.BUG})
        self.assertEqual(held["key"], review.key_of(verify.working_tree()))
        self.assertEqual([(call["kind"], call["brief"]) for call in self.runs.calls], [(review.KIND, review.BUG)] * 2)
        self.assertTrue(all("written by the dev's account" in call["prompt"] for call in self.runs.calls))
        self.assertEqual(sorted(entry["kind"] for entry in self.logged()), ["reading", "reading", "stamp"])
        # A second step owes nothing: the stamp is for this tree, and no reviewer is run again.
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assertIn("this tree has its stamp", out)
        self.assertEqual(len(self.runs.calls), 2)

    def test_other_shapes_the_brief_allows_earn_the_stamp(self) -> None:
        self.change(AFTER)
        self.runs.script(OTHERS[0], scripted(SHAPES["bold and bulleted"]))
        self.runs.script(OTHERS[1], scripted(SHAPES["tildes"]))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        unread = {row["vendor"]: row["readings"][-1]["unread"] for row in held["reviewers"]}
        self.assertEqual(unread, {OTHERS[0]: "none", OTHERS[1]: "README.md, as the change leaves it alone"})

    def test_a_malformed_report_earns_no_stamp_and_its_reviewer_is_still_owed(self) -> None:
        self.change(AFTER)
        self.runs.script(OTHERS[1], scripted(GOOD))
        for case, (answer, why) in MALFORMED.items():
            with self.subTest(case=case):
                # The other reviewer read the change on the first step: this report alone stands between the
                # tree and its stamp, and each step runs its reviewer again.
                calls = len(self.runs.calls)
                self.runs.script(TESTED, answer)
                code, out = self.step()
                self.assertEqual(code, 1, out)
                self.assertIn(TESTED, [call["vendor"] for call in self.runs.calls[calls:]])
                self.assertIn(f"{TESTED} {MODEL}, the {review.BUG}, has not reviewed: ", out)
                self.assertIn(why, out)
                self.assertIn(f"no stamp: {TESTED} has not reported", out)
                self.assertIsNone(self.stamp())
        self.assert_unstamped()
        # The review was one report short all along: a report that counts earns the stamp.
        self.runs.script(TESTED, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assert_stamped(out)
        self.assertEqual([call["vendor"] for call in self.runs.calls].count(OTHERS[1]), 1)

    def test_a_house_reviewer_that_left_the_rulebook_unread_earns_no_stamp(self) -> None:
        self.change({**AFTER, **HOUSED})
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        unread = report("Diff end: {word}", "", "Findings: none", "", "Unread: .agents/skills/house-review/SKILL.md")
        self.runs.script(AUTHOR, scripted(unread))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn(f"the {review.HOUSE}, has not reviewed: it left the rulebook unread", out)
        self.assert_unstamped()
        house = [call for call in self.runs.calls if call["brief"] == review.HOUSE]
        self.assertEqual([call["vendor"] for call in house], [AUTHOR])
        self.runs.script(AUTHOR, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertIn((AUTHOR, review.HOUSE), [(row["vendor"], row["brief"]) for row in held["reviewers"]])

    def test_a_report_on_a_tree_that_moved_while_it_was_read_earns_no_stamp(self) -> None:
        self.change(AFTER)
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        self.runs.during = lambda: self.put({"tools/sample.py": AFTER["tools/sample.py"] + "\n# moved\n"})
        code, out = self.step()
        self.assertEqual(code, 1, out)
        for vendor in OTHERS:
            refused = (
                f"{vendor} {MODEL}, the {review.BUG}, has not reviewed: the tree outside docs/ changed while it read"
            )
            self.assertIn(refused, out)
        # Neither report is kept as a reading: both reviewers are still owed one.
        self.assertEqual(
            {vendor: held["readings"] for vendor, held in review.load()["reviewers"].items()},
            {vendor: [] for vendor in OTHERS},
        )
        self.assertIsNone(self.stamp())

    def test_a_tree_verify_has_not_passed_runs_no_reviewer_and_earns_no_stamp(self) -> None:
        self.change(AFTER)
        self.put({"README.md": "# Sample, edited after verify\n"})
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn("verify has not passed this tree", out)
        self.assertEqual(self.runs.calls, [])
        self.assert_unstamped()


class Finding(Review):
    """A finding holds the stamp until the lead closes it, and a malformed second reading earns none."""

    def test_a_dismissed_finding_lets_the_stamp_through_and_the_stamp_counts_it(self) -> None:
        self.change(AFTER)
        self.runs.script(OTHERS[0], scripted(FOUND))
        self.runs.script(OTHERS[1], scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn("no stamp: 1 finding(s) neither fixed nor dismissed", out)
        self.assert_unstamped()
        code, out = self.main("--dismiss", "1", "by design")
        self.assertEqual(code, 1, out)
        self.assertIn("with a reason the dev can read", out)
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 1, out)
        self.assertIn("so finding 1 is not fixed", out)
        self.assert_unstamped()
        code, out = self.main("--dismiss", "1", "the issue asks for the unsigned area")
        self.assertEqual(code, 0, out)
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual((held["fixed"], held["dismissed"]), (0, 1))
        self.assertIn("why: the issue asks for the unsigned area", out)
        self.assertEqual(len(self.runs.calls), 2)

    def test_a_fix_is_read_back_and_a_malformed_second_reading_earns_no_stamp(self) -> None:
        self.change(AFTER)
        self.runs.script(OTHERS[0], scripted(FOUND))
        self.runs.script(OTHERS[1], scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.change({"tools/sample.py": 'def area(w, h):\n    """The area of a rectangle."""\n    return w * h\n'})
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 0, out)
        self.runs.script(OTHERS[0], MALFORMED["no unread line"][0])
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn("no `Unread:` line", out)
        self.assert_unstamped()
        second = self.runs.calls[-1]
        self.assertEqual(second["vendor"], OTHERS[0])
        self.assertIn("Reading: the second", second["prompt"])
        self.assertIn("tools/sample.py:3: area() takes the absolute value", second["prompt"])
        self.runs.script(OTHERS[0], scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual((held["fixed"], held["dismissed"], held["unread_back"]), (1, 0, []))
        self.assertEqual([call["vendor"] for call in self.runs.calls].count(OTHERS[1]), 1)


class Stamp(Review):
    """A stamp record that lacks what review.py writes, or is for another tree or base, stands for no review."""

    def test_a_stamp_record_that_is_not_one_stands_for_no_review(self) -> None:
        self.change(AFTER)
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        path = review.kept(review.STAMP)
        one = [row for row in held["reviewers"] if row["vendor"] != OTHERS[0]]
        broken = {
            "not JSON": "stamped\n",
            "a list": "[]\n",
            **{f"no {name}": json.dumps({**held, name: ""}) for name in ("key", "base", "at", "review")},
            "no reviewer and no waiver": json.dumps({**held, "reviewers": [], "waived": []}),
            "one bug-reviewer of a change that is not prose": json.dumps({**held, "reviewers": one}),
        }
        for case, text in broken.items():
            with self.subTest(case=case):
                path.write_text(text, encoding="utf-8")
                code, out = self.main("--status")
                self.assertEqual(code, 1, out)
                self.assertIn("this tree has no stamp", out)
        with self.subTest(case="another tree's"):
            path.write_text(json.dumps({**held, "key": "0" * 40}), encoding="utf-8")
            code, out = self.main("--status")
            self.assertEqual(code, 1, out)
            self.assertIn("the stamp is stale", out)
        path.write_text(json.dumps(held), encoding="utf-8")
        code, out = self.main("--status")
        self.assertEqual(code, 0, out)

    def with_origin(self) -> None:
        """Give the scratch repository an origin to push to and ask, and commit the change on the branch."""
        origin = self.folder / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True, capture_output=True)
        self.git("remote", "add", "origin", origin.as_posix())
        self.git("push", "-q", "origin", "HEAD:refs/heads/main")
        self.enterContext(mock.patch.object(core, "ROOT", self.root))
        self.enterContext(mock.patch.dict(os.environ))
        os.environ.pop(reviewed.PUSHED, None)
        self.addCleanup(reviewed.commits.origin_main.cache_clear)
        self.put(AFTER)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", f"Issue #{NUMBER}: give area() a docstring")
        self.change({})

    def pushed(self) -> list:
        """The push check's hits for HEAD, origin asked afresh: a push asks it once, and keeps the answer."""
        reviewed.commits.origin_main.cache_clear()
        return list(reviewed.stamped())

    def main_lands(self) -> str:
        """Land a change on origin's main and return its commit; the branch is checked out again after."""
        self.git("switch", "-q", "-c", "landed", "origin/main")
        self.put({"tools/landed.py": "LANDED = True\n"})
        self.git("add", "--all")
        self.git("commit", "-q", "-m", "Sample: main lands a change")
        self.git("push", "-q", "origin", "HEAD:refs/heads/main")
        self.git("switch", "-q", BRANCH)
        return self.git("rev-parse", "landed")

    def test_a_stamp_is_stale_for_its_tree_measured_from_another_base(self) -> None:
        # The case of issue #38: the branch is stamped, main lands a change, and the branch takes in main keeping
        # its own side of every file. Its tree is the stamped one, and a push of it would undo what main landed.
        self.with_origin()
        first = self.git("rev-parse", "origin/main")
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual(held["base"], review.key_of(first))
        self.assertEqual(self.pushed(), [])
        landed = self.main_lands()
        self.git("merge", "-q", "-s", "ours", "--no-edit", "origin/main")
        self.assertEqual(review.key_of(self.git("rev-parse", "HEAD^{tree}")), held["key"])
        code, out = self.main("--status")
        self.assertEqual(code, 1, out)
        self.assertIn("the stamp is stale: the stamp's review measured this tree from base", out)
        hits = self.pushed()
        self.assertEqual([hit.rule for hit in hits], ["review-stamp"], hits)
        self.assertIn("measured this tree from base", hits[0].message)
        self.assertNotIn("git fetch", hits[0].message)
        # With this checkout's origin/main behind origin's, the review measures from the old base and finds its
        # stamp, so the push's refusal says to fetch first.
        with self.subTest(case="origin/main behind origin's"):
            self.git("update-ref", "refs/remotes/origin/main", first)
            code, out = self.main("--status")
            self.assertEqual(code, 0, out)
            hits = self.pushed()
            self.assertEqual([hit.rule for hit in hits], ["review-stamp"], hits)
            self.assertIn("`git fetch origin`", hits[0].message)
        self.git("update-ref", "refs/remotes/origin/main", landed)
        # The step reads the change afresh from the new base, and the diff now shows main's change undone.
        calls = len(self.runs.calls)
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assertIn("measured this tree from base", out)
        fresh = self.runs.calls[calls:]
        self.assertEqual(sorted(call["vendor"] for call in fresh), sorted(OTHERS))
        for call in fresh:
            diff = re.search(r"^The diff: `([^`]+)`", call["prompt"], re.MULTILINE)
            self.assertIn("-LANDED = True", (self.root / diff[1]).read_text(encoding="utf-8"))
        again = self.assert_stamped(out)
        self.assertEqual(again["base"], review.key_of(landed))
        self.assertEqual(self.pushed(), [])

    def test_no_stamp_is_written_when_the_base_moved_while_the_change_was_read(self) -> None:
        # The branch already holds origin's newer main, and this checkout's origin/main is behind it until a fetch
        # moves it while the reviewers read: their readings measured the change from the old base.
        self.with_origin()
        first = self.git("rev-parse", "origin/main")
        landed = self.main_lands()
        self.git("merge", "-q", "-s", "ours", "--no-edit", landed)
        self.git("update-ref", "refs/remotes/origin/main", first)
        hits = self.pushed()
        self.assertEqual([hit.rule for hit in hits], ["review-stamp"], hits)
        self.assertIn("has no review stamp: `git fetch origin`", hits[0].message)
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        # The reviewers run side by side: the stand-in fetch moves the ref once, under a lock.
        once = threading.Lock()
        fetched: list[bool] = []

        def fetch() -> None:
            with once:
                if not fetched:
                    self.git("update-ref", "refs/remotes/origin/main", landed)
                    fetched.append(True)

        self.runs.during = fetch
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn(f"no stamp: where the branch left {review.MAIN} moved while the change was read", out)
        self.assert_unstamped()
        self.runs.during = lambda: None
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step("--restart")
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual(held["base"], review.key_of(landed))
        self.assertEqual(self.pushed(), [])

    def test_a_prose_change_is_stamped_by_one_reviewer_and_never_by_none(self) -> None:
        self.change({"README.md": "# Sample\n\nA rectangle's area.\n"})
        reader = next(vendor for vendor in review.FAST if vendor != AUTHOR)
        self.runs.script(reader, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual([call["vendor"] for call in self.runs.calls], [reader])
        self.assertEqual([row["vendor"] for row in held["reviewers"]], [reader])
        # One reader is enough for prose, so only the record's own fields stand between it and a stamp.
        path = review.kept(review.STAMP)
        for case, text in {
            "no reviewer and no waiver": json.dumps({**held, "reviewers": [], "waived": []}),
            "no review": json.dumps({**held, "review": ""}),
        }.items():
            with self.subTest(case=case):
                path.write_text(text, encoding="utf-8")
                code, out = self.main("--status")
                self.assertEqual(code, 1, out)
                self.assertIn("this tree has no stamp", out)


if __name__ == "__main__":
    unittest.main()
