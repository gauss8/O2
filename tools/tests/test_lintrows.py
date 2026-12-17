"""The tests of tools/check/lintrows.py: a crate escapes the workspace's lint rows only from the list, and only whole.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test holds stand-in manifests, their text written here, to held() with a stand-in list, except the first,
which reads the real list. Nothing is read from the tree's own manifests, and nothing in the tree is written.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import lintrows  # noqa: E402

WORKSPACE = (
    '[workspace]\nmembers = ["crates/*"]\n'
    '[workspace.lints.rust]\nunsafe_code = "forbid"\nmissing_docs = "warn"\n'
    '[workspace.lints.clippy]\nunwrap_used = "warn"\npanic = { level = "warn", priority = 1 }\n'
)
EDITOR = "crates/editor/Cargo.toml"
ENGINE = "crates/engine/Cargo.toml"
LISTED = {EDITOR: "talks to Vulkan"}
INHERITS = '[package]\nname = "o2-engine"\n[lints]\nworkspace = true\n'
RESTATED = (
    '[package]\nname = "o2-editor"\n'
    '[lints.rust]\nunsafe_code = "deny"\nmissing_docs = "warn"\n'
    '[lints.clippy]\nunwrap_used = "warn"\npanic = { level = "warn", priority = 1 }\n'
)


def messages(members: dict[str, str], listed: dict[str, str] | None = None) -> list[str]:
    """The message of each hit for the stand-in workspace and `members`, held to `listed` or the stand-in list."""
    manifests = {"Cargo.toml": WORKSPACE, **members}
    return [hit.message for hit in lintrows.held(manifests, LISTED if listed is None else listed)]


class TheList(unittest.TestCase):
    def test_the_real_list_names_the_editor_with_a_reason(self) -> None:
        self.assertIn(EDITOR, lintrows.OVERRIDES)
        self.assertTrue(all(reason.strip() for reason in lintrows.OVERRIDES.values()))

    def test_a_listed_manifest_that_does_not_exist_is_a_hit(self) -> None:
        hits = messages({ENGINE: INHERITS})
        self.assertEqual(len(hits), 1)
        self.assertIn("no such Cargo.toml exists", hits[0])

    def test_a_listed_crate_that_takes_the_workspace_rows_is_a_hit(self) -> None:
        hits = messages({EDITOR: INHERITS})
        self.assertEqual(len(hits), 1)
        self.assertIn("take it off", hits[0])


class AnUnlistedCrate(unittest.TestCase):
    def test_taking_the_workspace_rows_passes(self) -> None:
        self.assertEqual(messages({ENGINE: INHERITS, EDITOR: RESTATED}), [])

    def test_restating_the_rows_is_a_hit_even_when_they_match(self) -> None:
        hits = messages({ENGINE: RESTATED.replace("o2-editor", "o2-engine")}, listed={})
        self.assertEqual(len(hits), 1)
        self.assertIn("is not on the list", hits[0])

    def test_no_lints_table_at_all_is_a_hit(self) -> None:
        hits = messages({ENGINE: '[package]\nname = "o2-engine"\n'}, listed={})
        self.assertEqual(len(hits), 1)
        self.assertIn("does not take the lint rows", hits[0])

    def test_a_workspace_with_no_lint_rows_holds_no_crate(self) -> None:
        manifests = {"Cargo.toml": '[workspace]\nmembers = ["crates/*"]\n', ENGINE: '[package]\nname = "e"\n'}
        self.assertEqual(list(lintrows.held(manifests, {})), [])

    def test_a_manifest_with_no_package_is_not_held(self) -> None:
        self.assertEqual(messages({"crates/Cargo.toml": "[patch.crates-io]\n"}, listed={}), [])

    def test_a_manifest_that_does_not_parse_is_a_hit(self) -> None:
        hits = messages({ENGINE: "[package\n"}, listed={})
        self.assertEqual(len(hits), 1)
        self.assertIn("does not parse", hits[0])


class AListedCrate(unittest.TestCase):
    def test_every_row_restated_passes_with_its_own_unsafe_code(self) -> None:
        self.assertEqual(messages({EDITOR: RESTATED}), [])

    def test_unsafe_code_is_free_to_be_left_out(self) -> None:
        self.assertEqual(messages({EDITOR: RESTATED.replace('unsafe_code = "deny"\n', "")}), [])

    def test_a_row_dropped_is_a_hit(self) -> None:
        hits = messages({EDITOR: RESTATED.replace('unwrap_used = "warn"\n', "")})
        self.assertEqual(hits, ["[lints.clippy] leaves out `unwrap_used`, which the workspace sets to 'warn'"])

    def test_a_row_at_another_level_is_a_hit(self) -> None:
        hits = messages({EDITOR: RESTATED.replace('missing_docs = "warn"', 'missing_docs = "allow"')})
        self.assertEqual(hits, ["[lints.rust] sets `missing_docs` to 'allow', where the workspace sets 'warn'"])

    def test_a_row_with_another_priority_is_a_hit(self) -> None:
        hits = messages({EDITOR: RESTATED.replace("priority = 1", "priority = 2")})
        self.assertEqual(len(hits), 1)
        self.assertIn("sets `panic`", hits[0])

    def test_a_row_the_workspace_does_not_set_is_a_hit(self) -> None:
        hits = messages({EDITOR: RESTATED + 'todo = "allow"\n'})
        self.assertEqual(hits, ["[lints.clippy] adds `todo`, which the workspace does not set"])

    def test_a_whole_table_dropped_is_a_hit_for_each_row(self) -> None:
        text = '[package]\nname = "o2-editor"\n[lints.rust]\nunsafe_code = "deny"\nmissing_docs = "warn"\n'
        hits = messages({EDITOR: text})
        self.assertEqual(len(hits), 2)
        self.assertTrue(all("[lints.clippy] leaves out" in hit for hit in hits))

    def test_a_table_the_workspace_does_not_have_is_a_hit(self) -> None:
        hits = messages({EDITOR: RESTATED + '[lints.rustdoc]\nbare_urls = "allow"\n'})
        self.assertEqual(hits, ["[lints.rustdoc] adds `bare_urls`, which the workspace does not set"])


if __name__ == "__main__":
    unittest.main()
