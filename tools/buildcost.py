"""buildcost: what a Rust build costs on this machine, measured on request in a checkout of its own. No verify step,
hook or check runs it, and no number it gives fails anything: the timings are advisory.

Usage, from the repo root:
    python tools/buildcost.py                    every case, three measured runs each, of this checkout's HEAD
    python tools/buildcost.py --runs N           N measured runs of each case, N at least 3
    python tools/buildcost.py --only CASE ...    those cases alone, by name; --only may be given again
    python tools/buildcost.py --rev REV          the commit REV, as this checkout names it, in place of HEAD
    python tools/buildcost.py --keep             leave the checkout and its caches in place afterwards
    python tools/buildcost.py --list             the cases, and stop
A whole run took 18 minutes on the dev's PC with nothing else running (2026-12-20), most of it the test runs and the
empty-target workspace builds; a loaded machine makes it slower and its numbers no baseline.

Where it builds. REV is taken to its commit here, then cloned with --no-hardlinks into a new folder under the system's
temporary folder and checked out there, detached: uncommitted changes are never measured, no worktree is added to
this repository, and no file of it is shared with the clone. The clone builds into its own target/, which
CARGO_TARGET_DIR names, so no setting outside can move it. `.cargo/config.toml` wraps rustc in sccache, whose one
cache every checkout on the machine shares; this tool never uses that cache or its server. Each command it runs is
given a cache folder of its own (SCCACHE_DIR) and a server of its own on a free port (SCCACHE_SERVER_PORT), so the
shared cache is neither read, added to nor zeroed. A cold cache is a new empty folder; a primed one is the folder a
build of the same scope filled. Git's repository variables are taken out of every child's environment. At the end its
server is stopped and, unless --keep, the clone and caches are removed. So that what is built is what the record
says, every command is given RUSTC_WRAPPER=sccache, CARGO_TERM_COLOR=never and CARGO_BUILD_BUILD_DIR the clone's
target, and none is given CARGO_BUILD_TARGET, CARGO_BUILD_TARGET_DIR, CARGO_BUILD_RUSTC_WRAPPER or either form of the
workspace wrapper. A cargo config file outside the clone that sets build.target or build.rustc-workspace-wrapper,
which no variable can take back, stops the run before any case.

The cases, in the order they run. Every cargo command carries --locked, and every build --timings.
    engine-cold, workspace-cold       `cargo build -p o2-engine` / `cargo build --workspace`: an empty target and a
                                      new empty cache each run
    engine-primed, workspace-primed   the same, an empty target each run and the cache a build of the scope filled
    engine-nochange, workspace-nochange   the same, built already, no edit
    engine-impl, engine-impl-engine   a line `const _: u32 = N;` added to crates/engine/src/playback.rs, which no
                                      public signature changes with; built for the workspace, then for the engine
    engine-api, engine-api-engine     a documented `pub fn buildcost_probe_N() -> u32` added to
                                      crates/engine/src/lib.rs: the engine's public surface changes
    render, render-renderer           the `const` line added to crates/renderer/src/lib.rs, the renderer (#324);
                                      built for the workspace, then for the renderer alone (`-p o2-renderer`)
    gpu                               the `const` line added to crates/gpu/src/lib.rs, the GPU owner's Vulkan code
    shell                             the `const` line added to crates/editor/src/main.rs, the Tauri shell
    commit                            an empty commit in the clone: no file changes, and the build scripts, which
                                      watch HEAD and the ref it names, run again
    test-build                        `cargo nextest run --workspace --no-run` after an engine-impl edit: the tests'
                                      compiling and linking together
    test-build-empty                  the same with an empty target and the workspace's primed cache, which a
                                      `--no-run` has filled with the tests' own dependencies too
    test-run-first                    `cargo nextest run --workspace`, the tests built, the scratch checkout test's own
                                      target (target/tmp) empty, its nested cargo builds counted in it; each run starts
                                      from a copy of the cache as the tests' build left it
    test-run                          the same, after a run before the measured ones; the scratch checkout test
                                      empties its own nested target each run, so only the rest of target/tmp and
                                      the cache it starts from differ from test-run-first
    doc-tests                         `cargo test --doc --workspace`, as verify runs them after nextest
Each case first makes its own starting state, unmeasured: it fills the cache it needs, builds what it starts from
with its own command and scope, and runs `--no-run` before a test run, so `--only` measures what a whole run does and
a case's runs are comparable. An edit run adds a line unlike every earlier run's, so each rebuilds from the one
before; the file is put back when the case ends. The empty commit is made with no user or system git configuration,
and the clone is checked out at the measured commit again when the case ends.

What it records. Once: the commit; host and target (rustc -vV's host; no --target is passed); rustc, cargo and
nextest as the clone's rust-toolchain.toml picks them; the profile (dev, and test for the test builds); the features
(each crate's defaults: the editor's custom-protocol is off, as verify builds); the worker count (CARGO_BUILD_JOBS
when set, and the jobs= and ncpu= of cargo's timings report); sccache's version. Each run: the command, its
wall-clock seconds, the crates it compiled (cargo's `Compiling` lines), the cache (cold or primed) with sccache's
requests, hits and misses in that run, and what else was running: how many rustc, cargo, sccache, python and node
processes there were when it started. Each case: the median and range of its runs. For a build, out of the timings
report of its median run (the lower middle one for an even count): what held it up, the chain back from the unit
that ended last through the unit whose end, or whose metadata, let each start; its longest units; and the features
each package was built with. Apart from any time, from `cargo tree -e normal,build` for the engine alone and for the
workspace, each resolved as its own build resolves it: the packages, those with dev dependencies counted apart, the
longest dependency path in packages, and each package that resolves to more than one version.

Where it writes: local/buildcost/<UTC time>/ in the checkout it is run from, which git ignores: record.json,
summary.txt (what it prints at the end) and timings/<case>-<run>.html; a second run started in the same second
writes to <UTC time>-2/. The summary names the temporary folder
`<run>` and the user's home `~`, so it can be quoted on a public page as it is; record.json keeps the paths.

Exit code: 0 when every case ran; 1 when a command failed (the record names it, and keeps the cases run before); 2 for
bad arguments.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import json
import os
import re
import shutil
import socket
import stat
import statistics
import subprocess
import sys
import tempfile
import time
import tomllib
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parent / "check"))

import launch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ENGINE, EDITOR, RENDERER = "o2-engine", "o2-editor", "o2-renderer"
MIN_RUNS = 3
# One command may run this long before the run stops: a cold workspace build takes minutes, not an hour.
COMMAND_TIMEOUT = 3600
# The processes counted at each run's start, by name without .exe or a version: what else was loading the machine.
WATCHED = ("rustc", "cargo", "sccache", "python", "node")
LONGEST = 5  # how many of a build's longest units, and of a run's slowest tests, the summary gives
# Git's variables that name a repository, when `git rev-parse --local-env-vars` cannot be asked.
GIT_FALLBACK_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR")
# Cargo's variables that would build for another target, into another folder or through another wrapper than the record
# says: taken out of every child's environment, which then names the wrapper and the colour itself.
CARGO_DROPPED = (
    "CARGO_BUILD_TARGET",
    "CARGO_BUILD_TARGET_DIR",
    "CARGO_BUILD_RUSTC_WRAPPER",
    "CARGO_BUILD_RUSTC_WORKSPACE_WRAPPER",
    "RUSTC_WORKSPACE_WRAPPER",
)
# What a cargo config file may set that no variable can take back, and that would build otherwise than the record says.
CONFIG_REFUSED = ("target", "rustc-workspace-wrapper")

IMPL_FILE = "crates/engine/src/playback.rs"
API_FILE = "crates/engine/src/lib.rs"
# Before #324 the editor's Vulkan code and its drawing were one file, crates/editor/src/gpu.rs, which this tool at
# a886e48 edits for its `render` case.
RENDER_FILE = "crates/renderer/src/lib.rs"
GPU_FILE = "crates/gpu/src/lib.rs"
SHELL_FILE = "crates/editor/src/main.rs"


def const_line(n: int) -> str:
    """An implementation edit: an unnamed constant, which changes the file's code and no signature."""
    return f"\nconst _: u32 = {n};\n"


def api_line(n: int) -> str:
    """An API edit: a documented public function, so the crate's public surface changes."""
    return f"\n/// A probe of tools/buildcost.py, number {n}.\npub fn buildcost_probe_{n}() -> u32 {{\n    {n}\n}}\n"


@dataclass(frozen=True)
class Case:
    name: str
    scope: str  # "engine", "renderer" or "workspace": `-p o2-engine`, `-p o2-renderer` or `--workspace`
    kind: str  # what it measures, and so the state it starts from: see Bench.measure
    edit: tuple[str, Callable[[int], str]] | None = None
    what: str = ""


def _edit(name: str, scope: str, path: str, line: Callable[[int], str], kind: str = "edit") -> Case:
    what = "`pub fn buildcost_probe_N`" if line is api_line else "`const _: u32 = N;`"
    return Case(name, scope, kind, (path, line), f"{what} added to {path}")


CASES: tuple[Case, ...] = (
    Case("engine-cold", "engine", "cold", what="empty target, new empty cache"),
    Case("workspace-cold", "workspace", "cold", what="empty target, new empty cache"),
    Case("engine-primed", "engine", "primed", what="empty target, the cache a build of the engine filled"),
    Case("workspace-primed", "workspace", "primed", what="empty target, the cache a build of the workspace filled"),
    Case("engine-nochange", "engine", "nochange", what="built, no edit"),
    Case("workspace-nochange", "workspace", "nochange", what="built, no edit"),
    _edit("engine-impl", "workspace", IMPL_FILE, const_line),
    _edit("engine-impl-engine", "engine", IMPL_FILE, const_line),
    _edit("engine-api", "workspace", API_FILE, api_line),
    _edit("engine-api-engine", "engine", API_FILE, api_line),
    _edit("render", "workspace", RENDER_FILE, const_line),
    _edit("render-renderer", "renderer", RENDER_FILE, const_line),
    _edit("gpu", "workspace", GPU_FILE, const_line),
    _edit("shell", "workspace", SHELL_FILE, const_line),
    Case("commit", "workspace", "commit", what="an empty commit, no file changed"),
    _edit("test-build", "workspace", IMPL_FILE, const_line, "test-build"),
    Case("test-build-empty", "workspace", "test-build-empty", what="empty target, the workspace's primed cache"),
    Case("test-run-first", "workspace", "test-run-first", what="tests built, target/tmp empty, cache as they left it"),
    Case("test-run", "workspace", "test-run", what="tests built, after a run; the scratch test empties its own target"),
    Case("doc-tests", "workspace", "doc-tests", what="as verify runs them"),
)
BY_NAME = {case.name: case for case in CASES}


SCOPES = {"engine": ["-p", ENGINE], "renderer": ["-p", RENDERER], "workspace": ["--workspace"]}


def scope_args(scope: str) -> list[str]:
    return SCOPES[scope]


def build_command(scope: str) -> list[str]:
    return ["cargo", "build", "--locked", *scope_args(scope), "--timings"]


BUILD, NEXTEST, DOCTEST = ["cargo", "build", "--locked"], ["cargo", "nextest", "run"], ["cargo", "test", "--doc"]
TEST_BUILD = ["cargo", "nextest", "run", "--workspace", "--locked", "--no-run", "--timings"]
TEST_RUN = ["cargo", "nextest", "run", "--workspace", "--locked"]
TEST_RUN += ["--status-level", "all", "--final-status-level", "none"]
DOC_TESTS = ["cargo", "test", "--doc", "--workspace", "--locked"]


# ---- what the tool reads out of a command's output: each a function of text alone, so its test runs no cargo ----

COMPILING = re.compile(r"^\s*Compiling (\S+) v(\S+)", re.MULTILINE)


def compiled(stderr: str) -> list[str]:
    """The crates a cargo command compiled, `name version` each, from its `Compiling` lines, in their order."""
    return [f"{name} {version}" for name, version in COMPILING.findall(stderr)]


def spread(values: Iterable[float]) -> dict[str, float]:
    """The median and range of a case's runs."""
    seen = sorted(values)
    if not seen:
        return {}
    return {"median": statistics.median(seen), "min": seen[0], "max": seen[-1]}


def median_run(runs: list[dict[str, object]]) -> dict[str, object]:
    """The run whose report stands for its case: the median run, or the lower of the two middle ones."""
    ranked = sorted(runs, key=lambda run: float(run["seconds"]))  # type: ignore[arg-type]
    return ranked[(len(ranked) - 1) // 2] if ranked else {}


def processes(names: Iterable[str]) -> dict[str, int]:
    """How many of each WATCHED process the program names given are, read as a path's last part in any case, without
    .exe or a trailing version: python3.12 is python."""
    counts = dict.fromkeys(WATCHED, 0)
    for name in names:
        name = re.sub(r"[\d.]+$", "", Path(name.strip()).name.lower().removesuffix(".exe"))
        if name in counts:
            counts[name] += 1
    return counts


def process_names() -> list[str]:
    """The program name of every process running, or an empty list when they cannot be read. On Windows they are read
    in this process from a Toolhelp snapshot: `tasklist` took over two minutes on the dev's PC, which stood between
    measured runs. Elsewhere `ps -A -o comm=` gives them."""
    if not launch.WINDOWS:
        try:
            done = launch.run(
                ["ps", "-A", "-o", "comm="], capture_output=True, text=True, errors="replace", check=False
            )
        except OSError:
            return []
        return [line for line in done.stdout.splitlines() if line.strip()]
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):  # PROCESSENTRY32W
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    for step in (kernel32.Process32FirstW, kernel32.Process32NextW):
        step.restype = wintypes.BOOL
        step.argtypes = (wintypes.HANDLE, ctypes.POINTER(Entry))
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if snapshot in (None, wintypes.HANDLE(-1).value):
        return []
    names: list[str] = []
    try:
        entry = Entry(dwSize=ctypes.sizeof(Entry))
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            names.append(entry.szExeFile)
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return names


# A test's end, from nextest's status lines. SLOW and START lines are not ends: a test past nextest's slow period
# prints SLOW lines before its last one, which alone holds its time.
STATUS = re.compile(
    r"^\s*(PASS|FAIL|FLAKY|TIMEOUT|LEAK|ABORT|SIGSEGV|SIGABRT|SIGBUS|SIGILL)\s+\[\s*([\d.]+)s\]\s+"
    r"(?:\(\s*\d+/\d+\)\s+)?(\S+)\s+(\S+)",
    re.MULTILINE,
)


def test_times(output: str) -> list[dict[str, object]]:
    """Each test's end and time from nextest's status lines (`--status-level all`), slowest first."""
    found = [
        {"status": status, "seconds": float(secs), "binary": binary, "test": name}
        for status, secs, binary, name in STATUS.findall(output)
    ]
    return sorted(found, key=lambda entry: -float(entry["seconds"]))  # type: ignore[arg-type]


def sccache_counts(stats: Mapping[str, object]) -> dict[str, int]:
    """Requests, hits and misses out of `sccache --show-stats --stats-format json`."""
    inner = stats.get("stats", {})
    if not isinstance(inner, dict):
        return {}

    def total(key: str) -> int:
        counts = inner.get(key, {})
        return sum(counts.get("counts", {}).values()) if isinstance(counts, dict) else 0

    return {
        "requests": int(inner.get("compile_requests", 0)),
        "hits": total("cache_hits"),
        "misses": total("cache_misses"),
    }


def counts_between(before: Mapping[str, int], after: Mapping[str, int]) -> dict[str, int]:
    """What a run added to sccache's counts; nothing when either count could not be read, which is no zero."""
    if not before or not after:
        return {}
    return {key: after[key] - before.get(key, 0) for key in after}


# ---- cargo's timings report ----

UNIT_DATA = re.compile(r"const UNIT_DATA = (\[.*?\]);\s*const ", re.DOTALL)
SUMMARY_ROW = re.compile(r"<td>([^<:]+):</td>\s*<td>(.*?)</td>", re.DOTALL)


def read_timings(html: str) -> tuple[list[dict[str, object]], dict[str, str]]:
    """The units of a `cargo --timings` report, as cargo 1.100 embeds them, and its summary table's rows."""
    match = UNIT_DATA.search(html)
    units = json.loads(match.group(1)) if match else []
    rows = {label.strip(): value.replace("<br>", "; ").strip() for label, value in SUMMARY_ROW.findall(html)}
    return units, rows


def unit_label(unit: Mapping[str, object]) -> str:
    target = str(unit.get("target", "")).strip()
    return f"{unit['name']} {unit['version']}" + (f" {target}" if target else "")


def holdup(units: list[dict[str, object]]) -> list[dict[str, object]]:
    """What held a build up: the chain back from the unit that ended last, each step the unit whose end (or whose
    metadata, for a unit its `unblocked_rmeta_units` names) let the next one start, first unit first. A build that
    compiled nothing has no unit and no chain."""
    if not units:
        return []
    by_index = {unit["i"]: unit for unit in units}
    before: dict[object, object] = {}
    for unit in units:
        for later in [*unit.get("unblocked_units", []), *unit.get("unblocked_rmeta_units", [])]:  # type: ignore[misc]
            before.setdefault(later, unit["i"])
    last = max(units, key=lambda unit: float(unit["start"]) + float(unit["duration"]))  # type: ignore[arg-type]
    chain, seen, current = [], set(), last["i"]
    while current in by_index and current not in seen:
        seen.add(current)
        unit = by_index[current]
        chain.append({"unit": unit_label(unit), "start": unit["start"], "seconds": unit["duration"]})
        current = before.get(current)
    return chain[::-1]


def longest_units(units: list[dict[str, object]], count: int = LONGEST) -> list[dict[str, object]]:
    ranked = sorted(units, key=lambda unit: -float(unit["duration"]))  # type: ignore[arg-type]
    return [{"unit": unit_label(unit), "seconds": unit["duration"]} for unit in ranked[:count]]


def unit_features(units: list[dict[str, object]]) -> dict[str, list[str]]:
    """The features each package was built with in one build, by `name version`."""
    features: dict[str, set[str]] = {}
    for unit in units:
        features.setdefault(f"{unit['name']} {unit['version']}", set()).update(unit.get("features") or [])  # type: ignore[arg-type]
    return {name: sorted(found) for name, found in sorted(features.items())}


# ---- the dependency graph, from cargo tree ----

TREE_LINE = re.compile(r"^(\d+)(\S+) v(\S+)")


def tree_edges(tree: str) -> tuple[list[str], set[tuple[str, str]]]:
    """The roots and the edges of `cargo tree --prefix depth --format {p}`'s output, each package `name version`.
    A package cargo tree has shown once is marked `(*)` after, with its dependencies left out: they are the edges
    its first showing gave."""
    roots: list[str] = []
    edges: set[tuple[str, str]] = set()
    above: list[str] = []
    for line in tree.splitlines():
        match = TREE_LINE.match(line)
        if not match:
            continue
        depth, label = int(match.group(1)), f"{match.group(2)} {match.group(3)}"
        del above[depth:]
        if depth == 0:
            roots.append(label)
        elif above:
            edges.add((above[-1], label))
        above.append(label)
    return roots, edges


def graph_facts(tree: str, with_dev: str) -> dict[str, object]:
    """From two `cargo tree` outputs of one scope, without and with dev dependencies: the packages each resolves to,
    the longest dependency path in packages, and each package name that resolves to more than one version."""
    roots, edges = tree_edges(tree)
    below: dict[str, list[str]] = {}
    for parent, child in sorted(edges):
        below.setdefault(parent, []).append(child)
    known = set(roots) | {node for edge in edges for node in edge}
    longest: dict[str, list[str]] = {}

    def path_from(node: str) -> list[str]:
        if node not in longest:
            longest[node] = [node]  # held while its dependencies are walked: a cycle ends here
            tails = [path_from(child) for child in below.get(node, [])]
            longest[node] = [node, *max(tails, key=len, default=[])]
        return longest[node]

    deepest = max((path_from(root) for root in roots), key=len, default=[])
    dev_roots, dev_edges = tree_edges(with_dev)
    every = set(dev_roots) | {node for edge in dev_edges for node in edge} | known
    versions: dict[str, set[str]] = {}
    for node in every:
        name, version = node.split(" ", 1)
        versions.setdefault(name, set()).add(version)
    return {
        "packages": len(known),
        "packages_with_dev": len(every),
        "longest_path": deepest,
        "duplicates": {name: sorted(found) for name, found in sorted(versions.items()) if len(found) > 1},
    }


# ---- running ----


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def without(base: Mapping[str, str], drop: Iterable[str]) -> dict[str, str]:
    gone = {name.upper() for name in drop}
    return {key: value for key, value in base.items() if key.upper() not in gone}


def child_env(base: Mapping[str, str], drop: Iterable[str], cache: Path, port: int, target: Path) -> dict[str, str]:
    """A child's environment: git's repository variables and CARGO_DROPPED out; the tool's own sccache folder, server
    port and wrapper, the clone's target folder, and no colour in."""
    env = without(base, (*drop, *CARGO_DROPPED))
    env["RUSTC_WRAPPER"] = "sccache"
    env["CARGO_TERM_COLOR"] = "never"
    env["SCCACHE_DIR"] = str(cache)
    env["SCCACHE_SERVER_PORT"] = str(port)
    env["CARGO_TARGET_DIR"] = str(target)
    env["CARGO_BUILD_BUILD_DIR"] = str(target)  # over a config file's build.build-dir
    return env


def configured(clone: Path, env: Mapping[str, str]) -> list[str]:
    """Each CONFIG_REFUSED setting in the cargo config files a build in `clone` reads: `.cargo/config.toml` (or
    `config`) in the clone and each folder above it, then CARGO_HOME's. A file that cannot be read is named too."""
    home = Path(env.get("CARGO_HOME") or Path.home() / ".cargo")
    found: list[str] = []
    seen: set[Path] = set()
    for folder in [*(above / ".cargo" for above in (clone, *clone.parents)), home]:
        for path in (folder / "config.toml", folder / "config"):
            if path in seen or not path.is_file():
                continue
            seen.add(path)
            try:
                build = tomllib.loads(path.read_text(encoding="utf-8")).get("build", {})
            except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
                found.append(f"{path}: not readable ({error})")
                continue
            found += [f"{path}: build.{key}" for key in CONFIG_REFUSED if key in build]
    return found


def isolated_git(env: Mapping[str, str], no_config: Path) -> dict[str, str]:
    """An environment in which git reads no user or system configuration and commits as a fixed author, as the
    scratch checkout test commits: no identity, hook or signing setting of the machine's can stop the commit."""
    fixed = {
        "GIT_CONFIG_GLOBAL": str(no_config),
        "GIT_CONFIG_SYSTEM": str(no_config),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "buildcost",
        "GIT_AUTHOR_EMAIL": "buildcost@localhost",
        "GIT_COMMITTER_NAME": "buildcost",
        "GIT_COMMITTER_EMAIL": "buildcost@localhost",
    }
    return {**env, **fixed}


def append(path: Path, text: str) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(text)


@contextlib.contextmanager
def restored(path: Path) -> Iterator[None]:
    """Puts the file back as it was when the block ends, however it ends."""
    original = path.read_bytes()
    try:
        yield
    finally:
        path.write_bytes(original)


def remove(path: Path) -> None:
    """Removes a folder, the files git made read-only among them. The clone shares no file with this repository
    (--no-hardlinks), so a flag cleared here is the clone's alone."""

    def writable(func: Callable[[str], object], name: str, _exc: BaseException) -> None:
        os.chmod(name, stat.S_IWRITE)
        func(name)

    if path.exists():
        shutil.rmtree(path, onexc=writable)


def public(text: str, folder: Path) -> str:
    """The text with the run's temporary folder named `<run>` and the user's home `~`, in either slash."""
    for path, name in ((folder, "<run>"), (Path.home(), "~")):
        for form in {str(path), path.as_posix()}:
            text = text.replace(form, name)
    return text


STARTED = time.monotonic()


def say(text: str) -> None:
    """A progress line, with the minutes and seconds since the tool started: a whole run takes hours."""
    minutes, seconds = divmod(int(time.monotonic() - STARTED), 60)
    print(f"[{minutes:3d}:{seconds:02d}] {text}", flush=True)


class Failed(Exception):
    """A command the measure needs did not succeed."""


@dataclass
class Bench:
    """The clone, its private sccache server, and the state its target and caches are in, as the cases leave it."""

    clone: Path
    out: Path
    runs: int
    git_vars: tuple[str, ...]
    record: dict[str, object]
    port: int = field(default_factory=free_port)
    cache: Path | None = None
    primed: dict[str, Path] = field(default_factory=dict)
    built: bool = False  # the target holds a fresh `cargo build --workspace`
    counter: int = 0
    serving: bool = False  # the tool's own server answers on `port`: set once its start succeeded
    filled: dict[str, dict[str, list[str]]] = field(default_factory=dict)  # features of each fill's build

    @property
    def target(self) -> Path:
        return self.clone / "target"

    @property
    def caches(self) -> Path:
        return self.clone.parent / "sccache"

    def env(self) -> dict[str, str]:
        assert self.cache is not None, "a command runs only once a cache is chosen"
        return child_env(os.environ, self.git_vars, self.cache, self.port, self.target)

    def run(
        self, command: list[str], check: bool = True, env: dict[str, str] | None = None, measured: bool = False
    ) -> subprocess.CompletedProcess:
        """Runs a command in the clone. A cargo build or test run not measured says so as it starts."""
        if not measured and command[:3] in (BUILD, NEXTEST, DOCTEST):
            say(f"  unmeasured: {' '.join(command)}")
        try:
            done = launch.run(
                command,
                cwd=self.clone,
                env=env or self.env(),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=COMMAND_TIMEOUT,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise Failed(f"{' '.join(command)}: {error}") from error
        if check and done.returncode != 0:
            raise Failed(f"{' '.join(command)} exited {done.returncode}:\n{done.stderr[-4000:]}")
        return done

    def use_cache(self, folder: Path) -> None:
        """Points the tool's own sccache server at `folder`, starting it again when the folder changes. The server
        outlives the start, so its streams go nowhere: a pipe it held would keep the start from ending."""
        if self.cache == folder:
            return
        self.stop()
        folder.mkdir(parents=True, exist_ok=True)
        self.cache = folder
        try:
            done = launch.run(
                ["sccache", "--start-server"],
                env=self.env(),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=120,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise Failed(f"sccache --start-server: {error}") from error
        if done.returncode != 0:
            raise Failed(f"sccache --start-server exited {done.returncode}, port {self.port}")
        self.serving = True

    def stop(self, check: bool = True) -> None:
        """Stops the tool's own server, and no other: one that did not start may have left the port to another. A
        stop that fails leaves it counted as running, and is a failure unless `check` is off, as at the end."""
        if not self.serving:
            return
        try:
            done = self.run(["sccache", "--stop-server"], check=False)
        except Failed:
            if check:
                raise
            return
        if done.returncode == 0:
            self.serving = False
        elif check:
            raise Failed(f"sccache --stop-server exited {done.returncode}, port {self.port}")

    def stats(self) -> dict[str, int]:
        done = self.run(["sccache", "--show-stats", "--stats-format", "json"], check=False)
        try:
            return sccache_counts(json.loads(done.stdout))
        except json.JSONDecodeError:
            return {}

    def load(self) -> dict[str, int]:
        return processes(process_names())

    def timed(self, case: Case, command: list[str], number: int, state: str) -> dict[str, object]:
        """Runs one measured command and returns what it cost."""
        load, before = self.load(), self.stats()
        report = self.target / "cargo-timings" / "cargo-timing.html"
        report.unlink(missing_ok=True)
        start = time.perf_counter()
        done = self.run(command, measured=True)
        seconds = time.perf_counter() - start
        entry: dict[str, object] = {
            "run": number,
            "command": " ".join(command),
            "seconds": round(seconds, 2),
            "compiled": compiled(done.stderr),
            "cache": state,
            "sccache": counts_between(before, self.stats()),
            "load": load,
        }
        if report.exists():
            kept = self.out / "timings" / f"{case.name}-{number}.html"
            kept.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(report, kept)
            units, rows = read_timings(kept.read_text(encoding="utf-8"))
            entry["timings"] = {
                "file": kept.name,
                "summary": rows,
                "units": len(units),
                "holdup": holdup(units),
                "longest": longest_units(units),
                "features": unit_features(units),
            }
        if case.kind in ("test-run", "test-run-first"):
            entry["tests"] = test_times(done.stdout + done.stderr)
        say(f"  {case.name} run {number}: {seconds:.1f} s, {len(entry['compiled'])} compiled")  # type: ignore[arg-type]
        return entry

    # -- the states a case starts from, each made unmeasured --

    def fill(self, scope: str) -> Path:
        """A primed cache for `scope`: the one a build of it filled, or one filled now."""
        if scope not in self.primed:
            folder = self.caches / f"primed-{scope}"
            remove(folder)
            self.use_cache(folder)
            remove(self.target)
            self.run(build_command(scope))
            report = self.target / "cargo-timings" / "cargo-timing.html"
            if report.exists():  # an empty-target build of the scope: its features, as a measured one would give them
                self.filled[scope] = unit_features(read_timings(report.read_text(encoding="utf-8"))[0])
            self.primed[scope] = folder
            self.built = scope == "workspace"
        return self.primed[scope]

    def ready(self, scope: str) -> None:
        """The target fresh for `scope`, on the workspace's primed cache, built from a workspace build."""
        self.use_cache(self.fill("workspace"))
        if not self.built:
            self.run(build_command("workspace"))
            self.built = True
        self.run(build_command(scope))

    def head(self) -> str:
        return self.run(["git", "rev-parse", "HEAD"]).stdout.strip()

    def commit(self) -> None:
        self.counter += 1
        no_config = self.clone.parent / "no-config"
        no_config.touch()
        env = isolated_git(self.env(), no_config)
        self.run(["git", "commit", "--allow-empty", "--quiet", "-m", f"buildcost probe {self.counter}"], env=env)

    # -- the cases --

    def measure(self, case: Case) -> dict[str, object]:
        """Makes the case's starting state, then runs it `runs` times and records each run."""
        say(f"{case.name}: {case.what}")
        numbers = range(1, self.runs + 1)
        entries: list[dict[str, object]] = []
        if case.kind == "cold":
            for number in numbers:
                folder = self.caches / f"cold-{case.scope}-{number}"
                remove(folder)
                self.use_cache(folder)
                remove(self.target)
                self.built = False
                entries.append(self.timed(case, build_command(case.scope), number, "cold"))
                if number > 1:
                    remove(self.caches / f"cold-{case.scope}-{number - 1}")
            self.primed[case.scope] = self.cache  # type: ignore[assignment]
            self.built = case.scope == "workspace"
        elif case.kind in ("primed", "test-build-empty"):
            self.use_cache(self.fill(case.scope))
            command = build_command(case.scope) if case.kind == "primed" else TEST_BUILD
            if case.kind == "test-build-empty":  # every unit the runs need in the cache, the tests' own among them
                remove(self.target)
                self.run(TEST_BUILD)
            for number in numbers:
                remove(self.target)
                self.built = False
                entries.append(self.timed(case, command, number, "primed"))
            self.built = case.kind == "primed" and case.scope == "workspace"
        elif case.kind == "nochange":
            self.ready(case.scope)
            entries = [self.timed(case, build_command(case.scope), number, "primed") for number in numbers]
        elif case.kind in ("edit", "test-build"):
            assert case.edit is not None, "an edit case names its file and line"
            path, line = case.edit
            if not (self.clone / path).is_file():
                raise Failed(f"{case.name} edits {path}, which the measured commit does not hold")
            self.ready(case.scope)
            command = build_command(case.scope)
            if case.kind == "test-build":
                command = TEST_BUILD
                self.run(TEST_BUILD)
            with restored(self.clone / path):
                for number in numbers:
                    self.counter += 1
                    append(self.clone / path, line(self.counter))
                    entries.append(self.timed(case, command, number, "primed"))
        elif case.kind == "commit":
            self.ready(case.scope)
            measured = self.head()
            try:
                for number in numbers:
                    self.commit()
                    entries.append(self.timed(case, build_command(case.scope), number, "primed"))
            finally:  # the cases after it build the commit the record names
                self.run(["git", "checkout", "--quiet", "--detach", measured])
        elif case.kind == "test-run-first":
            self.ready(case.scope)
            self.run(TEST_BUILD)
            start = self.cache
            assert start is not None, "ready chose a cache"
            self.stop()  # the server writes its cache as it goes: stopped, the copy is whole
            for number in numbers:
                folder = self.caches / f"first-{number}"
                remove(folder)
                try:
                    shutil.copytree(start, folder)
                except OSError as error:
                    raise Failed(f"a copy of the cache for {case.name} run {number}: {error}") from error
                self.use_cache(folder)
                if number > 1:  # one copy at a time: its server has moved to this one
                    remove(self.caches / f"first-{number - 1}")
                remove(self.target / "tmp")
                entries.append(self.timed(case, TEST_RUN, number, "primed"))
            self.use_cache(start)
            remove(self.caches / f"first-{self.runs}")
        elif case.kind == "test-run":
            self.ready(case.scope)
            self.run(TEST_BUILD)
            self.run(TEST_RUN)  # a run before, as a later run finds it; the scratch test empties its own target
            entries = [self.timed(case, TEST_RUN, number, "primed") for number in numbers]
        elif case.kind == "doc-tests":
            self.ready(case.scope)
            self.run(DOC_TESTS)
            entries = [self.timed(case, DOC_TESTS, number, "primed") for number in numbers]
        result = {
            "what": case.what,
            "scope": case.scope,
            "runs": entries,
            **spread(float(entry["seconds"]) for entry in entries),  # type: ignore[arg-type]
        }
        self.record["cases"][case.name] = result  # type: ignore[index]
        return result


# ---- the record and its summary ----


def facts(bench: Bench, commit: str) -> dict[str, object]:
    """What the measure is of, recorded once."""

    def out(command: list[str]) -> str:
        return bench.run(command).stdout.strip()

    verbose = out(["rustc", "-vV"])
    host = next((line.split(":", 1)[1].strip() for line in verbose.splitlines() if line.startswith("host:")), "")
    return {
        "commit": commit,
        "subject": out(["git", "log", "-1", "--format=%s", commit]),
        "host": host,
        "target": "the host's: no --target is passed",
        "rustc": out(["rustc", "-V"]),
        "cargo": out(["cargo", "-V"]),
        "nextest": out(["cargo", "nextest", "--version"]).splitlines()[0],
        "profile": "dev; test for the test builds",
        "features": f"each crate's defaults: {EDITOR}'s custom-protocol off, as verify builds",
        "cpus": os.cpu_count(),
        "jobs": os.environ.get("CARGO_BUILD_JOBS", "unset: cargo's default, one per CPU"),
        "rustc_wrapper": "sccache, set by the tool for every command",
        "incremental": os.environ.get("CARGO_INCREMENTAL", "unset: the dev profile's default, on"),
        "sccache": out(["sccache", "--version"]),
    }


def graph(bench: Bench, host: str) -> dict[str, object]:
    """The graph facts of each scope, as its own build resolves it."""
    found = {}
    for scope in ("engine", "workspace"):
        tree = ["cargo", "tree", "--locked", *scope_args(scope), "--target", host, "--prefix", "depth"]
        tree += ["--format", "{p}", "--charset", "ascii", "-e"]
        found[scope] = graph_facts(bench.run([*tree, "normal,build"]).stdout, bench.run([*tree, "all"]).stdout)
    return found


def _seconds(value: object) -> str:
    return f"{float(value):.1f}"  # type: ignore[arg-type]


def summary(record: Mapping[str, object]) -> str:
    """The record as text: what it is of, each case's cost, what held each build up, and the graph's facts."""
    about: dict = record.get("facts", {})  # type: ignore[assignment]
    cases: dict = record.get("cases", {})  # type: ignore[assignment]
    lines = []
    if about:
        lines += [
            f"buildcost of {about['commit'][:12]} {about['subject']}",
            f"  host {about['host']}, target {about['target']}; {about['rustc']}; {about['cargo']}; {about['nextest']}",
            f"  profile {about['profile']}; features: {about['features']}",
            f"  {about['cpus']} CPUs, CARGO_BUILD_JOBS {about['jobs']}; {about['sccache']}, a cache and server of the"
            " run's own",
            f"  RUSTC_WRAPPER {about['rustc_wrapper']}; CARGO_INCREMENTAL {about['incremental']}",
            "",
        ]
    lines.append("case                 median  range (s)     compiled                  most at a run's start")
    for name, case in cases.items():
        runs = case["runs"]
        if not runs:
            continue
        rebuilt = sorted({crate.split()[0] for run in runs for crate in run["compiled"]})
        shown = ", ".join(rebuilt) if len(rebuilt) <= 2 else f"{len(rebuilt)} crates"
        most = {key: max(int(run["load"].get(key, 0)) for run in runs) for key in WATCHED}
        busy = ", ".join(f"{key} {count}" for key, count in most.items() if count)
        span = f"{_seconds(case['min'])}-{_seconds(case['max'])}"
        lines.append(f"{name:<20} {_seconds(case['median']):>6}  {span:<12}  {shown or 'none':<24}  {busy}")
    for name, case in cases.items():
        middle = median_run(case["runs"])
        timings = middle.get("timings")
        if timings:
            lines += ["", f"{name}, run {middle['run']}: {timings['summary'].get('Max concurrency', '')}"]
            if timings["holdup"]:
                steps = " > ".join(f"{step['unit']} {_seconds(step['seconds'])}" for step in timings["holdup"])
                lines.append(f"  held up by {steps}")
                longest = "; ".join(f"{unit['unit']} {_seconds(unit['seconds'])}" for unit in timings["longest"])
                lines.append(f"  longest {longest}")
            else:
                lines.append("  no unit built")
        tests = middle.get("tests")
        if tests:
            lines += ["", f"{name}, run {middle['run']}: the slowest tests"]
            lines += [f"  {_seconds(t['seconds']):>6}  {t['binary']} {t['test']}" for t in tests[:LONGEST]]
    for scope, found in record.get("graph", {}).items():  # type: ignore[union-attr]
        doubles = "; ".join(f"{name} {', '.join(found_)}" for name, found_ in found["duplicates"].items())
        lines += [
            "",
            f"{scope}: {found['packages']} packages resolved, {found['packages_with_dev']} with dev dependencies",
            f"  longest path, {len(found['longest_path'])} packages: {' > '.join(found['longest_path'])}",
            f"  more than one version: {doubles or 'none'}",
        ]
    features: dict | None = record.get("features")  # type: ignore[assignment]
    for scope in ("engine", "workspace") if features is not None else ():
        crates = features.get(scope)
        if crates is None:
            lines.append(f"{scope} built with features: not read, since no build of it began from an empty target")
            continue
        built = "; ".join(f"{name} [{', '.join(found)}]" for name, found in crates.items())
        lines.append(f"{scope} built with features: {built}")
    if record.get("failed"):
        lines += ["", f"failed: {record['failed']}"]
    lines += ["", f"reproduce: {record['command']}"]
    return "\n".join(lines) + "\n"


def features_built(
    cases: Mapping[str, dict], filled: Mapping[str, dict[str, list[str]]]
) -> dict[str, dict[str, list[str]]]:
    """Each scope's packages and the features its empty-target build built them with: a measured cold or primed
    case's first run, else the unmeasured build that filled the scope's cache."""
    found = {}
    for scope in ("engine", "workspace"):
        for name in (f"{scope}-cold", f"{scope}-primed"):
            runs = cases.get(name, {}).get("runs", [])
            if runs and "timings" in runs[0]:
                found[scope] = runs[0]["timings"]["features"]
                break
        else:
            if scope in filled:
                found[scope] = dict(filled[scope])
    return found


def new_folder(parent: Path, stamp: str) -> Path:
    """A folder for one run's record, made new: `stamp`, or `stamp-2` and on when a run started in the same second."""
    parent.mkdir(parents=True, exist_ok=True)
    folder, number = parent / stamp, 1
    while True:
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            number += 1
            folder = parent / f"{stamp}-{number}"


def git_vars() -> tuple[str, ...]:
    try:
        done = launch.run(["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, check=False)
    except OSError:
        return GIT_FALLBACK_VARS
    return tuple(done.stdout.split()) or GIT_FALLBACK_VARS


def clone(commit: str, into: Path, env: dict[str, str]) -> None:
    """Clones this repository into `into`, sharing no file with it, and checks `commit` out there. A commit no
    branch here holds is fetched by its hash."""
    steps = [
        ["git", "clone", "--quiet", "--no-hardlinks", "--no-checkout", str(ROOT), str(into)],
        ["git", "-C", str(into), "checkout", "--quiet", "--detach", commit],
    ]
    for number, step in enumerate(steps):
        done = launch.run(step, env=env, capture_output=True, text=True, check=False)
        if done.returncode != 0 and number == 1:
            launch.run(["git", "-C", str(into), "fetch", "--quiet", "origin", commit], env=env, capture_output=True)
            done = launch.run(step, env=env, capture_output=True, text=True, check=False)
        if done.returncode != 0:
            raise Failed(f"{' '.join(step)} exited {done.returncode}: {done.stderr.strip()}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="buildcost", description="Measure what a Rust build costs, on request.")
    parser.add_argument("--runs", type=int, default=MIN_RUNS, help=f"runs of each case, at least {MIN_RUNS}")
    parser.add_argument("--only", action="append", default=[], metavar="CASE", help="this case; again for more")
    parser.add_argument("--rev", default="HEAD", help="the commit to measure")
    parser.add_argument("--keep", action="store_true", help="leave the checkout and its caches in place")
    parser.add_argument("--list", action="store_true", help="the cases, and stop")
    args = parser.parse_args(argv)
    if args.list:
        for case in CASES:
            print(f"{case.name:<20} {case.what}")
        return 0
    unknown = [name for name in args.only if name not in BY_NAME]
    if unknown:
        parser.error(f"no such case: {', '.join(unknown)}")
    if args.runs < MIN_RUNS:
        parser.error(f"--runs is at least {MIN_RUNS}")
    drop = git_vars()
    clean = without(os.environ, drop)
    found = launch.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{args.rev}^{{commit}}"],
        cwd=ROOT,
        env=clean,
        capture_output=True,
        text=True,
        check=False,
    )
    if found.returncode != 0:
        parser.error(f"--rev {args.rev} names no commit here")
    commit = found.stdout.strip()
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    out = new_folder(ROOT / "local" / "buildcost", stamp)
    work = Path(tempfile.mkdtemp(prefix="o2-buildcost-"))
    selected = [case for case in CASES if not args.only or case.name in args.only]
    command = f"python tools/buildcost.py --rev {commit[:12]} --runs {args.runs}"
    command += "".join(f" --only {case.name}" for case in selected if args.only)
    record: dict[str, object] = {"command": command, "started": stamp, "folder": str(work), "cases": {}}
    say(f"buildcost: {commit[:12]} in {work}; the record in {out}")
    bench: Bench | None = None
    code = 0
    try:
        clone(commit, work / "checkout", clean)
        bench = Bench(work / "checkout", out, args.runs, drop, record)
        say("cloned")
        refused = configured(work / "checkout", clean)
        if refused:
            raise Failed("a cargo config file sets what no variable takes back: " + "; ".join(refused))
        bench.use_cache(work / "sccache" / "facts")
        about = facts(bench, commit)
        record["facts"] = about
        record["graph"] = graph(bench, str(about["host"]))
        say("facts and graph recorded")
        for case in selected:
            bench.measure(case)
        record["features"] = features_built(record["cases"], bench.filled)  # type: ignore[arg-type]
    except Failed as error:
        record["failed"] = str(error)
        code = 1
    finally:
        try:
            if bench is not None:
                bench.stop(check=False)
            (out / "record.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
            text = public(summary(record), work)
            (out / "summary.txt").write_text(text, encoding="utf-8")
            print(text)
        finally:  # a record that could not be written leaves no clone behind
            if args.keep:
                print(f"kept: {work}")
            else:
                remove(work)
    if code:
        print(f"buildcost: {public(str(record['failed']), work)}", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
