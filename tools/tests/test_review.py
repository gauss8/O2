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
import launch  # noqa: E402
import look  # noqa: E402
import names  # noqa: E402
import review  # noqa: E402
import reviewed  # noqa: E402
import tooltest  # noqa: E402
import verify  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_verify import held_to  # noqa: E402

# dispatch's own run(), kept before any test stands in for it: the class Apart runs it.
REAL_RUN = dispatch.run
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
# Why a stamp does not carry where main changes a file with a `*` import.
STARRED = "tools/stars.py changes imports or definitions beside a `*` import, which may bind any name anew"
# Files of a base that call area() where a change of main's may reach: a class at its own level, on a line its edit
# leaves as it was, and a value between two others.
BOX = (
    "from sample import area\n\n\nclass Box:\n    if area(\n        1, 2\n    ):\n        SIDE = 1\n\n"
    "    def side(self):\n        return 1\n"
)
VALUES = "from sample import area\n\nA = 1\nB = area(1, 2)\nC = 3\n"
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


# House-reviewer `Unread:` lines that say the rulebook was read: the first two are #199's (#231), the next are
# shapes a reviewer could give, and "none of the rulebook" says none of it went unread.
SAID_READ = (
    "none of the changed files; the rulebook and the whole diff were read. The sources of glam and serde_json in"
    " the cargo registry were not read: access was denied.",
    "none. I read the rulebook and the whole diff. I did not open the changed files as they stand on disk; I took"
    " line numbers from the diff's hunks. The glam manifest was not read (see Fault).",
    "none. I read the rulebook and the diff to their ends, and I read `docs/design/editor.md` only as far as the"
    " claims needed.",
    "tauri-runtime-wry's source, because the cargo registry is outside the allowed directories and the read was"
    " refused. The rulebook, the diff and every changed file were read to the end.",
    "none of the changed files and none of the rulebook. I could not read the cargo registry.",
    "I read the rulebook and the diff, and the glam sources were not read: access was denied",
    "the rulebook and the diff were read, but the glam sources were not: access was denied",
    "the rulebook was read, yet the glam manifest was not",
    "everything was read, the rulebook included, except the glam sources",
    "I read the rulebook, i.e. SKILL.md, in full",
    "Read the rulebook and the whole diff. The glam manifest was not read",
    "none: I read the rulebook",
    "none",
    "README.md, as the change leaves it alone",
    # The review's findings on #231: an Oxford comma, an `and` that adds, and a failure of another file's read.
    "The rulebook, the diff, and every changed file were read to the end.",
    "I read the rulebook, and all changed files. The glam manifest was not read.",
    "I read the rulebook, and in full.",
    "I read the rulebook in full and could not read the glam manifest.",
    # The rulebook named after another thing read, sharing its verb (#242), and #207's slot that met it.
    "I read the diff to its end and the rulebook to its end.",
    "I’ve read the diff to its end and the rulebook to its end.",
    "none of the changed files was read to its end. I read the diff to its end and the rulebook to its end, then the"
    " code each claim touches: viewport.rs lines 124-133 and 150-623, gpu.rs lines 980-1147 and 1195-1295, win32.rs"
    " lines 122-135, build.rs, and the grep-located lines of main.rs, scene.rs and input.rs. For the TSX, CSS and"
    " JSON files I relied on the diff text. The winit, tauri-runtime-wry and Tauri sources were unreadable (see"
    " Fault).",
    # "none for" the rulebook and what else was read (#240), and #199's slot that met it.
    "none for the rulebook, the diff and the changed files as the diff gives them. I did not read the changed files"
    " on disk apart from `docs/design/editor.md`.",
    "none for the rulebook, the whole diff, every changed file, `docs/design/editor.md`",
    "I read .agents/skills/house-review/SKILL.md and .agents/skills/house-review/build-cost.md to their end.",
    "none. I read `SKILL.md` and `build-cost.md` in full.",
    "none for SKILL.md and build-cost.md.",
    "I read the rulebook and build-cost.md.",
    "I read SKILL.md, build-cost.md and the diff.",
    "crates/engine/tests/fixtures/rebuild-cost.md: access denied",
)
# Lines that say it went unread, or was read short of its end, or that the rules cannot tell: each is refused.
SAID_UNREAD = (
    ".agents/skills/house-review/SKILL.md",
    ".agents/skills/house-review/build-cost.md",
    "build-cost.md: access was denied",
    "SKILL.md read in full, build-cost.md timed out.",
    "the rulebook",
    "the rulebook: access was denied",
    "The Rulebook was NOT read",
    "I didn’t read the rulebook; access was denied",
    "I read every file except the rulebook",
    "Neither the rulebook nor the diff could be read: access was denied",
    "no part of the rulebook was read",
    "none of the rulebook could be opened",
    "the rulebook was read in part: the file was cut off at line 40",
    "the rulebook was read to line 40 of 120",
    "the rulebook was read, but not to its end",
    "the rulebook was read, but only to line 40",
    "the rulebook was read, though truncated at line 40",
    "the rulebook was read, but its second half was not",
    # The review's findings on #231: none of it read, a read that failed, a stop with the reviewer as subject.
    "none of the rulebook was read",
    "I read none of the rulebook",
    "SKILL.md (read error: file missing)",
    "I read the rulebook, but I stopped at line 40 of 120.",
    # Unclear: the glam sources or the rulebook. A clause these rules cannot tell is refused, as before #231.
    "the rulebook and the diff were read, but not the glam sources",
    "the rulebook, and the glam sources were not read",
    # #242 and #240, and the design review's findings on them: the rulebook with a verb of its own, `Read` as a
    # noun, a passive verb before it, and a word after it that is no file and says nothing of the read.
    "I read the diff and the rulebook, but not the glam sources",
    "I did not read the diff and the rulebook",
    "the diff was read and the rulebook",
    "I read the diff and the rulebook was too large to open",
    "I read the diff to its end and the rulebook timed out",
    "Read failures: the glam manifest and the rulebook (see Fault).",
    "none for the rulebook, partly",
    "none of the rulebook, unopened",
    # The review's findings on #242: a denial before the rulebook in "none for", an `I read` that is not the
    # clause's own verb, an omission the words of SHORT miss, a stop with no subject, and an `and` before the
    # qualifier.
    "none for the changed files, only the rulebook",
    "none for the diff, not the rulebook",
    "none for the diff, I could not read the rulebook.",
    "the glam sources (I read the diff) and the rulebook",
    "all files outside what I read in the diff and the rulebook",
    "I read the diff, leaving out the changed files and the rulebook.",
    "I read the diff to its end and the rulebook, but could not finish it.",
    "I read the diff and the rulebook and all changed files, but not the glam sources.",
    "I read the rulebook and all changed files, but not the glam sources",
)


def report(*lines: str, before: str = "I read the diff.", after: str = "") -> str:
    """An answer whose report block holds `lines`, with `before` above the block and `after` below it."""
    return "\n".join([before, "", "```text", *lines, "```", after]).strip()


def template() -> str:
    """The report block of the bug-reviewer brief as it stands, every slot left unfilled."""
    _, body = review.brief(review.BUG)
    return body[body.rindex("```text") :]


NONE = ("Findings: none", "", "Unread: none")
# What a stand-in reviewer's script gives for a run that failed, which review.py tries once more.
FAILED = "\0a failed run"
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
    or None for a run that timed out. `during` is called inside each run, before it answers; `held[vendor]`,
    when there is one, inside that vendor's run alone, after `during`: a slow reviewer.
    """

    def __init__(self, root: Path) -> None:
        self.root = root
        self.scripts: dict[str, list[Callable[[str], str | None]]] = {}
        self.calls: list[dict] = []
        self.during = lambda: None
        self.held: dict[str, Callable[[], None]] = {}

    def script(self, vendor: str, *answers: Callable[[str], str | None]) -> None:
        self.scripts.setdefault(vendor, []).extend(answers)

    def __call__(self, vendor: str, name: str, prompt: str, **given: object) -> dispatch.Run:
        tags = given.get("tags") or {}
        made = f"run-{len(self.calls) + 1}"
        self.calls.append(
            {"vendor": vendor, "kind": given.get("kind"), "brief": tags.get("brief"), "prompt": prompt, "id": made}
        )
        if not self.scripts.get(vendor):
            raise AssertionError(f"{vendor} was run, and the test did not expect it to be")
        self.during()
        self.held.get(vendor, lambda: None)()
        path = re.search(r"^The diff: `([^`]+)`", prompt, re.MULTILINE)
        if path is None:
            raise AssertionError("the prompt names no diff file")
        last = (self.root / path[1]).read_text(encoding="utf-8").splitlines()[-1]
        answer = self.scripts[vendor].pop(0)(last.removeprefix(review.ENDING.format(word="")))
        if answer is None:
            return dispatch.Run(vendor, MODEL, "high", "timeout", "", "it did not finish", 1.0, made)
        if answer == FAILED:
            return dispatch.Run(vendor, MODEL, "high", "failed", "", "exit 1; no answer", 1.0, made)
        return dispatch.Run(vendor, MODEL, "high", "ok", answer, "", 1.0, made)


class Review(unittest.TestCase):
    """A review run against stand-ins, in a scratch repository that git is held to."""

    def setUp(self) -> None:
        held = {key: os.environ.pop(key) for key in list(os.environ) if key.startswith("GIT_")}
        held[dispatch.INSIDE] = os.environ.pop(dispatch.INSIDE, None)
        self.addCleanup(lambda: os.environ.update({key: value for key, value in held.items() if value is not None}))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        # No configuration and no attributes of the machine's: the system's attributes file has a switch of its own,
        # and the global configuration names empty files for the per-user ones git would read.
        held_out = (
            ("GIT_CONFIG_GLOBAL", held_to(self.folder)),
            ("GIT_CONFIG_NOSYSTEM", "1"),
            ("GIT_ATTR_NOSYSTEM", "1"),
        )
        for key, value in held_out:
            os.environ[key] = value
            self.addCleanup(os.environ.pop, key, None)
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
        tooltest.seeded(self.root, self.build)
        for kept in (review.kept(review.STATE), review.kept(review.STAMP), verify.record_path()):
            self.assertTrue(kept.is_relative_to(self.root))

    def build(self) -> None:
        """The repository: the base on origin/main, and the issue's branch at it."""
        self.git("init", "-q", "-b", BRANCH)
        self.put(BEFORE)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", "Sample: the base")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def git(self, *args: str) -> str:
        who = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
        done = launch.run(["git", *who, *args], cwd=self.root, capture_output=True, text=True, check=True)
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
        """What review.py's main() returns for `args`, and what it printed: what reached the terminal, then, for a
        step, all of it, from the full output file the step wrote. What reached the terminal is kept in
        self.console."""
        full = self.root / verify.OUT / "review.txt"
        full.unlink(missing_ok=True)
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="\n")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = review.main(list(args))
        out.flush()
        self.console = out.buffer.getvalue().decode("utf-8")
        return code, self.console + (full.read_text(encoding="utf-8") if full.exists() else "")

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


class Independent(Review):
    """The reviewers read nothing of the lead's evidence record (#133): it is the lead's account of the change, and a
    reviewer that read it would check the change against that account and not against the diff."""

    def test_no_prompt_and_no_file_a_reviewer_is_given_holds_the_lead_s_lines(self) -> None:
        self.change(AFTER)
        planted = "the lead says this path is right; a reviewer reading this line is anchored"
        tree = verify.working_tree()
        base = self.git("rev-parse", "HEAD")
        blob = self.git("hash-object", "tools/sample.py")
        verify.write_evidence({"issue": NUMBER, "base": base, "lines": {"tools/sample.py": {"blob": f"100644 {blob}",
                               "does": planted}}})  # fmt: skip
        (self.root / verify.OUT).mkdir(parents=True, exist_ok=True)
        (self.root / verify.OUT / verify.PASSED).write_text(f"tree {tree}\nverify passed\n", encoding="utf-8")
        self.runs.script(OTHERS[0], scripted(GOOD))
        self.runs.script(OTHERS[1], scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        prompts = [call["prompt"] for call in self.runs.calls]
        self.assertEqual(len(prompts), 2)
        self.assertTrue(all("The check's results: `" in prompt for prompt in prompts), "each is given verify's output")
        named = {path for prompt in prompts for path in re.findall(r"`(local/[^`]+)`", prompt)}
        self.assertTrue(named, "the prompts name the files they give")
        given = [*prompts]
        for path in named:
            where = self.root / path
            files = [where] if where.is_file() else [file for file in where.rglob("*") if file.is_file()]
            given += [file.read_text(encoding="utf-8", errors="replace") for file in files]
        for text in given:
            self.assertNotIn(planted, text)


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

    def test_a_reading_names_each_attempt_a_retry_included(self) -> None:
        self.change(AFTER)
        self.runs.script(OTHERS[0], lambda word: FAILED, scripted(GOOD))
        self.runs.script(OTHERS[1], scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assert_stamped(out)
        readings = {entry["vendor"]: entry for entry in self.logged() if entry["kind"] == "reading"}
        ids = [call["id"] for call in self.runs.calls if call["vendor"] == OTHERS[0]]
        self.assertEqual(len(ids), 2)
        self.assertEqual(readings[OTHERS[0]]["runs"], ids)
        self.assertEqual(len(readings[OTHERS[1]]["runs"]), 1)
        self.assertEqual((readings[OTHERS[0]]["issue"], readings[OTHERS[0]]["branch"]), (NUMBER, BRANCH))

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

    def test_a_house_reviewer_that_left_the_build_cost_file_unread_earns_no_stamp(self) -> None:
        self.change({**AFTER, **HOUSED})
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        unread = report(
            "Diff end: {word}", "", "Findings: none", "", "Unread: .agents/skills/house-review/build-cost.md"
        )
        self.runs.script(AUTHOR, scripted(unread))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn(f"the {review.HOUSE}, has not reviewed: it left the rulebook unread", out)
        self.assert_unstamped()

    def test_a_house_reviewer_that_says_it_read_the_rulebook_and_names_another_file_earns_the_stamp(self) -> None:
        self.change({**AFTER, **HOUSED})
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        said = report("Diff end: {word}", "", "Findings: none", "", f"Unread: {SAID_READ[0]}", "", "Fault: none")
        self.runs.script(AUTHOR, scripted(said))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assertNotIn("left the rulebook unread", out)
        held = self.assert_stamped(out)
        house = [row for row in held["reviewers"] if row["brief"] == review.HOUSE]
        self.assertEqual([(row["vendor"], row["readings"][-1]["unread"]) for row in house], [(AUTHOR, SAID_READ[0])])

    def test_a_house_reviewer_is_told_its_reads_and_given_no_list(self) -> None:
        self.change({**AFTER, **HOUSED})
        for vendor in (*OTHERS, AUTHOR):
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        (house,) = [call for call in self.runs.calls if call["brief"] == review.HOUSE]
        # Its CLI's line, which names the lookup's `crate` verb: how it reads the pinned source of a crate (#238).
        self.assertIn(f"\nYour reads: {dispatch.READS[AUTHOR]}\n", house["prompt"])
        self.assertNotIn("The file list:", house["prompt"])
        self.assertNotIn("The names list:", house["prompt"])
        for call in self.runs.calls:
            if call["brief"] == review.BUG:
                self.assertIn(f"\nYour reads: {dispatch.READS[call['vendor']]}\n", call["prompt"])
                self.assertIn("\nThe file list: `", call["prompt"])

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


class RulebookUnread(unittest.TestCase):
    """How a house-reviewer's `Unread:` line is read for the rulebook, clause by clause (#231)."""

    def test_a_line_that_says_the_rulebook_was_read_is_not_unread(self) -> None:
        for unread in SAID_READ:
            with self.subTest(unread=unread):
                self.assertFalse(review.rulebook_unread(unread))

    def test_a_line_that_says_the_rulebook_went_unread_or_cannot_tell_is_unread(self) -> None:
        for unread in SAID_UNREAD:
            with self.subTest(unread=unread):
                self.assertTrue(review.rulebook_unread(unread))


class Closing(Review):
    """How a step ends on the terminal: its counts on a pass, all it printed on a failure, and either way the state
    line and the full output file's path. The file is written once the step ends, and none is there before."""

    def test_a_pass_prints_its_counts_the_state_line_and_the_path_alone(self) -> None:
        self.change(AFTER)
        self.runs.script(OTHERS[0], scripted(FOUND))
        self.runs.script(OTHERS[1], scripted(GOOD))
        self.assertEqual(self.step()[0], 1)
        self.assertEqual(self.main("--dismiss", "1", "the issue asks for the unsigned area")[0], 0)
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.stamp()
        counts, state, path = self.console.splitlines()
        read_by = ", ".join(f"{row['vendor']} {MODEL} ({review.BUG})" for row in held["reviewers"])
        self.assertEqual(
            counts,
            f"review: the stamp stands for tree {held['key'][:12]}, review {held['review']}, read by {read_by}; "
            "1 finding(s): 0 fixed, 1 dismissed; each dismissal and fault: --status",
        )
        self.assertEqual(
            state,
            f"state: branch {BRANCH}; tree {verify.working_tree()[:12]}; staged: none; not staged: tools/sample.py; "
            "next: the docs hand-over and the build report",
        )
        self.assertEqual(path, "full output: local/out/review.txt")
        # The full output file holds what the terminal did not: the stamp, and the dismissal for the report.
        full = (self.root / verify.OUT / "review.txt").read_text(encoding="utf-8")
        self.assertIn("== reviewed: tree", full)
        self.assertIn("why: the issue asks for the unsigned area", full)
        # A step whose stamp stands already, and one that owes no review, end the same way.
        code, out = self.step()
        self.assertEqual((code, len(self.console.splitlines())), (0, 3), out)
        self.assertTrue(self.console.startswith(f"review: the stamp stands for tree {held['key'][:12]}"), out)

    def test_a_stamp_whose_rows_name_no_brief_is_counted_all_the_same(self) -> None:
        self.change(AFTER)
        self.runs.script(OTHERS[0], scripted(GOOD))
        self.runs.script(OTHERS[1], scripted(GOOD))
        self.assertEqual(self.step()[0], 0)
        path = review.kept(review.STAMP)
        held = json.loads(path.read_text(encoding="utf-8"))
        for row in held["reviewers"]:
            del row["brief"]
        path.write_text(json.dumps(held) + "\n", encoding="utf-8")
        code, out = self.step()
        self.assertEqual((code, len(self.console.splitlines())), (0, 3), out)
        self.assertIn(f"{OTHERS[0]} {MODEL} ({review.BUG})", self.console)

    def test_a_full_output_file_that_cannot_be_removed_runs_no_reviewer(self) -> None:
        self.change(AFTER)
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="\n")
        real = Path.unlink

        def unlink(path: Path, missing_ok: bool = False) -> None:
            if path.name == "review.txt":
                raise PermissionError("held open")
            real(path, missing_ok=missing_ok)

        with mock.patch.object(Path, "unlink", unlink), contextlib.redirect_stdout(out):
            code = review.main(["--author", AUTHOR, "--issue", str(NUMBER)])
        out.flush()
        said = out.buffer.getvalue().decode("utf-8")
        self.assertEqual((code, self.runs.calls), (1, []), said)
        self.assertIn("local/out/review.txt could not be removed (held open)", said)

    def test_a_step_that_passed_fails_when_the_tree_moved_before_it_ended(self) -> None:
        self.change(AFTER)
        tree = verify.working_tree()
        self.assertEqual(review.closed(tree), 0)
        self.put({"README.md": "# Moved\n"})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(review.closed(tree), 1)
        self.assertIn(f"the tree changed while this step ran, from {tree[:12]}", out.getvalue())

    def test_a_failure_prints_all_it_printed_then_the_state_line(self) -> None:
        self.change(AFTER)
        self.runs.script(OTHERS[0], scripted(FOUND))
        self.runs.script(OTHERS[1], scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        *failed, state, path = self.console.splitlines()
        said = "\n".join(failed)
        self.assertIn("  1  ", said)
        self.assertIn("Claim: area() takes the absolute value, so a signed area is lost.", said)
        self.assertIn("Fails: area(-2, 3) returns 6", said)
        self.assertIn("no stamp: 1 finding(s) neither fixed nor dismissed", said)
        self.assertTrue(state.endswith("; next: what the lines above ask, then python tools/review.py"), state)
        self.assertEqual(path, "full output: local/out/review.txt")

    def test_no_full_output_file_is_there_while_a_reviewer_reads(self) -> None:
        self.change(AFTER)
        full = self.root / verify.OUT / "review.txt"
        full.parent.mkdir(parents=True)
        full.write_text(f"a step before, and its finding: {claim_of(OTHERS[0])}\n", encoding="utf-8")
        seen: list[bool] = []
        self.runs.script(OTHERS[0], scripted(GOOD))
        self.runs.script(OTHERS[1], scripted(GOOD))
        self.runs.held[OTHERS[1]] = lambda: seen.append(full.exists())
        out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", newline="\n")
        with contextlib.redirect_stdout(out):
            code = review.main(["--author", AUTHOR, "--issue", str(NUMBER)])
        self.assertEqual((code, seen), (0, [False]))
        self.assertNotIn(claim_of(OTHERS[0]), full.read_text(encoding="utf-8"))

    def test_a_dropped_review_s_dismissals_reach_the_terminal_on_a_pass(self) -> None:
        self.change(AFTER)
        self.runs.script(OTHERS[0], scripted(FOUND))
        self.runs.script(OTHERS[1], scripted(GOOD))
        self.assertEqual(self.step()[0], 1)
        self.assertEqual(self.main("--dismiss", "1", "the issue asks for the unsigned area")[0], 0)
        # The change is taken back: no review is owed, and the open one is dropped.
        self.change(BEFORE)
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assertIn("why: the issue asks for the unsigned area", self.console)
        self.assertIn("review: no review is owed: nothing outside docs/ differs", self.console)
        self.assertTrue(self.console.splitlines()[-1].startswith("full output: "), self.console)


class Finding(Review):
    """A finding holds the stamp until the lead closes it, and a malformed second reading earns none."""

    # A fix of tools/sample.py:3 that reaches a file no finding names, so its reviewer reads it.
    FIX = {
        "tools/sample.py": 'def area(w, h):\n    """The area of a rectangle."""\n    return w * h\n',
        "tools/extra.py": "SIGNED = True\n",
    }

    def setUp(self) -> None:
        super().setUp()
        # The change here is three lines, and what is tested is the second reading: the size rule is switched off.
        self.enterContext(mock.patch.object(review, "SIZE", 0))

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
        self.change(self.FIX)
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


def claim_of(vendor: str) -> str:
    """The claim of the finding found_by() gives `vendor`: each reviewer's finding can be told apart."""
    return f"{vendor} says area() takes the absolute value"


def found_by(vendor: str) -> str:
    """FOUND, its claim made claim_of(vendor)."""
    return FOUND.replace("area() takes the absolute value", claim_of(vendor))


class MovedBase(Review):
    """A review whose branch moved onto a newer origin/main is answered there, then read afresh (#239)."""

    # A fix of tools/sample.py:3, the line FOUND names: area() keeps the sign.
    FIX = {"tools/sample.py": 'def area(w, h):\n    """The area of a rectangle."""\n    return w * h\n'}
    # What main lands in a file the change does not touch.
    LANDED = {"tools/landed.py": "LANDED = True\n"}
    REASON = "the issue asks for the unsigned area"

    def opened(self, change: dict[str, str] = AFTER, detached: bool = False) -> str:
        """Commit `change` on the branch and read it, each reviewer giving a finding; return the review's id."""
        self.put(change)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", f"Issue #{NUMBER}: give area() a docstring")
        if detached:
            self.git("switch", "-q", "--detach")
        self.change({})
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(found_by(vendor)))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn("no stamp: 2 finding(s) neither fixed nor dismissed", out)
        return review.load()["id"]

    def lands(self, files: dict[str, str]) -> str:
        """Commit `files` on a branch from origin/main and return the commit; origin/main is not moved."""
        self.git("switch", "-q", "--detach", "origin/main")
        self.put(files)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", "Sample: main lands a change")
        landed = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", BRANCH)
        return landed

    def moved(self, files: dict[str, str] = LANDED) -> str:
        """Land `files` on origin/main and rebase the branch onto it; return main's new commit."""
        landed = self.lands(files)
        self.git("update-ref", "refs/remotes/origin/main", landed)
        self.git("rebase", "-q", "origin/main")
        self.change({})
        return landed

    def test_findings_are_answered_on_a_moved_base_and_a_restart_reads_the_change_from_there(self) -> None:
        opened = self.opened()
        landed = self.moved()
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn("answer each finding still open with --fixed N or --dismiss N WHY, then --restart", out)
        # The rebase moved the tree, and the change in it is the one that was read: nothing is fixed.
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 1, out)
        self.assertIn(f"is what the branch's move on {review.MAIN} makes of the one", out)
        self.assertIn("so finding 1 is not fixed", out)
        self.change(self.FIX)
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 0, out)
        self.assertIn("--restart reads the change from there", out)
        code, out = self.main("--dismiss", "2", self.REASON)
        self.assertEqual(code, 0, out)
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step("--restart")
        self.assertEqual(code, 0, out)
        self.assertIn(f"dropped review {opened}", out)
        held = self.assert_stamped(out)
        self.assertEqual(held["base"], review.key_of(landed))
        self.assertNotEqual(held["review"], opened)
        # The review log is the record that keeps the answers the restart dropped with the review.
        answers = {
            record["n"]: (record["outcome"], record["reason"])
            for record in self.logged()
            if record.get("review") == opened and record.get("kind") == "outcome"
        }
        self.assertEqual(answers, {1: ("fixed", ""), 2: ("dismissed", self.REASON)})

    def test_no_finding_is_dropped_unanswered_on_either_base(self) -> None:
        self.opened()
        for move in (lambda: None, self.moved):
            move()
            code, out = self.step("--restart")
            self.assertEqual(code, 1, out)
            self.assertIn("drops no finding unanswered. Fix or dismiss each first: 1, 2", out)
        self.assertEqual([found["outcome"] for found in review.load()["findings"]], ["open", "open"])

    def test_a_fetch_that_moves_the_base_under_an_unchanged_tree_fixes_nothing(self) -> None:
        # The branch already holds main's newer change, and this checkout's origin/main is behind it until a fetch.
        self.git("merge", "-q", "--no-edit", self.lands(self.LANDED))
        self.opened()
        self.git("update-ref", "refs/remotes/origin/main", self.git("rev-parse", "HEAD~1"))
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 1, out)
        self.assertIn(f"nothing outside {review.UNREVIEWED}/ has changed since", out)

    def test_main_s_edit_far_from_the_change_in_the_same_file_fixes_nothing(self) -> None:
        start = "def area(w, h):\n    return w * h\n" + "".join(f"\n\nN{n} = {n}\n" for n in range(10))
        self.put({"tools/sample.py": start})
        self.git("add", "--all")
        self.git("commit", "-q", "-m", "Sample: a longer base")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.opened({"tools/sample.py": start.replace("return w * h", "return abs(w * h)")})
        ended = start + "\n\nLAST = True\n"
        self.moved({"tools/sample.py": ended})
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 1, out)
        self.assertIn("so finding 1 is not fixed", out)
        self.change({"tools/sample.py": ended.replace("    return w * h", '    """Signed."""\n    return w * h')})
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 0, out)

    def test_a_fix_that_moves_a_line_of_the_change_elsewhere_in_its_file_is_a_fix(self) -> None:
        before = BEFORE["tools/sample.py"]
        self.opened({"tools/sample.py": before + "SIGNED = False\n"})
        self.moved()
        self.change({"tools/sample.py": "SIGNED = False\n" + before})
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 0, out)

    def test_a_part_of_the_change_that_main_lands_too_fixes_nothing(self) -> None:
        self.opened({**AFTER, **self.LANDED})
        self.moved({**self.LANDED, "tools/unrelated.py": "UNRELATED = True\n"})
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 1, out)
        self.assertIn("so finding 1 is not fixed", out)

    def test_a_conflict_resolved_to_the_side_that_was_read_fixes_nothing(self) -> None:
        self.opened({**AFTER, "tools/landed.py": "LANDED = False\n"})
        self.git("update-ref", "refs/remotes/origin/main", self.lands(self.LANDED))
        self.git("merge", "-q", "--no-edit", "-X", "ours", "origin/main")
        self.change({})
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 1, out)
        self.assertIn("so finding 1 is not fixed", out)

    def test_main_s_change_of_a_mode_beside_the_change_s_edit_fixes_nothing(self) -> None:
        self.opened()
        self.git("switch", "-q", "--detach", "origin/main")
        self.git("update-index", "--chmod=+x", "tools/sample.py")
        self.git("commit", "-q", "-m", "Sample: main makes the sample runnable")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("switch", "-q", BRANCH)
        self.git("rebase", "-q", "origin/main")
        self.change({})
        self.assertEqual(self.git("ls-files", "-s", "tools/sample.py").split()[0], "100755")
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 1, out)
        self.assertIn("so finding 1 is not fixed", out)

    def test_a_merge_git_cannot_run_is_never_a_fix(self) -> None:
        sides = [("100644", digit * 40) for digit in "123"]
        with self.assertRaises(subprocess.CalledProcessError):
            review.carried_on(*sides)

    def answered_elsewhere(self, detached: bool) -> None:
        """Open a review on the branch, or on a detached HEAD, move the branch onto a newer main, check out another
        branch or a detached HEAD there, and see that no finding is answered."""
        self.opened(detached=detached)
        self.git("switch", "-q", BRANCH)
        self.moved()
        self.git("switch", "-q", *(("--detach",) if detached else ("-c", "another")))
        code, out = self.main("--dismiss", "1", self.REASON)
        self.assertEqual(code, 1, out)
        self.assertIn("that is not what is checked out now: check that out", out)
        self.assertEqual(review.load()["findings"][0]["outcome"], "open")

    def test_another_branch_answers_no_finding(self) -> None:
        self.answered_elsewhere(detached=False)

    def test_a_detached_head_names_no_branch_and_opens_no_review(self) -> None:
        # No branch names the change, so how often each reviewer read it cannot be counted (#263).
        self.put(AFTER)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", f"Issue #{NUMBER}: give area() a docstring")
        self.git("switch", "-q", "--detach")
        self.change({})
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn("HEAD is detached, so no branch names the change", out)
        self.assertEqual(self.runs.calls, [])
        self.assertIsNone(review.load())


class Preview(Review):
    """A report that counts so far is shown to the lead while another reviewer still reads, and to nobody else.

    The slow reviewer is a stand-in that waits, inside its run, until the review's output holds what the lead
    is to read, then does what the lead may do before the last run ends, and only then answers.
    """

    # How long a slow stand-in waits for the output it is held for before the test fails.
    WAIT = 30.0
    FIX = {"tools/sample.py": 'def area(w, h):\n    """The area of a rectangle."""\n    return w * h\n'}

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(mock.patch.object(review, "scratch_home", return_value=self.folder / "scratch"))

    def clone(self) -> Path:
        """Where --scratch makes the clone of the working tree as it stands."""
        found = list(review.scratch_home().glob(f"{self.root.name}-*-{verify.working_tree()[: review.FOLDER_KEY]}"))
        self.assertEqual(len(found), 1, found)
        return found[0]

    def lead_reads(self, text: str, kept: bool = False) -> str:
        """Inside a run: wait until the review's output holds `text`, and give what the lead can read by then: what
        reached the terminal. With `kept`, `text` is looked for in what the step keeps until it ends as well."""
        held = sys.stdout
        lead = held.console if isinstance(held, verify.Held) else held
        end = time.monotonic() + self.WAIT
        while True:
            out = lead.buffer.getvalue().decode("utf-8")
            if text in out or (kept and text in held.since()):
                return out
            if time.monotonic() > end:
                raise AssertionError(f"the review printed no {text!r} while a run was held: {out}")
            time.sleep(0.01)

    def previewed(self, first: str, last: str) -> None:
        """`first` ends while `last` still reads: the lead reads `first`'s report, and nothing it does then counts."""
        self.change(AFTER)
        for vendor in (first, last):
            self.runs.script(vendor, scripted(found_by(vendor)))
        key = review.key_of(verify.working_tree())
        seen: dict[str, object] = {}

        def slow() -> None:
            seen["out"] = self.lead_reads(review.PROVISIONAL)
            # The preview adds no file: not the open review, the review log, or one beside the diff. The run log is
            # dispatch.run's, and the stand-in writes none: the class Apart shows it holds no answer while one reads.
            written = [path for path in self.folder.rglob("*") if path.is_file()]
            seen["files"] = [path for path in written if claim_of(first).encode() in path.read_bytes()]
            seen["status"] = self.main("--status")
            seen["closing"] = [
                self.main("--fixed", "1"),
                self.main("--dismiss", "1", "the lead read it in the preview"),
                self.main("--author", AUTHOR, "--without", last),
            ]
            # A scratch reproduction: the finding's case, then the fix, run in the clone and not in the worktree.
            seen["scratch"] = self.main("--scratch")
            clone = self.clone()
            case = "import sample; print(sample.area(-2, 3))"
            seen["before"] = launch.run(
                [sys.executable, "-c", case], cwd=clone / "tools", capture_output=True, text=True, check=True
            ).stdout.strip()
            (clone / "tools/sample.py").write_text(self.FIX["tools/sample.py"], encoding="utf-8")
            seen["after"] = launch.run(
                [sys.executable, "-c", case], cwd=clone / "tools", capture_output=True, text=True, check=True
            ).stdout.strip()
            seen["key"] = review.key_of(verify.working_tree())

        self.runs.held[last] = slow
        code, out = self.step()
        self.assertEqual(code, 1, out)
        # What the lead read before the last run ended: the first report, numbered as it is kept, and no other.
        lead = seen["out"]
        self.assertIn(f"-- preview: {first} {MODEL}, the {review.BUG}, read it in 1.0 s; 1 still read", lead)
        self.assertIn(f"  1  {first}  tools/sample.py:3  provisional", lead)
        self.assertIn(claim_of(first), lead)
        self.assertNotIn(claim_of(last), lead)
        self.assertEqual(seen["files"], [])
        self.assertNotIn(claim_of(first), next(call for call in self.runs.calls if call["vendor"] == last)["prompt"])
        # Nothing the lead did then closed, waived or stamped: the review was not saved, and a second command waits.
        code, said = seen["status"]
        self.assertEqual(code, 1, said)
        self.assertIn("no review has been run here", said)
        self.assertNotIn(claim_of(first), said)
        for code, said in seen["closing"]:
            self.assertEqual(code, 1, said)
            self.assertIn("another review command is running", said)
        # The reproduction ran in the clone: it showed the finding and its fix, and the tree under review is as it was.
        self.assertEqual(seen["scratch"][0], 0, seen["scratch"][1])
        self.assertEqual((seen["before"], seen["after"]), ("6", "-6"))
        self.assertEqual(seen["key"], key)
        # Each finding is kept once, numbered in the order its report came in: the preview's number is its own.
        kept = [(found["n"], found["vendor"], found["claim"]) for found in review.load()["findings"]]
        self.assertEqual([(n, vendor) for n, vendor, _ in kept], [(1, first), (2, last)])
        self.assertEqual([claim.startswith(claim_of(vendor)) for _, vendor, claim in kept], [True, True])
        self.assertIn(f"  1  {first}  tools/sample.py:3  open", out)
        self.assertIn(f"  2  {last}  tools/sample.py:3  open", out)
        self.assertNotIn(review.WAIVED, out)
        self.assertEqual([entry["n"] for entry in self.logged() if entry["kind"] == "finding"], [1, 2])
        self.assert_unstamped()
        # The fix found in the clone is made in the worktree once the run has ended. It changes the line both
        # findings named and nothing else, so neither reviewer reads it, and the stamp names both fixes.
        self.change(self.FIX)
        code, said = self.main("--fixed", "1", "2")
        self.assertEqual(code, 0, said)
        self.runs.held.clear()
        calls = len(self.runs.calls)
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual((held["fixed"], held["dismissed"]), (2, 0))
        self.assertEqual([found["n"] for found in held["unread_back"]], [1, 2])
        self.assertEqual(len(self.runs.calls), calls)

    def test_the_first_report_is_previewed_while_the_second_reviewer_reads(self) -> None:
        self.previewed(OTHERS[0], OTHERS[1])

    def test_the_first_report_is_previewed_when_the_reviewers_end_in_reverse_order(self) -> None:
        self.previewed(OTHERS[1], OTHERS[0])

    def test_a_failed_or_malformed_answer_gives_no_preview_and_still_holds_the_stamp(self) -> None:
        self.change(AFTER)
        for case in ("a run that never finished", "no unread line", "another word"):
            with self.subTest(case=case):
                self.runs.script(TESTED, MALFORMED[case][0])
                self.runs.script(OTHERS[1], scripted(found_by(OTHERS[1])))
                seen: list[str] = []
                self.runs.held[OTHERS[1]] = lambda seen=seen: seen.append(self.lead_reads(f"-- {TESTED} has ended"))
                # Both reviewers read afresh in each case: a preview is owed only while another still reads.
                code, out = self.step()
                self.assertEqual(code, 1, out)
                self.assertIn(f"-- {TESTED} has ended and gives no preview: ", seen[0])
                self.assertIn(MALFORMED[case][1], seen[0])
                self.assertNotIn("-- preview:", out)
                self.assertIn(f"no stamp: {TESTED} has not reported", out)
                self.assert_unstamped()
                # Each case is a change no reviewer has read: a restart would count the reading the other gave
                # (#263), so the review and the log that counts it are both cleared between cases.
                review.kept(review.STATE).unlink()
                for kept in self.logs.glob(review.LOG.format(month="*")):
                    kept.unlink()

    def moved(self, answer: str) -> str:
        """The first reviewer gives `answer` and is previewed; the lead then edits the worktree. The output."""
        self.change(AFTER)
        self.runs.script(OTHERS[0], scripted(answer))
        self.runs.script(OTHERS[1], scripted(GOOD))

        def slow() -> None:
            # A preview with no finding is kept, and reaches the terminal only if the step fails.
            self.lead_reads(review.PROVISIONAL, kept=True)
            # The lead fixes the finding in the worktree itself, and not in a scratch clone.
            self.put(self.FIX)

        self.runs.held[OTHERS[1]] = slow
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn(f"-- preview: {OTHERS[0]} {MODEL}", out)
        self.assertIn(f"!! the tree outside docs/ changed while the reviewers read: {review.VOID}", out)
        state = review.load()
        self.assertEqual((state["findings"], [row["readings"] for row in state["reviewers"].values()]), ([], [[], []]))
        self.assertIsNone(self.stamp())
        return out

    def test_a_tree_that_moves_while_the_reviewers_read_voids_every_preview(self) -> None:
        self.assertIn(f"  1  {OTHERS[0]}  tools/sample.py:3  provisional", self.moved(found_by(OTHERS[0])))

    def test_a_tree_that_moves_voids_a_preview_with_no_finding(self) -> None:
        self.assertIn("   no finding", self.moved(GOOD))

    def test_a_scratch_clone_holds_the_tree_verify_passed_and_no_other(self) -> None:
        self.change(AFTER)
        index = self.root / ".git" / "index"
        held = index.read_bytes()
        # A temporary folder inside the repository is refused: a reviewer could read the lead's edits there.
        with mock.patch.object(review, "scratch_home", return_value=self.root / "local" / "tmp"):
            code, out = self.main("--scratch")
        self.assertEqual(code, 1, out)
        self.assertIn("is inside the repository", out)
        self.assertFalse((self.root / "local" / "tmp").exists())
        # The index a caller's variable names is left alone, and the clone is made whole, with nothing left beside it.
        with mock.patch.dict(os.environ, {"GIT_INDEX_FILE": str(index)}):
            code, out = self.main("--scratch")
        self.assertEqual(code, 0, out)
        self.assertEqual(index.read_bytes(), held)
        clone = self.clone()
        self.assertEqual([path.name for path in review.scratch_home().iterdir()], [clone.name])
        self.assertFalse(clone.is_relative_to(self.root))
        self.assertIn(str(clone), out)
        self.assertEqual((clone / "tools/sample.py").read_text(encoding="utf-8"), AFTER["tools/sample.py"])
        staged = launch.run(
            ["git", "diff", "--cached", "--name-only"], cwd=clone, capture_output=True, text=True, check=True
        )
        self.assertEqual(staged.stdout.split(), ["tools/sample.py"])
        (clone / "README.md").write_text("# Edited in the clone\n", encoding="utf-8")
        code, out = self.main("--scratch")
        self.assertEqual(code, 0, out)
        self.assertIn("is there already, as it was left", out)
        self.assertEqual((self.root / "README.md").read_text(encoding="utf-8"), BEFORE["README.md"])
        self.put({"README.md": "# Edited after verify\n"})
        code, out = self.main("--scratch")
        self.assertEqual(code, 1, out)
        self.assertIn("verify has not passed this tree", out)


class Apart(Review):
    """A reviewer still reading finds no other reviewer's answer by its path, and a reading made alone says so.

    Here dispatch.run is dispatch's own, and the CLI alone is stood in for, at `_attempt`: the run folder, the
    record, its stub and the log are the ones a review writes. The fast reviewer leaves its answer where codex
    leaves one, in its run's folder; the slow one waits until the fast one's run has ended, then looks for that
    answer there and in every file under the scratch folder, which holds the repository and the logs.
    """

    WAIT = 30.0

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(mock.patch.object(dispatch, "run", REAL_RUN))
        self.enterContext(mock.patch.object(dispatch, "_attempt", side_effect=self.attempt))
        self.enterContext(mock.patch.object(dispatch, "_version", return_value="stand-in 1.0"))
        self.enterContext(mock.patch.object(dispatch, "_forget", return_value="no: a stand-in gives no conversation"))
        self.fast, self.slow = OTHERS
        self.ended = threading.Event()
        self.seen: dict[str, object] = {}

    def attempt(self, vendor: str, _model: str, _effort: str, prompt: str, folder: Path, *_: object) -> tuple:
        path = re.search(r"^The diff: `([^`]+)`", prompt, re.MULTILINE)[1]
        last = (self.root / path).read_text(encoding="utf-8").splitlines()[-1]
        word = last.removeprefix(review.ENDING.format(word=""))
        if vendor == self.fast:
            answer = found_by(vendor).format(word=word)
            (folder / "answer.txt").write_text(answer, encoding="utf-8")
            self.seen["folder"] = folder
            self.ended.set()
            return "ok", answer, "", {}, ""
        self.assertTrue(self.ended.wait(self.WAIT), "the fast reviewer never answered")
        # Until the fast run's stub is written, its run has not returned: then its record would be in the log.
        stubs, end = [], time.monotonic() + self.WAIT
        while not stubs and time.monotonic() < end:
            stubs = [stub for stub in dispatch.ended() if stub["vendor"] == self.fast]
            time.sleep(0.01)
        self.seen["stub"] = stubs
        claim = claim_of(self.fast).encode()
        files = [path for path in self.folder.rglob("*") if path.is_file()]
        self.seen["holding"] = [path for path in files if claim in path.read_bytes()]
        self.seen["answer file"] = (self.seen["folder"] / "answer.txt").exists()
        self.seen["logged"] = [entry for entry in dispatch.entries() if entry["vendor"] == self.fast]
        return "ok", GOOD.format(word=word), "", {}, ""

    def test_the_slow_reviewer_finds_no_answer_of_the_fast_one_and_the_log_holds_both_after(self) -> None:
        self.change(AFTER)
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertEqual(len(self.seen["stub"]), 1, "the fast run ended and its stub was written")
        self.assertNotIn(claim_of(self.fast).encode(), json.dumps(self.seen["stub"]).encode())
        self.assertEqual(self.seen["holding"], [])
        self.assertFalse(self.seen["answer file"])
        self.assertEqual(self.seen["logged"], [])
        # Once the reading has ended, the run log holds each answer whole, the fast one's first, as it ended first.
        logged = [entry for entry in dispatch.entries() if entry["kind"] == review.KIND]
        self.assertEqual([entry["vendor"] for entry in logged], [self.fast, self.slow])
        self.assertIn(claim_of(self.fast), logged[0]["output"])
        self.assertIn("Findings: none", logged[1]["output"])
        readings = [entry for entry in self.logged() if entry["kind"] == "reading"]
        self.assertEqual([entry["runs"] for entry in readings], [[entry["dispatch_id"]] for entry in logged])
        self.assertEqual([entry["apart"] for entry in readings], [True, True])
        self.assertNotIn(" alone:", out)


class Alone(Review):
    """A reviewer run on a later command, after another's answer to its round was written, reads that round alone.

    dispatch.run is dispatch's own here, so each answer reaches the run log as a review releases it; the CLI is
    the scripted stand-in, reached through `_attempt`.
    """

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(mock.patch.object(dispatch, "run", REAL_RUN))
        self.enterContext(mock.patch.object(dispatch, "_attempt", side_effect=self.attempt))
        self.enterContext(mock.patch.object(dispatch, "_version", return_value="stand-in 1.0"))
        self.enterContext(mock.patch.object(dispatch, "_forget", return_value="no: a stand-in gives no conversation"))

    def attempt(self, vendor: str, _model: str, _effort: str, prompt: str, *_: object) -> tuple:
        done = self.runs(vendor, "", prompt)
        return done.status, done.output, done.error, {}, ""

    def test_an_answer_in_the_run_log_with_no_reading_kept_still_counts_and_a_log_unread_is_said(self) -> None:
        self.change(AFTER)
        first, late = OTHERS
        self.runs.script(first, scripted(GOOD))
        self.runs.script(late, MALFORMED["a run that never finished"][0])
        self.assertEqual(self.step()[0], 1)
        state = review.load()
        # As a command interrupted after the run was released and before its reading was kept would leave it.
        state["reviewers"][first]["readings"] = []
        self.assertEqual(review.read_before(state, late), [first])
        self.assertEqual(review.read_before(state, first), [])
        said = io.StringIO()
        with mock.patch.object(dispatch, "entries", side_effect=PermissionError), contextlib.redirect_stdout(said):
            self.assertEqual(review.read_before(state, late), [])
        self.assertIn("the run log could not be read (PermissionError)", said.getvalue())

    def test_a_reviewer_that_timed_out_reads_round_one_alone_and_its_record_says_so(self) -> None:
        self.change(AFTER)
        first, late = OTHERS
        self.runs.script(first, scripted(found_by(first)))
        self.runs.script(late, MALFORMED["a run that never finished"][0])
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertNotIn(" alone:", out)
        self.runs.script(late, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn(f"-- {late} reads round 1 alone: {first}'s answer to it was written before. {review.ALONE}", out)
        readings = [entry for entry in self.logged() if entry["kind"] == "reading"]
        said = sorted((entry["vendor"], entry["status"], entry["apart"]) for entry in readings)
        self.assertEqual(said, sorted([(first, "ok", True), (late, "timeout", True), (late, "ok", False)]))
        # The reviewer that read first is not run again for round 1, and reads no round alone.
        self.assertEqual(sorted(call["vendor"] for call in self.runs.calls), sorted([first, late, late]))

    def test_a_refused_answer_was_written_too_so_the_next_reader_of_its_round_reads_alone(self) -> None:
        self.change(AFTER)
        refused, late = OTHERS
        self.runs.script(refused, MALFORMED["another word"][0])
        self.runs.script(late, MALFORMED["a run that never finished"][0])
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertNotIn(" alone:", out)
        # Both read round 1 again: the late one could open the refused answer, and the refused one had none to open.
        self.runs.script(refused, scripted(GOOD))
        self.runs.script(late, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assertIn(f"-- {late} reads round 1 alone: {refused}'s answer to it was written before.", out)
        self.assertNotIn(f"-- {refused} reads round 1 alone", out)
        again = [entry for entry in self.logged() if entry["kind"] == "reading" and entry["status"] == "ok"]
        self.assertEqual({entry["vendor"]: entry["apart"] for entry in again}, {refused: True, late: False})


def found_at(*places: str) -> str:
    """A report in the brief's shape with a finding at each of `places`, in order."""
    entries = [line for place in places for line in (f"Finding: {place}", CLAIM, FAILS, "")]
    return report("Diff end: {word}", "", *entries, "Unread: none", "", "Fault: none")


# A change whose file is long enough for a fix to lie far from the line a finding names, and the finding there.
LONG = [
    "def area(w, h):",
    '    """The area of a rectangle."""',
    "    return abs(w * h)",
    "",
    *(f"# note {number}" for number in range(5, 46)),
]
NAMED = "tools/sample.py:3"


def added(many: int) -> dict[str, str]:
    """LONG with `many` lines added right after its line 3, the line NAMED names."""
    lines = [*LONG[:3], *(f"# added {number}" for number in range(many)), *LONG[3:]]
    return {"tools/sample.py": "\n".join(lines) + "\n"}


def edited(*lines: int, more: dict[str, str] | None = None) -> dict[str, str]:
    """LONG with each of `lines` changed, by number from 1, and the files of `more` beside it."""
    text = [f"{line}  # fixed" if number in lines else line for number, line in enumerate(LONG, 1)]
    return {"tools/sample.py": "\n".join(text) + "\n", **(more or {})}


def sized(many: int, fixed: bool = False, more: dict[str, str] | None = None) -> dict[str, str]:
    """The first `many` lines of LONG, a change of `many` lines to the file of BEFORE; its line 3 changed when
    `fixed`, and the files of `more` beside it."""
    text = [f"{line}  # fixed" if fixed and number == 3 else line for number, line in enumerate(LONG[:many], 1)]
    return {"tools/sample.py": "\n".join(text) + "\n", **(more or {})}


# The size under which a change's fixes are not read back, whatever a test stands in for it.
SIZE = review.SIZE
# A file of numbered lines, and a skill: as it starts, as its fix leaves it, and the line a finding names in it.
BODY = "".join(f"line {number}\n" for number in range(1, 46))
SKILL = "".join(f"step {number}\n" for number in range(1, 46))
SKILL_FIXED = SKILL.replace("step 3\n", "step 3 fixed\n")
SKILL_NAMED = ".agents/skills/s/SKILL.md:3"


def skilled(source: str, copy: str | None = None) -> dict[str, str]:
    """edited(3), and the skill `s` written as `source`, its Claude copy as `copy`, the same unless given."""
    copied = source if copy is None else copy
    return edited(3, more={".agents/skills/s/SKILL.md": source, ".claude/skills/s/SKILL.md": copied})


class OneReading(Review):
    """A reviewer reads a change once, and the fixes since only when they call for it (calls_for())."""

    def fixed(
        self,
        fix: dict[str, str],
        raised: dict[str, tuple[str, ...]],
        second: tuple[str, ...] = (),
        start: dict[str, str] | None = None,
        between: Callable[[], None] = lambda: None,
    ) -> str:
        """Each reviewer raises the findings `raised` gives it on the change `start`, edited() unless given; the
        lead calls `between`, makes `fix` and marks every finding fixed; each vendor of `second` answers a second
        reading. The output of the step after, which stamps."""
        self.change(start or edited())
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(found_at(*raised[vendor]) if raised.get(vendor) else GOOD))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        between()
        self.change(fix)
        numbers = [str(found["n"]) for found in review.load()["findings"]]
        code, out = self.main("--fixed", *numbers)
        self.assertEqual(code, 0, out)
        for vendor in second:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual(len(self.runs.calls), len(OTHERS) + len(second))
        self.assertEqual(sorted(call["vendor"] for call in self.runs.calls[len(OTHERS) :]), sorted(second))
        self.assertTrue(all("Reading: the second" in call["prompt"] for call in self.runs.calls[len(OTHERS) :]))
        read_back = {found["vendor"] for found in held["unread_back"]}
        self.assertFalse(read_back & set(second))
        return out

    def once(self, fix: dict[str, str], *places: str, start: dict[str, str] | None = None) -> str:
        """OTHERS[0] raises a finding at each of `places`, and the fix of them is read by nobody: the stamp says so.
        The output of the step that stamps."""
        out = self.fixed(fix, {OTHERS[0]: places}, start=start)
        self.assertIn(f"{OTHERS[0]} does not read again, and the stamp names its fixes as not read back", out)
        self.assertEqual([found["n"] for found in self.stamp()["unread_back"]], list(range(1, len(places) + 1)))
        return out

    def twice(self, fix: dict[str, str], why: str, *places: str, **given: object) -> None:
        """OTHERS[0] raises a finding at each of `places`, NAMED unless given, and the fix of them is read a second
        time, for `why`. `given` goes to fixed()."""
        out = self.fixed(fix, {OTHERS[0]: places or (NAMED,)}, second=(OTHERS[0],), **given)
        self.assertIn(f"{OTHERS[0]} reads the fixes since it read: {why}", out)
        self.assertEqual(self.stamp()["unread_back"], [])

    def test_a_fix_at_the_line_named_is_stamped_after_one_reading_by_each_reviewer(self) -> None:
        self.once(edited(3), NAMED)

    def test_a_fix_within_the_reach_of_the_line_named_is_read_by_nobody(self) -> None:
        self.once(edited(3, 3 + review.FIX_REACH), NAMED)

    def test_a_fix_past_the_reach_of_the_line_named_is_read_a_second_time(self) -> None:
        far = 3 + review.FIX_REACH + 1
        self.twice(edited(3, far), f"they change tools/sample.py:{far}, more than {review.FIX_REACH} lines")

    def test_a_fix_in_a_file_no_finding_names_is_read_a_second_time(self) -> None:
        self.twice(edited(3, more={"tools/extra.py": "SIGNED = True\n"}), "they change tools/extra.py, which no")

    def test_a_fix_of_more_lines_than_the_limit_is_read_a_second_time_however_near(self) -> None:
        # Lines added right after the line named, one more than the limit allows.
        many = review.FIX_LINES + 1
        self.twice(added(many), f"they change {many} lines, more than")

    def test_a_fix_of_as_many_lines_as_the_limit_at_the_line_named_is_read_by_nobody(self) -> None:
        self.once(added(review.FIX_LINES), NAMED)

    def test_fifty_lines_of_fixes_at_the_line_named_are_read_a_second_time(self) -> None:
        # The dev's rule for #191 (2026-12-15): no fix of 50 lines or more goes unread, however near.
        self.twice(added(50), "they change 50 lines, more than")

    def test_forty_nine_lines_of_fixes_at_the_line_named_are_read_by_nobody(self) -> None:
        self.once(added(49), NAMED)

    def test_a_fix_no_finding_names_is_read_by_nobody_in_a_change_one_line_under_the_size(self) -> None:
        # With the fix, a line in a file no finding names, the change is one line short of SIZE (#283).
        extra = {"tools/extra.py": "SIGNED = True\n"}
        out = self.fixed(sized(SIZE - 2, True, extra), {OTHERS[0]: (NAMED,)}, start=sized(SIZE - 2))
        why = f"the change adds and removes {SIZE - 1} line(s), fewer than {SIZE}"
        self.assertIn(f"{OTHERS[0]} does not read again, and the stamp names its fixes as not read back: {why}", out)
        self.assertEqual([found["n"] for found in self.stamp()["unread_back"]], [1])

    def test_a_fix_no_finding_names_is_read_a_second_time_in_a_change_of_the_size(self) -> None:
        extra = {"tools/extra.py": "SIGNED = True\n"}
        self.twice(sized(SIZE - 1, True, extra), "they change tools/extra.py, which no", start=sized(SIZE - 1))

    def test_fixes_that_cut_a_change_read_at_the_size_to_under_it_are_read_a_second_time(self) -> None:
        # The lines taken out lie past the reach of the line named: a change read as a short one would spare them.
        far = 3 + review.FIX_REACH + 1
        why = f"they change tools/sample.py:{far}, more than {review.FIX_REACH} lines"
        cut = sized(SIZE - 12, True)
        out = self.fixed(cut, {OTHERS[0]: (NAMED,)}, second=(OTHERS[0],), start=sized(SIZE + 8))
        self.assertIn(f"{OTHERS[0]} reads the fixes since it read: {why}", out)
        # The line that says which review it is promises no more than the step does.
        self.assertIn("a code review, read by ", out)
        self.assertIn(f"a reviewer read it at {SIZE} lines or more", out)
        self.assertNotIn("a short code review", out)
        self.assertEqual(self.stamp()["unread_back"], [])

    def test_a_fix_no_finding_names_is_read_a_second_time_in_a_short_change_that_holds_a_lint_or_pin_file(
        self,
    ) -> None:
        # The dev's ruling on #289: a change that holds a lint or pin file is never short, so the fix that a change
        # one line under the size leaves unread is read back here.
        extra, pinned = {"tools/extra.py": "SIGNED = True\n"}, {"Cargo.toml": "[workspace]\n"}
        start, fix = sized(3, more=pinned), sized(3, True, {**extra, **pinned})
        out = self.fixed(fix, {OTHERS[0]: (NAMED,)}, second=(OTHERS[0],), start=start)
        self.assertIn(f"{OTHERS[0]} reads the fixes since it read: they change tools/extra.py, which no", out)
        self.assertIn("and it holds Cargo.toml, a lint or pin file, so it is never short", out)
        self.assertNotIn("a short code review", out)
        self.assertEqual(self.stamp()["unread_back"], [])

    def test_fixes_that_take_a_lint_or_pin_file_out_of_a_short_change_are_read_a_second_time(self) -> None:
        # The change as the reviewer read it held the file: its fixes are held to step 4 as that change's.
        start = sized(3, more={"tools/extra.py": "SIGNED = True\n", ".cargo/config.toml": "[build]\n"})
        fix = sized(3, True, {"tools/extra.py": "SIGNED = False\n"})
        out = self.fixed(
            fix,
            {OTHERS[0]: (NAMED,)},
            second=(OTHERS[0],),
            start=start,
            between=lambda: (self.root / ".cargo/config.toml").unlink(),
        )
        self.assertIn(f"{OTHERS[0]} reads the fixes since it read: they change ", out)
        self.assertIn("a reviewer read it holding .cargo/config.toml, a lint or pin file, so it is never short", out)
        self.assertNotIn("a short code review", out)
        self.assertEqual(self.stamp()["unread_back"], [])

    def test_a_fix_inside_the_lines_a_finding_names_is_read_by_nobody(self) -> None:
        # The fix is past the reach of the range's first line, so only its last line holds it.
        last = 2 + review.FIX_REACH + 1
        self.once(edited(last), f"tools/sample.py:2-{last}")

    def test_a_repository_that_colours_its_diffs_gives_the_same_answer(self) -> None:
        self.git("config", "color.diff", "always")
        self.once(edited(3), NAMED)

    def test_a_path_spelled_another_way_is_the_same_file(self) -> None:
        self.once(edited(3), "./tools/sample.py:3")

    def test_fixes_at_each_reviewers_own_findings_are_read_by_neither(self) -> None:
        # The two lines are further apart than the reach: each fix is near one reviewer's finding alone.
        far = 3 + review.FIX_REACH + 1
        out = self.fixed(edited(3, far), {OTHERS[0]: (NAMED,), OTHERS[1]: (f"tools/sample.py:{far}",)})
        for vendor in OTHERS:
            self.assertIn(f"{vendor} does not read again", out)
        self.assertEqual(sorted(found["vendor"] for found in self.stamp()["unread_back"]), sorted(OTHERS))

    def test_a_finding_marked_fixed_with_no_change_near_it_is_read_a_second_time(self) -> None:
        far = 3 + review.FIX_REACH + 1
        why = f"finding 2 names tools/sample.py:{far}, and they change no line within {review.FIX_REACH} of it"
        self.twice(edited(3), why, NAMED, f"tools/sample.py:{far}")

    def test_a_finding_marked_fixed_with_a_change_at_the_reach_of_it_is_read_by_nobody(self) -> None:
        self.once(edited(3), NAMED, f"tools/sample.py:{3 + review.FIX_REACH}")

    def test_a_range_to_a_huge_line_is_held_as_its_ends(self) -> None:
        self.once(edited(3), f"tools/sample.py:3-{10**15}")

    def test_a_change_of_a_files_mode_beside_a_near_edit_is_read_a_second_time(self) -> None:
        def executable() -> None:
            # A mode is the index's where git keeps no file mode, as on Windows, and the file's elsewhere: set both.
            self.git("update-index", "--chmod=+x", "tools/sample.py")
            (self.root / "tools/sample.py").chmod(0o755)

        self.twice(edited(3), "they change the mode of tools/sample.py", between=executable)

    def test_a_path_is_never_read_as_a_pattern(self) -> None:
        body = "".join(f"line {number}\n" for number in range(1, 46))
        start = {"tools/file[1].py": body, "tools/file1.py": body}
        fix = {
            "tools/file[1].py": body.replace("line 3\n", "line 3 fixed\n"),
            "tools/file1.py": body.replace("line 40\n", "line 40 fixed\n"),
        }
        self.once(fix, "tools/file[1].py:3", "tools/file1.py:40", start=start)

    def test_hunks_git_would_join_by_its_configuration_are_held_apart(self) -> None:
        # Two changes with a line between them past the reach of both, which a joined hunk would hold.
        far = 3 + 2 * review.FIX_REACH + 2
        self.git("config", "diff.interHunkContext", str(far))
        body = "".join(f"line {number}\n" for number in range(1, far + 10))
        fix = body.replace("line 3\n", "line 3 fixed\n").replace(f"line {far}\n", f"line {far} fixed\n")
        start = {"tools/sample.py": body}
        self.once({"tools/sample.py": fix}, NAMED, f"tools/sample.py:{far}", start=start)

    def set_env(self, **given: str) -> Callable[[], None]:
        """What sets `given` in the environment for the rest of the test, as a lead's shell may have it set."""

        def setting() -> None:
            for name, value in given.items():
                self.addCleanup(os.environ.pop, name, None)
                os.environ[name] = value

        return setting

    def test_context_the_environment_asks_for_is_never_counted_as_changed(self) -> None:
        body = "".join(f"line {number}\n" for number in range(1, 46))
        fix = {"tools/sample.py": body.replace("line 10\n", "line 10 fixed\n")}
        # Past the reach of line 10, the line changed, and within it of line 13, the last line of 3 of context.
        far = 10 + review.FIX_REACH + 2
        why = f"finding 2 names tools/sample.py:{far}, and they change no line within"
        between = self.set_env(GIT_DIFF_OPTS="--unified=3")
        places = ("tools/sample.py:10", f"tools/sample.py:{far}")
        self.twice(fix, why, *places, start={"tools/sample.py": body}, between=between)

    def test_a_literal_path_the_environment_asks_for_still_finds_its_file(self) -> None:
        self.fixed(edited(3), {OTHERS[0]: (NAMED,)}, between=self.set_env(GIT_LITERAL_PATHSPECS="1"))

    def test_a_binary_file_a_finding_names_is_said_to_be_binary(self) -> None:
        start = {**edited(), "tools/blob.bin": "\0one\n"}
        why = "they change tools/blob.bin, a binary file"
        self.twice({"tools/blob.bin": "\0two\n"}, why, "tools/blob.bin:1", start=start)

    def test_a_fix_another_reviewer_read_back_still_counts_as_near(self) -> None:
        # OTHERS[1] read its fix at line 3 back; OTHERS[0] has read once, and its fix at line `far` is not read
        # back. The diff from the tree OTHERS[0] read holds both fixes, and both are at a line a finding named,
        # further apart than the reach.
        far = 3 + review.FIX_REACH + 1
        self.change(edited())
        first = review.key_of(verify.working_tree())
        self.change(edited(3, far))
        now = review.key_of(verify.working_tree())
        reviewer = {"brief": review.BUG, "waived": ""}
        state = {
            "reviewers": {
                OTHERS[0]: {**reviewer, "readings": [{"key": first}]},
                OTHERS[1]: {**reviewer, "readings": [{"key": first}, {"key": now}]},
            },
            "findings": [
                {"n": n, "vendor": vendor, "path": "tools/sample.py", "line": line, "key": first, "outcome": "fixed"}
                for n, vendor, line in ((1, OTHERS[1], 3), (2, OTHERS[0], far))
            ],
        }
        for found in state["findings"]:
            found["seen"] = 1
        self.assertEqual(review.unread_back(state), [state["findings"][1]])
        due, why = review.calls_for(state, OTHERS[0], now)
        self.assertFalse(due, why)

    def test_tests_added_beside_a_near_fix_are_left_out_however_many(self) -> None:
        # More test lines than the limit, in a file no finding names: neither the count nor the file calls for it.
        tests = "".join(f"def test_{number}(): pass\n" for number in range(review.FIX_LINES + 1))
        out = self.once(edited(3, more={"tools/tests/test_extra.py": tests}), NAMED)
        self.assertIn(f"; {review.FIX_LINES + 1} lines of tests and skill copies left out", out)

    def test_a_test_file_a_finding_names_is_held_to_a_change_near_it(self) -> None:
        start = {**edited(), "tools/tests/test_extra.py": BODY}
        why = "finding 2 names tools/tests/test_extra.py:3, and they change no line within"
        self.twice(edited(3), why, NAMED, "tools/tests/test_extra.py:3", start=start)

    def test_a_test_file_a_finding_names_is_held_to_the_reach_of_its_line(self) -> None:
        start = {**edited(), "tools/tests/test_extra.py": BODY}
        fix = edited(3, more={"tools/tests/test_extra.py": BODY.replace("line 3\n", "x\n").replace("line 40\n", "y\n")})
        why = f"they change tools/tests/test_extra.py:40, more than {review.FIX_REACH} lines"
        self.twice(fix, why, NAMED, "tools/tests/test_extra.py:3", start=start)

    def test_a_fix_near_the_line_a_finding_names_in_a_test_file_is_read_by_nobody(self) -> None:
        start = {**edited(), "tools/tests/test_extra.py": BODY}
        fix = {"tools/tests/test_extra.py": BODY.replace("line 3\n", "x\n")}
        self.once(fix, "tools/tests/test_extra.py:3", start=start)

    def test_a_test_file_a_later_reading_names_is_never_left_out(self) -> None:
        # OTHERS[1]'s second reading raised a finding in a test file on the tree it read then, and it was fixed. The
        # diff from the tree OTHERS[0] read holds that fix: OTHERS[1] reads no more, so OTHERS[0] reads it.
        self.change(edited())
        first = review.key_of(verify.working_tree())
        self.change(edited(3))
        later = review.key_of(verify.working_tree())
        self.change(edited(3, more={"tools/tests/test_extra.py": "def test_one(): pass\n"}))
        now = review.key_of(verify.working_tree())
        reviewer = {"brief": review.BUG, "waived": ""}
        state = {
            "reviewers": {
                OTHERS[0]: {**reviewer, "readings": [{"key": first}]},
                OTHERS[1]: {**reviewer, "readings": [{"key": first}, {"key": later}]},
            },
            "findings": [
                {"n": 1, "vendor": OTHERS[0], "path": "tools/sample.py", "line": 3, "key": first, "outcome": "fixed"}
            ],
        }
        due, why = review.calls_for(state, OTHERS[0], now)
        self.assertFalse(due, why)
        later_found = {"n": 2, "vendor": OTHERS[1], "path": "tools/tests/test_extra.py", "line": 1, "key": later}
        state["findings"].append({**later_found, "outcome": "fixed"})
        due, why = review.calls_for(state, OTHERS[0], now)
        self.assertTrue(due, why)
        self.assertEqual(why, "they change tools/tests/test_extra.py, which no finding marked fixed names")

    def test_a_skill_copy_left_the_same_as_its_changed_source_is_left_out(self) -> None:
        out = self.once(skilled(SKILL_FIXED), SKILL_NAMED, start=skilled(SKILL))
        self.assertIn("; 2 lines of tests and skill copies left out", out)

    def test_a_skill_copy_that_differs_from_its_source_is_read_a_second_time(self) -> None:
        why = "they change .claude/skills/s/SKILL.md, which no finding marked fixed names"
        self.twice(skilled(SKILL_FIXED, SKILL_FIXED + "more\n"), why, SKILL_NAMED, start=skilled(SKILL))

    def test_a_skill_copy_changed_with_no_change_to_its_source_is_read_a_second_time(self) -> None:
        why = "they change .claude/skills/s/SKILL.md, which no finding marked fixed names"
        self.twice(skilled(SKILL, SKILL_FIXED), why, SKILL_NAMED, start=skilled(SKILL))

    def test_a_vendor_of_once_reads_first_and_never_its_fixes_whatever_they_call_for(self) -> None:
        once = next(vendor for vendor in OTHERS if vendor in review.ONCE)
        # A fix that reaches a file no finding names, which calls for a second reading by calls_for().
        out = self.fixed(edited(3, more={"tools/extra.py": "SIGNED = True\n"}), {once: (NAMED,)})
        self.assertEqual(sorted(call["vendor"] for call in self.runs.calls), sorted(OTHERS))
        self.assertIn(f"{once} does not read again, and the stamp names its fixes as not read back: its", out)
        self.assertEqual([(found["n"], found["vendor"]) for found in self.stamp()["unread_back"]], [(1, once)])

    def test_only_the_reviewer_outside_once_reads_its_fixes_again(self) -> None:
        once = next(vendor for vendor in OTHERS if vendor in review.ONCE)
        again = next(vendor for vendor in OTHERS if vendor not in review.ONCE)
        fix = edited(3, 14, more={"tools/extra.py": "SIGNED = True\n"})
        out = self.fixed(fix, {again: (NAMED,), once: ("tools/sample.py:14",)}, second=(again,))
        self.assertIn(f"{again} reads the fixes since it read: they change tools/extra.py", out)
        self.assertIn(f"{once} does not read again", out)
        self.assertEqual([found["vendor"] for found in self.stamp()["unread_back"]], [once])

    def test_a_fix_of_once_marked_before_a_later_fix_is_marked_again_and_then_stamps(self) -> None:
        # The fix no reviewer will read back was marked on a tree the lead has since moved: the lead marks it again
        # on the tree the stamp is for, as for any fix not read back.
        once = next(vendor for vendor in OTHERS if vendor in review.ONCE)
        again = next(vendor for vendor in OTHERS if vendor not in review.ONCE)
        self.change(edited())
        self.runs.script(again, scripted(found_at(NAMED)))
        self.runs.script(once, scripted(found_at("tools/sample.py:14")))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        number = {found["vendor"]: found["n"] for found in review.load()["findings"]}
        self.change(edited(3, 14, more={"tools/extra.py": "SIGNED = True\n"}))
        code, out = self.main("--fixed", *(str(n) for n in number.values()))
        self.assertEqual(code, 0, out)
        self.runs.script(again, scripted(found_at("tools/extra.py:1")))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn("no stamp: 1 finding(s) neither fixed nor dismissed", out)
        self.change(edited(3, 14, more={"tools/extra.py": "SIGNED = False\n"}))
        code, out = self.main("--fixed", "3")
        self.assertEqual(code, 0, out)
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn(f"no stamp: marked fixed on another tree than this one: {number[once]}.", out)
        self.assert_unstamped()
        code, out = self.main("--fixed", str(number[once]))
        self.assertEqual(code, 0, out)
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual(sorted(found["n"] for found in held["unread_back"]), sorted([number[once], 3]))
        self.assertEqual([call["vendor"] for call in self.runs.calls].count(once), 1)
        self.assertEqual([call["vendor"] for call in self.runs.calls].count(again), 2)

    def test_a_house_reviewer_of_a_vendor_of_once_still_reads_its_fixes_again(self) -> None:
        author = review.ONCE[0]
        self.change({**AFTER, **HOUSED})
        for vendor in review.VENDORS:
            if vendor != author:
                self.runs.script(vendor, scripted(GOOD))
        self.runs.script(author, scripted(found_at("crates/sample/src/lib.rs:2")))
        code, out = self.main("--author", author, "--issue", str(NUMBER))
        self.assertEqual(code, 1, out)
        many = [f"    // added {number}" for number in range(review.FIX_LINES + 1)]
        self.change({"crates/sample/src/lib.rs": "\n".join(["pub fn one() -> u32 {", *many, "    1", "}"]) + "\n"})
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 0, out)
        self.runs.script(author, scripted(GOOD))
        code, out = self.main("--author", author, "--issue", str(NUMBER))
        self.assertEqual(code, 0, out)
        self.assert_stamped(out)
        self.assertIn(f"{author} reads the fixes since it read: they change", out)
        self.assertEqual((self.runs.calls[-1]["vendor"], self.runs.calls[-1]["brief"]), (author, review.HOUSE))
        self.assertEqual(self.stamp()["unread_back"], [])

    def test_the_stamp_is_refused_while_a_finding_is_open_under_one_reading(self) -> None:
        self.change(edited())
        self.runs.script(OTHERS[0], scripted(found_at(NAMED, "tools/sample.py:14")))
        self.runs.script(OTHERS[1], scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        # The first is fixed at its line, which calls for no second reading; the second is neither fixed nor
        # dismissed, so nothing runs and no stamp is written.
        self.change(edited(3))
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 0, out)
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn("no stamp: 1 finding(s) neither fixed nor dismissed", out)
        self.assertNotIn("does not read again", out)
        self.assert_unstamped()
        self.assertEqual(len(self.runs.calls), len(OTHERS))
        code, out = self.main("--dismiss", "2", "the note is no code to fix")
        self.assertEqual(code, 0, out)
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual((held["fixed"], held["dismissed"]), (1, 1))
        self.assertEqual([found["n"] for found in held["unread_back"]], [1])
        self.assertEqual(len(self.runs.calls), len(OTHERS))


# tools/sample.py of BEFORE with a docstring and a comment and no statement changed, and a later wording of it.
WORDED = {"tools/sample.py": 'def area(w, h):\n    """The area of a rectangle."""\n    # w by h\n    return w * h\n'}
REWORDED = {"tools/sample.py": 'def area(w, h):\n    """A rectangle\'s area."""\n    # w times h\n    return w * h\n'}
# A Rust file with a string that holds `//`, a raw string, a quote as a character, a lifetime and a nested comment.
RUST = """\
//! A sample crate.

/// Adds one.
///
/// More of it.
pub fn inc<'a>(x: &'a u32) -> u32 {
    // the sum
    let _url = "http://example.invalid"; /* a /* nested */ note */
    let _raw = r#"a "quoted" // word"#;
    let _quote = '"';
    let _escaped = '\\'';
    *x + 1 // one more
}
"""
BLOCK_DOC = RUST.replace("/// Adds one.", "/** Adds 1. */")
# RUST with a doc test, as a fence and as an indented line.
FENCED = RUST.replace("/// More of it.", "/// ```\n/// assert_eq!(inc(&1), 2);\n/// ```")
INDENTED = RUST.replace("/// More of it.", "///     assert_eq!(inc(&1), 2);")
# A macro that gives back what a doc comment says, which it is handed as an attribute's literal.
TAGGED = """\
macro_rules! tag {
    (#[$key:ident = $said:literal]) => { $said };
}
pub const TAG: &str = tag!(
    /// one
);
"""
STARRED_DOC = TAGGED.replace("/// one", "///*one")
# A macro that counts what it is given, in which a doc comment is two tokens and a comment none.
COUNTED = """\
macro_rules! count {
    () => { 0usize };
    ($head:tt $($tail:tt)*) => { 1usize + count!($($tail)*) };
}
pub const N: usize = count!(
    // a
    x
);
"""
# A raw byte string that ends in a backslash, before a string that holds a comment's mark.
RAW_BYTES = 'const A: &[u8] = br"\\";\nconst B: &str = "//"; pub fn f() -> u32 { 1 }\n'
PYTHON = (
    '"""A sample."""\n\nimport os  # noqa: F401\n\n\n'
    'def area(w, h):\n    """The area."""\n    # w by h\n    return w * h\n'
)
# PYTHON with a comment that steers a tool at the end of a docstring's line.
NOTED = PYTHON.replace('"""The area."""', '"""The area."""  # noqa: D400')
MOVED = PYTHON.replace("  # noqa: F401", "").replace("* h", "* h  # noqa: F401")
# PYTHON with a main() that prints its docstring as its usage, and one that gives it to a parser.
PRINTS = PYTHON + "\n\ndef main():\n    print(__doc__)\n"
PARSES = PYTHON + "\n\ndef main(parser):\n    return parser(usage=__doc__)\n"
# A file whose first line says how it is encoded, and holds a letter that the line decides the reading of.
CODING = b"# coding: latin-1\n"
ENCODED = CODING + "# a sample\n# of an encoding\nNAME = 'é'\n".encode()


def same_python(old: str, new: str) -> bool:
    """review.same_python() of two sources given as text."""
    return review.same_python(old.encode(), new.encode())


class TextAlone(unittest.TestCase):
    """What shows a Python or a Rust file to differ in text alone (#283): same_python() and same_rust()."""

    def test_a_python_file_that_changes_only_a_docstring_or_a_comment_is_text(self) -> None:
        for case, new in {
            "a docstring": PYTHON.replace("The area.", "The area of a rectangle,\n    in its units."),
            "the module's docstring": PYTHON.replace("A sample.", "A sample of the tools."),
            "a docstring taken out": PYTHON.replace('    """The area."""\n', ""),
            "a comment": PYTHON.replace("# w by h", "# the width by the height\n    # in one line"),
            "a comment added after a statement": PYTHON.replace("return w * h", "return w * h  # the area"),
            "a comment added above one that steers a tool": PYTHON.replace("import os", "# the system\nimport os"),
            "the layout": PYTHON.replace("return w * h", "return w * h\n\n\n# the end"),
        }.items():
            with self.subTest(case=case):
                self.assertNotEqual(new, PYTHON)
                self.assertTrue(same_python(PYTHON, new))

    def test_a_python_file_that_changes_a_statement_is_code(self) -> None:
        for case, new in {
            "a statement": PYTHON.replace("w * h", "abs(w * h)"),
            "a comment made a statement": PYTHON.replace("# w by h", "w = abs(w)"),
            "a statement made a comment": PYTHON.replace("import os", "# import os"),
            "a string that is no docstring": PYTHON.replace("return w * h", 'return "w * h"'),
            "a docstring made a value": PYTHON.replace('"""The area."""', 'name = """The area."""'),
            "a comment that steers a tool, taken out": PYTHON.replace("  # noqa: F401", ""),
            "a comment that steers a tool, changed": PYTHON.replace("F401", "F811"),
            "a comment that steers a tool, moved": MOVED,
            "a comment that steers a tool, put on a line of its own": PYTHON.replace("  # noqa", "\n# noqa"),
            "a type comment": PYTHON.replace("# w by h", "# type: ignore"),
            "a file that does not parse": PYTHON.replace("def area(w, h):", "def area(w, h:"),
        }.items():
            with self.subTest(case=case):
                self.assertFalse(same_python(PYTHON, new))
        # One that does not parse on either side shows nothing, though the two be the same.
        self.assertFalse(same_python("def area(:\n", "def area(:\n"))

    def test_a_comment_that_steers_a_tool_stays_where_it_is(self) -> None:
        held_off = PYTHON.replace("# w by h", "# fmt: off")
        self.assertIn("    # fmt: off\n    return w * h\n", held_off)
        # Text around it changes as text, a docstring among it.
        self.assertTrue(same_python(held_off, held_off.replace("The area.", "The area, in its units.")))
        self.assertTrue(same_python(held_off, held_off.replace("    # fmt: off", "    # the product\n    # fmt: off")))
        moved = held_off.replace("    # fmt: off\n    return w * h\n", "    return w * h\n    # fmt: off\n")
        self.assertFalse(same_python(held_off, moved))
        # A docstring of four strings taken out, and the comment moved past two imports: as many tokens before it.
        sorted_off = '"a" "b" "c" "d"\n\n# isort: off\nimport z\nimport a\nimport b\n'
        self.assertFalse(same_python(sorted_off, "\n\nimport z\nimport a\n# isort: off\nimport b\n"))
        # One at the end of a docstring's line stays there, whatever the docstring says.
        self.assertTrue(same_python(NOTED, NOTED.replace("The area.", "The area, in its units.")))
        self.assertFalse(same_python(NOTED, NOTED.replace('"  # noqa: D400', '"\n    # noqa: D400')))
        self.assertFalse(same_python(NOTED, NOTED.replace('    """The area."""  # noqa: D400\n', "")))
        # The layout of a file that holds such a comment is kept; one that holds none may be laid out anew.
        self.assertFalse(same_python(held_off, held_off.replace("return w * h", "return (w * h)")))
        plain = held_off.replace("  # noqa: F401", "").replace("# fmt: off", "# w by h")
        self.assertTrue(same_python(plain, plain.replace("return w * h", "return (w * h)")))

    def test_a_python_file_that_gains_or_loses_the_mark_of_utf_8_is_code(self) -> None:
        run = b"#!/usr/bin/env python3\n# a sample\nNAME = 1\n"
        self.assertTrue(review.same_python(run, run.replace(b"# a sample", b"# one sample")))
        self.assertFalse(review.same_python(run, b"\xef\xbb\xbf" + run))
        self.assertFalse(review.same_python(b"\xef\xbb\xbf" + run, run))

    def test_the_line_that_says_how_a_python_file_is_encoded_is_no_text(self) -> None:
        # A comment reworded below the line leaves the file as it was read.
        self.assertTrue(review.same_python(ENCODED, ENCODED.replace(b"# a sample", b"# one sample")))
        for case, new in {
            "moved below the lines it counts in": ENCODED.replace(CODING, b"").replace(b"NAME", CODING + b"NAME"),
            "moved to the second line": b"# a sample\n# coding: latin-1\n# of an encoding\nNAME = '\xc3\xa9'\n",
            "taken out": ENCODED.replace(CODING, b""),
            "changed": ENCODED.replace(b"latin-1", b"utf-8"),
        }.items():
            with self.subTest(case=case):
                self.assertFalse(review.same_python(ENCODED, new))
        # The interpreter finds the word after any letters, as in `encoding:`. With no letter outside ASCII the tree
        # is the same whatever the line says, so only the comment's own change shows.
        for line in ("# -*- encoding: latin-1 -*-", "# vim: set fileencoding=latin-1 :", "# coding=latin-1"):
            with self.subTest(line=line):
                self.assertTrue(review.STEERS.match(line))
                spelt = f"{line}\nNAME = 1\n".encode()
                self.assertFalse(review.same_python(spelt, spelt.replace(b"latin-1", b"utf-8")))
                self.assertFalse(review.same_python(spelt, b"# a sample\nNAME = 1\n"))
                self.assertFalse(review.same_python(spelt, b"# a sample\n" + spelt))

    def test_a_docstring_the_file_reads_is_text_only_where_it_is_printed(self) -> None:
        self.assertTrue(same_python(PRINTS, PRINTS.replace("A sample.", "A sample: 50% of it.")))
        self.assertTrue(same_python(PARSES, PARSES.replace("# w by h", "# the width by the height")))
        named = PRINTS.replace("print(__doc__)", "print(main.__doc__)")
        for case, old in {"its usage": PARSES, "an attribute": named}.items():
            with self.subTest(case=case):
                self.assertFalse(same_python(old, old.replace("A sample.", "A sample: 50% of it.")))
                self.assertFalse(same_python(old, old.replace("The area.", "The area, in its units.")))

    def test_a_docstring_is_code_where_the_file_may_read_one_any_way(self) -> None:
        for case, reads in {
            "a name the encoding line decodes": '# coding: unicode_escape\n"1"\nVALUE = int(\\x5f_doc__)\n',
            "a string that names it": '"1"\nVALUE = int(globals()["__doc__"])\n',
            "a getter": '"1"\nimport inspect\nVALUE = inspect.getdoc(inspect)\n',
            "an import of the getter": '"1"\nfrom inspect import getdoc as read\n',
            "the tests a docstring holds": '"1"\nimport doctest\n',
            "a docstring that names it": '"1, by __doc__"\nVALUE = 1\n',
        }.items():
            with self.subTest(case=case):
                self.assertFalse(same_python(reads, reads.replace('"1', '"2', 1)))
                self.assertTrue(same_python(reads, reads + "# a comment\n"))
        self.assertTrue(same_python('"1"\nVALUE = 1\n', '"2"\nVALUE = 1\n'))

    def test_a_python_file_nested_too_deep_to_print_is_code_and_raises_nothing(self) -> None:
        deep = "x = " + "(" * 400 + "1" + ")" * 400 + "\ny = " + " + ".join(["1"] * 20000) + "\n"
        self.assertIn(same_python(deep, deep + "# a comment\n"), (True, False))
        with mock.patch.object(review.ast, "dump", side_effect=RecursionError):
            self.assertFalse(same_python(PYTHON, PYTHON.replace("# w by h", "# the width by the height")))

    def test_a_rust_file_that_changes_only_a_comment_is_text(self) -> None:
        for case, new in {
            "a line comment": RUST.replace("// the sum", "// the sum, said twice\n    // over"),
            "a comment after a statement": RUST.replace(" // one more", ""),
            "a comment inside a comment": RUST.replace("/* nested */", "/* nested /* twice */ */"),
            "a comment above the file": "// A header.\n" + RUST,
            "the layout": RUST.replace("    *x + 1", "        *x + 1"),
        }.items():
            with self.subTest(case=case):
                self.assertNotEqual(new, RUST)
                self.assertTrue(review.same_rust(RUST, new))
        # A comment beside a doc test that stays as it is.
        self.assertTrue(review.same_rust(FENCED, FENCED.replace("// the sum", "// the total")))
        # A file with no literal and no doc comment is one piece of code: a comment above it is text all the same.
        self.assertTrue(review.same_rust("pub fn f() {}\n", "// Explanation\npub fn f() {}\n"))
        self.assertTrue(review.same_rust("pub fn f() {}\n", "pub fn f() {}\n// The end.\n"))

    def test_a_rust_doc_comment_that_changes_is_code(self) -> None:
        for case, old, new in (
            ("a doc test changed", FENCED, FENCED.replace("inc(&1), 2", "inc(&2), 3")),
            ("a doc test added", RUST, FENCED),
            ("a doc test taken out", FENCED, RUST),
            ("an indented doc test changed", INDENTED, INDENTED.replace("inc(&1), 2", "inc(&2), 3")),
            ("a blank at the end of a doc test's line", FENCED, FENCED.replace("inc(&1), 2);", "inc(&1), 2); ")),
            ("a doc comment reworded", RUST, RUST.replace("/// More of it.", "/// Much more of it.")),
            ("the crate's doc comment reworded", RUST, RUST.replace("//! A sample crate.", "//! A sample.")),
            ("a doc comment added", RUST, RUST.replace("/// Adds one.", "/// Adds one.\n/// To a number.")),
            ("a doc comment taken out", RUST, RUST.replace("///\n/// More of it.\n", "")),
            ("a comment made a doc comment", RUST, RUST.replace("// the sum", "/// the sum")),
            ("a block doc comment", RUST.replace("/// Adds one.", "/** Adds one. */"), BLOCK_DOC),
            ("what a macro is given of a doc comment", TAGGED, TAGGED.replace("/// one", "/// two")),
            ("how many tokens a macro is given", COUNTED, COUNTED.replace("// a", "/// a")),
            ("a doc comment that opens with a star", STARRED_DOC, STARRED_DOC.replace("///*one", "///*two")),
            ("an inner doc comment that opens with a slash", "//!/ a\nfn f() {}\n", "//!/ b\nfn f() {}\n"),
            ("an inner block doc comment", "/*!* a */\nfn f() {}\n", "/*!* b */\nfn f() {}\n"),
        ):
            with self.subTest(case=case):
                self.assertFalse(review.same_rust(old, new))
        self.assertTrue(review.same_rust(COUNTED, COUNTED.replace("// a", "// b")))
        # Four slashes, and three stars, open a plain comment.
        plain = RUST.replace("// the sum", "//// the sum\n    /*** a note */")
        reworded = plain.replace("//// the sum", "//// the total").replace("a note", "notes")
        self.assertTrue(review.same_rust(plain, reworded))

    def test_a_rust_file_that_changes_code_or_cannot_be_scanned_is_code(self) -> None:
        for case, new in {
            "a statement": RUST.replace("*x + 1", "*x + 2"),
            "a string that holds a comment's mark": RUST.replace("http://example.invalid", "http://example.test"),
            "a raw string that holds one": RUST.replace("// word", "// words"),
            "a character": RUST.replace("'\"'", "'x'"),
            "code after the quote character": RUST.replace("let _escaped", "let _other"),
            "a lifetime": RUST.replace("'a", "'b"),
            "a statement made a comment": RUST.replace("    let _quote", "    // let _quote"),
            "tokens spaced another way": RUST.replace("*x + 1", "*x+1"),
            "an attribute that documents": RUST.replace("pub fn", '#[doc = "more"]\npub fn'),
        }.items():
            with self.subTest(case=case):
                self.assertFalse(review.same_rust(RUST, new))
        # The string after a raw byte string is a string, and the code after it code.
        self.assertFalse(review.same_rust(RAW_BYTES, RAW_BYTES.replace("{ 1 }", "{ 2 }")))
        self.assertTrue(review.same_rust(RAW_BYTES, RAW_BYTES + "// a comment\n"))
        for case, text in {
            "a string that does not end": 'const A: &str = "abc;\n',
            "a raw string that does not end": 'const A: &str = r#"abc";\n',
            "a block comment that does not end": "/* a\nfn f() {}\n",
            "a character escape that does not end": "const A: char = '\\u{41;\n",
        }.items():
            with self.subTest(case=case):
                self.assertIsNone(review.scanned(text))
                self.assertFalse(review.same_rust(text, text))


class Kinds(Review):
    """Which review a change gets, by what it changes (#283): text alone, a short change of code, or code."""

    def lands(self, files: dict[str, str]) -> None:
        """Put `files` on origin/main and on the branch, as the base the change starts from."""
        self.put(files)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", "Sample: more of the base")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def why(self, files: dict[str, str]) -> str:
        """Why the change `files` makes to the working tree is code to a review, or nothing when it is text alone."""
        self.put(files)
        base = review.key_of(self.git("rev-parse", "origin/main^{tree}"))
        return review.code_why(base, review.key_of(verify.working_tree()))

    def test_a_change_of_comments_and_docstrings_alone_is_read_by_one_reviewer_once(self) -> None:
        reader = next(vendor for vendor in review.FAST if vendor != AUTHOR)
        self.change(WORDED)
        self.runs.script(reader, scripted(found_at("tools/sample.py:2")))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        # The line that says which review it is reaches the terminal as the review opens.
        said = f"   a text review, read by {reader}'s {review.BUG}: a reviewer reads the change once"
        self.assertIn(said, self.console)
        self.assertIn("differs only in comments and docstrings", self.console)
        self.assertEqual([call["vendor"] for call in self.runs.calls], [reader])
        # Its fix is not read back, though it is in a line no finding names, and the stamp lists it.
        self.change(REWORDED)
        self.assertEqual(self.main("--fixed", "1")[0], 0)
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertIn("a text review", out)
        self.assertEqual([call["vendor"] for call in self.runs.calls], [reader])
        self.assertEqual([row["vendor"] for row in held["reviewers"]], [reader])
        self.assertEqual([found["n"] for found in held["unread_back"]], [1])

    def test_a_statement_changed_beside_the_text_is_read_by_both_reviewers(self) -> None:
        self.change({"tools/sample.py": WORDED["tools/sample.py"].replace("w * h", "abs(w * h)")})
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual(sorted(row["vendor"] for row in held["reviewers"]), sorted(OTHERS))
        self.assertIn("tools/sample.py changes more than comments and docstrings", out)
        self.assertNotIn("a text review", out)

    def test_a_text_change_that_gains_a_statement_is_owed_both_reviewers(self) -> None:
        reader = next(vendor for vendor in review.FAST if vendor != AUTHOR)
        self.change(WORDED)
        self.runs.script(reader, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assert_stamped(out)
        self.change({"tools/sample.py": WORDED["tools/sample.py"].replace("w * h", "abs(w * h)")})
        code, out = self.main("--status")
        self.assertEqual(code, 1, out)
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(row["vendor"] for row in self.assert_stamped(out)["reviewers"]), sorted(OTHERS))

    def test_a_comment_changed_under_crates_keeps_its_house_reviewer(self) -> None:
        self.lands({"crates/sample/src/lib.rs": RUST})
        reader = next(vendor for vendor in review.FAST if vendor != AUTHOR)
        self.change({"crates/sample/src/lib.rs": RUST.replace("// the sum", "// the total")})
        for vendor in (reader, AUTHOR):
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        readers = f"{reader}'s {review.BUG}, {AUTHOR}'s {review.HOUSE}"
        self.assertIn(f"   a text review, read by {readers}: a reviewer reads the change once", self.console)
        held = self.assert_stamped(out)
        briefs = {row["vendor"]: row["brief"] for row in held["reviewers"]}
        self.assertEqual(briefs, {reader: review.BUG, AUTHOR: review.HOUSE})
        # The house-reviewer's reading alone, the author's own vendor's, is no review by another vendor.
        alone = [row for row in held["reviewers"] if row["brief"] == review.HOUSE]
        review.kept(review.STAMP).write_text(json.dumps({**held, "reviewers": alone}), encoding="utf-8")
        code, out = self.main("--status")
        self.assertEqual(code, 1, out)
        self.assertIn("this tree has no stamp", out)

    def test_a_change_its_fix_leaves_as_text_keeps_the_reviewer_whose_fix_nobody_read(self) -> None:
        reader = next(vendor for vendor in review.FAST if vendor != AUTHOR)
        other = next(vendor for vendor in OTHERS if vendor != reader)
        self.change(AFTER)
        self.runs.script(other, scripted(found_by(other)))
        self.runs.script(reader, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        # The fix puts the statement back and keeps the docstring: the change is text alone from here.
        self.change({"tools/sample.py": 'def area(w, h):\n    """The area of a rectangle."""\n    return w * h\n'})
        self.assertEqual(self.main("--fixed", "1")[0], 0)
        calls = len(self.runs.calls)
        code, out = self.step("--restart")
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual(len(self.runs.calls), calls)
        self.assertEqual(sorted(row["vendor"] for row in held["reviewers"]), sorted(OTHERS))
        self.assertEqual((held["fixed"], [found["vendor"] for found in held["unread_back"]]), (1, [other]))
        # Both are kept, and the line says what the cap gives them: one reading of a change that is text.
        readers = ", ".join(f"{vendor}'s {review.BUG}" for vendor in OTHERS)
        self.assertIn(f"a text review, read by {readers}: a reviewer reads the change once at the most", out)

    def test_a_doc_test_changed_under_crates_is_read_as_code(self) -> None:
        self.lands({"crates/sample/src/lib.rs": FENCED})
        self.change({"crates/sample/src/lib.rs": FENCED.replace("inc(&1), 2", "inc(&2), 3")})
        for vendor in review.VENDORS:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual(sorted(row["vendor"] for row in held["reviewers"]), sorted(review.VENDORS))
        self.assertIn("crates/sample/src/lib.rs changes more than comments and docstrings", out)

    def test_a_file_the_test_cannot_show_to_be_text_is_code(self) -> None:
        self.lands({"tools/notes.md": "# Notes\n", "tools/table.toml": "a = 1\n", "harness/run.py": "# run\nRUN = 1\n"})
        self.lands({"crates/sample/src/lib.rs": RUST})
        text, rust = WORDED["tools/sample.py"], "crates/sample/src/lib.rs"
        self.assertEqual(self.why(WORDED), "")
        self.assertEqual(self.why({"README.md": "# Sample\n\nMore.\n"}), "")
        for case, files, why in (
            ("a file added", {"tools/more.py": "# only a comment\n"}, "tools/more.py is added or removed"),
            ("a `.md` file under tools/", {"tools/notes.md": "# Notes\n\nMore.\n"}, "tools/notes.md is under tools/"),
            ("another kind of file", {"tools/table.toml": "a = 1  # one\n"}, "tools/table.toml is under tools/"),
            ("a Python file elsewhere", {"harness/run.py": "# run it\nRUN = 1\n"}, "harness/run.py is no `.md` file"),
            ("one that does not parse", {"tools/sample.py": text + "def (:\n"}, "tools/sample.py changes more than"),
            ("Python that is not UTF-8", {"tools/sample.py": text.replace("by", "\udcff")}, "tools/sample.py changes"),
            ("Rust that is not UTF-8", {rust: RUST.replace("the sum", "\udcff")}, f"{rust} does not read as UTF-8"),
            ("a Rust doc comment", {rust: RUST.replace("Adds one.", "Adds 1.")}, f"{rust} changes more than"),
        ):
            with self.subTest(case=case):
                kept = {path: (self.root / path).read_bytes() for path in files if (self.root / path).exists()}
                for path, given in files.items():
                    (self.root / path).write_bytes(given.encode("utf-8", "surrogateescape"))
                base = review.key_of(self.git("rev-parse", "origin/main^{tree}"))
                key = review.key_of(verify.working_tree())
                self.assertIn(why, review.code_why(base, key))
                self.assertFalse(review.text_alone(base, key))
                for path in files:
                    (self.root / path).unlink()
                for path, held in kept.items():
                    (self.root / path).write_bytes(held)
        # A mode is the index's where git keeps no file mode, as on Windows, and the file's elsewhere: set both.
        self.git("update-index", "--chmod=+x", "tools/sample.py")
        (self.root / "tools/sample.py").chmod(0o755)
        self.assertIn("tools/sample.py changes its mode", self.why({}))

    def test_a_short_change_of_code_is_read_once_and_says_so(self) -> None:
        self.change(AFTER)
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        readers = ", ".join(f"{vendor}'s {review.BUG}" for vendor in OTHERS)
        said = f"   a short code review, read by {readers}: fixes made in this review are not read back, since the"
        self.assertIn(f"{said} change adds and removes 3 line(s), fewer than {SIZE}", self.console)
        self.assertEqual(sorted(row["vendor"] for row in self.assert_stamped(out)["reviewers"]), sorted(OTHERS))

    def test_a_short_change_under_crates_keeps_its_house_reviewer_and_no_fix_is_read_back(self) -> None:
        readers = ", ".join(f"{vendor}'s {review.BUG}" for vendor in OTHERS)
        self.change({**AFTER, **HOUSED})
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        self.runs.script(AUTHOR, scripted(found_at("crates/sample/src/lib.rs:2")))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn(f"a short code review, read by {readers}, {AUTHOR}'s {review.HOUSE}:", self.console)
        # A fix in another file than the finding names, which calls for a second reading where a change is not short.
        fixed = "pub fn one() -> u32 {\n    1\n}\n"
        self.change({"crates/sample/src/lib.rs": fixed, "crates/sample/src/two.rs": "// two\n"})
        self.assertEqual(self.main("--fixed", "1")[0], 0)
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertIn(f"{AUTHOR} does not read again, and the stamp names its fixes as not read back: the change", out)
        self.assertEqual(len(self.runs.calls), len(review.VENDORS))
        self.assertEqual([found["n"] for found in held["unread_back"]], [1])

    def test_a_change_with_no_count_of_lines_is_never_short(self) -> None:
        base = review.key_of(self.git("rev-parse", "origin/main^{tree}"))

        def lines(files: dict[str, bytes]) -> int | None:
            for path, data in files.items():
                (self.root / path).parent.mkdir(parents=True, exist_ok=True)
                (self.root / path).write_bytes(data)
            return review.short(base, review.key_of(verify.working_tree()))

        self.assertEqual(lines({"tools/sample.py": b"def area(w, h):\n    return abs(w * h)\n"}), 2)
        self.assertIsNone(lines({"tools/blob.bin": b"\x00\x01\x02"}))
        (self.root / "tools/blob.bin").unlink()
        self.assertEqual(lines({}), 2)
        self.git("update-index", "--chmod=+x", "tools/sample.py")
        (self.root / "tools/sample.py").chmod(0o755)
        self.assertIsNone(lines({}))

    def test_a_change_that_holds_a_lint_or_pin_file_is_never_short(self) -> None:
        # The dev's ruling on #289: added, removed or changed, in any folder, the file makes the change long.
        held = {"crates/sample/Cargo.toml": "[package]\n", "deny.toml": "a = 1\n", "harness/models.toml": "a = 1\n"}
        self.lands(held)
        base = review.key_of(self.git("rev-parse", "origin/main^{tree}"))
        for case, files, gone, lines in (
            ("a manifest added at the root", {"Cargo.toml": "[workspace]\n"}, (), None),
            ("a crate's manifest changed", {"crates/sample/Cargo.toml": "[package]\nname = 'x'\n"}, (), None),
            ("a lint file removed", {}, ("deny.toml",), None),
            ("a file under a .cargo folder", {"crates/sample/.cargo/config.toml": "[build]\n"}, (), None),
            ("the tools' pins", {"tools/pins.toml": "a = 1\n"}, (), None),
            ("a dotted clippy file", {".clippy.toml": "a = 1\n"}, (), None),
            ("a dotted ruff file in a folder", {"tools/check/.ruff.toml": "a = 1\n"}, (), None),
            ("a Python project file", {"pyproject.toml": "[tool.ruff]\n"}, (), None),
            ("npm's shrinkwrap", {"crates/sample/npm-shrinkwrap.json": "{}\n"}, (), None),
            ("a `.toml` that is neither", {"harness/models.toml": "a = 2\n"}, (), 2),
            ("a file named like one in no folder of one", {"tools/cargo/notes.py": "A = 1\n"}, (), 1),
        ):
            with self.subTest(case=case):
                self.put(files)
                for path in gone:
                    (self.root / path).unlink()
                key = review.key_of(verify.working_tree())
                self.assertEqual(review.short(base, key), lines)
                self.assertEqual(bool(review.lint_pin_in(base, key)), lines is None)
                self.git("checkout", "-q", "--", ".")
                self.git("clean", "-fdq")
        # Nothing of a case stays for the next.
        self.assertEqual(review.short(base, review.key_of(verify.working_tree())), 0)

    def test_the_lint_and_pin_files_are_the_gate_files_but_the_instruction_files_and_the_rest_of_tools(self) -> None:
        import idleq  # only here: it imports review

        self.assertEqual(idleq.GUARDED - {"AGENTS.md", "CLAUDE.md"} - review.LINT_PIN_NAMES, set())
        for path in (*review.LINT_PIN_PATHS, *(f"{folder}/config.toml" for folder in review.LINT_PIN_FOLDERS)):
            with self.subTest(path=path):
                self.assertTrue(idleq.gate_file(path))
                self.assertTrue(review.lint_pin(path))
        self.assertFalse(review.lint_pin("tools/verify.py"))
        self.assertFalse(review.lint_pin("AGENTS.md"))

    def test_a_lint_or_pin_file_is_one_in_any_case(self) -> None:
        # A file system that ignores case, as Windows's does, opens `.RUFF.TOML` when Ruff asks for `.ruff.toml`.
        for path in ("tools/check/.RUFF.TOML", "crates/sample/CARGO.TOML", "Tools/Pins.toml", "a/.CARGO/config.toml"):
            with self.subTest(path=path):
                self.assertTrue(review.lint_pin(path))
        for path in ("tools/check/RUFF.TOML.bak", "crates/sample/shrinkwrap.json", "a/CARGO/config.py"):
            with self.subTest(path=path):
                self.assertFalse(review.lint_pin(path))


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
            "one bug-reviewer of a change that is not text": json.dumps({**held, "reviewers": one}),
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

    def with_origin(self, change: dict[str, str] = AFTER) -> None:
        """Give the scratch repository an origin to push to and ask, and commit `change` on the branch."""
        origin = self.folder / "origin.git"
        launch.run(["git", "init", "-q", "--bare", str(origin)], check=True, capture_output=True)
        self.git("remote", "add", "origin", origin.as_posix())
        self.git("push", "-q", "origin", "HEAD:refs/heads/main")
        self.enterContext(mock.patch.object(core, "ROOT", self.root))
        self.enterContext(mock.patch.dict(os.environ))
        os.environ.pop(reviewed.PUSHED, None)
        self.addCleanup(reviewed.commits.origin_main.cache_clear)
        self.put(change)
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
        # The change now undoes main's change, a Python file, so the two meet at its names and the reviewer outside
        # ONCE reads the whole change from the new base as its second reading; the vendor of ONCE, at its cap, does
        # not, so the stamp names that change as not read back by it (#263).
        calls = len(self.runs.calls)
        again_by = next(vendor for vendor in OTHERS if vendor not in review.ONCE)
        once = next(vendor for vendor in OTHERS if vendor in review.ONCE)
        self.runs.script(again_by, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assertIn("measured this tree from base", out)
        (fresh,) = self.runs.calls[calls:]
        self.assertEqual(fresh["vendor"], again_by)
        self.assertIn("Reading: the second", fresh["prompt"])
        diff = re.search(r"^The diff: `([^`]+)`", fresh["prompt"], re.MULTILINE)
        text = (self.root / diff[1]).read_text(encoding="utf-8")
        self.assertIn("-LANDED = True", text)
        again = self.assert_stamped(out)
        self.assertEqual(again["base"], review.key_of(landed))
        unread = [(row["vendor"], row["paths"]) for row in again["unread_change"]]
        self.assertEqual(unread, [(once, ["tools/landed.py", "tools/sample.py"])])
        self.assertEqual(self.pushed(), [])

    def stamped_then_moved(
        self, base: dict[str, str] | None = None, change: dict[str, str] = AFTER
    ) -> tuple[str, dict]:
        """Stamp `change` on the branch from origin/main, with `base` landed on it first; return that commit and the
        stamp."""
        if base:
            self.put(base)
            self.git("add", "--all")
            self.git("commit", "-q", "-m", "Sample: more of the base")
            self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.with_origin(change)
        first = self.git("rev-parse", "origin/main")
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        return first, self.assert_stamped(out)

    def rebuilt(self, first: str, name: str, landed: dict[str, str], branch: dict[str, str]) -> tuple[int, str]:
        """Land `landed` on a main from `first`, as origin/main here, then check out a branch on it holding `branch`
        as its change, and record that verify passed it, as a rebase onto the new main and a verify run would leave
        it. Return what --status returns and prints."""
        self.git("switch", "-q", "-c", f"main-{name}", first)
        self.put(landed)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", f"Sample: main lands {name}")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("switch", "-q", "-c", f"{NUMBER}-{name}")
        self.put(branch)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", f"Issue #{NUMBER}: give area() a docstring")
        self.change({})
        return self.main("--status")

    def test_a_stamp_carries_across_a_clean_rebase_onto_a_main_that_changed_other_files(self) -> None:
        first, held = self.stamped_then_moved()
        landed = self.main_lands()
        self.git("rebase", "-q", "origin/main")
        key, base = review.key_of(self.git("rev-parse", "HEAD^{tree}")), review.key_of(landed)
        self.assertNotEqual((key, base), (held["key"], held["base"]))
        # Not before verify has passed the rebased tree.
        code, out = self.main("--status")
        self.assertEqual(code, 1, out)
        self.assertIn("verify has not passed this tree: once it has, the stamp carries", out)
        hits = self.pushed()
        self.assertEqual([hit.rule for hit in hits], ["review-stamp"], hits)
        self.assertIn("verify has not passed this tree", hits[0].message)
        self.change({})
        self.assertEqual(review.standing(key, base), (review.STAMPED, held))
        code, out = self.main("--status")
        self.assertEqual(code, 0, out)
        self.assertIn("the stamp carries to this tree", out)
        self.assertIn(f"its review read tree {held['key'][:12]} from base {held['base'][:12]}", out)
        self.assertEqual(self.pushed(), [])
        # The step runs no reviewer, and the stamp is left as its review wrote it.
        calls = len(self.runs.calls)
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assertIn("carried across a moved base", out)
        self.assertEqual(len(self.runs.calls), calls)
        self.assertEqual(self.stamp(), held)
        self.assertEqual(review.key_of(first), held["base"])

    def test_a_stamp_does_not_carry_where_main_and_the_change_meet(self) -> None:
        # Files main does not change give area() other names, one through another; and call it from a class, and
        # between two values.
        first, held = self.stamped_then_moved(
            {
                "tools/shapes.py": "from sample import area as size\n",
                "tools/facade.py": "from shapes import size as measure\n",
                "tools/box.py": BOX,
                "tools/values.py": VALUES,
                "tools/twin.py": "from values import (\n    area as twin,\n)\n",
                "tools/sizes.py": "size = 1\n",
                "tools/far.py": "from sizes import (\n    size as far,\n)\n",
                "tools/plain.py": "PLAIN = 1\n",
                "tools/calc.py": "import other as calc\n\nRESULT = calc.area(-2, 3)\n",
                "tools/check.py": "from sample import area\n\nassert area(\n    1, 2\n) <= 2\n",
            }
        )
        # git set to hide every Python line from a diff, and to join hunks across 30 lines: neither changes an answer.
        (self.root / ".git" / "info").mkdir(exist_ok=True)
        (self.root / ".git" / "info" / "attributes").write_text("*.py diff=same\n", encoding="utf-8")
        self.git("config", "diff.same.textconv", "true")
        self.git("config", "diff.interHunkContext", "30")
        after = AFTER["tools/sample.py"]
        cases = {
            # Main changed the file the change changes, though the change's own lines are as they were read.
            "same-path": (
                {"tools/sample.py": BEFORE["tools/sample.py"] + "\n\nSIDES = 4\n"},
                {"tools/sample.py": after + "\n\nSIDES = 4\n"},
                f"{review.MAIN} changed tools/sample.py since, and so does the change",
            ),
            # Main calls the name the change changes.
            "caller": (
                {"tools/landed.py": "from sample import area\n\nLANDED = area(2, 3)\n"},
                AFTER,
                f"what {review.MAIN} changed since uses or defines `area`, which the change changes, at "
                "tools/landed.py:3",
            ),
            # Main calls it under another name, which a file main does not change gives it.
            "caller-by-alias": (
                {"tools/landed.py": "from shapes import size\n\nLANDED = size(2, 3)\n"},
                AFTER,
                f"what {review.MAIN} changed since uses or defines `area`, which the change changes, at "
                "tools/landed.py:3",
            ),
            # Main calls it under a name that two imports give it.
            "caller-by-two-aliases": (
                {"tools/landed.py": "from facade import measure\n\nLANDED = measure(2, 3)\n"},
                AFTER,
                f"what {review.MAIN} changed since uses or defines `area`, which the change changes, at "
                "tools/landed.py:3",
            ),
            # Main edits a class at its own level and in a method: the class reaches its call on an unchanged line.
            "class": (
                {"tools/box.py": BOX.replace("1, 2", "1, 3").replace("return 1", "return 2")},
                AFTER,
                f"what {review.MAIN} changed since uses or defines `area`, which the change changes, at "
                "tools/box.py:5",
            ),
            # Main points an import at the module whose definition the change changes, off the alias's own line.
            "binds-changed": (
                {"tools/twin.py": "from sample import (\n    area as twin,\n)\n"},
                AFTER,
                f"what {review.MAIN} changed since uses or defines `area`, which the change changes, at "
                "tools/twin.py:2",
            ),
            # Main points an import at a module that gives the name the change changes another name.
            "binds-through-alias": (
                {"tools/far.py": "from shapes import (\n    size as far,\n)\n"},
                AFTER,
                f"what {review.MAIN} changed since uses or defines `area`, which the change changes, at tools/far.py:2",
            ),
            # Main points a module's other name at the module the change changes, and its caller keeps its line.
            "module-alias": (
                {"tools/calc.py": "import sample as calc\n\nRESULT = calc.area(-2, 3)\n"},
                AFTER,
                "tools/calc.py binds the module name `calc` otherwise, through which any name may be used",
            ),
            # Main changes an argument of a call of many lines, on a line that does not name what it calls.
            "argument": (
                {"tools/check.py": "from sample import area\n\nassert area(\n    -3, 2\n) <= 2\n"},
                AFTER,
                f"what {review.MAIN} changed since uses or defines `area`, which the change changes, at "
                "tools/check.py:3",
            ),
            # Main defines a name the change calls.
            "callee": (
                {"tools/landed.py": "def abs(value):\n    return value\n"},
                AFTER,
                f"the change uses or defines `abs`, which {review.MAIN} changed since, at tools/sample.py:",
            ),
            # The rebase changed the change: a file of it edited, as a conflict resolved would.
            "edited": (
                {"tools/landed.py": "LANDED = True\n"},
                {"tools/sample.py": after.replace("abs(w * h)", "w * h")},
                "the change from the new base is not the one its review read",
            ),
            "unparsed": (
                {"tools/landed.py": "def (:\n"},
                AFTER,
                "tools/landed.py is changed Python whose names cannot be read",
            ),
        }
        for name, (landed, branch, why) in cases.items():
            with self.subTest(case=name):
                code, out = self.rebuilt(first, name, landed, branch)
                self.assertEqual(code, 1, out)
                self.assertIn("the stamp is stale: the stamp's review read tree", out)
                self.assertIn(f"the stamp does not carry across, as {why}", out)
        # The nearby case that carries: main lands a file, and edits another, neither naming what the change changes.
        landed = {
            "tools/landed.py": "def side():\n    return 2\n",
            "tools/plain.py": "PLAIN = 2\n",
        }
        code, out = self.rebuilt(first, "apart", landed, AFTER)
        self.assertEqual(code, 0, out)
        self.assertIn("the stamp carries to this tree", out)
        self.assertEqual(self.stamp(), held)

    def test_a_stamp_does_not_carry_where_main_points_a_name_the_change_calls_elsewhere(self) -> None:
        # The change calls shapes.size(), which is sample's area(), and math's sqrt().
        user = "from math import sqrt\n\nfrom shapes import size\n\n\ndef total():\n    return 1\n"
        change = {"tools/user.py": user.replace("return 1", "return size(1, 2) + sqrt(4)")}
        first, held = self.stamped_then_moved(
            {
                "tools/shapes.py": "from sample import (\n    area as size,\n)\n",
                "tools/other.py": "def area(w, h):\n    return w * h * 2\n",
                "tools/roots.py": "from math import sqrt\n\nROOT = sqrt(4)\n",
                "tools/stars.py": "from sample import *\n",
                "tools/local.py": "from other import area as size\n\n\ndef size(w, h):\n    return 0\n",
                "tools/bridge.py": "import other as calc\n",
            },
            change,
        )
        cases = {
            # Main points the import at another module on a line that is not the alias's own.
            "rebound": (
                {"tools/shapes.py": "from other import (\n    area as size,\n)\n"},
                f"the change uses `size`, which an import {review.MAIN} changed since binds anew, at tools/user.py:7",
            ),
            "star": ({"tools/stars.py": "from other import *\n"}, STARRED),
            # A `*` import added where there was none.
            "star-added": (
                {"tools/roots.py": "from math import sqrt\nfrom other import *\n\nROOT = sqrt(4)\n"},
                STARRED.replace("stars", "roots"),
            ),
            # An import beside a `*` import, which may decide which of two bindings of a name wins.
            "star-order": ({"tools/stars.py": "from other import area\nfrom sample import *\n"}, STARRED),
            # An import moved past the file's own definition of the name, which now binds it in its place.
            "moved": (
                {"tools/local.py": "def size(w, h):\n    return 0\n\n\nfrom other import area as size\n"},
                "",
            ),
            # A module's other name pointed at another module, which a file neither change touches may call through.
            "module": (
                {"tools/bridge.py": "import sample as calc\n"},
                "tools/bridge.py binds the module name `calc` otherwise, through which any name may be used",
            ),
            # A second import of the name, which now binds it in place of the first.
            "shadowed": (
                {"tools/shapes.py": "from sample import (\n    area as size,\n)\nfrom other import area as size\n"},
                f"the change uses `size`, which an import {review.MAIN} changed since binds anew, at tools/user.py:7",
            ),
        }
        for name, (landed, why) in cases.items():
            with self.subTest(case=name):
                code, out = self.rebuilt(first, name, landed, change)
                self.assertEqual(code, 1, out)
                self.assertIn(f"the stamp does not carry across, as {why}", out)
        # The nearby case that carries: main imports one more name on a line that imports sqrt, which still binds it.
        roots = "from math import floor, sqrt\n\nROOT = sqrt(4)\nLOW = floor(1.5)\n"
        code, out = self.rebuilt(first, "extended", {"tools/roots.py": roots}, change)
        self.assertEqual(code, 0, out)
        self.assertIn("the stamp carries to this tree", out)

    def test_a_stamp_whose_tree_or_base_is_no_tree_does_not_carry(self) -> None:
        first, held = self.stamped_then_moved()
        self.main_lands()
        self.git("rebase", "-q", "origin/main")
        self.change({})
        path = review.kept(review.STAMP)
        cases = {
            "not text": {"key": 1, "base": 2},
            "no tree": {"base": "f" * 40},
            "revisions": {"key": "HEAD^{tree}", "base": "origin/main^{tree}"},
            "a tag of a full id's length": {"key": "a" * 64},
        }
        self.git("tag", "a" * 64, held["key"])
        for case, given in cases.items():
            with self.subTest(case=case):
                path.write_text(json.dumps({**held, **given}), encoding="utf-8")
                code, out = self.main("--status")
                self.assertEqual(code, 1, out)
                self.assertIn("the stamp is stale", out)
                self.assertEqual([hit.rule for hit in self.pushed()], ["review-stamp"])
        path.write_text(json.dumps(held), encoding="utf-8")
        self.assertEqual(self.main("--status")[0], 0)
        # Nor to the empty tree the push check measures from when origin has no main, though the two changes are apart.
        blob = {name: review.git("hash-object", "-w", "--stdin", stdin=f"# {name}\n").strip() for name in ("A", "N")}

        def tree(*rows: str) -> str:
            return review.git("mktree", stdin="".join(f"100644 blob {blob[row]}\t{row}.md\n" for row in rows)).strip()

        empty, alone = tree(), tree("N")
        verify.record_path().write_text(f"{alone} {self.git('rev-parse', 'HEAD')} 0\n", encoding="utf-8")
        apart = {**held, "key": tree("A", "N"), "base": tree("A")}
        self.assertEqual(review.unmoved(apart, alone, empty), f"there is no {review.MAIN} to carry it to")
        # Nor where verify's record names its tree by a revision.
        verify.record_path().write_text(f"HEAD {self.git('rev-parse', 'HEAD')} 0\n", encoding="utf-8")
        code, out = self.main("--status")
        self.assertEqual(code, 1, out)
        self.assertIn("verify has not passed this tree", out)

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

    def test_a_text_change_is_stamped_by_one_reviewer_and_never_by_none(self) -> None:
        self.change({"README.md": "# Sample\n\nA rectangle's area.\n"})
        reader = next(vendor for vendor in review.FAST if vendor != AUTHOR)
        self.runs.script(reader, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        held = self.assert_stamped(out)
        self.assertEqual([call["vendor"] for call in self.runs.calls], [reader])
        self.assertEqual([row["vendor"] for row in held["reviewers"]], [reader])
        # One reader is enough for text, so only the record's own fields stand between it and a stamp.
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



class Cap(Review):
    """A change is read at most twice by each reviewer, a restart included (Tyler, 2026-12-18, #263): the readings
    are counted over every review of the change, its branch, from the review log."""

    # Fixes of the finding FOUND names, tools/sample.py:3; a file no finding names, which calls for a second reading.
    # The fix leaves a statement changed, so the change is not text alone, which is read once (#283).
    FIX = {"tools/sample.py": 'def area(w, h):\n    """The area of a rectangle."""\n    return h * w\n'}
    EXTRA = {"tools/extra.py": "SIGNED = True\n"}
    REASON = "the issue asks for the unsigned area"

    def setUp(self) -> None:
        super().setUp()
        # The change here is three lines, and what is tested is the cap on readings: the size rule is switched off.
        self.enterContext(mock.patch.object(review, "SIZE", 0))
        self.again = next(vendor for vendor in OTHERS if vendor not in review.ONCE)
        self.once = next(vendor for vendor in OTHERS if vendor in review.ONCE)

    def first(self, finding: bool = True) -> None:
        """Commit AFTER on the branch and have both reviewers read it once: the reviewer outside ONCE raises a
        finding at tools/sample.py:3 when `finding`, the other none."""
        self.put(AFTER)
        self.git("add", "--all")
        self.git("commit", "-q", "-m", f"Issue #{NUMBER}: give area() a docstring")
        self.change({})
        self.runs.script(self.again, scripted(found_by(self.again) if finding else GOOD))
        self.runs.script(self.once, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 1 if finding else 0, out)

    def twice(self) -> None:
        """first(), then a fix that calls for a second reading, which raises finding 2 at tools/extra.py:1; the
        review stays open on it. The reviewer outside ONCE has read the change twice, the other once."""
        self.first()
        self.change({**self.FIX, **self.EXTRA})
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 0, out)
        self.runs.script(self.again, scripted(found_at("tools/extra.py:1")))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn(f"{self.again} reads the fixes since it read", out)
        self.assertEqual(len(review.load()["reviewers"][self.again]["readings"]), 2)

    def ran(self) -> list[str]:
        return [call["vendor"] for call in self.runs.calls]

    def test_a_restart_after_two_readings_runs_no_reviewer(self) -> None:
        self.twice()
        opened = review.load()["id"]
        self.change({**self.FIX, "tools/extra.py": "SIGNED = False\n"})
        code, out = self.main("--fixed", "2")
        self.assertEqual(code, 0, out)
        calls = len(self.runs.calls)
        code, out = self.step("--restart")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.runs.calls), calls, "no reviewer reads a third time, nor Gemini a second")
        self.assertIn(f"dropped review {opened}", out)
        self.assertIn(f"{self.again} has read this change 2 time(s), its most, and reads no more", out)
        held = self.assert_stamped(out)
        self.assertEqual(held["earlier"], [opened])
        # The fix of finding 2, which its reviewer did not read back, is carried on and named with the review it
        # was raised in.
        self.assertEqual(
            [(found.get("of"), found["n"], found["vendor"]) for found in held["unread_back"]],
            [([opened, 2], 1, self.again)],
        )
        self.assertIn(f"(raised in review {opened} as finding 2)", out)
        unread = {row["vendor"]: row["paths"] for row in held["unread_change"]}
        self.assertEqual(unread, {self.again: ["tools/extra.py"], self.once: ["tools/extra.py", "tools/sample.py"]})
        counts = [len(row["readings"]) for row in held["reviewers"] if row["vendor"] == self.again]
        self.assertEqual(counts, [2])
        # --without lets the review go on without a reviewer, and reads nothing either. The fix carried on is
        # marked again on each tree it stands in, as any fix not read back is.
        self.change({**self.FIX, "tools/extra.py": "SIGNED = None\n"})
        code, out = self.step("--restart", "--without", self.once)
        self.assertEqual(code, 1, out)
        self.assertIn("no stamp: marked fixed on another tree than this one: 1.", out)
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 0, out)
        code, out = self.step("--without", self.once)
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.runs.calls), calls)
        # Another issue named by a flag does not move the count: the branch names the change.
        self.change({**self.FIX, "tools/extra.py": "SIGNED = 0\n"})
        code, out = self.main("--author", AUTHOR, "--issue", "9999", "--restart")
        self.assertEqual(code, 1, out)
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 0, out)
        code, out = self.main("--author", AUTHOR, "--issue", "9999")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.runs.calls), calls)

    def test_a_restart_after_one_reading_reads_only_the_diff_since(self) -> None:
        self.first()
        self.change(self.FIX)
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 0, out)
        calls = len(self.runs.calls)
        self.runs.script(self.again, scripted(GOOD))
        code, out = self.step("--restart")
        self.assertEqual(code, 0, out)
        # The vendor of ONCE has read its one reading; the other reads its second, of what changed since.
        self.assertEqual(self.ran()[calls:], [self.again])
        prompt = self.runs.calls[-1]["prompt"]
        self.assertIn("Reading: the second", prompt)
        # It is told its own finding of the review the restart dropped.
        self.assertIn(f"tools/sample.py:3: {claim_of(self.again)}", prompt)
        diff = (self.root / re.search(r"^The diff: `([^`]+)`", prompt, re.MULTILINE)[1]).read_text(encoding="utf-8")
        self.assertIn("-    return abs(w * h)\n+    return h * w\n", diff)
        self.assertNotIn('+    """The area of a rectangle."""', diff)
        held = self.assert_stamped(out)
        readings = {row["vendor"]: [made["round"] for made in row["readings"]] for row in held["reviewers"]}
        self.assertEqual(readings, {self.again: [1, 2], self.once: [1]})
        logged = [record for record in self.logged() if record["kind"] == "reading" and record["vendor"] == self.again]
        self.assertEqual([record["round"] for record in logged], [1, 2])
        self.assertEqual(logged[1]["from"], logged[0]["key"])
        self.assertEqual(logged[1]["key"], held["key"])

    def test_after_two_readings_a_tree_changed_with_no_fix_is_stamped_in_place_of_a_restart(self) -> None:
        self.twice()
        code, out = self.main("--dismiss", "2", self.REASON)
        self.assertEqual(code, 0, out)
        self.change({**self.FIX, **self.EXTRA, "tools/more.py": "MORE = True\n"})
        calls = len(self.runs.calls)
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assertNotIn("--restart", out)
        self.assertEqual(len(self.runs.calls), calls)
        held = self.assert_stamped(out)
        unread = {row["vendor"]: row["paths"] for row in held["unread_change"]}
        self.assertEqual(unread[self.again], ["tools/more.py"])
        self.assertIn("tools/more.py", unread[self.once])

    def test_after_one_reading_a_tree_changed_with_no_fix_still_asks_for_a_restart(self) -> None:
        self.first()
        code, out = self.main("--dismiss", "1", self.REASON)
        self.assertEqual(code, 0, out)
        self.change({"tools/more.py": "MORE = True\n"})
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn("It is another change: --restart", out)
        self.assert_unstamped()

    def test_after_two_readings_a_moved_base_is_stamped_in_place_of_a_restart(self) -> None:
        self.twice()
        code, out = self.main("--dismiss", "2", self.REASON)
        self.assertEqual(code, 0, out)
        # Main lands a file, and the branch takes it in keeping its own side: from the new base the change undoes it.
        self.git("add", "--all")
        self.git("commit", "-q", "-m", f"Issue #{NUMBER}: the fixes")
        landed = MovedBase.lands(self, {"tools/landed.py": "LANDED = True\n"})
        self.git("update-ref", "refs/remotes/origin/main", landed)
        self.git("merge", "-q", "-s", "ours", "--no-edit", landed)
        self.change({})
        calls = len(self.runs.calls)
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assertNotIn("--restart", out)
        self.assertEqual(len(self.runs.calls), calls)
        held = self.assert_stamped(out)
        self.assertEqual(held["base"], review.key_of(landed))
        # The change now undoes main's Python file, so the two meet at its names: the whole change is unread.
        unread = {row["vendor"]: row["paths"] for row in held["unread_change"]}
        self.assertEqual(unread[self.again], ["tools/extra.py", "tools/landed.py", "tools/sample.py"])
        self.assertIn("tools/landed.py", unread[self.once])

    def test_after_one_reading_a_moved_base_still_asks_for_a_restart(self) -> None:
        self.first()
        code, out = self.main("--dismiss", "1", self.REASON)
        self.assertEqual(code, 0, out)
        landed = MovedBase.lands(self, {"tools/landed.py": "LANDED = True\n"})
        self.git("update-ref", "refs/remotes/origin/main", landed)
        self.git("merge", "-q", "-s", "ours", "--no-edit", landed)
        self.change({})
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn("then --restart reads the change from where it leaves", out)

    def test_another_branch_s_readings_are_not_counted(self) -> None:
        self.twice()
        code, out = self.main("--dismiss", "2", self.REASON)
        self.assertEqual(code, 0, out)
        code, out = self.step()
        self.assertEqual(code, 0, out)
        # The same issue on a new branch is a new change (Tyler, 2026-12-18): each reviewer reads it whole.
        review.kept(review.STATE).unlink()
        review.kept(review.STAMP).unlink()
        self.git("add", "--all")
        self.git("commit", "-q", "-m", f"Issue #{NUMBER}: the fixes")
        self.git("switch", "-q", "-c", f"{NUMBER}-later")
        self.change({"tools/later.py": "LATER = True\n"})
        calls = len(self.runs.calls)
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(self.ran()[calls:]), sorted(OTHERS))
        self.assertTrue(all("Reading: the first" in call["prompt"] for call in self.runs.calls[calls:]))

    def test_a_review_log_that_cannot_be_read_opens_no_review(self) -> None:
        self.change(AFTER)
        with mock.patch.object(review, "entries", side_effect=PermissionError("denied")):
            code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn("the review log could not be read", out)
        self.assertEqual(self.runs.calls, [])
        self.assertIsNone(review.load())

    def test_a_reading_the_log_lost_still_counts(self) -> None:
        self.first()
        self.change(self.FIX)
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 0, out)
        # The log loses every record: the review it replaces still holds both readings.
        for kept in self.logs.glob(review.LOG.format(month="*")):
            kept.unlink()
        self.runs.script(self.again, scripted(GOOD))
        calls = len(self.runs.calls)
        code, out = self.step("--restart")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.ran()[calls:], [self.again])
        self.assertIn("Reading: the second", self.runs.calls[-1]["prompt"])

    def test_a_finding_an_earlier_review_left_open_is_carried_on_and_holds_the_stamp(self) -> None:
        # The review is lost, as one left in another worktree is, with finding 2 unanswered: a new review counts
        # the readings, runs no reviewer, and still owes an answer to the finding.
        self.twice()
        opened = review.load()["id"]
        review.kept(review.STATE).unlink()
        calls = len(self.runs.calls)
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertEqual(len(self.runs.calls), calls)
        self.assertIn("no stamp: 1 finding(s) neither fixed nor dismissed", out)
        self.assertIn(f"(raised in review {opened} as finding 2)", out)
        code, out = self.main("--dismiss", "1", self.REASON)
        self.assertEqual(code, 0, out)
        outcome = [record for record in self.logged() if record["kind"] == "outcome"][-1]
        self.assertEqual(outcome["of"], [opened, 2])
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assert_stamped(out)
        # The tally gives the answer to the review that raised the finding.
        code, out = self.main("--tally", opened)
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"\n\s+2  chatgpt  round 2  tools/extra\.py:1  dismissed\n")
        # Answered in the review after, it is carried on no further.
        review.kept(review.STATE).unlink()
        review.kept(review.STAMP).unlink()
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assertEqual(review.load()["findings"], [])

    def test_an_open_finding_of_a_reviewer_not_asked_now_opens_no_review(self) -> None:
        self.twice()
        review.kept(review.STATE).unlink()
        code, out = self.main("--author", self.again, "--issue", str(NUMBER))
        self.assertEqual(code, 1, out)
        self.assertIn(f"{self.again} is no reviewer of this change with {self.again} as its author", out)
        self.assertIsNone(review.load())

    def test_a_carried_open_finding_fixed_before_its_reviewer_reads_is_marked_fixed(self) -> None:
        self.first()
        review.kept(review.STATE).unlink()
        self.change(self.FIX)
        self.runs.script(self.again, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn("no stamp: 1 finding(s) neither fixed nor dismissed", out)
        # Its reviewer read the fix as its second reading; the fix is measured from the reading that raised it.
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 0, out)
        # --confirmed and the other lead records take its number here.
        code, out = self.main("--confirmed", "1", "the sign was lost on area(-2, 3)")
        self.assertEqual(code, 0, out)
        code, out = self.step()
        self.assertEqual(code, 0, out)

    def test_a_carried_open_finding_is_not_fixed_by_a_rebase_alone(self) -> None:
        self.first()
        review.kept(review.STATE).unlink()
        landed = MovedBase.lands(self, {"tools/landed.py": "LANDED = True\n"})
        self.git("update-ref", "refs/remotes/origin/main", landed)
        self.git("rebase", "-q", "origin/main")
        self.change({})
        code, out = self.step()
        self.assertEqual(code, 1, out)
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 1, out)
        self.assertIn("so finding 1 is not fixed", out)

    def test_a_carried_fix_undone_before_a_restart_is_held_before_its_reviewer_reads(self) -> None:
        self.first()
        self.change(self.FIX)
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 0, out)
        # The fix is undone and another file changed: the reviewer's second reading would show only that file.
        self.change({**AFTER, "tools/more.py": "MORE = True\n"})
        calls = len(self.runs.calls)
        code, out = self.step("--restart")
        self.assertEqual(code, 1, out)
        self.assertIn("no stamp: marked fixed on another tree than this one: 1.", out)
        self.assertEqual(len(self.runs.calls), calls)
        # The review stays open on it: marking it again is the lead's word on this tree, as for any fix not read back.
        self.assertEqual(review.load()["findings"][0]["outcome"], "fixed")

    def test_a_reading_s_round_counts_one_whose_record_was_lost(self) -> None:
        state = {"reviewers": {"v": {"brief": review.BUG, "readings": [{"round": 2, "key": ""}]}}}
        self.assertEqual(review.read_count(state, "v"), 2)
        state["reviewers"]["v"]["readings"] = [{"round": 1}, {"round": 1}]
        self.assertEqual(review.read_count(state, "v"), 2)

    def test_a_carried_fix_marked_on_another_tree_is_marked_again_before_the_stamp(self) -> None:
        self.twice()
        named = ("tools/sample.py", "tools/extra.py")
        read_last = {path: (self.root / path).read_text(encoding="utf-8") for path in named}
        self.change({**self.FIX, "tools/extra.py": "SIGNED = False\n"})
        code, out = self.main("--fixed", "2")
        self.assertEqual(code, 0, out)
        code, out = self.step("--restart")
        self.assertEqual(code, 0, out)
        # The fix is undone, to the tree its reviewer last read, and the review is opened again.
        self.change(read_last)
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn("no stamp: marked fixed on another tree than this one: 1.", out)
        code, out = self.main("--status")
        self.assertEqual(code, 1, out)
        # Nothing has changed since its reviewer last read, so the fix cannot be marked again: it is undone.
        code, out = self.main("--fixed", "1")
        self.assertEqual(code, 1, out)
        self.assertIn("so finding 1 is not fixed", out)

    def test_a_reading_the_log_lost_is_put_back_in_its_order_and_its_tree_kept(self) -> None:
        later = {"kind": "reading", "status": "ok", "branch": BRANCH, "vendor": "v", "brief": review.BUG,
                 "review": "r1", "round": 2, "model": "m"}  # fmt: skip
        first = {"round": 1, "model": "m", "key": "k1", "base": "b", "review": "r0"}
        second = {"round": 2, "model": "m", "key": "k2", "base": "b", "review": "r1"}
        replaced = {"id": "r1", "base": "b", "findings": [],
                    "reviewers": {"v": {"brief": review.BUG, "readings": [first, second], "earlier": 1}}}  # fmt: skip
        readings, carried, reviews = review.earlier([later], BRANCH, replaced)
        self.assertEqual([made["key"] for made in readings[("v", review.BUG)]], ["k1", "k2"])
        self.assertEqual((carried, reviews), ([], ["r0", "r1"]))

    def test_a_conflict_or_a_binary_file_gives_the_whole_of_its_change_to_read(self) -> None:
        def tree(files: dict[str, str]) -> str:
            self.put(files)
            self.git("add", "--all")
            return review.key_of(self.git("write-tree"))

        # The branch keeps its side of a conflict, or a resolution of its own: the whole of its change to the file is
        # read, main's side included. It takes main's side: what was read of it and is gone is read.
        for name, was, read, base, now, seen in (
            ("conflict", "1\n2\n3\n", "1\nX\n3\n", "1\nY\n3\n", "1\nX\n3\n", 2),
            ("resolved", "1\n2\n3\n", "1\nX\n3\n", "1\nY\n3\n", "1\nXY\n3\n", 2),
            ("binary", "\0a", "\0b", "\0c", "\0b", 2),
            ("main's side taken", "1\n2\n3\n", "1\nX\n3\n", "1\nY\n3\n", "1\nY\n3\n", 1),
        ):
            with self.subTest(name=name):
                trees = [tree({"tools/f.bin": text}) for text in (was, read, base, now)]
                made = review.put_back(trees[1], trees[0], trees[2], trees[3])
                self.assertEqual(review.files_of(made)["tools/f.bin"], review.files_of(trees[seen])["tools/f.bin"])

    def test_main_s_new_caller_of_a_name_the_change_changes_is_read(self) -> None:
        def tree(files: dict[str, str]) -> str:
            self.put(files)
            self.git("add", "--all")
            return review.key_of(self.git("write-tree"))

        was = tree({})
        read = tree(AFTER)
        self.put(BEFORE)
        base = tree({"tools/landed.py": "from sample import area\n\nB = area(1, 2)\n"})
        key = tree(AFTER)
        state = {"base": was, "reviewers": {"v": {"brief": review.BUG, "readings": [{"key": read, "base": was}]}}}
        # The change alone is the one that was read, so no diff of it shows the caller: the whole change is read.
        self.assertEqual(review.put_back(read, was, base, key), key)
        self.assertEqual(review.since(state, "v", base, key), base)
        self.assertEqual(review.owed_from(state, "v", base, key), base)
        # A part of the change that was read and is now main's again is read as gone, beside the whole change.
        (self.root / "tools/landed.py").unlink()
        self.put(BEFORE)
        was_more = tree({"tools/other.py": "X = 1\n"})
        read_more = tree({**AFTER, "tools/other.py": "X = 2\n"})
        self.put({**BEFORE, "tools/other.py": "X = 1\n"})
        base_more = tree({"tools/landed.py": "from sample import area\n\nB = area(1, 2)\n"})
        key_more = tree(AFTER)
        state = {"base": was_more, "reviewers": {"v": {"brief": review.BUG,
                 "readings": [{"key": read_more, "base": was_more}]}}}  # fmt: skip
        start = review.files_of(review.since(state, "v", base_more, key_more))
        self.assertEqual(start["tools/other.py"], review.files_of(read_more)["tools/other.py"])
        self.assertEqual(start["tools/sample.py"], review.files_of(base_more)["tools/sample.py"])
        state = {"base": was, "reviewers": {"v": {"brief": review.BUG, "readings": [{"key": read, "base": was}]}}}
        # The house-reviewer reads crates/ alone, which no Python name reaches: the move is carried as ever.
        state["reviewers"]["v"] = {"brief": review.HOUSE, "readings": [{"key": read, "base": was}]}
        self.assertEqual(review.since(state, "v", base, key), key)

    def test_a_house_reviewer_s_tree_git_no_longer_holds_is_taken_to_differ(self) -> None:
        self.change(AFTER)
        key = review.key_of(verify.working_tree())
        state = {"base": key, "reviewers": {"v": {"brief": review.HOUSE, "readings": [{"key": "f" * len(key)}]}}}
        self.assertTrue(review.stale_for(state, "v", key))

    def test_the_tally_shows_each_change_s_readings_by_reviewer(self) -> None:
        self.twice()
        code, out = self.main("--tally")
        self.assertEqual(code, 0, out)
        self.assertIn(f"  {BRANCH} (#{NUMBER}): ", out)
        line = next(line for line in out.splitlines() if f" {BRANCH} (#{NUMBER}): " in line)
        self.assertIn(f"{self.again} {review.BUG} 2", line)
        self.assertIn(f"{self.once} {review.BUG} 1", line)
        self.assertTrue(line.startswith(" "), "no reviewer read it more than twice")


# A first report that asks for tries before its block; `{word}` is the diff's. Its finding names try 1.
ASKS = """\
I cannot settle the sign by reading alone.

Try 1: area(-2, 3) keeps its sign
```python
import sys
import sample
sys.exit(3 if sample.area(-2, 3) != -6 else 0)
```

Try 2: a square of side 2
```python
import sample
assert sample.area(2, 2) == 4
```

```text
Diff end: {word}

Finding: tools/sample.py:3
Claim: area() takes the absolute value, so a signed area is lost.
Fails: tools/sample.py:3 area(-2, 3) returns 6, and a caller that wants the sign gets no -6.
Seen: try 1

Unread: none

Fault: none
```"""
# A follow-up's report: its finding names the try given.
FOLLOWED = """\
```text
Diff end: {{word}}

Finding: tools/sample.py:3
Claim: area() takes the absolute value, so a signed area is lost.
Fails: area(-2, 3) returns 6.
Seen: {seen}

Unread: none

Fault: none
```"""


class Tries(Review):
    """A bug-reviewer's tries (#102): asked for in its answer, run after every first run in a sandboxed clone of
    the tree it read, one at a time, and read back by that reviewer alone in a follow-up. The sandbox is a stand-in
    that answers each try by its number, as `exits` scripts it: an exit, or None for one that ran out of time."""

    def setUp(self) -> None:
        super().setUp()
        self.exits: dict[str, int | None] = {}
        self.sandboxed: list[dict] = []

        def sandboxed(tree: str, files: dict[str, str], argv: list[str], timeout: int) -> dispatch.Sandboxed:
            script = files[review.TRY_FILE]
            # Every first run has ended before a try runs, and the tree it runs on is the one the reviewers read.
            self.sandboxed.append({"tree": tree, "script": script, "calls": len(self.runs.calls), "timeout": timeout})
            self.assertEqual(tree, verify.working_tree())
            name = "square" if "area(2, 2)" in script else "sign"
            code = self.exits.get(name, 0)
            said = "Traceback: AssertionError" if code not in (0, 3, None) else f"{name} ran"
            return dispatch.Sandboxed(code, said, 1.5 if code is not None else float(timeout))

        self.enterContext(mock.patch.object(dispatch, "sandboxed", side_effect=sandboxed))

    def follow_ups(self) -> list[dict]:
        # The brief names the heading too: the line under it is the follow-up's alone.
        heading = "\n## Your investigation\n\nThis is your follow-up"
        return [call for call in self.runs.calls if heading in call["prompt"]]

    def test_a_try_that_fails_makes_its_finding_observed_and_only_its_reviewer_reads_it(self) -> None:
        self.change(AFTER)
        self.exits = {"sign": review.SHOWN, "square": 0}
        asker, other = OTHERS
        self.runs.script(asker, scripted(ASKS), scripted(FOLLOWED.format(seen="try 1")))
        self.runs.script(other, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        # Both tries ran, once both first runs had ended, each on the tree the reviewers read.
        self.assertEqual([made["calls"] for made in self.sandboxed], [2, 2])
        self.assertEqual({made["timeout"] for made in self.sandboxed}, {review.TRY_SECONDS})
        self.assertIn(f"{asker}'s try 1: failed, exit 3", out)
        self.assertIn(f"{asker}'s try 2: passed", out)
        # One follow-up, the asker's: its own report and both tries, inline; the other reviewer's prompt holds none.
        (follow,) = self.follow_ups()
        self.assertEqual(follow["vendor"], asker)
        self.assertIn("It ended: failed, exit 3", follow["prompt"])
        self.assertIn("It ended: passed", follow["prompt"])
        self.assertIn("sample.area(-2, 3)", follow["prompt"])
        self.assertIn("Seen: try 1", follow["prompt"])
        self.assertLessEqual(len(follow["prompt"]), dispatch.MAX_PROMPT)
        for call in self.runs.calls:
            if call["vendor"] == other:
                self.assertNotIn("sample.area(-2, 3)", call["prompt"])
        # The follow-up's report is the reading's, its finding observed by the try's outcome.
        self.assertIn("[observed: try 1 failed]", out)
        state = review.load()
        (found,) = state["findings"]
        self.assertEqual(found["evidence"], "observed: try 1 failed")
        (reading,) = state["reviewers"][asker]["readings"]
        self.assertEqual(reading["follow"], self.runs.calls[2]["id"])
        self.assertEqual([one["outcome"] for one in reading["tries"]], [review.FAILED, review.PASSED])
        records = self.logged()
        tries = [record for record in records if record["kind"] == "try"]
        self.assertEqual([(record["n"], record["outcome"]) for record in tries], [(1, "failed"), (2, "passed")])
        (logged,) = [record for record in records if record["kind"] == "reading" and record["vendor"] == asker]
        self.assertEqual(logged["runs"], [self.runs.calls[0]["id"]] if self.runs.calls[0]["vendor"] == asker
                         else [self.runs.calls[1]["id"]])  # fmt: skip
        self.assertEqual(logged["follow"], self.runs.calls[2]["id"])
        # The time of the reading is its runs' and its tries'.
        self.assertEqual(logged["seconds"], 1.0 + 1.5 + 1.5 + 1.0)
        (finding,) = [record for record in records if record["kind"] == "finding"]
        self.assertEqual(finding["evidence"], "observed: try 1 failed")

    def test_a_pass_a_failure_that_broke_and_a_timeout_are_distinct_and_only_a_failure_or_a_timeout_is_seen(
        self,
    ) -> None:
        for exits, seen, shown in (
            ({"sign": 0, "square": 0}, "try 1", "[inferred]"),
            ({"sign": 1, "square": 0}, "try 1", "[inferred]"),
            ({"sign": None, "square": 0}, "try 1", "[observed: try 1 timed out]"),
            ({"sign": review.SHOWN, "square": 0}, "inferred", "[inferred]"),
            ({"sign": review.SHOWN, "square": 0}, "try 2", "[inferred]"),
        ):
            with self.subTest(exits=exits, seen=seen):
                # Each case is a review of its own, of a change no reviewer has read: the log that would count the
                # readings of the case before is cleared too (#263).
                review.kept(review.STATE).unlink(missing_ok=True)
                for kept in self.logs.glob(review.LOG.format(month="*")):
                    kept.unlink()
                self.sandboxed.clear()
                self.runs.calls.clear()
                self.change(AFTER)
                self.exits = exits
                asker, other = OTHERS
                self.runs.script(asker, scripted(ASKS), scripted(FOLLOWED.format(seen=seen)))
                self.runs.script(other, scripted(GOOD))
                code, out = self.step()
                (follow,) = self.follow_ups()
                ended = {0: "passed", 1: "broke, exit 1", None: "timed out", 3: "failed, exit 3"}[exits["sign"]]
                self.assertIn(f"Try 1: area(-2, 3) keeps its sign\nIt ended: {ended}", follow["prompt"])
                self.assertIn(shown, out)
                if seen.startswith("try") and shown == "[inferred]":
                    self.assertIn(f"names {seen}, which", out)

    def test_a_follow_up_that_does_not_count_leaves_the_first_report_every_finding_inferred(self) -> None:
        self.change(AFTER)
        self.exits = {"sign": review.SHOWN}
        asker, other = OTHERS
        self.runs.script(asker, scripted(ASKS), scripted("no report at all"))
        self.runs.script(other, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 1, out)
        self.assertIn(f"-- {asker}'s follow-up does not count", out)
        (found,) = review.load()["findings"]
        self.assertEqual(found["evidence"], review.INFERRED)
        # It is not tried again: one follow-up.
        self.assertEqual(len(self.follow_ups()), 1)

    def test_tries_that_cannot_run_give_no_follow_up_and_say_why(self) -> None:
        self.change(AFTER)
        self.enterContext(
            mock.patch.object(
                dispatch, "sandboxed", return_value=dispatch.Sandboxed(None, "", 0.0, "codex is not installed")
            )
        )
        asker, other = OTHERS
        self.runs.script(asker, scripted(ASKS))
        self.runs.script(other, scripted(GOOD))
        code, out = self.step()
        self.assertIn(f"{asker}'s try 1: not run", out)
        self.assertEqual(self.follow_ups(), [])
        (found,) = review.load()["findings"]
        self.assertEqual(found["evidence"], review.INFERRED)

    def test_a_house_reviewer_runs_no_try(self) -> None:
        self.change({**AFTER, **HOUSED})
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        self.runs.script(AUTHOR, scripted(ASKS))
        self.step()
        self.assertEqual(self.sandboxed, [])

    def test_the_tries_an_answer_asks_for(self) -> None:
        asked = review.tries_in(ASKS.format(word="abcd"))
        said = [(one["n"], one["says"]) for one in asked]
        self.assertEqual(said, [(1, "area(-2, 3) keeps its sign"), (2, "a square of side 2")])
        self.assertTrue(asked[0]["script"].startswith("import sys\n"))
        # A Try line with no block under it, or a block left open, asks for nothing; the report block is no try.
        self.assertEqual(review.tries_in("Try 1: nothing here\n\n```text\nDiff end: x\n```"), [])
        self.assertEqual(review.tries_in("Try 1: open\n```python\nprint(1)\n\n```text\nDiff end: x\n```"), [])
        # Past the most a reading runs, a number given twice, or a script too long: not run, and said.
        taken: set[int] = set()
        with mock.patch.object(dispatch, "sandboxed", return_value=dispatch.Sandboxed(0, "", 1.0)) as ran:
            made = [review.tried("tree", {"n": n, "says": "", "script": "x\n"}, taken) for n in (1, 1, 2, 3, 4)]
            long = review.tried("tree", {"n": 9, "says": "", "script": "#" * (review.TRY_CHARS + 1)}, set())
        self.assertEqual(ran.call_count, 3)
        self.assertEqual([one["outcome"] for one in made], ["passed", "not run", "passed", "passed", "not run"])
        self.assertIn("numbered 1", made[1]["output"])
        self.assertIn(f"{review.MAX_TRIES} tries at most", made[4]["output"])
        self.assertEqual(long["outcome"], review.NOT_RUN)

    def test_a_follow_up_is_fitted_to_the_prompt_s_cap(self) -> None:
        made = [
            {
                "n": n,
                "says": "s",
                "script": "x" * 1900 + "\n",
                "outcome": "failed",
                "exit": 3,
                "seconds": 1.0,
                "output": "y" * review.TRY_KEPT,
            }  # fmt: skip
            for n in (1, 2, 3)
        ]
        told = review.investigation("```text\n" + "z" * 9000 + "\n```", made, 8000)
        self.assertLessEqual(len(told), 8000)
        self.assertIn("is not repeated here", told)
        self.assertIn("characters are cut here", told)

    # What the landing review of #102 found in the tries, each held below.

    def test_no_try_record_reaches_the_review_log_while_a_follow_up_reads(self) -> None:
        self.change(AFTER)
        self.exits = {"sign": review.SHOWN, "square": 0}
        asker, other = OTHERS
        seen_then: list[int] = []
        path = self.logs / review.LOG.format(month=time.strftime("%Y-%m", INSTANT))

        def tries_logged() -> None:
            lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
            seen_then.append(sum('"kind": "try"' in line for line in lines))

        self.runs.during = tries_logged
        self.runs.script(asker, scripted(ASKS), scripted(FOLLOWED.format(seen="try 1")))
        self.runs.script(other, scripted(GOOD))
        self.step()
        self.assertEqual(len(seen_then), 3)
        self.assertEqual(seen_then[-1], 0)
        self.assertEqual(sum(record["kind"] == "try" for record in self.logged()), 2)

    def test_a_reviewer_none_of_whose_tries_ran_is_numbered_after_a_previewed_one(self) -> None:
        self.change(AFTER)
        asker, other = OTHERS
        # The asker ends first and gives no preview; the other ends last with its finding.
        self.runs.held[other] = lambda: time.sleep(0.3)
        self.enterContext(
            mock.patch.object(dispatch, "sandboxed", return_value=dispatch.Sandboxed(None, "", 0.0, "no codex"))
        )
        self.runs.script(asker, scripted(ASKS))
        self.runs.script(other, scripted(FOUND))
        self.step()
        findings = review.load()["findings"]
        self.assertEqual([found["vendor"] for found in findings], [other, asker])

    def test_a_seen_line_names_a_try_only_where_it_opens(self) -> None:
        made = {1: {"outcome": review.FAILED}}
        self.assertEqual(review.seen({"seen_as": "try 1"}, made)[0], "observed: try 1 failed")
        self.assertEqual(review.seen({"seen_as": "`Try #1`, it failed"}, made)[0], "observed: try 1 failed")
        self.assertEqual(review.seen({"seen_as": "inferred (try 1 failed for another reason)"}, made)[0], "inferred")
        # A number past three digits is no try, and never an error.
        self.assertEqual(review.seen({"seen_as": "try " + "9" * 5000}, made)[0], "inferred")
        self.assertEqual(review.tries_in("Try " + "9" * 5000 + ": x\n```python\npass\n```\n\n```text\nend\n```"), [])

    def test_a_number_given_twice_is_its_first_try_s_even_when_that_one_did_not_run(self) -> None:
        taken: set[int] = set()
        with mock.patch.object(dispatch, "sandboxed", return_value=dispatch.Sandboxed(3, "", 1.0)) as ran:
            first = review.tried("tree", {"n": 1, "says": "", "script": "#" * (review.TRY_CHARS + 1)}, taken)
            second = review.tried("tree", {"n": 1, "says": "", "script": "x\n"}, taken)
        ran.assert_not_called()
        self.assertEqual((first["outcome"], second["outcome"]), (review.NOT_RUN, review.NOT_RUN))
        self.assertIn("first of them is it", second["output"])
        self.assertIn("not run: the script is", review.outcome_line(first))

    def test_a_follow_up_holds_no_refused_script_and_no_nul(self) -> None:
        made = [
            {"n": 1, "says": "s", "script": "print(chr(0))\n", "outcome": "failed", "exit": 3, "seconds": 1.0,
             "output": "a\0b"},
            {"n": 2, "says": "t" * 5000, "script": "x" * 31000, "outcome": "not run", "exit": None, "seconds": 0.0,
             "output": "the script is 31,000 characters"},
        ]  # fmt: skip
        told = review.investigation("```text\nr\n```", made, 3000)
        self.assertLessEqual(len(told), 3000)
        self.assertNotIn("\0", told)
        self.assertIn("a\\0b", told)
        self.assertNotIn("x" * 100, told)

    def test_a_follow_up_never_passes_its_room_whatever_its_tries_hold(self) -> None:
        nul = {"says": "s", "script": "print(chr(0) * 2000)\n", "outcome": "failed", "exit": 3, "seconds": 1.0,
               "output": "\0" * review.TRY_KEPT}  # fmt: skip
        refused = {"says": "t" * 200, "script": "", "outcome": "not run", "exit": None, "seconds": 0.0,
                   "output": "a reading runs 3 tries at most"}  # fmt: skip
        made = [{"n": n, **nul} for n in (1, 2, 3)] + [{"n": n, **refused} for n in range(4, 154)]
        for room in (8000, 2000, 300):
            told = review.investigation("```text\nr\n```", made, room)
            self.assertLessEqual(len(told), room)
            self.assertNotIn("\0", told)
        self.assertIn("150 more tries were asked for and did not run", review.investigation("r", made, 20000))

    def test_a_clone_left_behind_stops_every_later_try(self) -> None:
        self.change(AFTER)
        asker, other = OTHERS
        left = dispatch.Sandboxed(review.SHOWN, "shown", 1.0, left=True)
        ran = self.enterContext(mock.patch.object(dispatch, "sandboxed", return_value=left))
        self.runs.script(asker, scripted(ASKS), scripted(FOLLOWED.format(seen="try 1")))
        self.runs.script(other, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(ran.call_count, 1)
        self.assertIn("an earlier try's clone could not be deleted", out)
        # Its follow-up's worker could read the clone left behind: none runs, and the first report stands.
        self.assertEqual(self.follow_ups(), [])
        self.assertIn("no follow-up runs", out)


class Results(Review):
    """The check's results (#102): verify's output for the very tree a reading reads, the same file for both
    reviewers, and never another tree's."""

    def kept(self, tree: str) -> None:
        path = self.root / verify.OUT / verify.PASSED
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"tree {tree}\n== tooltest\nRan 3 tests\n\nOK\n", encoding="utf-8")

    def test_focused_pass_allows_review_and_shows_the_deferred_steps(self) -> None:
        self.put(AFTER)
        tree = verify.working_tree()
        verify.git_path(verify.FOCUS_RECORD).write_text(f"{tree} {self.git('rev-parse', 'HEAD')} 0\n", encoding="utf-8")
        path = self.root / verify.OUT / verify.FOCUS_OUTPUT
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"tree {tree}\nFocused checks only. Deferred to pre-push: tooltest\n", encoding="utf-8")
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertEqual(code, 0, out)
        self.assertIsNone(verify.recorded())
        (given,) = (self.root / review.DIFFS).glob("*-check.txt")
        self.assertIn("Deferred to pre-push: tooltest", given.read_text(encoding="utf-8"))

    def test_both_reviewers_are_given_the_results_of_the_tree_they_read(self) -> None:
        self.change(AFTER)
        self.kept(verify.working_tree())
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        self.step()
        line = re.compile(r"^The check's results: `([^`]+)`", re.MULTILINE)
        named = {line.search(call["prompt"])[1] for call in self.runs.calls}
        (path,) = named
        self.assertIn("Ran 3 tests", (self.root / path).read_text(encoding="utf-8"))
        text = (self.root / path).read_text(encoding="utf-8")
        # It names the tree both ways: whole, as verify hashes it, and by the key the lists name it by.
        self.assertIn(verify.working_tree(), text)
        self.assertIn(review.key_of(verify.working_tree()), text)

    def test_results_kept_for_another_tree_are_stale_and_not_given(self) -> None:
        self.change(AFTER)
        self.kept(self.git("rev-parse", "HEAD^{tree}"))
        for vendor in OTHERS:
            self.runs.script(vendor, scripted(GOOD))
        code, out = self.step()
        self.assertIn("-- verify kept no results for tree", out)
        for call in self.runs.calls:
            self.assertIn("The check's results: none for this tree", call["prompt"])
        self.assertEqual(list((self.root / review.DIFFS).glob("*-check.txt")), [])


# Each test in a process of its own: nearly all of this file's time is git's process start-up, and no test shares a
# folder, a log or a variable with another.
load_tests = tooltest.alone(__name__)


if __name__ == "__main__":
    unittest.main()
