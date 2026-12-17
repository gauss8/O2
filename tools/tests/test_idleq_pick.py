"""The tests of tools/idleq.py's pick: a gate file refuses an issue only where its body says the issue changes it;
and an `engine` issue is taken only by a plan with `Engine: yes`, its lead told to start a builder.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test holds a stand-in issue, gh's JSON of it written here, to unworthy() with a stand-in period. Nothing asks gh
or git: the issue's branch is stood in for, and gh is replaced by a stand-in that fails the test if it is reached.
"""

from __future__ import annotations

import contextlib
import io
import json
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


def names(found: dict) -> list[str]:
    return [label["name"] for label in found["labels"]]


def engine(what: str = "Build the viewport.", boxes: str = "", labels: tuple[str, ...] = ("engine",)) -> dict:
    """gh's JSON of a ready issue labelled `engine` alone, unless `labels` are given."""
    found = held(what, boxes)
    return found | {"labels": [{"name": name} for name in labels]}


class Engine(unittest.TestCase):
    """A plan's `Engine:` line, and an engine issue held to the pick, the prompt and a landing's gate test."""

    SKIP = "an engine build: an idle period builds harness issues alone"

    def setUp(self) -> None:
        self.enterContext(mock.patch.object(idleq, "branch_of", return_value=""))
        self.enterContext(mock.patch.object(issue, "gh", side_effect=unreachable))

    def test_the_engine_line_is_read_with_the_other_headers(self) -> None:
        for line, taken in (("", False), ("Engine: yes", True), ("Engine: no", False)):
            with self.subTest(line=line):
                plan, faults = idleq.read_limits(f"Minutes: 60\nRuns: 20\n{line}\nNames: crates/*/Cargo.toml\n")
                self.assertEqual(faults, [])
                self.assertIs(plan["engine"], taken)
                self.assertEqual(plan["names"], ["crates/*/Cargo.toml"])
        for text, fault in (
            ("Engine: maybe", "`Engine:` takes `yes` or `no`"),
            ("Engine: Yes", "`Engine:` takes `yes` or `no`"),
            ("Engine: yes\nEngine: yes", "`Engine:` is given twice"),
        ):
            with self.subTest(text=text):
                _, faults = idleq.read_limits(f"Minutes: 60\nRuns: 20\n{text}\n")
                self.assertIn(fault, " ".join(faults))  # a plan with a fault starts nothing

    def test_without_the_line_an_engine_issue_is_skipped_with_the_reason_that_stands(self) -> None:
        for kept in ({"names": [], "issues": []}, period() | {"engine": False}, None):
            for labels in (("engine",), ("engine", "harness")):
                with self.subTest(kept=kept, labels=labels):
                    self.assertEqual(idleq.unworthy(engine(labels=labels), kept), self.SKIP)

    def test_with_the_line_an_engine_issue_passes_and_every_other_test_still_applies(self) -> None:
        taking = period("crates/*/Cargo.toml") | {"engine": True}
        self.assertEqual(idleq.unworthy(engine(), taking), "")
        self.assertEqual(idleq.unworthy(engine(labels=("engine", "harness")), taking), "")
        self.assertEqual(idleq.unworthy(held("A harness change."), taking), "")
        many = "\n".join(f"- [ ] Box {n}." for n in range(idleq.MOST_BOXES + 1))
        for found, why in (
            (engine(boxes=many), "not small"),
            (engine() | {"subIssuesSummary": {"total": 2}}, "a parent issue"),
            (engine("This adds a lint row to `clippy.toml`."), "`clippy.toml`"),
            (engine("This adds the crate's `crates/editor/clippy.toml`."), "`crates/editor/clippy.toml`"),
            (engine(labels=("docs",)), "not labelled `harness` or `engine`"),
        ):
            with self.subTest(why=why):
                self.assertIn(why, idleq.unworthy(found, taking))
        self.assertEqual(idleq.unworthy(engine("This adds `crates/editor/Cargo.toml`."), taking), "")
        tried = taking | {"issues": [{"issue": 9001, "outcome": "question"}]}
        self.assertIn("tried in this period already", idleq.unworthy(engine(), tried))
        with mock.patch.object(idleq, "branch_of", return_value="9001-viewport"):
            self.assertIn("it has a branch already", idleq.unworthy(engine(), taking))

    def test_an_engine_issues_prompt_starts_a_builder_and_moves_the_devs_own_boxes(self) -> None:
        kept = period("Cargo.lock") | {"engine": True}
        built = idleq.lead_prompt(170, "Editor: a viewport", kept, engine=True)
        for said in (
            "`builder`",
            '"A builder" in `docs/design/harness.md`',
            "`harness/agents/builder.md`",
            "`general-purpose`",
            f"#{idleq.CHECKS}",
            "Never tick it",
            "in person",
            "the exact command to run and what to look for",
            "naming #170",
        ):
            with self.subTest(said=said):
                self.assertIn(said, built)
        harness = idleq.lead_prompt(9001, "A trial issue", kept)
        self.assertNotIn("builder", harness)
        self.assertIn(f"#{idleq.CHECKS}", harness)

    def next_issue(
        self, found: dict, labels: list[str] | None = None, taking: bool = True, body: str = ""
    ) -> tuple[int, str, list[int]]:
        """`--next` on `found` in a period with `Engine: yes` unless not `taking`: its exit, its output, and the runs
        each bar asked. `labels` and `body` are what GitHub gives at the second read, when they differ from the first.
        """
        kept = period() | {"engine": taking, "id": "the-period", "landings": []}
        second = {"labels": names(found) if labels is None else labels, "body": body or found["body"]}
        asked: list[int] = []

        def barred(_: object, __: float, ___: float, runs: int) -> str:
            asked.append(runs)
            return ""

        means = idleq.Means(asked=lambda *_, **__: json.dumps(found), wall=lambda: 0.0)
        out = io.StringIO()
        with (
            mock.patch.object(idleq, "fresh", lambda *_, **__: kept),
            mock.patch.object(idleq, "barred_period", barred),
            mock.patch.object(idleq, "changes", lambda _: []),
            mock.patch.object(idleq, "asked_about", lambda *_: (second, "", True)),
            mock.patch.object(idleq, "save_period", lambda _: None),
            mock.patch.object(idleq, "kept_json", lambda _: {}),
            mock.patch.object(idleq, "keep_json", lambda *_: None),
            contextlib.redirect_stdout(out),
        ):
            code = idleq.next_issue(found["number"], "it passes each test", means)
        return code, out.getvalue(), asked

    def test_next_prints_the_builders_prompt_for_an_engine_issue_and_asks_for_its_runs(self) -> None:
        code, said, asked = self.next_issue(engine())
        self.assertEqual(code, 0)
        prompt = said.split(idleq.PROMPT_OPEN, 1)[1].split(idleq.PROMPT_CLOSE, 1)[0]
        self.assertIn('"A builder" in `docs/design/harness.md`', prompt)
        self.assertIn(f"Move it to #{idleq.CHECKS}", prompt)
        self.assertEqual(asked, [idleq.BUILD_RUNS, idleq.ENGINE_RUNS])
        code, said, asked = self.next_issue(held("A harness change."))
        self.assertEqual(code, 0)
        self.assertNotIn("builder", said.split(idleq.PROMPT_OPEN, 1)[1])
        self.assertEqual(asked, [idleq.BUILD_RUNS, idleq.BUILD_RUNS])

    def test_next_holds_the_labels_of_its_last_read(self) -> None:
        # Labelled `engine` between the two reads: a period without the line refuses it, and one with it builds it so.
        code, said, _ = self.next_issue(held("A harness change."), ["engine"], taking=False)
        self.assertEqual(code, 1)
        self.assertIn(self.SKIP, said)
        code, said, asked = self.next_issue(held("A harness change."), ["engine"])
        self.assertEqual(code, 0)
        self.assertIn("`builder`", said)
        self.assertEqual(asked[-1], idleq.ENGINE_RUNS)
        # Every label gone by the second read, or a gate file the period was not given added to the body.
        code, said, _ = self.next_issue(held("A harness change."), [])
        self.assertEqual(code, 1)
        self.assertIn("not labelled `harness`", said)
        later = held("This changes `tools/verify.py`.")["body"]
        code, said, _ = self.next_issue(engine(), ["harness"], taking=False, body=later)
        self.assertEqual(code, 1)
        self.assertIn("`tools/verify.py`", said)

    def test_a_landing_refuses_each_gate_file_the_names_do_not_give_whatever_the_label(self) -> None:
        change = [
            "Cargo.lock",
            "crates/editor/Cargo.toml",
            "crates/editor/src/lib.rs",
            "crates/editor/clippy.toml",
            "crates/editor/AGENTS.md",
            "crates/editor/.cargo/config.toml",
            "docs/design/harness.md",
        ]
        gates = [path for path in change if path != "crates/editor/src/lib.rs" and not path.startswith("docs/")]
        self.assertEqual(idleq.ungiven(["crates/editor/src/lib.rs", "docs/design/harness.md"], []), [])
        self.assertEqual(idleq.ungiven(change, []), gates)
        self.assertEqual(
            idleq.ungiven(change, ["Cargo.lock", "crates/*/Cargo.toml"]),
            ["crates/editor/clippy.toml", "crates/editor/AGENTS.md", "crates/editor/.cargo/config.toml"],
        )
        # A folder, pattern or not, gives what is under it; a pattern's `*` never crosses a `/`.
        self.assertEqual(idleq.ungiven(change, ["Cargo.lock", "crates/*/"]), [])
        self.assertEqual(idleq.ungiven(change, ["Cargo.lock", "crates/"]), [])
        # A folder pattern gives no file beside the folders it matches.
        beside = ["crates/AGENTS.md", "crates/Cargo.toml", "tools/verify.py", "AGENTS.md"]
        self.assertEqual(idleq.ungiven(beside, ["crates/*/", "tools/*/"]), beside)
        self.assertEqual(idleq.ungiven(["AGENTS.md", "tools/verify.py"], ["*/"]), ["AGENTS.md"])
        self.assertTrue(idleq.covered("tools/", ["tools/"]))
        self.assertTrue(idleq.covered("tools", ["tools/"]))
        self.assertTrue(idleq.covered("crates/editor/", ["crates/*/"]))
        self.assertEqual(idleq.ungiven(["crates/a/b/Cargo.toml"], ["crates/*/Cargo.toml"]), ["crates/a/b/Cargo.toml"])
        self.assertEqual(idleq.ungiven(["Cargo.toml"], ["crates/*/Cargo.toml"]), ["Cargo.toml"])
        self.assertTrue(idleq.covered("tools/idleq.py", ["tools/"]))
        self.assertFalse(idleq.covered("tools/idleq.py", ["tools"]))


if __name__ == "__main__":
    unittest.main()
