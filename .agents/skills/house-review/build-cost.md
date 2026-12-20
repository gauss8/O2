# Build cost

Part of the `house-review` rulebook: what a change under `crates/` costs the Rust build, beyond what a gate
holds. `python tools/check --list` prints those gates: which crates may be dependencies (`crate-approved`),
which crate may depend on which, and where Tauri may reach (`crate-edges`), an unused dependency
(`unused-deps`), and `pub` only on an item the crate's root exports (`unreachable_pub` in `lints`). This file
does not repeat them.

Speed at run time comes first. No rule here moves work into the frame loop, or slows a kernel or a hot path
that a profile has measured: where the two pull apart, the profile wins, and the change says so in its `//`
comment.

## Where the time goes

Measured by `python tools/buildcost.py --runs 3` at `fbadd91`, 2026-12-20, on the dev's PC:

- Cargo rebuilds every crate that depends on an edited one, however private the edit. An engine edit costs
  1.2 s built for the engine alone and 4.2 to 4.3 s built for the workspace, about 3.2 s of it the editor's
  own build and link.
- From an empty target with a cold cache the workspace takes 87.7 s, 43.8 s of it the `windows` crate under
  Tauri, and the engine alone 8.3 s, held up by `syn` and `serde_derive`.
- Each `.rs` file directly under a crate's `tests/` is a binary of its own, compiled and linked apart. The test build after
  an engine edit takes 7.7 s.
- `crates/engine/tests/scratch_checkout.rs` is 50 to 56 s of a 58.5 s test run, in the cargo builds it runs
  inside; no other test takes more than 0.7 s.

## The rules

Each says what the reviewer looks for in the changed lines and what it costs. A finding gives, in `Fails`,
the cost path: from the changed line through each crate or build step it reaches, to what is compiled,
linked or run again. A time, the features a build resolves and the crates a build rebuilt are measured, never
read off the lines: where a finding rests on one, `Fails` names the measurement below that would settle it.

### Dependency features

A dependency row whose default features bring code the crate does not use takes `default-features = false`
and lists what it keeps, and its comment says why, as `crates/editor/Cargo.toml` does for `winit` and
`crates/engine/Cargo.toml` for `glam`. Cargo unifies features across the crates one build takes in: a
feature the editor's `[dependencies]` turn on for a package the engine takes there too, the same
`Cargo.lock` entry, is compiled into the engine in every workspace build, and one its `[dev-dependencies]` turn on, in every workspace test build. A
build dependency's features are resolved apart from a normal one's. Report a new row with defaults on and no
reason, and a feature added to a dependency the engine also takes, by which of those builds it reaches.

### Procedural macros

A derive from a procedural-macro crate already in the graph, as `serde_derive` is in the engine's, costs
only its expansion in the crate that uses it. A new procedural-macro crate puts its own build, and often
`syn`'s, on the path of every crate that takes it, from an empty target: `syn` and `serde_derive` hold up
3.4 s of the engine's 8.3 s. A `std` derive or a hand impl for one type costs neither. Report a new procedural-macro
crate whose change gives no reason for it, and a derive on a type that no code uses it for.

### Heavy work in exported generics

A generic `pub fn`, or one marked `#[inline]`, is compiled in each crate that calls it, once per type it is
called with, and again each time that crate is rebuilt. Keep the public generic small: it turns its
arguments into concrete types and calls a private function that does the work, compiled once, in its own
crate.

```rust
/// Writes the state's file text to `out`.
pub fn save_to(&self, mut out: impl io::Write) -> Result<(), SaveError> {
    self.write_file(&mut out)
}

fn write_file(&self, out: &mut dyn io::Write) -> Result<(), SaveError> {
    serde_json::to_writer_pretty(out, &self.wire()).map_err(SaveError)
}
```

`wire` stands for the private types the file is written from. Put the `serde_json` call in `save_to` itself and the editor compiles the whole serializer, once for each
writer it passes. `AuthoredState::save` in `crates/engine/src/authored/file.rs` needs neither: it takes no
type parameter and returns a `String`. The split is for code off the hot path: file text, setup, parsing.
A kernel or a frame-loop call keeps its generics, and its inlining where a profile shows it pays.

### Public API changes

A private edit and a public one rebuild the same crates (4.3 s and 4.2 s above), so what a public change is
read for is what it hands to its callers: a new generic or `#[inline]` item, as above; a dependency's type
in a public signature, which ties every caller to that crate's version and features; and a `pub use` of a
dependency. Report each, with the crates that take the changed crate.

### Build script inputs

A build script names each input with `cargo::rerun-if-changed` or `cargo::rerun-if-env-changed`; one that
names none is run again after any change to its package. An input that changes often, as git's `HEAD` does
at each commit, belongs in a crate that few others take, since each rerun rebuilds that crate and every crate
that depends on it. Report a watched path or variable that a change adds, in `build.rs` or in what it calls, to a
crate that other crates take, with those crates. A leaf, as the editor is, pays only its own rebuild.

### Integration test binaries

A test goes under `tests/` when it runs a built binary through `CARGO_BIN_EXE_*` or holds the crate to its
public API alone; the rest are unit tests in their module. Each `.rs` file directly under `tests/` is a
binary of its own, a module in a folder there is not, so a new such file adds a compile and a link to every
test build: a test joins the file of its topic, and a new file opens
a topic none holds. A test that runs cargo inside costs its nested builds in every test run. Report a new
file under `tests/` whose tests fit an existing file's topic or a module's unit tests, and a test that starts
cargo or builds the editor.

## Measuring

The lead's. A builder runs the cargo commands below that write no file, and names under `Left to the lead`
what else its change needs measured: its brief keeps it from `tools/buildcost.py` and from `local/`. Run from
the worktree, with `--locked`. Before a hand measurement, build once so the next build shows only the edit.
`tools/buildcost.py` measures a commit, never uncommitted edits, and takes each case by its own `--only`.

- **Resolved features**, before and after a manifest edit:
  `cargo tree --workspace -e normal,build -f "{p} {f}" --prefix none --no-dedupe --locked | sort -u`, into
  `local/features-before.txt` and then `local/features-after.txt`, and
  `git diff --no-index local/features-before.txt local/features-after.txt`. For the engine as its own build
  resolves it, `-p o2-engine` in place of `--workspace`. Which crate turns a feature on:
  `cargo tree -e features -i CRATE --locked`.
- **Downstream rebuilds** after an implementation or an API edit: `cargo build --workspace --locked --timings`.
  Its `Compiling` lines are the crates rebuilt, and the report under `target/cargo-timings/` shows what held
  the build up. On a commit, `python tools/buildcost.py --only engine-impl --only engine-api --only render --only shell`
  gives the median of three runs each.
- **Regeneration** after an edit to a watched input and after an unrelated one:
  `cargo build -p o2-engine --locked -v`. The `Dirty` line names the file that made the crate stale; the build
  script ran only where a `Running` line starts its `build_script_build` itself, not through `sccache`. A
  commit's own cost: `python tools/buildcost.py --only commit`.
- **Compiling and linking apart from running**: `cargo nextest run --workspace --locked --no-run`, then the
  same without `--no-run`, which then only runs; the doc tests apart, `cargo test --doc --workspace --locked`.
  Measured: `python tools/buildcost.py --only test-build --only test-run-first --only test-run --only doc-tests`.
- **The engine alone**: `cargo check -p o2-engine --locked`, and `cargo nextest run -p o2-engine --locked`.
  Neither compiles the editor or Tauri, and no engine test starts cargo.
- **Tests that still run the editor**: the `o2-editor` tests, among them `crates/editor/tests/version.rs`,
  which starts the built editor. A test that names `CARGO_BIN_EXE_o2-editor`, or starts a cargo build that
  takes in the editor, is another. `crates/run/tests/scratch_checkout.rs` starts cargo one package at a time
  and builds no editor.

## A worked review

Three changes as they stand at `fbadd91`, each read as a reviewer reads its diff, then as the lead measures it.

**An avoidable rebuild.** `crates/engine/build.rs` calls `build_version::emit`, which watches git's `HEAD` and
the ref it names, and the library includes what it writes:

```rust
pub fn build_version() -> &'static str {
    include!(concat!(env!("OUT_DIR"), "/build_version.rs"))
}
```

From the lines: the engine's build script watches a file each commit changes, and `o2-run`, the editor and
every test binary depend on the engine. Finding at the `emit` call, under build script inputs. `Fails`: a
commit reruns the script, which rebuilds `o2-engine` and then each crate that takes it, each test binary
among them in a test build. Only the binaries report the version, so the input belongs in a crate that only
they take. The editor's own build script watches `HEAD` too, so its rebuild after a commit stays; the
engine's watch adds the engine and what takes it. The lead measures `--only commit`, which builds without
the tests: an empty commit rebuilt both crates in 4.5 s, where a build with no change takes 0.7 s and an
engine edit built alone 1.2 s.

**An acceptable derive.** `#[derive(Serialize, Deserialize)]` on the private `WireFile` and `WireObject` in
`crates/engine/src/authored/file.rs`. From the lines: `serde_derive` is already in the engine's graph, by
`crates/engine/Cargo.toml`'s `derive` feature; `save` and `load` use the types, and neither is generic, so
the expansion is compiled in the engine alone. No finding, and nothing to measure.

**An acceptable integration test.** `crates/engine/tests/replay.rs` starts `o2-run` through
`CARGO_BIN_EXE_o2-run`, which only a test under `tests/` can name, and holds the replay apart from
`version.rs`'s version report. Its file costs one compile and link per test build: 1.4 s of the test build
after an engine edit. No finding. `scratch_checkout.rs` beside it starts cargo, which the reviewer reports as a test that builds the
editor; how much it costs only a test run shows, and the lead measures `--only test-run-first --only test-run`:
50 to 56 s of each run.
