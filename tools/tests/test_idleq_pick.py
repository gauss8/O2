"""The tests of tools/idleq.py's pick: a gate file refuses an issue only where its body says the issue changes it.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test holds a stand-in issue, gh's JSON of it written here, to unworthy() with a stand-in period. Nothing asks gh
or git: the issue's branch is stood in for, and gh is replaced by a stand-in that fails the test if it is reached.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import idleq  # noqa: E402
import issue  # noqa: E402

VERIFY = "- [ ] `python tools/verify.py` passes."


def unreachable(*args: object, **kwargs: object) -> None:
    raise AssertionError("a test reached the real gh")


def held(what: str, boxes: str = "", out: str = "") -> dict:
    """gh's JSON of a ready harness issue in the template's shape, with one box of its own unless `boxes` are given."""
    boxes = boxes or "- [ ] The build report says what was tried."
    body = f"## What and why\n\n{what}\n\n## Done when\n\n{boxes}\n{VERIFY}\n"
    if out:
        body += f"\n## Out of scope\n\n{out}\n"
    return {
        "number": 9001,
        "title": "A trial issue",
        "labels": [{"name": "harness"}],
        "body": body.replace("\n", "\r\n"),
        "subIssuesSummary": {"total": 0},
    }


def period(*names: str) -> dict:
    return {"names": list(names), "issues": []}


class Pick(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(mock.patch.object(idleq, "branch_of", return_value=""))
        self.enterContext(mock.patch.object(issue, "gh", side_effect=unreachable))

    def test_a_body_that_only_reads_the_root_instruction_file_passes(self) -> None:
        reads = held(
            "The root `AGENTS.md` advises extending the owner, and the lead reads `AGENTS.md` for its budget\n"
            "before it writes `docs/design/harness.md`.\n\nThe lead reads:\n- `AGENTS.md`\n\n"
            "Out of the list, `docs/design/harness.md` is updated."
        )
        self.assertEqual(idleq.changed_gates(reads["body"]), [])
        for names in ((), ("tools/",)):
            with self.subTest(names=names):
                self.assertEqual(idleq.unworthy(reads, period(*names)), "")

    def test_a_body_that_says_it_changes_the_root_instruction_file_is_refused_by_name(self) -> None:
        for said in (
            held("This changes the root `AGENTS.md`: a row is added to its index."),
            held("Gate files for the dev to name: `AGENTS.md`."),
            held("The study has no row.", boxes="- [ ] The root `AGENTS.md` has a row for the study."),
            # A sentence wrapped across lines is read whole, and "e.g." ends no sentence.
            held("This changes the index of\nthe root `AGENTS.md`, inside its budget."),
            held("This changes the instruction files, e.g. `AGENTS.md`, inside their budgets."),
            held("This changes the old vs. current layout (E.g. `AGENTS.md`)."),
            # The list or table under a lead-in that says a change, with a blank line between or none.
            held("Gate files for the dev to name:\n- `tools/idleq.py`\n- `AGENTS.md`"),
            held("**Gate files for the dev to name:**\n- `AGENTS.md`"),
            held("The files this modifies:\n\n1) `AGENTS.md`"),
            held("Files this issue changes:\n\n| File | Role |\n| --- | --- |\n| `AGENTS.md` | root |"),
            held("The study has no row.", boxes="- [ ] Modify these files:\n  - `AGENTS.md`"),
            # A heading in fenced code is an example, and does not open "Out of scope".
            held("The template reads:\n\n```text\n## Out of scope\n```\n\nThis edits `AGENTS.md`."),
        ):
            with self.subTest(body=said["body"]):
                why = idleq.unworthy(said, period("tools/"))
                self.assertIn("`AGENTS.md`", why)
                self.assertIn("which the period was not given", why)

    def test_a_body_that_says_it_changes_a_file_under_tools_passes_only_when_the_names_cover_it(self) -> None:
        said = held("Gate files for the dev to name: `tools/dispatch.py`. It reads `tools/review.py`.")
        self.assertEqual(idleq.changed_gates(said["body"]), ["tools/dispatch.py"])
        for names in ((), ("tools/check/",), ("tools/review.py",), ("tools",)):
            with self.subTest(names=names):
                self.assertIn("`tools/dispatch.py`", idleq.unworthy(said, period(*names)))
        for names in (("tools/",), ("tools/dispatch.py",), ("tools/check/", "tools/dispatch.py")):
            with self.subTest(names=names):
                self.assertEqual(idleq.unworthy(said, period(*names)), "")
        # A tool named by its command counts in a sentence that says a change to it.
        for ran in (
            held("Add a `--dry-run` option to `python tools/dispatch.py`."),
            held("The design is kept.", boxes="- [ ] Add a `--dry-run` option to `python tools/dispatch.py`."),
        ):
            with self.subTest(body=ran["body"]):
                self.assertEqual(idleq.changed_gates(ran["body"]), ["tools/dispatch.py"])

    def test_the_verify_box_is_never_counted(self) -> None:
        for box in ("", "- [x] `python tools/verify.py` passes"):
            with self.subTest(box=box):
                only = held("Nothing here names a gate file.", boxes=box)
                self.assertEqual(idleq.changed_gates(only["body"]), [])
                self.assertEqual(idleq.unworthy(only, period()), "")

    def test_a_command_the_issue_runs_and_its_out_of_scope_slot_are_not_counted(self) -> None:
        ran = held(
            "Nothing is changed but the design.",
            boxes="- [ ] `python tools/check --list` prints the rule that `docs/design/harness.md` states.",
            out="- Changing `tools/dispatch.py` or the root `AGENTS.md`.",
        )
        self.assertEqual(idleq.changed_gates(ran["body"]), [])
        self.assertEqual(idleq.unworthy(ran, period()), "")


if __name__ == "__main__":
    unittest.main()
