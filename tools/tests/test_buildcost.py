"""The tests of tools/buildcost.py: what it reads out of cargo's, nextest's, sccache's and the system's output, the
edits it makes, and the environment it gives each command. No test runs cargo: the measure itself is run by hand.

Run by verify, or from the repo root: python -m unittest discover -s tools/tests -p test_buildcost.py
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TOOLS), str(TOOLS / "check")]

import buildcost  # noqa: E402


def unit(i, name, start, duration, unblocked=(), rmeta=(), target="", features=(), version="1.0.0"):
    return {
        "i": i,
        "name": name,
        "version": version,
        "mode": "todo",
        "target": target,
        "features": list(features),
        "start": start,
        "duration": duration,
        "unblocked_units": list(unblocked),
        "unblocked_rmeta_units": list(rmeta),
        "sections": None,
    }


def report(units) -> str:
    """A timings report as cargo 1.100.1 writes one: the units as JSON in a script, and a summary table."""
    return (
        "<html><table>\n<tr>\n<td>Profile:</td><td>dev</td>\n</tr>\n"
        "<tr>\n<td>Max concurrency:</td><td>10 (jobs=16 ncpu=16)</td>\n</tr>\n"
        "<tr>\n<td>rustc:</td><td>rustc 1.100.1<br>Host: x86_64-pc-windows-msvc</td>\n</tr>\n</table>\n"
        f"<script>\nconst UNIT_DATA = {json.dumps(units, indent=2)};\nconst CONCURRENCY_DATA = [\n];\n</script>"
    )


# `cargo tree --prefix depth --format {p}` of a workspace of two crates: the editor takes the engine, tauri and, to
# build, tauri-build; tauri takes serde 1, shown once and marked (*) after; the engine takes serde 1.
WORKSPACE_TREE = """0o2-editor v0.0.0 (C:\\checkout\\crates\\editor)
1o2-engine v0.0.0 (C:\\checkout\\crates\\engine)
2serde v1.0.0
3serde_core v1.0.0
1tauri v2.0.0
2serde v1.0.0 (*)
1tauri-build v2.0.0
2toml v0.9.0

0o2-engine v0.0.0 (C:\\checkout\\crates\\engine) (*)
"""
# The same with dev dependencies: the engine's proptest takes serde 0.9.
WORKSPACE_DEV_TREE = (
    WORKSPACE_TREE
    + """1proptest v1.0.0
2serde v0.9.0
"""
)
ENGINE_TREE = """0o2-engine v0.0.0 (C:\\checkout\\crates\\engine)
1serde v1.0.0
2serde_core v1.0.0
"""


class Reading(unittest.TestCase):
    def test_compiled_names_each_crate_cargo_compiled_in_order(self):
        stderr = (
            "   Compiling serde v1.0.230\n"
            "warning: unused\n"
            "   Compiling o2-engine v0.0.0 (C:\\checkout\\crates\\engine)\n"
            "    Finished `dev` profile [unoptimized + debuginfo] target(s) in 1.00s\n"
        )
        self.assertEqual(buildcost.compiled(stderr), ["serde 1.0.230", "o2-engine 0.0.0"])
        self.assertEqual(buildcost.compiled("    Finished `dev` profile in 0.10s\n"), [])

    def test_spread_gives_the_median_and_range(self):
        self.assertEqual(buildcost.spread([3.0, 1.0, 2.0]), {"median": 2.0, "min": 1.0, "max": 3.0})
        self.assertEqual(buildcost.spread([4.0, 1.0, 2.0, 3.0]), {"median": 2.5, "min": 1.0, "max": 4.0})
        self.assertEqual(buildcost.spread([]), {})

    def test_processes_counts_the_watched_names_by_a_paths_last_part_in_any_case(self):
        names = ["rustc.exe", "RUSTC.EXE", "cargo.exe", "/usr/bin/python", "rustdoc.exe", "node", " bash "]
        counts = buildcost.processes(names)
        self.assertEqual(counts, {"rustc": 2, "cargo": 1, "sccache": 0, "python": 1, "node": 1})
        self.assertEqual(buildcost.processes(["python3", "python3.12", "Python3.13.exe"])["python"], 3)

    def test_process_names_include_this_python_process(self):
        names = buildcost.process_names()
        self.assertGreaterEqual(buildcost.processes(names)["python"], 1, names[:20])

    def test_test_times_takes_each_tests_end_from_nextests_status_lines_slowest_first(self):
        output = (
            "        PASS [   0.121s] (51/63) o2-engine::replay the_run_reaches_checkpoints\n"
            "        SLOW [> 60.000s] (──────) o2-engine::scratch_checkout one_version\n"
            "        PASS [  91.500s] (62/63) o2-engine::scratch_checkout one_version\n"
            "        FAIL [   1.078s] (63/63) o2-engine build_version::tests::this_checkout\n"
            "     Summary [  92.000s] 63 tests run: 62 passed, 1 failed\n"
        )
        found = buildcost.test_times(output)
        self.assertEqual(
            [(t["binary"], t["test"], t["status"], t["seconds"]) for t in found],
            [
                ("o2-engine::scratch_checkout", "one_version", "PASS", 91.5),
                ("o2-engine", "build_version::tests::this_checkout", "FAIL", 1.078),
                ("o2-engine::replay", "the_run_reaches_checkpoints", "PASS", 0.121),
            ],
        )

    def test_sccache_counts_sums_each_languages_hits_and_misses(self):
        stats = {
            "stats": {
                "compile_requests": 30,
                "cache_hits": {"counts": {"Rust": 20, "C/C++": 2}, "adv_counts": {}},
                "cache_misses": {"counts": {"Rust": 5}, "adv_counts": {}},
            }
        }
        self.assertEqual(buildcost.sccache_counts(stats), {"requests": 30, "hits": 22, "misses": 5})
        self.assertEqual(buildcost.sccache_counts({"stats": None}), {})
        before = {"requests": 10, "hits": 2, "misses": 1}
        self.assertEqual(
            buildcost.counts_between(before, buildcost.sccache_counts(stats)), {"requests": 20, "hits": 20, "misses": 4}
        )
        # A count that could not be read is unknown, not zero: the run's share of the other is not known either.
        self.assertEqual(buildcost.counts_between({}, buildcost.sccache_counts(stats)), {})
        self.assertEqual(buildcost.counts_between(before, {}), {})

    def test_the_median_run_is_the_lower_middle_one_for_an_even_count(self):
        runs = [{"run": n, "seconds": s} for n, s in ((1, 9.0), (2, 3.0), (3, 5.0), (4, 7.0))]
        self.assertEqual(buildcost.median_run(runs)["run"], 3)
        self.assertEqual(buildcost.median_run(runs[:3])["run"], 3)
        self.assertEqual(buildcost.median_run([]), {})

    def test_public_names_the_runs_folder_and_the_home_in_either_slash(self):
        folder = Path.home() / "AppData" / "Local" / "Temp" / "o2-buildcost-x"
        text = f"Compiling o2-engine v0.0.0 ({folder / 'checkout'})\n{folder.as_posix()}/sccache\n{Path.home()}\\other"
        shown = buildcost.public(text, folder)
        self.assertNotIn(str(Path.home()), shown)
        self.assertNotIn(Path.home().as_posix(), shown)
        self.assertIn("(<run>", shown)
        self.assertIn("<run>/sccache", shown)
        self.assertIn("~", shown)


class Timings(unittest.TestCase):
    def test_the_holdup_follows_back_from_the_last_unit_through_what_unblocked_each(self):
        # a (0-2s) lets b start; b's metadata at 3s lets c start; d runs beside, ending before c.
        units = [
            unit(1, "a", 0.0, 2.0, unblocked=[2]),
            unit(2, "b", 2.0, 4.0, rmeta=[3]),
            unit(3, "c", 3.0, 5.0, target=' o2-run "bin"'),
            unit(4, "d", 0.0, 7.5),
        ]
        units_read, rows = buildcost.read_timings(report(units))
        self.assertEqual(units_read, units)
        self.assertEqual(rows["Max concurrency"], "10 (jobs=16 ncpu=16)")
        self.assertEqual(rows["rustc"], "rustc 1.100.1; Host: x86_64-pc-windows-msvc")
        chain = buildcost.holdup(units_read)
        self.assertEqual([step["unit"] for step in chain], ["a 1.0.0", "b 1.0.0", 'c 1.0.0 o2-run "bin"'])
        self.assertEqual(
            [u["unit"] for u in buildcost.longest_units(units_read, 2)], ["d 1.0.0", 'c 1.0.0 o2-run "bin"']
        )

    def test_a_report_with_no_units_holds_nothing_up(self):
        self.assertEqual(buildcost.read_timings("<html></html>"), ([], {}))
        self.assertEqual(buildcost.holdup([]), [])

    def test_unit_features_joins_a_packages_units(self):
        units = [
            unit(1, "serde", 0.0, 1.0, target=" build-script", features=["std", "derive"]),
            unit(2, "serde", 1.0, 1.0, features=["std", "alloc"]),
        ]
        self.assertEqual(buildcost.unit_features(units), {"serde 1.0.0": ["alloc", "derive", "std"]})


class Graph(unittest.TestCase):
    def test_tree_edges_takes_a_marked_packages_edges_from_its_first_showing(self):
        roots, edges = buildcost.tree_edges(WORKSPACE_TREE)
        self.assertEqual(roots, ["o2-editor 0.0.0", "o2-engine 0.0.0"])
        self.assertIn(("tauri 2.0.0", "serde 1.0.0"), edges)
        self.assertIn(("serde 1.0.0", "serde_core 1.0.0"), edges)
        self.assertNotIn(("o2-engine 0.0.0", "tauri 2.0.0"), edges)

    def test_the_engine_alone_resolves_its_own_dependencies(self):
        found = buildcost.graph_facts(ENGINE_TREE, ENGINE_TREE)
        self.assertEqual(found["packages"], 3)
        self.assertEqual(found["packages_with_dev"], 3)
        self.assertEqual(found["longest_path"], ["o2-engine 0.0.0", "serde 1.0.0", "serde_core 1.0.0"])
        self.assertEqual(found["duplicates"], {})

    def test_the_workspace_finds_the_longest_path_and_counts_dev_dependencies_apart(self):
        found = buildcost.graph_facts(WORKSPACE_TREE, WORKSPACE_DEV_TREE)
        self.assertEqual(found["packages"], 7)
        self.assertEqual(found["packages_with_dev"], 9)
        self.assertEqual(
            found["longest_path"], ["o2-editor 0.0.0", "o2-engine 0.0.0", "serde 1.0.0", "serde_core 1.0.0"]
        )
        self.assertEqual(found["duplicates"], {"serde": ["0.9.0", "1.0.0"]})

    def test_an_empty_tree_has_no_path(self):
        self.assertEqual(
            buildcost.graph_facts("", ""),
            {"packages": 0, "packages_with_dev": 0, "longest_path": [], "duplicates": {}},
        )


class Running(unittest.TestCase):
    def test_a_childs_environment_drops_gits_repository_variables_and_names_the_tools_own_cache(self):
        base = {"GIT_DIR": "x", "git_work_tree": "y", "PATH": "p", "SCCACHE_DIR": "shared"}
        env = buildcost.child_env(base, ["GIT_DIR", "GIT_WORK_TREE"], Path("c"), 4321, Path("t"))
        self.assertNotIn("GIT_DIR", env)
        self.assertNotIn("git_work_tree", env)
        self.assertEqual(env["PATH"], "p")
        self.assertEqual(env["SCCACHE_DIR"], "c")
        self.assertEqual(env["SCCACHE_SERVER_PORT"], "4321")
        self.assertEqual(env["CARGO_TARGET_DIR"], "t")

    def test_a_childs_environment_builds_for_the_host_into_its_target_through_sccache_without_colour(self):
        base = {name: "elsewhere" for name in buildcost.CARGO_DROPPED}
        base |= {"RUSTC_WRAPPER": "", "CARGO_TERM_COLOR": "always", "CARGO_BUILD_JOBS": "4"}
        env = buildcost.child_env(base, [], Path("c"), 4321, Path("t"))
        for name in ("CARGO_BUILD_TARGET", "CARGO_BUILD_TARGET_DIR", "CARGO_BUILD_RUSTC_WRAPPER"):
            self.assertNotIn(name, env)
        self.assertEqual(env["RUSTC_WRAPPER"], "sccache")
        self.assertEqual(env["CARGO_TERM_COLOR"], "never")
        self.assertEqual(env["CARGO_BUILD_JOBS"], "4", "the worker count is recorded, not changed")
        self.assertNotIn("CARGO_BUILD_RUSTC_WORKSPACE_WRAPPER", env)
        self.assertEqual(env["CARGO_BUILD_BUILD_DIR"], "t", "over a config file's build.build-dir")

    def test_a_cargo_config_that_sets_the_target_or_a_workspace_wrapper_is_named(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            clone, home = root / "run" / "checkout", root / "home"
            (clone / ".cargo").mkdir(parents=True)
            (clone / ".cargo" / "config.toml").write_text('[build]\nrustc-wrapper = "sccache"\n', encoding="utf-8")
            home.mkdir()
            env = {"CARGO_HOME": str(home)}
            mine = [line for line in buildcost.configured(clone, env) if line.startswith(folder)]
            self.assertEqual(mine, [], "the clone's own wrapper is the one every command is given")
            (root / "run" / ".cargo").mkdir()
            (root / "run" / ".cargo" / "config.toml").write_text('build.target = "wasm32-unknown-unknown"\n')
            (home / "config.toml").write_text('[build]\nrustc-workspace-wrapper = "other"\n', encoding="utf-8")
            mine = [line for line in buildcost.configured(clone, env) if line.startswith(folder)]
            self.assertEqual(
                mine,
                [
                    f"{root / 'run' / '.cargo' / 'config.toml'}: build.target",
                    f"{home / 'config.toml'}: build.rustc-workspace-wrapper",
                ],
            )

    def test_features_come_from_the_build_that_filled_a_scopes_cache_when_no_cold_or_primed_case_ran(self):
        cases = {"engine-cold": {"runs": [{"timings": {"features": {"glam 1.0.0": ["std"]}}}]}}
        filled = {"engine": {"glam 1.0.0": []}, "workspace": {"serde 1.0.0": ["derive"]}}
        found = buildcost.features_built(cases, filled)
        self.assertEqual(found, {"engine": {"glam 1.0.0": ["std"]}, "workspace": {"serde 1.0.0": ["derive"]}})
        self.assertEqual(buildcost.features_built({}, {}), {})

    def test_a_second_run_in_the_same_second_gets_a_folder_of_its_own(self):
        with tempfile.TemporaryDirectory() as folder:
            parent = Path(folder) / "buildcost"
            first = buildcost.new_folder(parent, "20261220T000000Z")
            second = buildcost.new_folder(parent, "20261220T000000Z")
            self.assertEqual((first.name, second.name), ("20261220T000000Z", "20261220T000000Z-2"))

    def test_a_server_that_did_not_start_is_never_stopped(self):
        with tempfile.TemporaryDirectory() as folder:
            bench = buildcost.Bench(Path(folder) / "checkout", Path(folder), 3, (), {"cases": {}})
            refused = buildcost.subprocess.CompletedProcess([], 1)
            with mock.patch.object(buildcost.launch, "run", return_value=refused) as started:
                with self.assertRaises(buildcost.Failed):
                    bench.use_cache(Path(folder) / "cache")
                bench.stop()
            self.assertEqual(started.call_count, 1, "the start alone: no --stop-server to a port another may hold")
            self.assertFalse(bench.serving)

    def test_a_stop_that_fails_is_a_failure_and_leaves_the_server_counted_as_running(self):
        with tempfile.TemporaryDirectory() as folder:
            bench = buildcost.Bench(Path(folder) / "checkout", Path(folder), 3, (), {"cases": {}})
            bench.cache, bench.serving = Path(folder) / "cache", True
            refused = buildcost.subprocess.CompletedProcess([], 2, "", "")
            with mock.patch.object(buildcost.launch, "run", return_value=refused):
                with self.assertRaises(buildcost.Failed):
                    bench.stop()
                self.assertTrue(bench.serving, "the end of the run tries again")
                bench.stop(check=False)
            self.assertTrue(bench.serving)

    def test_the_summary_says_when_no_empty_target_build_gave_the_features(self):
        record = {"cases": {}, "features": {"workspace": {"serde 1.0.0": ["std"]}}, "command": "buildcost"}
        text = buildcost.summary(record)
        self.assertIn("engine built with features: not read, since no build of it began from an empty target", text)
        self.assertIn("workspace built with features: serde 1.0.0 [std]", text)

    def test_the_empty_commit_reads_no_user_or_system_git_configuration(self):
        env = buildcost.isolated_git({"PATH": "p", "GIT_CONFIG_GLOBAL": "mine"}, Path("none"))
        self.assertEqual(env["GIT_CONFIG_GLOBAL"], "none")
        self.assertEqual(env["GIT_CONFIG_SYSTEM"], "none")
        self.assertEqual(env["GIT_CONFIG_NOSYSTEM"], "1")
        self.assertEqual(env["GIT_COMMITTER_EMAIL"], "buildcost@localhost")
        self.assertEqual(env["PATH"], "p")

    def test_each_edit_adds_a_line_unlike_the_last_and_restoring_brings_the_file_back(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "lib.rs"
            source.write_text("pub fn kept() {}\n", encoding="utf-8")
            for line in (buildcost.const_line, buildcost.api_line):
                first, second = line(1), line(2)
                self.assertNotEqual(first, second)
                with buildcost.restored(source):
                    buildcost.append(source, first)
                    buildcost.append(source, second)
                    self.assertEqual(source.read_text(encoding="utf-8"), "pub fn kept() {}\n" + first + second)
                self.assertEqual(source.read_text(encoding="utf-8"), "pub fn kept() {}\n")
            with self.assertRaises(RuntimeError), buildcost.restored(source):
                buildcost.append(source, buildcost.const_line(3))
                raise RuntimeError("a build failed half-way")
            self.assertEqual(source.read_text(encoding="utf-8"), "pub fn kept() {}\n")
            self.assertIn("pub fn buildcost_probe_1() -> u32", buildcost.api_line(1))
            self.assertIn("/// ", buildcost.api_line(1))

    def test_every_case_is_named_once_and_runs_at_least_three_times(self):
        names = [case.name for case in buildcost.CASES]
        self.assertEqual(len(names), len(set(names)))
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.assertEqual(buildcost.main(["--list"]), 0)
        self.assertEqual(len(printed.getvalue().splitlines()), len(names))
        for wrong in (["--runs", "2"], ["--only", "no-such-case"]):
            with self.assertRaises(SystemExit) as stopped, contextlib.redirect_stderr(io.StringIO()):
                buildcost.main(wrong)
            self.assertEqual(stopped.exception.code, 2)

    def test_remove_takes_a_folder_with_a_read_only_file(self):
        with tempfile.TemporaryDirectory() as folder:
            inner = Path(folder) / "inner"
            inner.mkdir()
            kept = inner / "object"
            kept.write_text("x", encoding="utf-8")
            kept.chmod(0o444)
            buildcost.remove(inner)
            self.assertFalse(inner.exists())


class Recorded(buildcost.Bench):
    """A bench that runs nothing: each command is kept, with the cache it would have used, and every measured run
    takes one second."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.done: list[tuple[str, tuple[str, ...], str]] = []
        self.from_empty: list[tuple[str, ...]] = []  # each build or test command that began with no target
        self.copies: list[list[str]] = []  # the cache copies there are at each measured run

    def use_cache(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.cache = folder

    def stop(self) -> None:
        pass

    def run(self, command, check=True, env=None, measured=False):
        self.done.append(("measured" if measured else "unmeasured", tuple(command), self.cache.name))
        if command[:3] in (buildcost.BUILD, buildcost.NEXTEST):
            if not self.target.exists():
                self.from_empty.append(tuple(command))
            self.target.mkdir(parents=True, exist_ok=True)
        if command == buildcost.TEST_BUILD:  # cargo makes CARGO_TARGET_TMPDIR as it builds a test that names it
            (self.target / "tmp").mkdir(parents=True, exist_ok=True)
        stdout = "f00d\n" if command[:3] == ["git", "rev-parse", "HEAD"] else ""
        return buildcost.subprocess.CompletedProcess(command, 0, stdout, "")

    def timed(self, case, command, number, state):
        self.copies.append(sorted(path.name for path in self.caches.glob("first-*")))
        self.run(command, measured=True)
        return {"run": number, "seconds": 1.0, "compiled": [], "load": {}}


class States(unittest.TestCase):
    """The state each case starts its measured runs from, made by the case itself, as `--only` runs it alone."""

    def measure(self, name: str) -> list[tuple[str, tuple[str, ...], str]]:
        return self.bench(name).done

    def bench(self, name: str) -> Recorded:
        with tempfile.TemporaryDirectory() as folder:
            bench = Recorded(Path(folder) / "checkout", Path(folder), 3, (), {"cases": {}})
            with contextlib.redirect_stdout(io.StringIO()):
                bench.measure(buildcost.BY_NAME[name])
            self.left = sorted(path.name for path in bench.caches.glob("first-*"))
            return bench

    def test_an_empty_target_test_build_starts_from_a_cache_the_tests_build_filled(self):
        bench = self.bench("test-build-empty")
        first = next(i for i, (how, _, _) in enumerate(bench.done) if how == "measured")
        self.assertIn(("unmeasured", tuple(buildcost.TEST_BUILD), "primed-workspace"), bench.done[:first])
        # From an empty target, so it compiles, and caches, every unit the measured runs will ask for.
        self.assertEqual(bench.from_empty.count(tuple(buildcost.TEST_BUILD)), 1 + 3)

    def test_a_warm_test_run_follows_an_unmeasured_run(self):
        done = self.measure("test-run")
        first = next(i for i, (how, _, _) in enumerate(done) if how == "measured")
        self.assertEqual(done[first - 1], ("unmeasured", tuple(buildcost.TEST_RUN), "primed-workspace"))
        self.assertEqual([how for how, _, _ in done[first:]], ["measured"] * 3)

    def test_each_first_test_run_starts_from_its_own_copy_of_the_cache(self):
        bench = self.bench("test-run-first")
        caches = [cache for how, _, cache in bench.done if how == "measured"]
        self.assertEqual(caches, ["first-1", "first-2", "first-3"])
        self.assertEqual(bench.copies, [["first-1"], ["first-2"], ["first-3"]], "one copy at a time")
        self.assertEqual(self.left, [])

    def test_an_edit_of_a_file_the_commit_does_not_hold_fails_before_any_build(self):
        with tempfile.TemporaryDirectory() as folder:
            bench = Recorded(Path(folder) / "checkout", Path(folder), 3, (), {"cases": {}})
            with self.assertRaises(buildcost.Failed) as failed, contextlib.redirect_stdout(io.StringIO()):
                bench.measure(buildcost.BY_NAME["render"])
        self.assertIn("crates/renderer/src/lib.rs, which the measured commit does not hold", str(failed.exception))
        self.assertEqual(bench.done, [])

    def test_the_renderer_alone_is_built_for_its_edit_after_a_workspace_build(self):
        with tempfile.TemporaryDirectory() as folder:
            bench = Recorded(Path(folder) / "checkout", Path(folder), 3, (), {"cases": {}})
            source = bench.clone / buildcost.RENDER_FILE
            source.parent.mkdir(parents=True)
            source.write_text("//! The renderer.\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                bench.measure(buildcost.BY_NAME["render-renderer"])
            self.assertEqual(source.read_text(encoding="utf-8"), "//! The renderer.\n")
        alone = ("cargo", "build", "--locked", "-p", "o2-renderer", "--timings")
        workspace = tuple(buildcost.build_command("workspace"))
        self.assertIn(("unmeasured", workspace, "primed-workspace"), bench.done)
        self.assertEqual([command for how, command, _ in bench.done if how == "measured"], [alone] * 3)

    def test_the_commit_case_checks_the_measured_commit_out_again(self):
        done = self.measure("commit")
        self.assertEqual(done[-1][1], ("git", "checkout", "--quiet", "--detach", "f00d"))


if __name__ == "__main__":
    unittest.main()
