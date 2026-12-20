"""The tests of tools/check/cratedeps.py: a workspace crate depends on another only along the list, only the crates
the list names declare a low-level crate such as ash, and only the crates the list names reach Tauri and tauri-build,
by any kind, feature or target.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests

Each test of a graph writes a stand-in workspace in a temporary folder: two members named as ours are, and beside
the workspace the stand-in crates `tauri`, `tauri-build` and the others a test takes, each by its path, so cargo
needs no registry and no network. The tree's rust-toolchain.toml is copied in, so cargo is the pinned one;
`cargo generate-lockfile --offline` writes the lock, and the check's own `cargo metadata --locked --offline` reads it.
The list is a stand-in, except in the test that reads the real one. Nothing in the tree is written.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import cratedeps  # noqa: E402
import launch  # noqa: E402

LISTED = {
    "workspace": {
        "o2-engine": {"may": [], "why": "the bottom crate"},
        "o2-editor": {"may": ["o2-engine"], "why": "shows the engine's state"},
    },
    "direct": {"ash": {"only": ["o2-editor"], "why": "the editor's Vulkan calls"}},
    "reach": {
        "tauri": {"only": ["o2-editor"], "why": "the editor's shell"},
        "tauri-build": {"only": ["o2-editor"], "why": "the editor's build script"},
    },
}
# Each stand-in crate beside the workspace, and the [dependencies] it takes, each by its path beside it.
OUTSIDE = {
    "tauri": "",
    "tauri-build": "",
    "shared": "",
    "shader-helper": "",
    "helper": 'tauri-build = { path = "../tauri-build" }\n',
    "testkit": "",
    "scripted": '\n[build-dependencies]\ntauri-build = { path = "../tauri-build" }\n',
    "ash": "",
    "wrapper": 'ash = { path = "../ash" }\n',
}
ASH = 'path = "../../../outside/ash"'
TAURI = 'path = "../../../outside/tauri"'
# The editor as ours is: it takes the engine and tauri, and has a build script on tauri-build.
EDITOR = (
    f'[dependencies]\no2-engine = {{ path = "../engine" }}\ntauri = {{ {TAURI} }}\n'
    '[build-dependencies]\ntauri-build = { path = "../../../outside/tauri-build" }\n'
)
# The editor without the engine, for a test whose engine takes the editor: cargo refuses a cycle of normal edges.
ALONE = EDITOR.replace('o2-engine = { path = "../engine" }\n', "")
ENGINE = "crates/engine/Cargo.toml"
LIST_PATH = cratedeps.LIST_PATH


def package(name: str) -> str:
    return f'[package]\nname = "{name}"\nversion = "0.0.0"\nedition = "2024"\n'


class Workspace:
    """A stand-in workspace in `folder`: `ws/crates/engine` and `ws/crates/editor`, beside `outside/`.

    Each member's manifest is its [package] and then the text given; the editor has a library, unless `binary`,
    when it has only a `main.rs`, as ours does.
    """

    def __init__(self, folder: Path, engine: str, editor: str = EDITOR, *, binary: bool = False) -> None:
        self.root = folder / "ws"
        shutil.copy(TOOLS.parent / "rust-toolchain.toml", folder / "rust-toolchain.toml")
        self.write("Cargo.toml", '[workspace]\nresolver = "3"\nmembers = ["crates/*"]\n')
        self.write("crates/engine/Cargo.toml", package("o2-engine") + engine)
        self.write("crates/engine/src/lib.rs", "")
        self.write("crates/editor/Cargo.toml", package("o2-editor") + editor)
        self.write("crates/editor/src/main.rs" if binary else "crates/editor/src/lib.rs", "fn main() {}\n")
        for name, dependencies in OUTSIDE.items():
            self.write(f"../outside/{name}/Cargo.toml", package(name) + "[dependencies]\n" + dependencies)
            self.write(f"../outside/{name}/src/lib.rs", "")

    def write(self, path: str, text: str) -> None:
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text, encoding="utf-8")

    def lock(self) -> None:
        done = launch.run(
            ["cargo", "generate-lockfile", "--offline"], cwd=self.root, capture_output=True, text=True, encoding="utf-8"
        )
        if done.returncode != 0:
            raise AssertionError(f"cargo generate-lockfile failed: {done.stderr}")


def messages(
    engine: str,
    editor: str = EDITOR,
    *,
    listed: dict | None = None,
    binary: bool = False,
    files: dict[str, str] | None = None,
) -> list[str]:
    """Each hit as `path  message`, for a locked stand-in workspace whose members' manifests end in the text given.

    `files` are written over the stand-in, each by its path from the workspace root, before the lock.
    """
    with tempfile.TemporaryDirectory() as folder:
        workspace = Workspace(Path(folder), engine, editor, binary=binary)
        for path, text in (files or {}).items():
            workspace.write(path, text)
        workspace.lock()
        metadata, failure = cratedeps.graph(workspace.root)
        if metadata is None:
            raise AssertionError(failure)
        hits = cratedeps.held(metadata, LISTED if listed is None else listed, workspace.root)
        return [f"{hit.path}  {hit.message}" for hit in hits]


def reaches(name: str, path: str, only: str = "`o2-editor`") -> str:
    """The message of a reach hit on the engine: its path, from the engine on, and the crate it reaches."""
    alone = f"{only} alone" if only.startswith("`") else only
    return f"{ENGINE}  `o2-engine`{path}: `{name}` may be reached from {alone} ({LIST_PATH})"


class Passes(unittest.TestCase):
    def test_the_editor_on_the_engine_tauri_and_tauri_build_passes(self) -> None:
        self.assertEqual(messages(""), [])

    def test_a_shared_crate_and_a_tauri_free_build_helper_pass(self) -> None:
        engine = (
            '[dependencies]\nshared = { path = "../../../outside/shared" }\n'
            '[build-dependencies]\nshader-helper = { path = "../../../outside/shader-helper" }\n'
        )
        editor = EDITOR + '[dev-dependencies]\nshared = { path = "../../../outside/shared" }\n'
        self.assertEqual(messages(engine, editor), [])

    def test_the_real_workspace_and_list_pass(self) -> None:
        # The tree's own graph, every feature on, the editor's custom-protocol among them, held to the real list.
        self.assertEqual(list(cratedeps.edges()), [])


class Directions(unittest.TestCase):
    def test_the_engine_on_the_editor_is_a_hit_and_reaches_tauri_through_it(self) -> None:
        found = messages('[dependencies]\no2-editor = { path = "../editor" }\n', ALONE)
        self.assertEqual(
            found,
            [
                f"{ENGINE}  `o2-engine` -(normal)-> `o2-editor`: a direction the [workspace] row for `o2-engine` in "
                f"{LIST_PATH} does not name in `may`",
                reaches("tauri", " -(normal)-> `o2-editor` -(normal)-> `tauri`"),
                reaches("tauri-build", " -(normal)-> `o2-editor` -(build)-> `tauri-build`"),
            ],
        )

    def test_an_engine_test_on_the_binary_editor_is_a_hit(self) -> None:
        # The editor as ours is, with no library: cargo leaves the edge out of the graph it resolves, so nothing is
        # reached through it, but the engine's manifest still declares it.
        found = messages('[dev-dependencies]\no2-editor = { path = "../editor" }\n', binary=True)
        self.assertEqual(len(found), 1, found)
        self.assertIn(f"{ENGINE}  `o2-engine` -(dev)-> `o2-editor`: a direction", found[0])

    def test_an_engine_test_on_an_editor_with_a_library_reaches_tauri_too(self) -> None:
        found = messages('[dev-dependencies]\no2-editor = { path = "../editor" }\n')
        self.assertEqual(len(found), 3, found)
        self.assertIn("`o2-engine` -(dev)-> `o2-editor`: a direction", found[0])
        self.assertEqual(found[1], reaches("tauri", " -(dev)-> `o2-editor` -(normal)-> `tauri`"))

    def test_a_renamed_optional_target_dependency_on_the_editor_is_a_hit_with_each_kind(self) -> None:
        engine = (
            '[features]\ntools = ["dep:ui"]\n'
            "[target.'cfg(windows)'.dependencies]\n"
            'ui = { package = "o2-editor", path = "../editor", optional = true }\n'
            '[build-dependencies]\no2-editor = { path = "../editor" }\n'
        )
        found = messages(engine, ALONE, binary=True)
        self.assertEqual(len(found), 1, found)
        self.assertIn("`o2-engine` -(build, normal on cfg(windows))-> `o2-editor` as `ui`: a direction", found[0])

    def test_an_engine_test_on_the_editor_by_version_and_a_patch_is_a_hit(self) -> None:
        # No path in the engine's manifest names the editor: the workspace's [patch] makes the version it writes the
        # editor, and cargo's resolved graph says so.
        root = '[workspace]\nresolver = "3"\nmembers = ["crates/*"]\n'
        root += '[patch.crates-io]\no2-editor = { path = "crates/editor" }\n'
        found = messages(
            '[dev-dependencies]\nui = { package = "o2-editor", version = "0.0.0" }\n', files={"Cargo.toml": root}
        )
        self.assertEqual(len(found), 3, found)
        self.assertIn(f"{ENGINE}  `o2-engine` -(dev)-> `o2-editor` as `ui`: a direction", found[0])
        # The editor as ours is, with no library: cargo resolves no edge to it, and the declaration is still a hit.
        found = messages(
            '[dev-dependencies]\nui = { package = "o2-editor", version = "0.0.0" }\n',
            files={"Cargo.toml": root},
            binary=True,
        )
        self.assertEqual(len(found), 1, found)
        self.assertIn(f"{ENGINE}  `o2-engine` -(dev)-> `o2-editor` as `ui`: a direction", found[0])

    def test_a_crate_from_outside_of_a_members_name_is_no_direction(self) -> None:
        # The engine takes the editor in its tests, and a crate from outside also named o2-editor in its build script:
        # the hit is the editor's edge alone, with its kind and its rename.
        engine = (
            '[dev-dependencies]\nui = { package = "o2-editor", path = "../editor" }\n'
            '[build-dependencies]\nlegacy = { package = "o2-editor", path = "../../../outside/old-editor" }\n'
        )
        files = {
            "../outside/old-editor/Cargo.toml": package("o2-editor").replace("0.0.0", "0.1.0"),
            "../outside/old-editor/src/lib.rs": "",
        }
        found = messages(engine, files=files, binary=True)
        self.assertEqual(len(found), 1, found)
        self.assertIn(f"{ENGINE}  `o2-engine` -(dev)-> `o2-editor` as `ui`: a direction", found[0])

    def test_a_member_with_no_row_is_a_hit_and_its_edges_are_not(self) -> None:
        listed = {**LISTED, "workspace": {"o2-editor": LISTED["workspace"]["o2-editor"]}}
        self.assertEqual(
            messages('[dependencies]\no2-editor = { path = "../editor" }\n', ALONE, listed=listed, binary=True),
            [f"{ENGINE}  `o2-engine` is a workspace member with no [workspace] row in {LIST_PATH}"],
        )

    def test_the_editor_dropped_from_the_engines_row_is_a_hit_on_the_editor(self) -> None:
        listed = {**LISTED, "workspace": {**LISTED["workspace"], "o2-editor": {"may": [], "why": "none"}}}
        found = messages("", listed=listed)
        self.assertEqual(len(found), 1, found)
        self.assertIn("crates/editor/Cargo.toml  `o2-editor` -(normal)-> `o2-engine`: a direction", found[0])


class Reach(unittest.TestCase):
    def test_a_renamed_tauri_is_still_tauri(self) -> None:
        found = messages(f'[dependencies]\nshell = {{ package = "tauri", {TAURI} }}\n')
        self.assertEqual(found, [reaches("tauri", " -(normal)-> `tauri` as `shell`")])

    def test_of_two_versions_of_a_crate_under_two_names_the_path_shows_the_one_it_takes(self) -> None:
        # helper 0.0.0 takes tauri-build, and helper 0.1.0 does not: the step is the one renamed `bad` alone.
        engine = (
            '[dependencies]\nbad = { package = "helper", path = "../../../outside/helper" }\n'
            'safe = { package = "helper", path = "../../../outside/helper-safe" }\n'
        )
        files = {
            "../outside/helper-safe/Cargo.toml": package("helper").replace("0.0.0", "0.1.0"),
            "../outside/helper-safe/src/lib.rs": "",
        }
        found = messages(engine, files=files)
        self.assertEqual(found, [reaches("tauri-build", " -(normal)-> `helper` as `bad` -(normal)-> `tauri-build`")])

    def test_two_renames_that_differ_by_a_dash_are_told_apart_by_their_targets(self) -> None:
        # Both are called my_helper in code, one for each system: the step is the one for Windows alone.
        engine = (
            "[target.'cfg(windows)'.dependencies]\n"
            'my-helper = { package = "helper", path = "../../../outside/helper" }\n'
            "[target.'cfg(unix)'.dependencies]\n"
            'my_helper = { package = "helper", path = "../../../outside/helper-safe" }\n'
        )
        files = {
            "../outside/helper-safe/Cargo.toml": package("helper").replace("0.0.0", "0.1.0"),
            "../outside/helper-safe/src/lib.rs": "",
        }
        found = messages(engine, files=files)
        path = " -(normal on cfg(windows))-> `helper` as `my-helper` -(normal)-> `tauri-build`"
        self.assertEqual(found, [reaches("tauri-build", path)])

    def test_a_build_dependency_that_takes_tauri_build_is_a_hit_with_its_path(self) -> None:
        found = messages('[build-dependencies]\nhelper = { path = "../../../outside/helper" }\n')
        self.assertEqual(found, [reaches("tauri-build", " -(build)-> `helper` -(normal)-> `tauri-build`")])

    def test_a_dependency_whose_build_script_takes_tauri_build_is_a_hit_with_its_path(self) -> None:
        found = messages('[dependencies]\nscripted = { path = "../../../outside/scripted" }\n')
        self.assertEqual(found, [reaches("tauri-build", " -(normal)-> `scripted` -(build)-> `tauri-build`")])

    def test_an_optional_tauri_behind_a_feature_is_a_hit(self) -> None:
        found = messages(f'[features]\nui = ["dep:tauri"]\n[dependencies]\ntauri = {{ {TAURI}, optional = true }}\n')
        self.assertEqual(found, [reaches("tauri", " -(normal)-> `tauri`")])

    def test_a_tauri_for_one_target_is_a_hit_on_every_system(self) -> None:
        for target in ("cfg(windows)", 'cfg(target_os = "linux")', 'cfg(target_os = "macos")'):
            with self.subTest(target=target):
                found = messages(f"[target.'{target}'.dev-dependencies]\ntauri = {{ {TAURI} }}\n")
                self.assertEqual(found, [reaches("tauri", f" -(dev on {target})-> `tauri`")])

    def test_a_dev_dependency_of_a_dependency_is_not_followed(self) -> None:
        # cargo builds no dev-dependency of a dependency. The editor here takes tauri through its tests alone, by
        # testkit: the editor reaches it, and the engine, which takes the editor, does not. The engine's one hit
        # is its direction.
        OUTSIDE["testkit"] = 'tauri = { path = "../tauri" }\n'
        self.addCleanup(OUTSIDE.__setitem__, "testkit", "")
        editor = '[dev-dependencies]\ntestkit = { path = "../../../outside/testkit" }\n'
        found = messages('[dependencies]\no2-editor = { path = "../editor" }\n', editor)
        self.assertEqual(len(found), 1, found)
        self.assertIn("`o2-engine` -(normal)-> `o2-editor`: a direction", found[0])

    def test_a_reach_row_with_no_member_named_holds_every_member(self) -> None:
        listed = {**LISTED, "reach": {**LISTED["reach"], "shared": {"only": [], "why": "none may"}}}
        found = messages('[dependencies]\nshared = { path = "../../../outside/shared" }\n', listed=listed)
        # The editor reaches it through the engine, and the engine directly: a hit on each member's manifest.
        self.assertEqual(
            found,
            [
                "crates/editor/Cargo.toml  `o2-editor` -(normal)-> `o2-engine` -(normal)-> `shared`: `shared` may be "
                f"reached from no workspace crate ({LIST_PATH})",
                reaches("shared", " -(normal)-> `shared`", only="no workspace crate"),
            ],
        )


def declares(kinds: str, crate: str = "ash", only: str = "`o2-editor` alone", member: str = "o2-engine") -> str:
    """The message of a direct hit on a member's manifest: the kinds it declares `crate` by, and who may."""
    return (
        f"crates/{member.removeprefix('o2-')}/Cargo.toml  `{member}` -({kinds})-> `{crate}`: `{crate}` may be "
        f"declared by {only} ([direct] in {LIST_PATH})"
    )


class Direct(unittest.TestCase):
    def test_a_member_not_named_that_declares_ash_is_a_hit(self) -> None:
        self.assertEqual(messages(f"[dependencies]\nash = {{ {ASH} }}\n"), [declares("normal")])

    def test_ash_declared_by_every_kind_renamed_and_for_one_target_is_one_hit_with_each(self) -> None:
        # cargo takes one crate by one name in a member, so the rename is the same in each table.
        engine = (
            f'[dev-dependencies]\nvk = {{ package = "ash", {ASH} }}\n'
            f'[build-dependencies]\nvk = {{ package = "ash", {ASH} }}\n'
            f"[target.'cfg(windows)'.dependencies]\nvk = {{ package = \"ash\", {ASH}, optional = true }}\n"
        )
        found = messages(engine)
        self.assertEqual(len(found), 1, found)
        self.assertEqual(
            found[0], declares("build, dev, normal on cfg(windows)").replace("-> `ash`:", "-> `ash` as `vk`:")
        )

    def test_the_member_named_declares_ash_and_another_reaches_it_through_a_crate_both_pass(self) -> None:
        editor = EDITOR + f"[dev-dependencies]\nash = {{ {ASH} }}\n"
        engine = '[dependencies]\nwrapper = { path = "../../../outside/wrapper" }\n'
        self.assertEqual(messages(engine, editor), [])

    def test_a_direct_row_with_no_member_named_holds_every_member(self) -> None:
        listed = {**LISTED, "direct": {"ash": {"only": [], "why": "none may"}}}
        editor = EDITOR + f"[dev-dependencies]\nash = {{ {ASH} }}\n"
        found = messages(f"[dependencies]\nash = {{ {ASH} }}\n", editor, listed=listed)
        self.assertEqual(
            found,
            [
                declares("dev", only="no workspace crate", member="o2-editor"),
                declares("normal", only="no workspace crate"),
            ],
        )


class TheList(unittest.TestCase):
    def test_the_real_list_has_a_row_for_each_member_and_tauri_kept_to_the_editor(self) -> None:
        listed = tomllib.loads(cratedeps.LIST.read_text(encoding="utf-8"))
        found, wrong = cratedeps.rows(listed)
        self.assertEqual(wrong, [])
        editor = ["o2-engine", "o2-build-info", "o2-gpu", "o2-platform", "o2-renderer"]
        self.assertEqual(found["workspace"]["o2-editor"], editor)
        for crate in ("o2-gpu", "o2-platform", "o2-renderer"):
            self.assertNotIn("o2-editor", found["workspace"][crate])
        owners = {"ash": ["o2-gpu"], "gpu-allocator": ["o2-gpu"], "windows-sys": ["o2-platform"]}
        self.assertEqual(found["direct"], owners)
        self.assertEqual(found["reach"]["tauri"], ["o2-editor"])
        self.assertEqual(found["reach"]["tauri-build"], ["o2-editor"])
        self.assertEqual(found["reach"]["winit"], ["o2-editor", "o2-platform"])

    def test_each_wrong_row_is_a_hit(self) -> None:
        listed = {
            "workspace": {
                "o2-engine": {"may": [], "why": " "},
                "o2-editor": {"may": "o2-engine", "why": "a string, not a list"},
                "o2-gone": {"may": [], "why": "no such member"},
            },
            "reach": {"tauri": {"only": ["o2-editr"], "why": "a misspelt member"}, "wry": ["o2-editor"]},
            "direct": {"ash": {"only": ["o2-gpu"], "why": "no such member"}},
            "bogus": {},
        }
        metadata = {
            "packages": [
                {"id": "e", "name": "o2-engine", "manifest_path": "/w/crates/engine/Cargo.toml", "dependencies": []},
                {"id": "d", "name": "o2-editor", "manifest_path": "/w/crates/editor/Cargo.toml", "dependencies": []},
            ],
            "workspace_members": ["e", "d"],
            "resolve": {"nodes": [{"id": "e", "deps": []}, {"id": "d", "deps": []}]},
        }
        found = [hit.message for hit in cratedeps.held(metadata, listed, Path("/w"))]
        self.assertEqual(
            found,
            [
                "[bogus] is no table this check reads: it reads [workspace], [direct] and [reach]",
                "the [workspace] row for `o2-engine` gives no reason in its `why`",
                'the [workspace] row for `o2-editor` is not { may = ["crate", ...], why = "the reason" }',
                'the [reach] row for `wry` is not { only = ["crate", ...], why = "the reason" }',
                "the [workspace] row for `o2-gone` names no workspace member",
                "the [direct] row for `ash` names `o2-gpu` in `only`, which is no workspace member",
                "the [reach] row for `tauri` names `o2-editr` in `only`, which is no workspace member",
                f"`o2-editor` is a workspace member with no [workspace] row in {LIST_PATH}",
            ],
        )

    def test_a_list_that_does_not_parse_is_one_hit_and_not_a_crash(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "edges.toml"
            broken.write_text("[workspace]\no2-engine = { may = [] \n", encoding="utf-8")
            with mock.patch.object(cratedeps, "LIST", broken):
                found = list(cratedeps.edges())
        self.assertEqual(len(found), 1)
        self.assertIn("cannot be read, so no direction can be held to it", found[0].message)


class TheGraph(unittest.TestCase):
    def test_a_workspace_with_no_lock_is_one_hit_with_what_cargo_said(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            workspace = Workspace(Path(folder), "")
            with mock.patch.object(cratedeps, "ROOT", workspace.root):
                found = list(cratedeps.edges())
        self.assertEqual(len(found), 1, found)
        self.assertEqual(found[0].path, "Cargo.toml")
        self.assertIn("exited 101, so the dependency graph cannot be read", found[0].message)
        self.assertIn("--locked", found[0].message)

    def test_a_package_never_fetched_is_one_hit_that_says_how_to_fetch_it(self) -> None:
        # A lock that names a registry crate no cache holds: offline, cargo cannot read its manifest.
        with tempfile.TemporaryDirectory() as folder:
            workspace = Workspace(Path(folder), "")
            workspace.lock()
            workspace.write(
                "crates/engine/Cargo.toml", package("o2-engine") + '[dependencies]\nno-such-crate-o2 = "9.9.9"\n'
            )
            lock = (workspace.root / "Cargo.lock").read_text(encoding="utf-8")
            entry = (
                '\n[[package]]\nname = "no-such-crate-o2"\nversion = "9.9.9"\n'
                'source = "registry+https://github.com/rust-lang/crates.io-index"\n'
                'checksum = "0000000000000000000000000000000000000000000000000000000000000000"\n'
            )
            lock = lock.replace(
                'name = "o2-engine"\nversion = "0.0.0"\n',
                'name = "o2-engine"\nversion = "0.0.0"\ndependencies = [\n "no-such-crate-o2",\n]\n',
            )
            workspace.write("Cargo.lock", lock + entry)
            metadata, failure = cratedeps.graph(workspace.root)
        self.assertIsNone(metadata)
        self.assertIn("cannot be read. Fetch every platform's packages, online, with `cargo fetch --locked`.", failure)

    def test_cargo_not_found_is_one_hit_and_not_a_crash(self) -> None:
        with mock.patch.object(launch, "run", side_effect=FileNotFoundError("no cargo")):
            metadata, failure = cratedeps.graph(Path("."))
        self.assertIsNone(metadata)
        self.assertIn("could not be run, so the dependency graph cannot be read: no cargo", failure)

    def test_a_graph_with_no_node_for_a_member_is_one_hit(self) -> None:
        printed = '{"packages": [], "workspace_members": ["e", "d"], "resolve": {"nodes": [{"id": "e", "deps": []}]}}'
        done = subprocess.CompletedProcess([], 0, stdout=printed, stderr="")
        with mock.patch.object(launch, "run", return_value=done):
            metadata, failure = cratedeps.graph(Path("."))
        self.assertIsNone(metadata)
        self.assertIn("printed a graph with no node for the workspace member d", failure)

    def test_output_that_is_not_the_metadata_is_one_hit(self) -> None:
        for printed in ("not json", "[]", '{"packages": []}'):
            with self.subTest(printed=printed):
                done = subprocess.CompletedProcess([], 0, stdout=printed, stderr="")
                with mock.patch.object(launch, "run", return_value=done):
                    metadata, failure = cratedeps.graph(Path("."))
                self.assertIsNone(metadata)
                self.assertIn(
                    "the dependency graph cannot be read" if printed == "not json" else "no packages", failure
                )


if __name__ == "__main__":
    unittest.main()
