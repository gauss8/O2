"""Check which way the workspace's crates depend on each other, and which of them take or reach a crate kept to a few.

The engine is what a game links. A crate of ours it depends on, or a crate from outside that it reaches through any
chain, is built with it: at 6055a3a Tauri and tauri-build alone brought 202 of the 232 packages below the editor.
`crate-approved` (cratelist.py) holds the names a manifest writes and exempts our own crates; this check holds the
directions between our crates and the graph cargo resolves, against the one list, `edges.toml`.

Three rules, one id:
    directions  each dependency one workspace member declares on another, of any kind, for any target, optional
                or not, is named in the `may` of the first one's [workspace] row; and every member has a row
    direct      a crate with a [direct] row is declared, of any kind, for any target, optional or not, only by the
                members its `only` names: the low-level crates, Vulkan's and Win32's, each kept to its owner (#324).
                Reaching it through another crate is not held by this rule
    reach       a crate with a [reach] row is reached, directly or through any chain, only from the members its
                `only` names
No rule names a crate of its own: the list does.

Both read one run of `cargo metadata --format-version 1 --locked --offline --all-features` on the workspace: the
lock as it is, nothing fetched and nothing written. Its scope:
    features  every feature of every member, so an optional dependency counts whether or not a default feature
              turns it on, the editor's `custom-protocol` among them. Cargo unifies features across the workspace
              in this graph, so a shared crate's edges are those any member's features turn on.
    targets   every platform: no `--filter-platform`, so a `[target.'cfg(..)'.dependencies]` row counts on every
              system, the one the check runs on or not.
    kinds     a member's own edges of every kind, normal, dev and build; onward from there, normal and build
              alone, since cargo builds no dev-dependency of a dependency.
Directions and direct are read from each member's declared dependencies, as its manifest writes them, and matched to
a member by the folder their `path` names: cargo leaves a dependency on a crate with no library, as the editor is,
out of the graph it resolves, with a warning, though the manifest still declares it. Else a declaration is matched
to its edge in that resolved graph, by name, kind, target and the name its code calls it by, so a `[patch]` that
makes one written by version a member counts, and a crate from outside that shares a member's name does not; a
declaration cargo resolved no edge for is on the member of its name, if there is one. Reach is read from the
resolved graph, matched by package ID and named by each package's own name, so a dependency a manifest renames, as
`shell = { package = "tauri", .. }`, is still `tauri`. A graph with no node for a member is not read.

A hit is on the manifest of the member it starts from, and gives the path: each step with its kinds, the target
where one is written, and the name the manifest gives it where it renames it. When cargo cannot give the graph, as
when the lock is not in step with the manifests or a package's source for some platform has never been fetched, the
one hit names the command and what cargo said. Every platform's packages are fetched by `cargo fetch --locked`,
which needs the network, as verify's deps step, cargo deny, does already.
"""

from __future__ import annotations

import json
import subprocess
import tomllib
from collections import deque
from collections.abc import Iterable, Iterator
from pathlib import Path

import launch
from core import ROOT, Hit, check

LIST = Path(__file__).with_name("edges.toml")
LIST_PATH = LIST.relative_to(ROOT).as_posix()
RULE = "crate-edges"
COMMAND = ("cargo", "metadata", "--format-version", "1", "--locked", "--offline", "--all-features")
# Seconds cargo may take to give the graph: about one on the dev's PC, the cache warm (2026-12-19).
TIMEOUT = 300
# Each table of the list, and the field a row of it names members in, beside its `why`.
TABLES = {"workspace": "may", "direct": "only", "reach": "only"}
# The tables in words, as a hit names them.
READ = ", ".join(f"[{table}]" for table in list(TABLES)[:-1]) + f" and [{list(TABLES)[-1]}]"
# The kinds cargo builds of a package reached through another: normal and build, no dev-dependency of a dependency.
ONWARD = (None, "build")
# The kinds of target cargo builds a library of, which is what another package's code calls a dependency by.
LIBRARY = {"lib", "rlib", "dylib", "cdylib", "staticlib", "proc-macro"}
# A step of a path: the package it leaves, the package it reaches, each kind it is taken by on the path, and the
# edge as cargo's resolved graph gives it.
Step = tuple[str, str, list[dict], dict]


def graph(root: Path) -> tuple[dict | None, str]:
    """The metadata cargo gives for the workspace at `root`, or None and why it could not be had."""
    shown = " ".join(COMMAND)
    command = [*COMMAND, "--manifest-path", str(root / "Cargo.toml")]
    try:
        done = launch.run(
            command, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, f"`{shown}` could not be run, so the dependency graph cannot be read: {error}"
    if done.returncode != 0:
        said = " | ".join(line.strip() for line in done.stderr.splitlines() if line.strip())[-800:] or "nothing"
        hint = " Fetch every platform's packages, online, with `cargo fetch --locked`." if "offline" in said else ""
        return (
            None,
            f"`{shown}` exited {done.returncode}, so the dependency graph cannot be read.{hint} cargo said: {said}",
        )
    try:
        metadata = json.loads(done.stdout)
    except ValueError as error:
        return None, f"`{shown}` printed no JSON, so the dependency graph cannot be read: {error}"
    resolve = metadata.get("resolve") if isinstance(metadata, dict) else None
    if not (
        isinstance(resolve, dict)
        and isinstance(metadata.get("packages"), list)
        and isinstance(metadata.get("workspace_members"), list)
        and isinstance(resolve.get("nodes"), list)
    ):
        return None, f"`{shown}` printed JSON with no packages, workspace_members or resolve.nodes to read"
    noded = {node.get("id") for node in resolve["nodes"] if isinstance(node, dict)}
    missing = [str(member) for member in metadata["workspace_members"] if member not in noded]
    if missing:
        return None, f"`{shown}` printed a graph with no node for the workspace member {', '.join(missing)}"
    return metadata, ""


def manifest(package: dict, root: Path) -> str:
    """The repo path of a package's manifest, or the path cargo gave where it is outside `root`."""
    given = str(package.get("manifest_path", ""))
    try:
        return Path(given).resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return given


def rows(listed: dict) -> tuple[dict[str, dict[str, list[str]]], list[Hit]]:
    """The list's rows, by table, each crate with the members its row names; and a hit for each row that is wrong."""
    found: dict[str, dict[str, list[str]]] = {table: {} for table in TABLES}
    wrong = [
        Hit(RULE, LIST_PATH, 0, f"[{table}] is no table this check reads: it reads {READ}")
        for table in listed
        if table not in TABLES
    ]
    for table, field in TABLES.items():
        body = listed.get(table)
        if not isinstance(body, dict):
            wrong.append(Hit(RULE, LIST_PATH, 0, f"no [{table}] table: its rows are the list"))
            continue
        for crate, row in body.items():
            named = row.get(field) if isinstance(row, dict) else None
            if (
                not isinstance(row, dict)
                or set(row) != {field, "why"}
                or not isinstance(named, list)
                or not all(isinstance(name, str) for name in named)
            ):
                shape = f'{{ {field} = ["crate", ...], why = "the reason" }}'
                wrong.append(Hit(RULE, LIST_PATH, 0, f"the [{table}] row for `{crate}` is not {shape}"))
                continue
            if not isinstance(row["why"], str) or not row["why"].strip():
                wrong.append(Hit(RULE, LIST_PATH, 0, f"the [{table}] row for `{crate}` gives no reason in its `why`"))
            found[table][crate] = named
    return found, wrong


def reached(start: str, nodes: dict[str, list[dict]]) -> dict[str, list[Step]]:
    """Each package `start` reaches in the resolved graph, with the shortest path to it.

    `start`'s own edges count of every kind, and an edge onward its normal and build kinds alone. An edge that
    gives no kinds counts as normal.
    """
    paths: dict[str, list[Step]] = {start: []}
    queue = deque([start])
    while queue:
        here = queue.popleft()
        for dep in nodes.get(here, []):
            kinds = [kind for kind in dep.get("dep_kinds") or [{}] if here == start or kind.get("kind") in ONWARD]
            if kinds and dep.get("pkg") not in paths:
                paths[dep["pkg"]] = [*paths[here], (here, dep["pkg"], kinds, dep)]
                queue.append(dep["pkg"])
    del paths[start]
    return paths


def said(kinds: Iterable[dict]) -> str:
    """The kinds of an edge in words, as `dev, normal on cfg(windows)`."""
    words = {(kind.get("kind") or "normal") + (f" on {kind['target']}" if kind.get("target") else "") for kind in kinds}
    return ", ".join(sorted(words))


def declares(declared: dict, dep: dict, packages: dict[str, dict]) -> bool:
    """Whether a dependency a manifest declares is the edge `dep` of cargo's resolved graph.

    One package may take two crates of one name, two versions, or one from outside and one of ours, so the name
    is not enough: the edge must also be taken by the declaration's kind on its target, and called in code by its
    rename, `-` read as `_`, or where it has none, by the name of the library it reaches.
    """
    there = packages.get(str(dep.get("pkg")), {})
    if declared.get("name") != there.get("name"):
        return False
    if (declared.get("kind"), declared.get("target")) not in {
        (kind.get("kind"), kind.get("target")) for kind in dep.get("dep_kinds") or [{}]
    }:
        return False
    if isinstance(declared.get("rename"), str):
        return declared["rename"].replace("-", "_") == dep.get("name")
    libraries = [target.get("name") for target in there.get("targets", []) if LIBRARY & set(target.get("kind", []))]
    return str(libraries[0] if libraries else there.get("name", "")).replace("-", "_") == dep.get("name")


def step(packages: dict[str, dict], taken: Step) -> str:
    """One step of a path, as ` -(kinds)-> `name``, with the name the manifest writes where it renames it."""
    here, there, kinds, dep = taken
    name = packages[there]["name"] if there in packages else there
    renames = {
        declared["rename"]
        for declared in packages.get(here, {}).get("dependencies", [])
        if isinstance(declared.get("rename"), str) and declares(declared, dep, packages)
    }
    written = f" as `{'`, `'.join(sorted(renames))}`" if renames else ""
    return f" -({said(kinds)})-> `{name}`{written}"


def on_member(
    declared: dict, edges: list[dict], packages: dict[str, dict], folders: dict[Path, str], by_name: dict[str, str]
) -> str | None:
    """The workspace member a dependency a manifest declares is on, or None where it is on none.

    The member whose folder its `path` names; else the package of the resolved edge it is, as a `[patch]` makes
    one written by version a member; else, where cargo resolved no edge for it, the member of its name: cargo
    leaves out an edge to a crate with no library, as the editor is, whether a path or a patch names it.
    """
    if isinstance(declared.get("path"), str):
        folder = folders.get(Path(declared["path"]).resolve())
        if folder is not None:
            return folder
    resolved = [dep["pkg"] for dep in edges if declares(declared, dep, packages)]
    if resolved:
        return resolved[0] if resolved[0] in by_name.values() else None
    return by_name.get(str(declared.get("name")))


def held(metadata: dict, listed: dict, root: Path) -> Iterator[Hit]:
    """The hits for cargo's `metadata` of the workspace at `root`, held to the parsed list `listed`."""
    found, wrong = rows(listed)
    yield from wrong
    may, direct, only = found["workspace"], found["direct"], found["reach"]
    packages = {package["id"]: package for package in metadata["packages"]}
    members = sorted(
        (id for id in metadata["workspace_members"] if id in packages), key=lambda id: packages[id]["name"]
    )
    names = {packages[id]["name"] for id in members}
    folders = {Path(packages[id]["manifest_path"]).parent.resolve(): id for id in members}
    by_name = {packages[id]["name"]: id for id in members}
    nodes = {node["id"]: node.get("deps") or [] for node in metadata["resolve"]["nodes"]}
    for crate in sorted(may.keys() - names):
        yield Hit(RULE, LIST_PATH, 0, f"the [workspace] row for `{crate}` names no workspace member")
    for table, field in TABLES.items():
        for crate, named in found[table].items():
            for name in sorted(set(named) - names):
                yield Hit(
                    RULE,
                    LIST_PATH,
                    0,
                    f"the [{table}] row for `{crate}` names `{name}` in `{field}`, which is no workspace member",
                )
    for member in members:
        name, where = packages[member]["name"], manifest(packages[member], root)
        if name not in may:
            yield Hit(RULE, where, 0, f"`{name}` is a workspace member with no [workspace] row in {LIST_PATH}")
        on: dict[str, list[dict]] = {}
        taken: dict[str, list[dict]] = {}
        for declared in packages[member].get("dependencies", []):
            other = on_member(declared, nodes.get(member, []), packages, folders, by_name)
            if other is not None and other != member:
                on.setdefault(other, []).append(declared)
            elif other is None and str(declared.get("name")) in direct:
                taken.setdefault(str(declared.get("name")), []).append(declared)
        for crate, declared in sorted(taken.items()):
            if name not in direct[crate]:
                renames = sorted({entry["rename"] for entry in declared if entry.get("rename")})
                written = f" as `{'`, `'.join(renames)}`" if renames else ""
                allowed = ", ".join(f"`{owner}`" for owner in direct[crate])
                allowed = f"{allowed} alone" if allowed else "no workspace crate"
                yield Hit(
                    RULE,
                    where,
                    0,
                    f"`{name}` -({said(declared)})-> `{crate}`{written}: `{crate}` may be declared by {allowed} "
                    f"([direct] in {LIST_PATH})",
                )
        for other, declared in sorted(on.items(), key=lambda item: packages[item[0]]["name"]):
            if name in may and packages[other]["name"] not in may[name]:
                renames = sorted({entry["rename"] for entry in declared if entry.get("rename")})
                written = f" as `{'`, `'.join(renames)}`" if renames else ""
                yield Hit(
                    RULE,
                    where,
                    0,
                    f"`{name}` -({said(declared)})-> `{packages[other]['name']}`{written}: a direction the [workspace] "
                    f"row for `{name}` in {LIST_PATH} does not name in `may`",
                )
        for target, path in reached(member, nodes).items():
            reaching = packages[target]["name"] if target in packages else None
            if reaching in only and name not in only[reaching]:
                shown = f"`{name}`" + "".join(step(packages, taken) for taken in path)
                allowed = ", ".join(f"`{crate}`" for crate in only[reaching])
                allowed = f"{allowed} alone" if allowed else "no workspace crate"
                yield Hit(RULE, where, 0, f"{shown}: `{reaching}` may be reached from {allowed} ({LIST_PATH})")


@check(
    RULE,
    rule=(
        f"A workspace crate depends on another, by any kind, for any target, only where its row in {LIST_PATH} "
        "names that crate in `may`, and every workspace crate has a row; a crate with a [direct] row there, as ash "
        "and windows-sys, is declared as a dependency, of any kind and for any target, only by the workspace crates "
        "its `only` names; a crate with a [reach] row, as tauri and tauri-build, is reached, directly or through any "
        "chain, with every feature on and for every target, only from the workspace crates its `only` names. The "
        "graph is `cargo metadata --locked --offline`'s."
    ),
)
def edges() -> Iterable[Hit]:
    try:
        listed = tomllib.loads(LIST.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:  # ValueError: a TOML error, or bytes that are not UTF-8
        return [Hit(RULE, LIST_PATH, 0, f"cannot be read, so no direction can be held to it: {error}")]
    metadata, failure = graph(ROOT)
    if metadata is None:
        return [Hit(RULE, "Cargo.toml", 0, failure)]
    return list(held(metadata, listed, ROOT))
