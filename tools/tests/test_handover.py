"""The tests of tools/check/handover.py: a lead's hand-over is refused when a slot of its template is missing, headed
twice or empty, and passes when each is filled, `none` included.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Most tests hold a hand-over written here to the real template, `.agents/skills/work-issue/handover.md`, so a slot
added to the template is held at once. The template checks hand stand-in templates to the check. The run of
`python tools/check --handover` is made in this process with the gate log's run stood in for, so the tests write no
record: none in the tally of real runs, and no spool of any worktree is moved.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import gatelog  # noqa: E402
import handover  # noqa: E402
import launch  # noqa: E402

TEMPLATE = (TOOLS.parent / handover.TEMPLATE).read_text(encoding="utf-8")


def filled(template: str = TEMPLATE) -> str:
    """The template with `none` written under each slot's heading, its comments kept."""
    return re.sub(r"(?m)^(## .+)$", r"\1\n\nnone", template)


def faults(text: str, template: str = TEMPLATE) -> list[str]:
    """The message of each fault of a hand-over's text."""
    return [message for _, message in handover.faults(text, template)]


def template_faults(template: str) -> list[str]:
    """The message of each fault of a template."""
    return [message for _, message in handover.template_faults(template)]


class TheTemplate(unittest.TestCase):
    def test_the_real_template_heads_slots_and_has_no_fault(self) -> None:
        self.assertEqual(list(handover.template_held()), [])
        names = [slot.name for slot in handover.slots(TEMPLATE)]
        self.assertIn("Assumed, not checked", names)
        self.assertIn("Names", names)
        self.assertIn("Docs", names)

    def test_a_template_with_no_slot_is_a_fault(self) -> None:
        self.assertEqual(len(template_faults("# Hand-over\n\nNo slots here.\n")), 1)

    def test_a_slot_headed_twice_or_saying_nothing_is_a_fault(self) -> None:
        found = template_faults("## Names\n\n<!-- each name -->\n\n## names:\n\n<!-- again -->\n\n## Docs\n\n")
        self.assertEqual(len(found), 2)
        self.assertIn("headed twice", found[0])
        self.assertIn("says nothing", found[1])

    def test_a_bare_heading_mark_is_a_fault_and_not_folded_into_the_slot_above(self) -> None:
        found = template_faults("## Names\n\n<!-- each name -->\n\n##\n\n<!-- the design -->\n")
        self.assertEqual(found, ["a `## ` heading with no name"])

    def test_a_heading_inside_a_comment_or_a_fence_of_the_template_heads_no_slot(self) -> None:
        template = "## Names\n\n<!-- each name, as in:\n## Example\n##\n-->\n\n## Docs\n\n~~~\n```\n##\n~~~\n"
        self.assertEqual(template_faults(template), [])
        self.assertEqual([slot.name for slot in handover.slots(template)], ["Names", "Docs"])

    def test_a_heading_with_only_spaces_after_its_marks_is_one_fault(self) -> None:
        self.assertEqual(template_faults("## Names\n\n<!-- each -->\n\n##  \n\n<!-- what -->\n"), [
            "a `## ` heading with no name"
        ])

    def test_guidance_of_fence_marks_alone_says_nothing(self) -> None:
        found = template_faults("## Names\n\n~~~\n~~~\n")
        self.assertEqual(len(found), 1)
        self.assertIn("says nothing", found[0])

    def test_guidance_of_empty_comment_marks_alone_says_nothing(self) -> None:
        found = template_faults("## Names\n\n<!-- -->\n")
        self.assertEqual(len(found), 1)
        self.assertIn("says nothing", found[0])


class AHandOver(unittest.TestCase):
    def test_every_slot_filled_with_none_passes(self) -> None:
        self.assertEqual(faults(filled()), [])

    def test_a_missing_slot_is_a_hit_naming_it(self) -> None:
        text = filled().replace("## Docs\n\nnone\n", "")
        self.assertEqual(faults(text), ['no slot "## Docs": write it, with `none` under it if nothing goes there'])

    def test_a_slot_that_keeps_only_its_comment_is_empty(self) -> None:
        text = filled().replace("## Names\n\nnone", "## Names")
        found = faults(text)
        self.assertEqual(len(found), 1)
        self.assertIn('"## Names" is empty', found[0])

    def test_a_slot_with_nothing_under_it_before_the_next_is_empty(self) -> None:
        text = filled().replace("## Faults\n\nnone", "## Faults\n\n   \n")
        self.assertIn('"## Faults" is empty', faults(text)[0])

    def test_a_slot_headed_twice_is_a_hit(self) -> None:
        found = faults(filled() + "\n## Questions and answers\n\nmore\n")
        self.assertEqual(len(found), 1)
        self.assertIn("heads 2 slots", found[0])

    def test_fenced_code_alone_fills_a_slot(self) -> None:
        text = filled().replace("## Faults\n\nnone", "## Faults\n\n```text\nrg: not found\n```")
        self.assertEqual(faults(text), [])

    def test_a_heading_inside_a_fence_heads_no_slot(self) -> None:
        text = filled().replace("## Docs\n\nnone\n", "").replace(
            "## Faults\n\nnone", "## Faults\n\n```text\n## Docs\n\nnone\n```"
        )
        self.assertEqual(len(faults(text)), 1)
        self.assertIn('no slot "## Docs"', faults(text)[0])

    def test_a_quoted_heading_that_heads_no_slot_is_text_of_the_slot_above(self) -> None:
        quoted = "## Questions and answers\n\n## Two questions for the dev\n\n1. Which? Answer: \"the first\".\n"
        text = filled().replace("## Questions and answers\n\nnone\n", quoted)
        self.assertEqual(faults(text), [])

    def test_a_slot_heading_matches_whatever_its_case_emphasis_or_colon(self) -> None:
        text = filled().replace("## Assumed, not checked", "## **assumed, NOT checked:** ##")
        self.assertEqual(faults(text), [])

    def test_a_hash_that_opens_the_name_is_part_of_it(self) -> None:
        text = filled().replace("## Docs\n", "## #Docs\n")
        self.assertEqual(len(faults(text)), 1)
        self.assertIn('no slot "## Docs"', faults(text)[0])

    def test_a_slot_heading_inside_a_comment_heads_nothing(self) -> None:
        text = filled().replace("## Docs\n\nnone\n", "").replace(
            "## Names\n\nnone", "## Names\n\nnone\n\n<!--\n## Docs\n\nnone\n-->"
        )
        found = list(handover.faults(text, TEMPLATE))
        self.assertEqual(len(found), 1)
        self.assertIn('no slot "## Docs"', found[0][1])

    def test_a_comment_keeps_the_line_numbers_below_it(self) -> None:
        text = filled().replace("## Faults\n\nnone", "## Faults\n")
        line = text.splitlines().index("## Faults") + 1
        self.assertEqual([number for number, _ in handover.faults(text, TEMPLATE)], [line])

    def test_a_comment_mark_inside_a_fence_opens_no_comment(self) -> None:
        text = filled().replace("## Names\n\nnone", "## Names\n\n```html\n<!-- a comment in an example\n```")
        self.assertEqual(faults(text), [])

    def test_a_comment_never_closed_hides_the_rest_of_the_file(self) -> None:
        text = filled().replace("## Docs\n\nnone\n", "") + "\n<!--\n## Docs\n\nnone\n"
        self.assertEqual(len(faults(text)), 1)
        self.assertIn('no slot "## Docs"', faults(text)[0])

    def test_a_slot_heading_inside_a_shorter_fence_within_a_longer_one_heads_nothing(self) -> None:
        nested = "## Questions and answers\n\n````markdown\n```\n## Docs\n\nnone\n```\n````\n"
        text = filled().replace("## Questions and answers\n\nnone\n", nested)
        self.assertEqual(faults(text), [])

    def test_text_beside_a_comment_on_one_line_fills_a_slot_and_the_comment_alone_does_not(self) -> None:
        self.assertEqual(faults(filled().replace("## Names\n\nnone", "## Names\n\n<!-- x --> gpt-6.2-astra")), [])
        multiline = filled().replace("## Names\n\nnone", "## Names\n\n<!--\nhint\n-->")
        self.assertIn('"## Names" is empty', faults(multiline)[0])

    def test_a_comment_mark_in_a_code_span_opens_no_comment(self) -> None:
        for built in ("Strips `<!--` outside fences.", "Reads ``a `<!--` b`` and ` `` ` <!-- x -->, then text."):
            text = filled().replace("## What is built\n\nnone", f"## What is built\n\n{built}")
            self.assertEqual(faults(text), [], built)

    def test_a_backtick_run_with_no_close_is_text_and_a_comment_after_it_opens(self) -> None:
        self.assertEqual(handover.uncommented("none ` <!-- x", False), ("none ` ", True))
        self.assertEqual(handover.uncommented("a ``<!--`` b <!-- c --> d", False), ("a ``<!--`` b  d", False))

    def test_an_empty_fence_fills_no_slot_and_one_with_a_line_does(self) -> None:
        for fence in ("~~~\n~~~", "~~~\n\n   \n~~~"):
            empty = filled().replace("## Questions and answers\n\nnone", f"## Questions and answers\n\n{fence}")
            self.assertIn('"## Questions and answers" is empty', faults(empty)[0])
        full = filled().replace("## Questions and answers\n\nnone", "## Questions and answers\n\n~~~\nnone\n~~~")
        self.assertEqual(faults(full), [])

    def test_a_heading_the_template_lacks_and_any_order_are_allowed(self) -> None:
        slots = re.split(r"(?m)^(?=## )", filled())
        text = "".join([slots[0], *reversed(slots[1:])]) + "\n## Extra notes\n\nmore\n"
        self.assertEqual(faults(text), [])


class TheFile(unittest.TestCase):
    def test_a_file_not_there_or_not_utf8_is_a_hit_not_a_crash(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            missing = str(Path(folder, "handover.md"))
            self.assertIn("cannot be read", handover.hits(missing)[0].message)
            Path(missing).write_bytes(b"## The issue\n\n\xff\xfe\n")
            self.assertIn("cannot be read", handover.hits(missing)[0].message)

    def test_a_file_with_a_byte_order_mark_and_crlf_passes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "handover.md")
            path.write_bytes(b"\xef\xbb\xbf" + filled().replace("\n", "\r\n").encode("utf-8"))
            self.assertEqual(handover.hits(str(path)), [])


class WhereItSits(unittest.TestCase):
    def test_a_hand_over_git_would_commit_is_a_hit_and_one_it_ignores_is_not(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            run = ["git", "-C", folder]
            launch.run([*run, "init", "-q"], capture_output=True, check=True)
            Path(folder, "local").mkdir()
            Path(folder, ".gitignore").write_text("/local/\n/target/\n", encoding="utf-8")
            Path(folder, "target").mkdir()
            for where in ("handover.md", "-handover.md", "target/handover.md", "local/handover.md"):
                Path(folder, where).write_text(filled(), encoding="utf-8")
            for where in ("handover.md", "-handover.md", "target/handover.md"):
                messages = [hit.message for hit in handover.hits(str(Path(folder, where)))]
                self.assertEqual(messages, [handover.NOT_PLACED], where)
            self.assertEqual(handover.hits(str(Path(folder, "local", "handover.md"))), [])

    def test_a_place_git_cannot_judge_is_a_hit(self) -> None:
        answers = [subprocess.CompletedProcess([], 0), subprocess.CompletedProcess([], 128)]
        with mock.patch.object(handover.subprocess, "run", side_effect=answers):
            self.assertIn("git could not say", handover.placed("local/handover.md") or "")

    def test_a_template_that_is_not_utf8_is_a_hit_and_not_a_crash(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, handover.TEMPLATE).parent.mkdir(parents=True)
            Path(folder, handover.TEMPLATE).write_bytes(b"## Names\n\n\xff\n")
            with mock.patch.object(handover, "ROOT", Path(folder)):
                found = list(handover.template_held())
                self.assertEqual(len(found), 1)
                self.assertIn("cannot be read", found[0].message)
                self.assertIn("cannot be read", handover.hits(str(Path(folder, "h.md")))[0].message)


class TheCommand(unittest.TestCase):
    def run_check(self, text: str) -> tuple[int, str]:
        """`python tools/check --handover FILE` on the text, in this process: its exit code and what it printed.

        The gate log's run is stood in for, so nothing is logged and no worktree's spool is moved.
        """
        spec = importlib.util.spec_from_file_location("check_main", TOOLS / "check" / "__main__.py")
        assert spec is not None and spec.loader is not None
        main = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(main)
        printed = io.StringIO()
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(gatelog, "Run") as run:
            path = Path(folder, "handover.md")
            path.write_text(text, encoding="utf-8")
            with contextlib.redirect_stdout(printed):
                code = main.main(["--handover", str(path)])
        run.assert_called_once()
        return code, printed.getvalue()

    def test_a_filled_hand_over_exits_0_and_a_faulty_one_exits_1_with_the_rule(self) -> None:
        code, printed = self.run_check(filled())
        self.assertEqual(code, 0, printed)
        code, printed = self.run_check(filled().replace("## Names\n\nnone\n", ""))
        self.assertEqual(code, 1, printed)
        self.assertIn("[handover-slots]", printed)
        self.assertIn('no slot "## Names"', printed)
        self.assertIn("rule: A lead's hand-over", printed)


if __name__ == "__main__":
    unittest.main()
