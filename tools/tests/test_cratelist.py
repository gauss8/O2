"""The tests of tools/check/cratelist.py: a dependency not on the approved list fails, of each kind and from each table.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test holds stand-in manifests, their text written here, to unlisted() with a stand-in list, except the first,
which reads the real list, and the one that hands a broken list, written in a temporary folder, to the check
itself. Nothing is read from the tree's own manifests, and nothing in the tree is written.
"""

from __future__ import annotations

import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import cratelist  # noqa: E402

LISTED = {"crates": {"ash": "Vulkan", "glam": "math", "tracy-client": "profiling"}}
MEMBER = "crates/engine/Cargo.toml"
PACKAGE = '[package]\nname = "o2-engine"\n'


def named(manifests: dict[str, str], approved: dict | None = None) -> list[str]:
    """The message of each hit for the manifests, held to `approved` or the stand-in list."""
    return [hit.message for hit in cratelist.unlisted(manifests, LISTED if approved is None else approved)]


class TheList(unittest.TestCase):
    def test_the_real_list_holds_the_five_crates_each_with_a_reason(self) -> None:
        rows = tomllib.loads(cratelist.LIST.read_text(encoding="utf-8"))["crates"]
        self.assertLessEqual({"ash", "gpu-allocator", "winit", "glam", "tracy-client"}, set(rows))
        self.assertEqual(list(cratelist.unlisted({}, {"crates": rows})), [])

    def test_a_row_with_no_reason_is_a_hit(self) -> None:
        self.assertEqual(len(named({}, {"crates": {"ash": "Vulkan", "glam": " "}})), 1)

    def test_a_list_with_no_crates_table_is_a_hit(self) -> None:
        self.assertEqual(len(named({}, {})), 1)

    def test_a_list_that_does_not_parse_is_a_hit_and_not_a_crash(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "crates.toml"
            broken.write_text('[crates]\nash = "Vulkan"\nash = "again"\n', encoding="utf-8")
            with mock.patch.object(cratelist, "LIST", broken):
                hits = list(cratelist.approved())
        self.assertEqual(len(hits), 1)
        self.assertIn("cannot be read", hits[0].message)

    def test_a_list_that_is_not_utf8_is_a_hit_and_not_a_crash(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "crates.toml"
            broken.write_bytes(b'[crates]\nash = "Vulkan \xff"\n')
            with mock.patch.object(cratelist, "LIST", broken):
                hits = list(cratelist.approved())
        self.assertEqual(len(hits), 1)
        self.assertIn("cannot be read", hits[0].message)


class EachKind(unittest.TestCase):
    def test_listed_crates_pass_however_they_are_written(self) -> None:
        member = (
            PACKAGE + '[dependencies]\nash = "0.38"\nglam = { version = "0.30" }\nvulkan = { package = "ash" }\n'
            'o2-core = { path = "../core" }\ntracy = { workspace = true }\n[dependencies.ash2]\npackage = "ash"\n'
        )
        workspace = (
            '[workspace]\nmembers = ["crates/*"]\n[workspace.dependencies]\nglam = "0.30"\n'
            'tracy = { package = "tracy-client", version = "0.18" }\n'
        )
        self.assertEqual(named({MEMBER: member, "Cargo.toml": workspace}), [])

    def test_an_inherited_dependency_the_workspace_does_not_declare_is_a_hit(self) -> None:
        workspace = '[workspace]\n[workspace.dependencies]\nglam = "0.30"\n'
        hits = named({MEMBER: PACKAGE + "[dependencies]\ntracy = { workspace = true }\n", "Cargo.toml": workspace})
        self.assertEqual(len(hits), 1)
        self.assertIn("inherits `tracy`", hits[0])

    def test_an_inherited_dependency_is_held_to_its_own_workspace_alone(self) -> None:
        other = '[workspace]\n[workspace.dependencies]\ntracy = { package = "tracy-client", version = "0.18" }\n'
        manifests = {
            MEMBER: PACKAGE + "[dependencies]\ntracy = { workspace = true }\n",
            "Cargo.toml": '[workspace]\n[workspace.dependencies]\nglam = "0.30"\n',
            "fixtures/other/Cargo.toml": other,
        }
        hits = named(manifests)
        self.assertEqual(len(hits), 1)
        self.assertIn("inherits `tracy`", hits[0])

    def test_inheriting_inside_the_workspace_table_is_held_to_the_list(self) -> None:
        hits = named({"Cargo.toml": "[workspace]\n[workspace.dependencies]\ntypo = { workspace = true }\n"})
        self.assertEqual(len(hits), 1)
        self.assertIn("[workspace.dependencies] names `typo`", hits[0])

    def test_a_normal_dependency_not_on_the_list_is_a_hit(self) -> None:
        self.assertEqual(
            named({MEMBER: PACKAGE + '[dependencies]\nash = "0.38"\nashh = "0.38"\n'}),
            [f"[dependencies] names `ashh`, which is not on the list in {cratelist.LIST_PATH}"],
        )

    def test_a_dev_dependency_not_on_the_list_is_a_hit(self) -> None:
        hits = named({MEMBER: PACKAGE + '[dev-dependencies]\nproptestt = "1"\n'})
        self.assertEqual(len(hits), 1)
        self.assertIn("[dev-dependencies] names `proptestt`", hits[0])

    def test_a_build_dependency_not_on_the_list_is_a_hit(self) -> None:
        hits = named({MEMBER: PACKAGE + '[build-dependencies]\nslang-build = "1"\n'})
        self.assertEqual(len(hits), 1)
        self.assertIn("[build-dependencies] names `slang-build`", hits[0])

    def test_a_workspace_dependency_not_on_the_list_is_a_hit(self) -> None:
        hits = named({"Cargo.toml": '[workspace]\n[workspace.dependencies]\nglam = "0.30"\nwinit-utils = "1"\n'})
        self.assertEqual(len(hits), 1)
        self.assertIn("[workspace.dependencies] names `winit-utils`", hits[0])

    def test_a_target_dependency_not_on_the_list_is_a_hit(self) -> None:
        hits = named({MEMBER: PACKAGE + "[target.'cfg(windows)'.dependencies]\nwin-vk = \"1\"\n"})
        self.assertEqual(len(hits), 1)
        self.assertIn("names `win-vk`", hits[0])


class TheName(unittest.TestCase):
    def test_a_renamed_crate_is_held_by_its_package_not_its_key(self) -> None:
        hits = named({MEMBER: PACKAGE + '[dependencies]\nash = { package = "ash-sys", version = "1" }\n'})
        self.assertEqual(len(hits), 1)
        self.assertIn("names `ash-sys`", hits[0])

    def test_a_path_outside_the_repository_is_held_to_the_list(self) -> None:
        hits = named({MEMBER: PACKAGE + '[dependencies]\nnear = { path = "../../../near" }\n'})
        self.assertEqual(len(hits), 1)
        self.assertFalse(cratelist.inside(MEMBER, str(cratelist.ROOT.parent / "near")))
        self.assertTrue(cratelist.inside(MEMBER, str(cratelist.ROOT / "crates" / "core")))
        self.assertTrue(cratelist.inside(MEMBER, "../core"))

    def test_a_manifest_that_does_not_parse_is_a_hit(self) -> None:
        hits = named({MEMBER: PACKAGE + "[dependencies\n"})
        self.assertEqual(len(hits), 1)
        self.assertIn("does not parse", hits[0])


if __name__ == "__main__":
    unittest.main()
