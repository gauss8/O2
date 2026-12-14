"""Check that every dependency a manifest names is a crate on the approved list, `crates.toml`.

A model invents a crate name as easily as a function's, and a name nobody has registered is one an attacker
can. It enters as a direct dependency: a name written in a Cargo.toml. So each name written there, normal, dev
or build, for any target, in a crate's own tables or in `[workspace.dependencies]`, is held to the list. A
dependency taken with `workspace = true` is held where its own workspace declares it, and so must be declared
there; one named by a `path`
inside this repository is a crate of ours, not a name fetched from a registry. The transitive crates are
cargo deny's, through deny.toml.

The check reads every Cargo.toml and the list, and changes neither.
"""

from __future__ import annotations

import posixpath
import tomllib
from collections.abc import Iterable, Iterator
from pathlib import Path, PureWindowsPath

from core import ROOT, Hit, check, files, read

LIST = Path(__file__).with_name("crates.toml")
LIST_PATH = LIST.relative_to(ROOT).as_posix()
RULE = "crate-approved"
# The dependency tables cargo reads, the last two in the spelling older editions still take.
KINDS = ("dependencies", "dev-dependencies", "build-dependencies", "dev_dependencies", "build_dependencies")


def tables(manifest: dict) -> Iterator[tuple[str, dict]]:
    """Each dependency table of a parsed manifest, with the header it is written under."""
    for kind in KINDS:
        if isinstance(manifest.get(kind), dict):
            yield f"[{kind}]", manifest[kind]
    targets = manifest.get("target")
    for target, body in targets.items() if isinstance(targets, dict) else ():
        for kind in KINDS:
            if isinstance(body, dict) and isinstance(body.get(kind), dict):
                yield f"[target.'{target}'.{kind}]", body[kind]
    workspace = manifest.get("workspace", {})
    if isinstance(workspace, dict) and isinstance(workspace.get("dependencies"), dict):
        yield "[workspace.dependencies]", workspace["dependencies"]


def inside(manifest: str, path: str, root: Path = ROOT) -> bool:
    """Whether a dependency's `path`, read from the folder of the manifest at `manifest`, ends in the repo.

    The path is resolved as the filesystem has it, so a link that leads out of the repository leads out here.
    A Windows path with a drive leads out on a system that would read the drive as a folder, and a path that
    cannot be resolved, as through a loop of links, is taken as leading out.
    """
    if PureWindowsPath(path).drive and not Path(path).is_absolute():
        return False
    try:
        return ((root / manifest).parent / path).resolve().is_relative_to(root.resolve())
    except (OSError, RuntimeError):
        return False


def workspace_of(path: str, parsed: dict[str, dict]) -> str | None:
    """The manifest whose [workspace] holds the manifest at `path`: the nearest, its own included, or None."""
    folder = posixpath.dirname(path)
    while True:
        candidate = posixpath.join(folder, "Cargo.toml")
        if isinstance(parsed.get(candidate, {}).get("workspace"), dict):
            return candidate
        if not folder:
            return None
        folder = posixpath.dirname(folder)


def unlisted(manifests: dict[str, str], approved: dict) -> Iterator[Hit]:
    """The hits for the manifests, each a repo path and its text, held to the parsed list `approved`."""
    rows = approved.get("crates")
    if not isinstance(rows, dict) or not rows:
        yield Hit(RULE, LIST_PATH, 0, "no [crates] table: the list is its rows")
        rows = {}
    for name, reason in rows.items():
        if not isinstance(reason, str) or not reason.strip():
            yield Hit(RULE, LIST_PATH, 0, f"the row for `{name}` gives no reason: its value is the reason")
    parsed: dict[str, dict] = {}
    for path, text in sorted(manifests.items()):
        try:
            parsed[path] = tomllib.loads(text)
        except tomllib.TOMLDecodeError as error:
            yield Hit(RULE, path, 0, f"does not parse, so its dependencies cannot be read: {error}")
    for path, manifest in parsed.items():
        workspace = workspace_of(path, parsed)
        declared = dict(tables(parsed[workspace])).get("[workspace.dependencies]", {}) if workspace else {}
        for header, table in tables(manifest):
            for key, entry in table.items():
                spec = entry if isinstance(entry, dict) else {}
                if spec.get("workspace") is True and header != "[workspace.dependencies]":
                    if key not in declared:
                        yield Hit(
                            RULE, path, 0, f"{header} inherits `{key}`, which no [workspace.dependencies] declares"
                        )
                    continue
                if isinstance(spec.get("path"), str) and inside(path, spec["path"]):
                    continue
                name = spec["package"] if isinstance(spec.get("package"), str) else key
                if name not in rows:
                    yield Hit(RULE, path, 0, f"{header} names `{name}`, which is not on the list in {LIST_PATH}")


@check(
    RULE,
    rule=(
        f"Every dependency a Cargo.toml names, normal, dev or build, in a crate or in [workspace.dependencies], "
        f"is a crate listed in {LIST_PATH}, whose rows are added on Tyler's word alone, each with its reason. "
        "A crate of this repository, named by its path, needs no row."
    ),
)
def approved() -> Iterable[Hit]:
    try:
        listed = tomllib.loads(LIST.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:  # ValueError: a TOML error, or bytes that are not UTF-8
        return [Hit(RULE, LIST_PATH, 0, f"cannot be read, so no dependency can be held to it: {error}")]
    manifests = {path: read(path) for path in files() if Path(path).name == "Cargo.toml"}
    return unlisted(manifests, listed)
