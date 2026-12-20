"""The tests of tools/check/lintrows.py: a crate escapes the workspace's lint rows only from the list, and only whole,
with `unsafe_code` at "deny"; and `unsafe_code` is lifted only in a listed crate, never for a whole crate.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test holds stand-in manifests, their text written here, to held() with a stand-in list, except the first,
which reads the real list, and the stand-in `.rs` sources the lift tests give. Nothing is read from the tree's own
manifests or sources, and nothing in the tree is written.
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


# A module lift as rustfmt writes a long one, across lines, its reason naming the lint again.
MODULE_LIFT = (
    '//! Vulkan.\n#![expect(\n    unsafe_code,\n    reason = "ash; unsafe_code is lifted here alone"\n)]\nfn f() {}\n'
)


def lifts(sources: dict[str, str], listed: dict[str, str] | None = None) -> list[tuple[str, int, str]]:
    """Each hit on a source as (path, line, message), for the stand-in workspace's engine and editor and `sources`."""
    manifests = {"Cargo.toml": WORKSPACE, ENGINE: INHERITS, EDITOR: RESTATED}
    hits = lintrows.held(manifests, LISTED if listed is None else listed, sources)
    return [(hit.path, hit.line, hit.message) for hit in hits]


class TheList(unittest.TestCase):
    def test_the_real_list_names_the_gpu_and_platform_owners_alone_with_a_reason(self) -> None:
        self.assertEqual(sorted(lintrows.OVERRIDES), ["crates/gpu/Cargo.toml", "crates/platform/Cargo.toml"])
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

    def test_unsafe_code_left_out_is_a_hit_since_it_would_allow_unsafe_everywhere(self) -> None:
        hits = messages({EDITOR: RESTATED.replace('unsafe_code = "deny"\n', "")})
        self.assertEqual(hits, ["[lints.rust] leaves it out: a listed crate sets `unsafe_code` to 'deny'"])

    def test_unsafe_code_at_any_level_but_deny_is_a_hit(self) -> None:
        for level in ("allow", "warn", "forbid"):
            hits = messages({EDITOR: RESTATED.replace('unsafe_code = "deny"', f'unsafe_code = "{level}"')})
            self.assertEqual(hits, [f"[lints.rust] sets it to '{level}': a listed crate sets `unsafe_code` to 'deny'"])

    def test_unsafe_code_deny_as_a_table_passes(self) -> None:
        text = RESTATED.replace('unsafe_code = "deny"', 'unsafe_code = { level = "deny", priority = 0 }')
        self.assertEqual(messages({EDITOR: text}), [])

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


class ALift(unittest.TestCase):
    def test_a_module_lift_in_a_listed_crate_passes(self) -> None:
        self.assertEqual(lifts({"crates/editor/src/vk.rs": MODULE_LIFT}), [])

    def test_an_item_lift_at_a_listed_crate_root_passes(self) -> None:
        source = '#[expect(unsafe_code, reason = "one call")]\nfn f() {}\n'
        self.assertEqual(lifts({"crates/editor/src/lib.rs": source}), [])

    def test_a_lift_in_a_crate_not_listed_is_a_hit_at_its_line(self) -> None:
        found = lifts({"crates/engine/src/live.rs": "fn g() {}\n" + MODULE_LIFT})
        self.assertEqual(len(found), 1, found)
        self.assertEqual(found[0][:2], ("crates/engine/src/live.rs", 3))
        self.assertIn("in a crate tools/check/lintrows.py does not list", found[0][2])

    def test_an_item_lift_and_an_allow_in_a_crate_not_listed_are_each_a_hit(self) -> None:
        source = "#[allow(unsafe_code)]\nfn f() {}\n#[cfg_attr(test, expect(dead_code, unsafe_code))]\nfn g() {}\n"
        found = lifts({"crates/engine/src/live.rs": source})
        self.assertEqual([line for _, line, _ in found], [1, 3])

    def test_every_lift_is_a_hit_when_no_crate_is_listed(self) -> None:
        found = lifts({"crates/editor/src/vk.rs": MODULE_LIFT}, listed={})
        self.assertTrue(any("only no crate may lift it" in message for _, _, message in found), found)

    def test_an_inner_lift_at_each_crate_root_of_a_listed_crate_is_a_hit(self) -> None:
        roots = [
            "src/lib.rs",
            "src/main.rs",
            "build.rs",
            "src/bin/tool.rs",
            "src/bin/tool/main.rs",
            "tests/device.rs",
            "examples/demo.rs",
            "benches/frame.rs",
        ]
        for root in roots:
            found = lifts({f"crates/editor/{root}": MODULE_LIFT})
            self.assertEqual(len(found), 1, (root, found))
            self.assertEqual(found[0][1], 2)
            self.assertIn("for the whole crate", found[0][2])

    def test_an_inner_lift_at_a_one_folder_target_root_is_a_hit(self) -> None:
        for root in ("tests/device/main.rs", "examples/demo/main.rs", "benches/frame/main.rs"):
            found = lifts({f"crates/editor/{root}": MODULE_LIFT})
            self.assertEqual(len(found), 1, (root, found))

    def test_an_inner_lift_at_a_path_the_manifest_gives_a_target_is_a_hit(self) -> None:
        manifest = RESTATED + '[lib]\npath = "native/vk.rs"\n[[bin]]\nname = "probe"\npath = "./probe.rs"\n'
        for path in ("native/vk.rs", "probe.rs"):
            hits = lintrows.held(
                {"Cargo.toml": WORKSPACE, EDITOR: manifest}, LISTED, {f"crates/editor/{path}": MODULE_LIFT}
            )
            self.assertEqual([hit.line for hit in hits], [2], path)

    def test_a_target_path_with_dots_or_outside_the_folder_is_a_root(self) -> None:
        manifest = RESTATED + '[[bin]]\nname = "probe"\npath = "src/../native/probe.rs"\n'
        manifest += '[[example]]\nname = "shared"\npath = "../shared/probe.rs"\n'
        for path in ("crates/editor/native/probe.rs", "crates/shared/probe.rs"):
            hits = lintrows.held({"Cargo.toml": WORKSPACE, EDITOR: manifest}, LISTED, {path: MODULE_LIFT})
            self.assertEqual([(hit.path, hit.line) for hit in hits], [(path, 2)])

    def test_a_kind_of_target_cargo_is_told_not_to_find_is_no_root(self) -> None:
        manifest = RESTATED.replace('name = "o2-editor"\n', 'name = "o2-editor"\nautotests = false\n')
        sources = {"crates/editor/tests/device/main.rs": MODULE_LIFT, "crates/editor/src/lib.rs": MODULE_LIFT}
        hits = lintrows.held({"Cargo.toml": WORKSPACE, EDITOR: manifest}, LISTED, sources)
        self.assertEqual([hit.path for hit in hits], ["crates/editor/src/lib.rs"])

    def test_a_shebang_is_read_past(self) -> None:
        source = "#!/usr/bin/env rust-script # {\n#![expect(unsafe_code)]\n"
        self.assertEqual([line for _, line, _ in lifts({"crates/editor/src/main.rs": source})], [2])

    def test_an_inner_lift_with_space_after_the_hash_is_still_one(self) -> None:
        for spelling in ("# ![expect(unsafe_code)]\n", "# /* a note */ ![allow(unsafe_code)]\n"):
            found = lifts({"crates/editor/src/lib.rs": spelling})
            self.assertEqual([line for _, line, _ in found], [1], spelling)

    def test_an_inline_modules_inner_lift_in_a_root_is_a_module_lift(self) -> None:
        source = 'mod native {\n    #![expect(unsafe_code, reason = "Vulkan calls")]\n}\n'
        self.assertEqual(lifts({"crates/editor/src/lib.rs": source}), [])

    def test_unsafe_code_named_by_another_lint_attribute_is_no_lift(self) -> None:
        source = '#![cfg_attr(test, deny(unsafe_code), expect(dead_code, reason = "test helper"))]\n'
        self.assertEqual(lifts({"crates/editor/src/lib.rs": source}), [])
        self.assertEqual(lifts({"crates/engine/src/lib.rs": source}), [])

    def test_an_inner_lift_below_a_root_is_a_module_lift(self) -> None:
        for path in ("src/bin/tool/vk.rs", "tests/common/mod.rs", "tests/device/vk.rs", "src/vk/mod.rs"):
            self.assertEqual(lifts({f"crates/editor/{path}": MODULE_LIFT}), [], path)

    def test_the_lint_named_in_comments_strings_and_reasons_alone_is_no_lift(self) -> None:
        source = (
            "//! #![expect(unsafe_code)] in a doc comment\n/* #[allow(unsafe_code)] */\n"
            'const A: &str = "#[allow(unsafe_code)]";\nconst B: &str = r#"#[expect(unsafe_code)]"#;\n'
            "const C: char = '[';\n#[expect(dead_code, reason = \"not unsafe_code\")]\nfn f<'a>(_: &'a str) {}\n"
        )
        self.assertEqual(lifts({"crates/engine/src/live.rs": source}), [])

    def test_a_source_outside_every_crate_is_not_read(self) -> None:
        self.assertEqual(lifts({"tools/scratch/x.rs": MODULE_LIFT}), [])


if __name__ == "__main__":
    unittest.main()
