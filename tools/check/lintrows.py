"""Check that every crate takes the workspace's lint rows, that a crate allowed to restate them restates them all, and
that `unsafe_code` is lifted only where the list allows, and never for a whole crate.

The lint rows of the root Cargo.toml are where the toolchain holds most of the engine's rules, and a crate escapes
them all by leaving out `[lints] workspace = true`. cargo takes no table of a crate's own beside that line, so a
crate that needs one row changed, as the GPU owner and the platform owner need `unsafe_code`, restates every row,
and a restated row can drift from the workspace's unseen. So a crate in a workspace that has `[workspace.lints]`
takes them with `[lints] workspace = true`, unless this check's own list, OVERRIDES, names its manifest; and a
listed crate's `[lints.*]` tables equal the workspace's row for row, except the `unsafe_code` row, which it sets to
"deny" (#324): neither left out, which would allow `unsafe` everywhere, nor "forbid", which no attribute can lift.

Then each `.rs` file under a crate's folder is read for an attribute that lifts `unsafe_code`: an `expect` or an
`allow` that names it, written on any number of lines, inside a `cfg_attr` or not. Comments, strings and character
literals are read past, so a reason or a doc comment that names the lint is no lift. A lift is a hit in a crate the
list does not name, whose `unsafe_code` is the workspace's "forbid" (the compiler refuses it too, and this says why);
and in a listed crate, an inner attribute (`#![..]`, `#` and `!` apart or not) outside every item's braces in a crate
root, which would lift it for the whole crate: `src/lib.rs`, `src/main.rs`, `build.rs`, a file directly under
`src/bin/`, `tests/`, `examples/` or `benches/`, a `main.rs` one folder below one of those (each where the manifest
leaves cargo's finding of that kind of target on: `autolib`, `autobins`, `autotests`, `autoexamples`, `autobenches`),
and each path the manifest gives a target or its build script, `..` resolved, inside the crate's folder or not. A
shebang first line is read past, as rustc reads past it. A lift stays on the module or the item that needs it; an
inline module's own inner attribute is a module's. An `expect` or `allow` lifts the lint only where it names it among
its own arguments, so `cfg_attr(test, deny(unsafe_code), expect(dead_code))` lifts nothing.

The check reads every Cargo.toml and every `.rs` file, and changes none.
"""

from __future__ import annotations

import posixpath
import re
import tomllib
from collections.abc import Iterable, Iterator
from pathlib import Path, PurePosixPath

from core import Hit, check, files, read
from cratelist import workspace_of

RULE = "lint-rows"
# The manifests that may restate the workspace's lint rows, each with its reason. A row is added on Tyler's word.
OVERRIDES = {
    "crates/gpu/Cargo.toml": "the GPU owner: every Vulkan call, lifted by module behind a safe API (#324)",
    "crates/platform/Cargo.toml": "the platform owner: every Win32 call, lifted by module behind a safe API (#324)",
}
# The one row an overriding crate sets apart from the workspace's, and the level it sets it to.
FREE = ("rust", "unsafe_code")
LIFTED = "deny"
# An attribute's opening, then a lint attribute or the lint's name inside its body.
OPENING = re.compile(r"#\s*(!?)\s*\[")
LINT_ATTRIBUTE = re.compile(r"\b(?:expect|allow)\s*\(")
UNSAFE_CODE = re.compile(r"\bunsafe_code\b")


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


def blanked(source: str) -> str:
    """`source` with every comment, string and character literal made spaces, its line breaks kept, so a position in
    it is a position in `source` and only code is left to match."""
    out = list(source)
    i, n = 0, len(source)

    def blank(start: int, end: int) -> None:
        for k in range(start, min(end, n)):
            if out[k] != "\n":
                out[k] = " "

    # A first line that opens `#!` and is no inner attribute is a shebang, which rustc reads past.
    if source.startswith("#!") and not source[2:].lstrip().startswith("["):
        i = source.find("\n")
        i = n if i < 0 else i
        blank(0, i)

    while i < n:
        c = source[i]
        if source.startswith("//", i):
            end = source.find("\n", i)
            end = n if end < 0 else end
            blank(i, end)
            i = end
        elif source.startswith("/*", i):
            depth, j = 1, i + 2
            while j < n and depth:
                if source.startswith("/*", j):
                    depth, j = depth + 1, j + 2
                elif source.startswith("*/", j):
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            blank(i, j)
            i = j
        elif raw := re.match(r'b?r(#*)"', source[i:]):
            closing = '"' + raw.group(1)
            end = source.find(closing, i + raw.end())
            end = n if end < 0 else end + len(closing)
            blank(i, end)
            i = end
        elif c == '"' or source.startswith('b"', i):
            j = i + (2 if c == "b" else 1)
            while j < n and source[j] != '"':
                j += 2 if source[j] == "\\" else 1
            blank(i, j + 1)
            i = j + 1
        elif c == "'" and (char := re.match(r"'(?:\\(?:u\{[0-9a-fA-F_]*\}|x[0-9a-fA-F]{2}|.)|[^\\'\n])'", source[i:])):
            blank(i, i + char.end())
            i += char.end()
        else:
            i += 1
    return "".join(out)


def closing(code: str, start: int, pair: str) -> int:
    """The index just past the bracket that closes the one opened before `start`, `pair` its two characters."""
    depth, end = 1, start
    while end < len(code) and depth:
        depth += {pair[0]: 1, pair[1]: -1}.get(code[end], 0)
        end += 1
    return end


def lifts(source: str) -> Iterator[tuple[int, bool]]:
    """Each attribute of `source` that lifts `unsafe_code`: its line, and whether it lifts it for the whole file, an
    inner attribute outside every item's braces. An `expect` or `allow` lifts it when the lint is among its own
    arguments: `cfg_attr(test, deny(unsafe_code), expect(dead_code))` lifts nothing."""
    code = blanked(source)
    for opening in OPENING.finditer(code):
        body = code[opening.end() : closing(code, opening.end(), "[]")]
        named = (body[lint.end() : closing(body, lint.end(), "()")] for lint in LINT_ATTRIBUTE.finditer(body))
        if any(UNSAFE_CODE.search(arguments) for arguments in named):
            before = code[: opening.start()]
            whole = opening.group(1) == "!" and before.count("{") == before.count("}")
            yield before.count("\n") + 1, whole


# Where cargo finds each kind of target by itself, the manifest key that turns that off, and the key's default.
FOUND = {
    "lib": ("autolib", lambda parts: parts == ("src", "lib.rs")),
    "bin": (
        "autobins",
        lambda parts: (
            parts == ("src", "main.rs")
            or (parts[:2] == ("src", "bin") and (len(parts) == 3 or (len(parts) == 4 and parts[3] == "main.rs")))
        ),
    ),
    **{
        folder: (
            f"auto{folder}",
            lambda parts, folder=folder: (
                parts[:1] == (folder,) and (len(parts) == 2 or (len(parts) == 3 and parts[2] == "main.rs"))
            ),
        )
        for folder in ("tests", "examples", "benches")
    },
}


def roots(folder: PurePosixPath, manifest: dict, files: Iterable[str]) -> set[str]:
    """The repo paths among `files` that cargo builds as crate roots of the package whose manifest, parsed, is
    `manifest`, in `folder`: where cargo finds a target by itself, unless the manifest turns that finding off, and
    each path the manifest gives a target or its build script, `..` resolved, inside the folder or not."""
    package = manifest.get("package") if isinstance(manifest.get("package"), dict) else {}
    found: set[str] = set()
    for path in files:
        file = PurePosixPath(path)
        if folder != PurePosixPath(".") and folder not in file.parents:
            continue
        parts = file.relative_to(folder).parts
        if any(package.get(key, True) is not False and finds(parts) for key, finds in FOUND.values()):
            found.add(path)
    declared = [package.get("build", "build.rs" if (folder / "build.rs").as_posix() in files else None)]
    tables = [manifest.get("lib")]
    for kind in ("bin", "test", "example", "bench"):
        listed = manifest.get(kind)
        tables += listed if isinstance(listed, list) else []
    declared += [table.get("path") for table in tables if isinstance(table, dict)]
    for path in declared:
        if isinstance(path, str):
            found.add(posixpath.normpath((folder / path.replace("\\", "/")).as_posix()))
    return found


def lifted(sources: dict[str, str], crates: dict[str, dict], overrides: dict[str, str]) -> Iterator[Hit]:
    """The hits for each lift of `unsafe_code` in `sources`, each a repo path and its text, where `crates` are the
    parsed manifests of the workspace's packages, by path, and `overrides` the list."""
    folders = sorted((PurePosixPath(path).parent for path in crates), key=lambda folder: -len(folder.parts))
    rooted = {
        root: manifest
        for manifest in sorted(crates)
        if manifest in overrides
        for root in roots(PurePosixPath(manifest).parent, crates[manifest], sources)
    }
    for path, source in sorted(sources.items()):
        file = PurePosixPath(path)
        folder = next((f for f in folders if f == PurePosixPath(".") or f in file.parents), None)
        if folder is None and path not in rooted:
            continue
        manifest = rooted.get(path) or (folder / "Cargo.toml").as_posix()  # type: ignore[operator]
        for line, whole in lifts(source):
            if manifest not in overrides:
                yield Hit(
                    RULE,
                    path,
                    line,
                    f"lifts `unsafe_code` in a crate tools/check/lintrows.py does not list, where the workspace "
                    f"forbids it: only {', '.join(sorted(overrides)) or 'no crate'} may lift it",
                )
            elif whole and path in rooted:
                yield Hit(
                    RULE,
                    path,
                    line,
                    "lifts `unsafe_code` for the whole crate, as an inner attribute of a crate root: lift it in the "
                    "module or on the item that needs it",
                )


def held(manifests: dict[str, str], overrides: dict[str, str], sources: dict[str, str] | None = None) -> Iterator[Hit]:
    """The hits for the manifests, each a repo path and its text, with `overrides` as the list; and for the `.rs`
    files `sources`, each a repo path and its text."""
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
        own = lints if isinstance(lints, dict) else {}
        for difference in differences(own, rows):
            yield Hit(RULE, path, 0, difference)
        rust = own.get("rust")
        level = rust.get(FREE[1]) if isinstance(rust, dict) else None
        if isinstance(level, dict):
            level = level.get("level")
        if level != LIFTED:
            shown = "leaves it out" if level is None else f"sets it to {level!r}"
            yield Hit(RULE, path, 0, f"[lints.rust] {shown}: a listed crate sets `{FREE[1]}` to {LIFTED!r}")
    packages = {path: manifest for path, manifest in parsed.items() if isinstance(manifest.get("package"), dict)}
    yield from lifted(sources or {}, packages, overrides)


@check(
    RULE,
    rule=(
        "A crate takes the workspace's lint rows with `[lints] workspace = true`, unless tools/check/lintrows.py "
        "lists it, on Tyler's word; a listed crate restates every [workspace.lints] row as the workspace sets it, "
        'but sets `unsafe_code` to "deny"; and `unsafe_code` is lifted, by an `expect` or `allow`, only in a listed '
        "crate, on a module or an item, never by an inner attribute of a crate root."
    ),
)
def rows() -> Iterable[Hit]:
    listed = files()
    manifests = {path: read(path) for path in listed if Path(path).name == "Cargo.toml"}
    sources = {path: read(path) for path in listed if path.endswith(".rs")}
    return held(manifests, OVERRIDES, sources)
