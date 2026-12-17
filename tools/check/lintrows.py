"""Check that every crate takes the workspace's lint rows, and that a crate allowed to restate them restates them all.

The lint rows of the root Cargo.toml are where the toolchain holds most of the engine's rules, and a crate escapes
them all by leaving out `[lints] workspace = true`. cargo takes no table of a crate's own beside that line, so a
crate that needs one row changed, as the editor needs `unsafe_code`, restates every row, and a restated row can
drift from the workspace's unseen. So a crate in a workspace that has `[workspace.lints]` takes them with
`[lints] workspace = true`, unless this check's own list, OVERRIDES, names its manifest; and a listed crate's
`[lints.*]` tables equal the workspace's row for row, except the `unsafe_code` row, which it may set as it needs.

The check reads every Cargo.toml and changes none.
"""

from __future__ import annotations

import tomllib
from collections.abc import Iterable, Iterator
from pathlib import Path

from core import Hit, check, files, read
from cratelist import workspace_of

RULE = "lint-rows"
# The manifests that may restate the workspace's lint rows, each with its reason. A row is added on Tyler's word.
OVERRIDES = {
    "crates/editor/Cargo.toml": "talks to Vulkan and Win32: unsafe_code is deny, lifted by two modules (#170)",
}
# The one row an overriding crate may set apart from the workspace's.
FREE = ("rust", "unsafe_code")


def differences(own: dict, workspace: dict) -> Iterator[str]:
    """Each way the `[lints]` tables `own` differ from `workspace`'s, the FREE row aside, as a sentence."""
    for tool in sorted(set(own) | set(workspace)):
        mine, theirs = own.get(tool, {}), workspace.get(tool, {})
        if not isinstance(mine, dict) or not isinstance(theirs, dict):
            if mine != theirs:
                yield f"[lints.{tool}] is not a table of rows as the workspace's is"
            continue
        for row in sorted(set(mine) | set(theirs)):
            if (tool, row) == FREE:
                continue
            if row not in mine:
                yield f"[lints.{tool}] leaves out `{row}`, which the workspace sets to {theirs[row]!r}"
            elif row not in theirs:
                yield f"[lints.{tool}] adds `{row}`, which the workspace does not set"
            elif mine[row] != theirs[row]:
                yield f"[lints.{tool}] sets `{row}` to {mine[row]!r}, where the workspace sets {theirs[row]!r}"


def held(manifests: dict[str, str], overrides: dict[str, str]) -> Iterator[Hit]:
    """The hits for the manifests, each a repo path and its text, with `overrides` as the list."""
    parsed: dict[str, dict] = {}
    for path, text in sorted(manifests.items()):
        try:
            parsed[path] = tomllib.loads(text)
        except tomllib.TOMLDecodeError as error:
            yield Hit(RULE, path, 0, f"does not parse, so its lint rows cannot be read: {error}")
    for path in sorted(overrides):
        if path not in manifests:
            yield Hit(RULE, path, 0, "is on the list in tools/check/lintrows.py, but no such Cargo.toml exists")
    for path, manifest in parsed.items():
        if not isinstance(manifest.get("package"), dict):
            continue
        workspace = workspace_of(path, parsed)
        rows = parsed[workspace]["workspace"].get("lints") if workspace else None
        if not isinstance(rows, dict):
            continue
        lints = manifest.get("lints")
        inherits = isinstance(lints, dict) and lints.get("workspace") is True
        if path not in overrides:
            if not inherits:
                yield Hit(
                    RULE,
                    path,
                    0,
                    f"does not take the lint rows of {workspace} with `[lints] workspace = true`, and is not on "
                    "the list of crates that may restate them",
                )
            continue
        if inherits:
            yield Hit(RULE, path, 0, "takes the workspace's lint rows, so it needs no place on the list: take it off")
            continue
        for difference in differences(lints if isinstance(lints, dict) else {}, rows):
            yield Hit(RULE, path, 0, difference)


@check(
    RULE,
    rule=(
        "A crate takes the workspace's lint rows with `[lints] workspace = true`, unless tools/check/lintrows.py "
        "lists it, on Tyler's word; a listed crate restates every [workspace.lints] row as the workspace sets it, "
        "and only its `unsafe_code` row may differ."
    ),
)
def rows() -> Iterable[Hit]:
    manifests = {path: read(path) for path in files() if Path(path).name == "Cargo.toml"}
    return held(manifests, OVERRIDES)
