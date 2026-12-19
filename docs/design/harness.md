# The harness

How the harness is laid out and the order it is built in. This file is kept current: it says how things are
and are meant to be, and it is a plan wherever a piece does not exist yet. Why each part is as it is, and
when Tyler ruled on it, is in `docs/decisions/`.

## What carries over, what changes

ElyteLab's harness is built for one CLI, Claude Code, and for another language. Two of its ideas are the
core of this one and carry over whole:

1. **Rule tiers.** A prose rule costs every turn and a gate costs none, so a rule enters at the lowest one
   that holds it: a gate, then a folder file or a skill, then a line in the root file.
2. **Every gate names its rule.** Here the check carries the rule's sentence itself and a hit prints it, so the rule has no
   second home in prose.

What has to change, and why:

| There | Here | Why |
|---|---|---|
| One file per piece of work, listed by a script | A GitHub issue for each; GitHub is the index and links each commit to its issue | Tyler, 2026-12-06: less doc bloat, better GitHub integration. What carries over is that nothing is listed by hand |
| Hooks in `.claude/settings.json` are where most guards live | `verify` and the git hooks are the floor; each CLI's hooks only bring the same checks forward | Codex and Antigravity never run Claude's hooks |
| Briefs and skills written once, in `.claude/` | One neutral source, three generated copies, a check that they match | Each CLI reads a different folder and format |
| Per-folder `CLAUDE.md`, loaded by Claude when a file there is read | Per-folder `AGENTS.md`, a one-line `CLAUDE.md` bridge beside each, and a root index the other two CLIs are told to follow | Only Claude loads a subfolder's file on its own |
| One large check script | A package of small checks behind one registry | A single file is harder to change and to test |
| A worker's tool calls limited by a deny list | An allow list | A deny list still loads every definition into each spawn |
| Native subagent runs audited from Claude's transcripts | Every worker run is recorded by our own tools: `dispatch.py` records a run it starts, and the hook adapter a native subagent | Three transcript formats, one record |
| CRLF normalised by a hook | LF everywhere, set once in `.gitattributes` | Removes a tool, a hook and a guard |
| Compiler analyzers for type rules | `[workspace.lints]`, clippy's `disallowed-*` tables, crate boundaries | The Rust compiler and clippy already hold these |

Built in from the start, from what ElyteLab's harness still had open: gates record their fires, report
templates with fixed slots for small models, brief-writing rules in the agents folder and not the root file,
the gates' own Python linted, a secret scan before a push, a `ready` view of the backlog from what blocks
what and what waits on a ruling (here GitHub's blocked-by relation and one label), and a review's findings
in a block a script can parse.

## Repository layout

```text
AGENTS.md                  # root rules for all three CLIs; index of folder files
CLAUDE.md                  # @AGENTS.md
Cargo.toml, Cargo.lock     # workspace, [workspace.lints]
rust-toolchain.toml        # pinned stable
clippy.toml, deny.toml, ruff.toml, .gitattributes, sgconfig.yml
README.md, LICENSE         # what O2 is and how to run the check; MIT

crates/                    # the engine; each crate has AGENTS.md + CLAUDE.md bridge + README.md map
  editor/                  # the editor's workspace (#207) on the spike of #170: Tauri, a React and TypeScript UI in `ui/`, a native Vulkan viewport; holds `unsafe`
  gpu/                     # planned (#46): Vulkan, allocation, synchronisation; with `editor/`, one of the crates that hold `unsafe`
  shaders/                 # Slang sources, their build step, generated host bindings
  physics/  render/  platform/  engine/
  sandbox/                 # the runnable app

harness/                   # neutral sources the per-CLI files are generated from
  agents/<name>.md         # one brief each: class, tier, tools, body, report template
  models.toml              # tier -> model name per vendor, and vendor routing
  hooks.toml               # which check runs on which event

.agents/skills/<name>/SKILL.md   # skills: the source; Codex and Antigravity read it here
.agents/skills/<name>/<file>     # a skill may hold files beside its SKILL.md: each has a copy under .claude/skills/
.claude/   .codex/   .agents/    # generated: agents, skill copies, hook wiring, settings

tools/                     # Python, standard library only; AGENTS.md says when to run each
  verify.py                # the one check
  check/                   # the checks: one module per concern, one registry; launch.py starts every program
  rules/                   # ast-grep rules for Rust and Slang
  hooks/                   # git commit-msg, pre-push and reference-transaction
  doctor.py  generate.py  dispatch.py  hook.py  gatelog.py
  issue.py                 # files an issue from a draft; lists the open issues and the ready ones
  land.py                  # opens a pushed branch's pull request, merges it, clears what has landed
  review.py                # the landing gate: runs the reviewers on a change and stamps the tree
  idleq.py                 # the idle queue, read-only workers on a batch; the idle period, landings and builds
  notify.py                # a Windows pop-up for Tyler: built, landed, failed or question
  look.py                  # a worker's lookup: lists files, finds a word, prints a name's rows or a word's passages; only reads
  names.py                 # where a Python or Rust name is defined and what may call it; writes the names folder
  readtrial.py             # the read trial: what each CLI's worker can read; model runs, on Tyler's word
  tests/                   # the tools' own tests, on the standard library's unittest; verify runs them

.github/ISSUE_TEMPLATE/to-do.md  # the fixed slots of an issue; the backlog itself is GitHub's issues

docs/
  design/                  # how things are now, kept current; a plain topic name each
  decisions/               # Tyler's rulings: one file per day, added to and never rewritten
  research/                # studies, a dated snapshot each; archive/ holds the superseded ones

local/                     # git-ignored: working output and private notes, never tracked
```

The `repo-layout` check holds the top level and the three folders under `docs/`. A file with no place in
this tree gets one here first, on Tyler's word.

## The floor: `verify` and the git hooks

`python tools/verify.py` is the one check, run by `pre-push` for every CLI. Steps stop at the first
failure. Nothing a step prints reaches the terminal as it runs: the step's own output, its commands' output
included (stdout and stderr merged, read as UTF-8 with replacement), goes to `local/out/verify.txt`, which
each run writes anew and which grows as the steps print. On a pass the terminal gets one line of counts
(steps run, steps skipped, tests, seconds); on a failure it gets the failing step in full. Either way it then
gets the state line (`state: branch B; tree T; staged: ...; not staged: ...; next: ...`), where each list is
capped at 10 paths and untracked paths count as not staged, and the path of the full output. A run that finds
the file held open by another run in the same checkout keeps its own `local/out/verify-PID.txt`.

1. The pinned tools: the Rust toolchain, the Vulkan SDK and its `slangc`, ast-grep, the cargo ones. A pin is met
   only when its version appears whole in what the tool prints: no digit or dot right before it, no digit, or dot
   and digit, right after it, and no hyphen and letter right after it (`at_pin` in `tools/pins.py`). So 1.14.1 is
   not met by 1.14.10, 11.14.1 or the prerelease 1.14.1-rc.1, and 2026.17 is not met by 2026.170 or 2026.17.1,
   while slangc's `2026.17-25-gc7954ebd1`, the commits since its release tag, is. This holds for every row and
   for rustc's pin in `rust-toolchain.toml`. Tried on 2026-12-15 in a scratch clone: with `at_pin` put back to a
   substring match, `tooltest` failed on the tests of `tools/tests/test_pins.py`; with the refusal of a hyphen and a
   letter taken out, its test of 1.14.1-rc.1 failed; each put back, they passed.
2. `cargo fmt --check`.
3. `cargo clippy --workspace --all-targets --locked -- -D warnings`.
4. `cargo doc --workspace --no-deps --document-private-items --locked`. rustdoc's lints run only in a doc
   build, and each row of `[workspace.lints.rustdoc]` is a deny, so no flag is passed.
5. `cargo nextest run --workspace --locked`, then the doc tests, which nextest does not run.
6. Shaders: compile every Slang module to SPIR-V; validate the SPIR-V.
7. Host and shader agree: host structs are generated from Slang's reflection output, and the step fails if
   the generated file is stale.
8. GPU tests on the target card with the validation layer on: any validation error fails the run.
9. Kernel checks: each GPU kernel's result against its CPU reference, within a stated tolerance.
10. `cargo deny check`, then `cargo shear --deny-warnings --locked`.
11. The harness checks (`tools/check`), whole tree.
12. Record the verified tree.

Steps 2 to 5 and 10, the six Rust steps (`fmt`, `clippy`, `docs`, `test`, `deps`, `shear`), are skipped when no
Rust-owned path differs between the tree and either of two trees: where the branch left `origin/main`, read from the
remote-tracking ref `refs/remotes/origin/main` that `git show-ref --verify` finds, so that a local branch of a
similar name is never taken for it, with no network; or the tree in this worktree's record, the tree `verify` last
passed here. The record is used only when it can be read and its tree is a full object id; otherwise it is passed
over and the run writes a new one. With neither tree to measure from, every step runs. Rust-owned means a `.rs`
file; a `Cargo.toml` or `Cargo.lock` anywhere; anything under `.cargo/`, `.config/` or `crates/`;
`rust-toolchain.toml`, `clippy.toml`, `.clippy.toml`, `deny.toml`, `rustfmt.toml` or `.rustfmt.toml`; and
`tools/verify.py`, `tools/pins.py` and `tools/pins.toml`, which hold the steps' commands and tools. A rename counts
by both its paths, and a submodule's commit by its path. A skipped step has no step entry in the run's record, and
the record lists it under `skipped`. The cost accepted with `deps` skipped: a new advisory against a pinned crate is
first seen on the next change that runs the Rust steps.

The `shear` step runs `cargo shear --deny-warnings --locked` after `deps`, with the pinned tool `cargo-shear` 1.14.1
(`tools/pins.toml`). It fails on a dependency (normal, dev or build) that a crate's manifest lists and no code uses,
and on a `[workspace.dependencies]` row that no member takes (built 2026-12-15, issue #120). Tried once on
2026-12-15 in a scratch clone: `glam` 0.34 added to `crates/engine/Cargo.toml`'s `[dependencies]`, with its lock
updated and used by no code, made `verify` pass `fmt` through `deps` and stop at `shear` with exit 1, naming
`unused dependency glam`. Separately, an unused `glam` row under `[workspace.dependencies]` in the root `Cargo.toml`
made `cargo shear` alone report `unused workspace dependency` with exit 1.

`python tools/verify.py --if-changed` is what `pre-push` runs. When the working tree is the one the record holds,
only the `harness` step (step 11) runs, since its `secret` and commit checks read the commits a push sends, not the
tree alone; then `record` runs, and rewrites the record with the commit now checked out. `tools/land.py` merges only
a commit the record names. Any other tree runs as with no flag. The full suite waits for pre-push.

During development, test the affected code. Before review, after a batch of fixes and after the docs hand-over,
run `python tools/verify.py --focused`. It checks pins, Python lint and harness rules, and records the exact
tree in `o2-focused-tree`. Review, scratch clones, evidence and idle work accept either pass. Only a full pass
updates `o2-verified-tree`, counts as a Rust baseline or authorizes a merge. The build report shows full
verification as pending until it passes. Fix a push failure and repeat the affected checks and review before
trying again.

The harness's own Python has kept tests, under `tools/tests/`. `verify` runs them as its `tooltest` step, after
`tools` and before `fmt`, as `python -m unittest discover -s tools/tests` (Tyler, 2026-12-13). unittest finds each
file named `test*.py` there, so a new test file needs no list. A run that finds no test fails the step: unittest
exits 5 on it from Python 3.12, and verify prints a line that says no test was found and where unittest looks. The
step refuses a Python older than 3.12 before it runs, because that unittest passes a run that found no test. A test
that is skipped counts as found: a run whose every test is skipped passes, with its skips counted on its last line.
It and the `tools` step, the lint of that Python, run after the pinned tools and before `cargo fmt`, and neither has
a number in the list above. The step runs the tests with the variables that name a git repository's parts removed
from its environment: the set `git_locals()` in `tools/dispatch.py` holds, GIT_DIR among them. git sets GIT_DIR for
the pre-push hook, naming the worktree being pushed, so without this the tests that make throwaway repositories
would reach that worktree instead (issue #255).

A case tried once in a scratch clone becomes a kept test: a method in the tool's `test_<tool>.py`, or in a new file
named `test*.py`, where nothing else is edited. The test calls the tool's own functions or its `main()`, never a copy
of its logic. `gh`, a vendor's model run (`dispatch.run`), the clock and the network are replaced by `unittest.mock`
stand-ins, and the files and git repositories it needs are made in `tempfile.TemporaryDirectory`, never in the
checkout. Before it is kept, the case is tripped: the tool is broken in a scratch copy as the reproduction broke it,
the test is seen to fail and to name itself in verify's output, and the break is undone and the test is seen to pass.
One file runs alone with `python -m unittest discover -s tools/tests -p test_<tool>.py`. Tried on 2026-12-14 in a
scratch clone: with no file under `tools/tests` matching `test*.py`, verify stopped at `tooltest` with exit 5,
unittest's `NO TESTS RAN` and verify's line; with the ready view's `--limit` taken out of `tools/issue.py`, verify
stopped at `tooltest` with exit 1 and named the three failing tests of `test_issue.Ready`, and with the break undone
it passed.

`tools/tests/test_review.py` is the one file that runs its tests side by side: through unittest's `load_tests` hook,
each test in a process of its own, one process per CPU core, so each test's result is reported as its own and a
failing one is reported with its whole output. A test file that does the same needs a reason; here, git's process
start-up was nearly all of that file's time. One of its tests run alone with `python -m unittest <id>` runs
in-process.

**A test for a defect** (issue #243). For Rust, a test written for a defect is shown twice, by the same command.
Before the repair (or with the defect put back, in a scratch clone), the test is run by its exact name, for example
`cargo test -p CRATE --locked -- --exact MODULE::NAME`, and its output shows one test ran and failed, with a message
that names what the defect does. After the repair the same command passes, and so does the nearby valid case. A build
that fails does not reproduce the defect: `cargo test` exits 101 on it, as on a failing test, so the exit code alone
cannot tell the two apart. Nor does a run in which the test never ran: a name that matches no test runs none and exits
0. The builder's `Tests:` slot says how the test failed before the repair, and the build report's "Tripped once" names
the two runs. The kept Python test and the kept proptest case already follow this for their own cases. Tried once on
2026-12-18, in a scratch crate outside the repository, on the example of issue #199 under "Before the build": a batch
edit of one run's masses that wrote each mass as it checked it compiled, and its failure-case test,
`a_refused_edit_leaves_every_scene_unchanged`, failed with exit 101 on the assertion "a refused edit changed a scene"
(the run's first body kept the mass written before the refusal); the valid-case test and the reset test passed.
Checking every edit before writing any made all three pass. In the same crate a filter that matched no test ran 0
tests and exited 0, and a test calling a method that does not exist stopped the build with exit 101.

**Property tests of the editor's scene** (issue #246). `crates/editor/src/scene/props.rs` holds property tests of
what `Scene::drawn` yields, written with proptest 1.12.0, a dev-dependency of `crates/editor` alone (its row is in
the approved list). They run in step 5's `test` run; no step of their own.

- **Repeatable**: every property runs under one config: a fixed seed (0x5eed, 24301), 512 cases, proptest's ChaCha
  generator named, and failure persistence off, so a run writes no `proptest-regressions` file. The config refuses
  an environment that would set the case count to 0 or change the generator, so a property run alone refuses it
  too.
- **Replay**: `PROPTEST_RNG_SEED` and `PROPTEST_CASES` replace the seed and the count for one run. The default is
  `PROPTEST_RNG_SEED=24301 PROPTEST_CASES=512 cargo test -p o2-editor --locked props`; in PowerShell, set the two
  `$env:` variables first. Another seed or count is another run of the same properties.
- **Keeping a failure**: a failing run prints its shrunk input as `minimal failing input`. That input is kept as a
  plain `#[test]` beside the properties, its input written as literals and its expected result written out
  independently, so it runs on every seed. Each kept case was seen to fail with its planted fault and to pass
  without it.
- **Bounds**: generated edges stay within 2^14 pixels of the surface's corner and surfaces within 4096 pixels a
  side. Past that, the pixel-to-f32 round trip is no longer exact, and a generator would report false failures.
- **Sketch for #212, not built**: generate an edit sequence as values (create, change a property, drag, delete,
  cancel, undo, redo, save), run it on the scene and on a simple model of the history (a `Vec` of snapshots, a
  cursor into it, the saved index), and compare after each step: the outline with the snapshot at the cursor, the
  unsaved marker with the saved index. The model's rules are #212's: an edit drops the snapshots past the cursor
  and pushes one; undo and redo move the cursor within bounds; a cancelled edit and a change of running state push
  nothing. A failing sequence shrinks and is kept as a plain test, as above.

**Starting a program** (issue #216). A tool starts every program through `tools/check/launch.py`: `run()`,
`start()` and `stop()`. On Windows a started program gets no console window (`CREATE_NO_WINDOW`). A start that asks for
`DETACHED_PROCESS` or `CREATE_NEW_CONSOLE`, or that leaves its stdout or stderr to the caller, is refused, since such a
program writes what it leaves to a console no one sees. `stop()` ends the program's whole tree on Windows, and kills
the program even when `taskkill` fails. A Ctrl+C or Ctrl+Break in the caller's console does not reach a started program,
whose console is its own, so `launch.py` stands in for it: the first program `start()` starts sets a handler for the
caller's console, and on either key it kills each program `start()` started that still runs; the caller's own
KeyboardInterrupt follows, and a caller waiting on a program then finds it ended. A program started in a process group
of its own, and a program `run()` runs, are left alone. The rule `one-launch` holds this: `tools/check/launches.py`
refuses a direct `subprocess` or `os` launcher under `tools/` outside `launch.py`, a name bound to either module
included, and `.pyw` files are read too. `python tools/check --list` prints its sentence.

The slow tier, run on request and never by `pre-push`: synchronisation and GPU-assisted validation,
Miri over the crates with no FFI, mutation testing, benchmark scenes against their frame-time budgets.

Git hooks: `commit-msg` checks the subject (`Issue #NN: …` or `Area: …`) and, on an issue's branch, its
number; `pre-push` refuses a push to `main` and a dirty tree, runs the checks `verify` cannot
(`tools/check --push`: the two under "Git checks" below and `open-question` under "The build report", which
need the network; and `review-stamp`, under "The landing gate"), then runs `verify --if-changed` (above), whose `secret` check
reads every commit the push can send, and refuses the push if `HEAD` moved while it was checked. When the hook
refuses a push, it raises a pop-up for Tyler (`failed`, with the reason) and exits with the code it would have. A
push to a tag passes unchecked, and a tag pushed
to a branch is a branch push;
`reference-transaction` starts `tools/land.py` once a push has gone through or a fetch has moved
`origin/main`, as "The push agent" below has it.

## Rust gates

- `unsafe_code = "forbid"` for the workspace; the crates that may lift it are one list a check owns, `OVERRIDES`
  in `tools/check/lintrows.py`, which holds `crates/editor` alone (Tyler, 2026-12-16). Inside it: every `unsafe`
  block carries a `// SAFETY:` comment. The `lint-rows` check holds the other crates to `[lints] workspace = true`,
  and a listed crate to the workspace's rows; `python tools/check --list` prints its rule. The `crates/editor` row is
  `deny`, lifted with `#![expect]` by `src/gpu.rs` and `src/win32.rs` alone.
- No `unwrap`, `expect` or `panic!` outside tests. A lint is silenced with `#[expect]` and a `reason`,
  never with `#[allow]`.
- Banned types and methods through clippy's `disallowed-*` tables, each row with its reason — the
  counterpart of a banned-use table. A nested shape such as `Rc<RefCell<…>>` is not a path the
  table can name, so it is an ast-grep rule.
- Project-specific syntax rules as ast-grep YAML in `tools/rules/`, one id each.
- No silent downgrades: a nested `clippy.toml` or `.cargo/config.toml` that changes lints is a hit.

## What neither compiler sees

These are where an engine goes wrong and no Rust gate helps, so they get gates of their own:

- **Shader and host layout** — step 7 above.
- **Vulkan misuse** — step 8. The layer has no "fail on error" switch, so the GPU test fixture counts
  error-severity messages through a debug-utils callback and asserts zero at teardown.
- **A kernel that runs and is wrong** — step 9. Every kernel lands with a CPU reference.
- **Performance** — the engine's stated goal. Benchmark scenes carry a frame-time budget; a regression is a
  lead, and Tyler rules on it.
- **How it looks** — not checkable by a script. A headless render writes PNGs from fixed scenes for an
  agent to describe; the judgement is Tyler's, in person. His in-person checks are paused and how one is
  recorded is not decided: issue #6.
- **A frame that changed** — checkable, once Tyler has approved one. A perceptual difference between a new
  render and the approved frame says the two no longer match, and never that either looks right. A plan,
  issue #22, which waits on #6. The approved frames and the threshold decide a pass, so they come under
  the lock of issue #2.

## The audit toolset

Agreed by Tyler on 2026-12-06. The evidence for each is in
`docs/research/2026-12-06-ai-rust-tendencies.md`, section 6, and
`docs/research/2026-12-06-rust-stack-facts.md`, section 7.

**What decides the kind**, from ElyteLab:

- A **gate** — a lint row, a check or a `verify` step — when the step is mechanical and repeats. A gate
  costs no prose, so a rule goes here first.
- A **skill** when it is a procedure a session runs in steps, each with a "done when"; or a rulebook that
  should load only for the session that needs it, not for every session.
- A **worker** when the work would flood the lead's context with output, when a reader needs a fresh
  context that holds the code and not the author's view of it, or when independent pieces run side by
  side. A worker reports; it never gives the verdict.

**Built** — rows under the `lints`, `doc-lints` and `deps` rules, and the three comment checks:

| Base | Held by |
|---|---|
| A failure turned into a panic | clippy `unwrap_used`, `expect_used`, `panic` |
| A failure dropped silently | clippy `let_underscore_must_use`, `map_err_ignore` |
| A lint silenced, or silenced for good | clippy `allow_attributes`, `allow_attributes_without_reason` |
| `unsafe` outside the listed crates, or unexplained | rustc `unsafe_code`; clippy `undocumented_unsafe_blocks`, `multiple_unsafe_ops_per_block` |
| Bit reinterpretation | `clippy.toml` ban on `core::mem::transmute` |
| A run that is not repeatable | `clippy.toml` ban on `HashMap` and `HashSet` |
| A leaked GPU resource; float equality | clippy `mem_forget`, `float_cmp_const` |
| Console output from a library; leftovers | clippy `print_stdout`, `print_stderr`, `dbg_macro`, `todo`, `unimplemented` |
| A public surface wider than its use | rustc `unreachable_pub`, `missing_docs` |
| A public function silent on how it fails | clippy `missing_errors_doc`, `missing_panics_doc` |
| A safety note where there is no `unsafe` | clippy `unnecessary_safety_comment`, `unnecessary_safety_doc` |
| A doc link that does not resolve, a code block rustdoc cannot run, a bare URL, a lone backtick | `[workspace.lints.rustdoc]`, through the doc build |
| A comment that marks a placeholder, narrates a change, or cites an issue, a date or a doc outside `docs/design/` | the `comment-placeholder`, `comment-narration` and `comment-citation` checks: plain text over the comments of `.rs` and `.slang` files under `crates/` |
| A vulnerable, yanked, unmaintained or unsound crate; licence; source | `deny.toml` |
| A release too new to trust | `.cargo/config.toml`, a seven-day publish age |
| An invented crate name: a direct dependency, normal, dev or build, that is not on the approved list | the `crate-approved` check, run by `python tools/check` and so by `verify`, against `tools/check/crates.toml` (built 2026-12-14, issue #119) |
| An unused dependency | verify's `shear` step, `cargo shear --deny-warnings --locked`, pinned 1.14.1; rule id `unused-deps`, which `python tools/check --list` prints (built 2026-12-15, issue #120) |
| A run that reads the wall clock | `clippy.toml` `disallowed-methods` rows for `std::time::Instant::now`, `Instant::elapsed`, `SystemTime::now` and `SystemTime::elapsed`, each with its reason; the clock's one owner lifts its row with `#[expect]` and its reason. `std::thread::sleep` has no row (built 2026-12-15, issue #21) |

cargo shear honours its own ignore list: `ignored = [...]` under `[package.metadata.cargo-shear]` or
`[workspace.metadata.cargo-shear]`, and a crate listed there passes the step. Its failure output advises that
ignore list, and no gate refuses the list yet, so it is one more case of "A gate quietly weakened" under "Next"
(parent issue #43). cargo-shear 1.14.1 builds and runs on Windows 11: installed with the pin's install line,
`cargo shear --version` printed `Version: 1.14.1`, and on the tree it reported no issue and exited 0 (tried
2026-12-15).

**Next: gates that need no engine code.** Each is a new rule id, and each check carries its own rule line.
The gates still to build are under parent issue #43, which stays open until they are in place (Tyler,
2026-12-12).

| Base | Held by |
|---|---|
| Shapes clippy has no lint for: `unsafe impl Send`/`Sync`, an empty `Err` arm, `Arc<Mutex<…>>` and `Rc<RefCell<…>>`, `allow` inside `cfg_attr` | ast-grep rules in `tools/rules/`, one id each, run by a check |
| A gate quietly weakened: a nested `clippy.toml`, `deny.toml`, `rustfmt.toml` or cargo config; `RUSTFLAGS` and its kin set. The root config's `rustc-wrapper = "sccache"` is allowed: the lead's note on issue #166, not Tyler's | a Python check |
| Stray files: `*.bak`, `*.orig`, `*_v2.rs`, empty files | a Python check |
| A secret in a pushed commit | built 2026-12-07: the `secret` check, run by `verify` and so by `pre-push` |

**With the code it checks** — build-order step 4 and after:

| Base | Held by | Kind |
|---|---|---|
| A shader that does not compile, or bad SPIR-V | `slangc` and `spirv-val` over every module | gate, `verify` step |
| Host and shader disagree on a layout | `slangc -reflection-json` against the host structs | gate, ours to write |
| GLSL, HLSL or single-vendor names in Slang | a text or ast-grep rule | gate |
| Vulkan misuse | the validation layer, with error messages counted and zero asserted | gate, in the GPU test fixture |
| Vulkan synchronisation and GPU-side faults | synchronisation and GPU-assisted validation | slow tier |
| A frame that no longer matches the one Tyler approved | a perceptual difference against the approved frame (issue #22) | gate, `verify` step |
| A NaN from a zero-length vector | `clippy.toml` ban on `glam`'s `normalize`, when `glam` is a dependency | gate |
| A crate reaching across a boundary | allowed edges over `cargo metadata`, at the second crate | gate |
| Undefined behaviour in pure-Rust `unsafe` | Miri and `cargo careful`, nightly, crates with no FFI | slow tier |
| A race in our own queues | `loom` or `shuttle`, when such a structure exists | slow tier |
| Copied code | `jscpd` | slow tier, a lead |

The slow tier is one **skill**: which run fits which change, how to read its output, and when it is done.
Its runs go to a **worker** on the small tier that returns the output verbatim, because that output is long.

**Waiting on unit tests** (Tyler, 2026-12-06): the nextest settings and the gate against deleted tests,
`cargo-mutants`, `cargo-llvm-cov`, `proptest` for each kernel against its CPU reference (in place for the
editor's scene, above; the kernels still wait), the `insta` settings, the allocation counters, and `tango-bench`.

**Briefs and skills this needs**, built with the generator in step 3 and the workflow in step 5:

- `house-review`, a skill: the line-level rules no gate holds, each with its reason. It loads for the
  session that writes engine code and for the reviewer, not for every session. Its first section is
  written: where each kind of fact lives, what a comment may say, and what the reviewer checks in one.
- `verifier`, small: runs `verify` and returns its output unchanged.
- `house-reviewer`, medium, the author's vendor: reads the diff against the rulebook in a fresh context.
- `bug-reviewer`, large, never the author's vendor: gets the code, not the author's view.

**By hand, Tyler's**: RenderDoc and the Radeon Developer Tools; how a scene looks and feels.

**No gate covers**: physics that agrees with a reference the same model wrote; a Vulkan hazard on a path
no run takes; a comment or a `// SAFETY:` line that is false; whether an approximation looks right. The
comment checks read wording and never meaning, so a false comment is the reviewer's, under `house-review`.

**Not in the toolset yet, and the research's main finding**: nothing stops a model from editing the gate files
themselves — `tools/`, the lint tables, `clippy.toml`, `deny.toml`, the cargo config. Issue #2 builds the lock.

## Instruction files

- Root `AGENTS.md`: what applies to every session, kept under its budget and under 24,000 bytes.
- Each folder with rules of its own: `AGENTS.md` (how code here is written, the traps this kind has hit),
  `README.md` (the map and the Decisions table), and a `CLAUDE.md` that is exactly `@AGENTS.md`.
- The root file ends with an index: folder, then the file to read before editing there. Codex and
  Antigravity follow it by instruction; Claude loads the folder file itself.
- Checks: every folder `AGENTS.md` has its bridge and its index row (`instruction-bridge`); word budgets with
  a ratchet (`prose-budget`); twelve words in a row in two places (`prose-copy`).

## Rules and rulings

Tyler, 2026-12-09. A plan wherever it names a file or a check that does not exist yet.

**Where a rule lives**

- The root `AGENTS.md` is the last resort for a rule, not the first. It holds what every session needs and
  no gate can hold.
- A line that states a rule a gate holds leaves the prose. A rule that one kind of work needs goes in the
  folder file or the skill that loads for that work.
- Nothing is written into an `AGENTS.md`, the root one or a folder's, without Tyler's word for that line
  (Tyler, 2026-12-09: much stricter than it has been). The lead says what the line is, why no lower rule
  tier holds it and what it costs against the budget, and waits. What holds this beyond prose is a point of
  issue #26.
- The root file is gone through line by line first: issue #26. `prose-budget` then keeps it from growing
  back, since a trimmed file has its row lowered and a new line needs a cut.
- Two more kinds of gate follow it, both through the one hook adapter: the checks that can judge one file,
  run straight after an edit (issue #29), and guards that refuse a command before it runs (issue #30).

**What a ruling is**

- A decision of Tyler's is a ruling when three tests all hold. It is hard to reverse. It is surprising
  without its context: a reader would ask why not the obvious way, and might undo it. It is a real
  trade-off: another course lost, for a reason that can be stated.
- A decision that fails a test gets no entry. It is made in the file it changes — a budget row, a line of a
  design, a check — and the build report names it.

**An entry in `docs/decisions/`**

- It holds rulings and nothing else. Each has the ruling in a sentence, the course it beat, why, what holds
  it, and the ruling it replaces when there is one.
- It carries no account of a build and no question for Tyler.

**The register**, `docs/design/rulings.md`: issue #27.

- One row per ruling that stands: the ruling in a line, why, its date and issue, and what holds it — a rule
  id, a lint row, a setting on GitHub, or a section of a design file.
- A check fails a row whose holder does not exist.
- A ruling that is replaced loses its row in the change that adds the entry replacing it. The decisions log is
  only added to and keeps the history; the register says what stands.

**The build report**

- What was built, what was tripped once, what was not tried, the review's dismissals, each question put to
  Tyler with his ruling or its issue, and each choice the lead made that Tyler did not rule on, named as the
  lead's own. Its slot "Readers" names each reader a build did not run, and why ("Before the build").
- It is a comment on the issue, posted by the lead before it asks Tyler for the commit, and held to the
  bar of a tracked file. Work with no issue is reported in the session alone.
- Its slot "Open, for the dev" reads `none` when nothing waits. A push is refused unless the newest build
  report on the branch's issue has that slot and it reads `none`: the `open-question` check, which runs at a
  push in `tools/check/report.py`. A line that opens the next slot, "Readers" among them, ends that slot. A
  report is put right by posting it again.

**An open question**

- It is put to Tyler in the session as choices, each with the lead's recommendation, and "pass for now" among
  them, before the build report is written. What the lead can settle from the repository is listed as its
  own choice, not as a question.
- A pass for now is filed as an issue labelled `needs-dev`, and the build report lists its number. The lead
  passes no question of its own.
- What holds it: the `open-question` check, which refuses a push until the report's slot reads `none`; the form
  of a question is at the top of the `work-issue` skill, and its step 7 orders the questions before the build
  report.
- It is never a line in the decisions log or in a design file. The ready view already leaves those issues out.
- The questions the decisions log held before this are issue #28.

**One word for each thing** (Tyler, 2026-12-10)

- `docs/design/glossary.md` holds each working word once, the harness's and the engine's: the term, what
  it means here, and after `Not:` the phrases that are not used for it. Its head gives the shape of a line.
- The `glossary-word` check reads the glossary itself, so no second table lists those phrases. It refuses
  each in the kept-current files: every `AGENTS.md`, the design files, the skills, the briefs and
  `README.md`. Code, a path, a link's destination and a longer term that holds the phrase are not read; the
  check's docstring draws each line. The hit names the term to use, so a session that never loaded the
  glossary is still put right.
- The check holds the glossary's own shape as well: a bullet that is no term, a `Not:` that is not a
  bullet's tail, a term given twice and a phrase refused under two terms are each a hit, since a line the
  parser passed over would be a phrase nobody refuses.
- `tools/land.py` holds the `pr-writer`'s title and description to the same phrases, each read apart, and
  uses the plain title when one is there or when the glossary cannot be read.
- Who is told: the `pr-writer` brief and the `file-issue` skill name the glossary, and the `issue-drafter`
  reads that skill. The `doc-keeper` keeps the glossary.
- What no script holds: a plain English word with a second sense here, as a bare "tool" for a CLI or a
  bare "tier" for a rule tier. The glossary's meaning says which sense is meant, and the writer keeps it.
- What is not read: `docs/decisions/` and `docs/research/`, which keep the words they were written in; an
  issue's text; and a rule line or a docstring under `tools/`.

## Skills and agents

- **Skills** are plain `SKILL.md` procedures, written once under `.agents/skills/`. A skill folder may hold a
  file beside its `SKILL.md`, as `work-issue` holds `handover.md`, the template of a lead's hand-over. Each file
  under `.agents/skills/` has a byte-for-byte copy under `.claude/skills/`; the `skill-copy` check fails when a
  copy differs or is left behind.
- **Briefs** are written once in `harness/agents/`. Each declares a class — read-only, builder or
  writer — a tier, and an allow list of tool calls. `generate.py` writes the Claude, Codex and Antigravity
  forms; a check fails if a generated file was edited or is stale.
  - The `builder` brief, `harness/agents/builder.md`, exists and has no generated form for any CLI yet (piece 1 of
    #45). Nothing but the brief and the lead's reading of `git status` confines its worker.
  - The one Claude Code agent definition not written from a brief is `lead`: `.claude/agents/lead.md`, written by
    hand (issue #195, 2026-12-15). It names no tier and asks for `model: inherit`, so the lead runs on the session's
    model and effort; no tier of `harness/models.toml` maps `inherit`. It is a non-tiered exception to that rule for
    briefs. Issue #45's generator must keep this file and not overwrite or flag it, and must narrow `prose_files()` in
    `tools/check/core.py` to the files it writes by hand: `.claude/agents/*.md` are prose files now, held by
    `prose-budget`, `prose-copy` and `glossary-word` (Tyler, 2026-12-15, issue #195). Otherwise each generated brief
    in `.claude/agents/` would need a budget row, and would hit `prose-copy` on its shared `Fault:` line.
- **Tiers, not model names.** A brief says `small`, `medium` or `large`; `harness/models.toml` maps each to a
  model per vendor, with no `inherit`, so a session on a higher model cannot pass it down. A tier gets its
  row when a brief that is run needs it: `small` has Claude's, and Gemini's ahead of a run (#264, #266),
  and `medium` and `large` have all three.
- **Report templates.** Every brief ends with a fenced template; an empty slot reads "none". Unread is
  listed as unread and never folded into a verdict. The template's last line is the `Fault:` slot, worded the
  same in every brief: each tool call that was refused or failed, each command that printed nothing, and each
  file the brief names that is not there, with what the worker then did; `none` when there was none. It is a
  fault in the worker's environment only. What the worker was handed and could not use is `Unread`, `Missing`,
  `Could not place` or `Guessed`. The `brief-fault` check in `tools/check/briefs.py` holds every `.md` under
  `harness/agents/` to that line. The three tools that parse a report, `tools/review.py`, `tools/idleq.py` and
  `tools/land.py`, read the slot's name from `SLOT` in `tools/check/briefs.py`.
- **A filled `Fault:` is a lead, never a verdict** (Tyler, 2026-12-13). It stops no stamp and fails no report.
  The lead reads it, puts right what the build can, and names each fault in its build report under "Not tried",
  with what became of it. A fault the lead cannot put right in the build is filed as an issue the first time, unless
  an open issue or "Not checked" below already holds it; the build report then names that one. The lead is told by
  the printed line of the tool that reads the report: `tools/review.py` for a reviewer, `tools/idleq.py` for a
  tracer, `tools/land.py` for a pr-writer. A `doc-keeper`'s or an `issue-drafter`'s report reaches the lead through
  no tool, so this section is what tells it.
- **The docs get a keeper** (Tyler, 2026-12-09). The `doc-keeper` brief, small tier, writes the docs under
  `docs/` from what the lead hands it: what changed, or what was ruled. It reports what it wrote, what it
  could not place and what is missing, and the lead reads that report back. It writes by the `keep-docs`
  skill. What it writes is everything under `docs/`: design files, the glossary, research files and the
  day's decisions entries (Tyler, 2026-12-10). Its brief and its skill name `docs/design/glossary.md` as
  the briefs that write prose do.
  - It runs as a native subagent in Claude Code, on the model `harness/models.toml` gives Claude for the small tier
    (Tyler, 2026-12-10). The lead starts it with the brief, then the hand-over, as its prompt; a lead in
    Codex or Antigravity writes the docs itself by the `keep-docs` rules. Until step 3's generator gives the
    brief its per-CLI forms, nothing but the brief confines it to `docs/`, so the lead stages the build with
    `git add -A` before each run and reads `git status` after it: nothing unstaged may lie outside `docs/`.
    A lead in Codex or Antigravity has no form of the brief until then.
  - It writes nothing into a root or folder `AGENTS.md`. A research file's row for the root index is
    returned in its report for Tyler's word (Tyler, 2026-12-10).
  - No instruction file tells a lead to hand the docs over (Tyler, 2026-12-10). What tells a session is the
    `keep-docs` skill's description, which every session sees. Step 7 of the `work-issue` skill names the
    hand-over.
  - Two checks in `tools/check/docs.py`, both run by `verify`. `decisions-append`: a file under
    `docs/decisions/` must still open with the bytes `main` holds of it. What `main` holds is read as stored;
    the working copy is read as a commit would store it, so a CRLF counts as an LF. A changed line, a final
    newline removed, a line break made a lone carriage return, a line inserted in the middle, and a deleted
    file are hits. Where `main`'s last line has no ending, giving it one is no hit, and an empty file on
    `main` may gain anything. An entry added at the end and a new day's file pass, and so does a file
    rewritten in CRLF with a line added. `main` is read from the remote-tracking ref, with no network. A
    checkout with no `origin/main` gets no hit. In a shallow clone, or on a branch that shares no commit
    with `origin/main` or has no commit yet, the file is held to `origin/main` itself. Any other failure of
    git, or a ref that names no commit, fails the checker: a check that could not run has not passed.
    `research-provenance`: a file under `docs/research/`, `archive/` included, opens with a
    `> **Provenance.**` block. Above the block only blank lines, one `# ` title as the first line, and plain
    paragraphs may stand; a list, a fence, a rule, another quote, a table row, HTML, an indented line or any
    other heading above it is a hit. The block's first paragraph must have text, a letter or a digit, on the
    marker's line or on the lines that carry it on. It reads how a line starts and never what the block says.
  - Not built: a check that every research file has a row in the root index, which waits on issue #26; and
    a check that a path a design file names exists, which cannot hold while a design file names files that
    are plans.

## Three vendors under one lead

- **Claude Code is the interactive interface**, chosen for vendor-terms and subfolder-loading reasons rather
  than a capability claim. In Claude Code the lead is a native subagent that the main agent starts for each
  issue Tyler names; the session he talks to builds none of it (Tyler, 2026-12-13). In Codex and Antigravity the
  lead is the session Tyler talks to, and builds a harness issue itself. The lead stays out of direct engine
  edits and delegates those builds to isolated worktrees, where **all three vendors build and
  review**: Claude through the `builder`, a native subagent in the issue's own worktree, `local/wt/NN` ("A builder"),
  ChatGPT through `codex exec` and Gemini through `agy -p`.
- **Orchestration lives in Python, not prose.** `tools/dispatch.py` owns cross-vendor invocation, vendor
  routing (read from `harness/models.toml`), sandbox selection (read-only unless the brief is a builder's),
  and run logging — recording prompt, vendor, model, tier, task kind, output, status, duration and
  the run's own id. Briefs stay vendor-neutral (`class` and `tier` only); the lead asks for a role and Python
  enforces the policy.
- **What a worker is told of its limit.** `tools/dispatch.py` sends every prompt with one paragraph first, then a
  blank line, then the caller's prompt. The paragraph names the seconds of the `timeout` that ends the run, counted
  from the CLI's start; says an answer not given by then is lost; says the worker may have no clock and should pace
  its reading to answer well inside the limit; and asks it, if it cannot finish, to answer with what it has in the
  shape asked for, naming what it did not reach under `Unread` where that shape has the slot, else on a last line,
  unless the shape fixes how the answer ends (`tools/readtrial.py`'s `ANSWER:` line, the pr-writer's closing
  fence). A run cut off at its limit keeps status `timeout` and an empty `output` (Tyler, 2026-12-17). A caller's
  prompt is held to `MAX_PROMPT`, 29,550 characters, so that what is sent stays within `SENT_MOST`, 30,000; the
  paragraph has the 450 characters left (`TOLD_MOST`).
- **How a kind of run gets its limit.** The limit follows the caller: `tools/review.py`'s `--timeout` (1800 s by
  default), `tools/council.py`'s `--timeout` (900), `tools/readtrial.py`'s `--timeout` (300), `tools/land.py`'s
  pr-writer (180), the idle period from its time left, else dispatch's `TIMEOUT` (900). A native subagent (the lead,
  a builder, the doc-keeper, a reader) is started by the Agent tool, not by dispatch: nothing of the harness ends
  it, and its prompt names no limit (Tyler, 2026-12-17).
- **Axis 1 — tier (fixed in the brief):**
  - `small`: mechanical lookups, `verify` runs and slot-filling writers (`scout`, `verifier`, `doc-keeper`).
  - `medium`: rule-checking, rendered-frame description and bounded routine builds (`house-reviewer`,
    `shot-reader`, small harness or wiring issues).
  - `large`: open-ended judgement, subtle defects and engine/GPU/physics work (`builder` for engine crates,
    `design-reviewer`, `bug-reviewer`, `request-reader`, and `tracer`, the brief the idle queue runs).
- **Axis 2 — vendor (enforced by `dispatch.py`):**
  - *Native-first for `small`*: Claude native subagents handle fast mechanical work to avoid CLI startup
    overhead.
  - *Parallel fan-out for high-leverage choices*: architectural, solver-family, Vulkan synchronisation and
    `unsafe` designs (and stalled root-cause investigations) go independently to the other two vendors at
    `large` before locking in a path.
  - *Builder rotation and milestone bake-offs*: all three vendors rotate across `builder` issues tagged by
    task kind (`harness`, `rust-safe`, `vulkan-unsafe`, `slang-shader`, `physics-math`). On selected milestone
    issues, all three build in parallel worktrees against the same spec and CPU reference.
  - *Cross-vendor review (`reviewer != author`)*: every reviewed change gets both non-author vendors as
    independent `bug-reviewer`s (`large`), and a change under `crates/` one `house-reviewer` (`medium`) as
    well, which the author's own vendor runs. "The landing gate" below has the rest.
- **Data-gated specialisation.** No vendor stereotypes are hardcoded upfront. `dispatch.py` and `gatelog.py`
  tag runs by `(vendor, tier, task_kind)` to track first-pass `verify` rate, repair rounds, gate hits by rule
  id, confirmed defects caught in review, and reviewer precision. Vendor-specific routing entries enter
  `harness/models.toml` only once the repo's own telemetry supports them (roughly 10–15 issues per task kind),
  and are re-tested on major model releases.
- The review stamp is written by the script that ran the reviewer, so it works for all three CLIs.
- Each CLI's hooks call one adapter, `tools/hook.py <tool> <event>`, which turns that CLI's event into one
  shape and runs the checks `harness/hooks.toml` lists. A check lives in `tools/check`; the hook wiring is
  generated. Built so far: the adapter records and decides nothing, and stops nothing, so there is no
  `hooks.toml` yet, and the three wiring files are written by hand. A session's start and its end are recorded and answered
  as every other event is: no CLI is shown the open issues at one (Tyler, 2026-12-13). Issue #2 adds the first
  event that decides.
- Every run of a gate and every hit is appended to the gate log with the CLI that ran it and a worker's
  `dispatch_id`, so a tally can show which rules fire, which never do, and how the three vendors compare.
  That tally is the harness research;
  "What is recorded" below has what the log holds.

## What is recorded

Built: the gates by issue #31, and what a session does between them by issue #32.

**The records**

- **A run of `verify`**, passed, failed or cut short: the tree and the head, the branch and its issue, each
  step's result and seconds, the steps it skipped under `skipped`, and the step it stopped at.
- **A run of `tools/check`**, from the command line, from `verify` or from a git hook: the rules that ran,
  whether or not one hit. A run that `verify` started names that run as its parent.
- **A hit**: the rule, the path and the line, and the id of the run that found it.
- **A model run through `tools/dispatch.py`**: the vendor, the model, the caller's prompt and, apart from it as
  `told`, the line put first in what was sent, the output and how it ended, in the run log, with the run's
  `dispatch_id`: 32 hex characters, made when the run starts, and the worktree whose `tools/` started it, in
  `worktree`. An idle-queue run is one of these, of the kind `idleq`.
- **A review through `tools/review.py`**: each reading with how it ended, each finding, what became of it
  and the reason for a dismissal, each under the reviewer's vendor, model and brief; each reading's `Fault:` line; and each waiver of a
  reviewer.
- **A session's start and its end**, with the model when the CLI gives one. The end carries the CLI's reason
  for it. Claude Code's `SessionEnd` gives one of `clear`, `resume`, `logout`, `prompt_input_exit` or `other`;
  Codex's gives `other` today. Antigravity has no such event, so its sessions end in no record.
- **A message that reaches a Claude Code session**, as a `prompt` record: its time and its session, with the fields
  every adapter record holds, and never its text nor its length. A background task that Claude Code ran and that ends
  (a background shell command, or a native subagent run in the background reporting back) reaches the session as a prompt too, made of
  `<task-notification>` blocks. A prompt of those blocks and whitespace alone makes no record; any other prompt does,
  one with a message beside a notification included. The notices are left out so that a run of `--wait` in the
  background does not put its own end after the due mark. The event runs as a background hook.
- **The two worktree fields.** Every record the hook adapter writes carries `worktree`: the root of the worktree
  of this repository that holds the session's working folder, as the CLI's event gives that folder, or an empty
  string when the folder is in no worktree of the repository. When Antigravity's `cwd` is empty, the folder the
  hook adapter was started in stands in. A tool call's record that is aimed at a path also carries
  `target_worktree`: the worktree of this repository that holds the path, when one does. A relative path, in a
  target or in `target_worktree`, is taken from the working folder the event names; when the event names none, it
  is taken from the root of the checkout the hook adapter belongs to, not from the folder the adapter runs in. A path
  outside the repository is kept as given when it is absolute, and a relative one as the full path it was taken to be.
  The two fields differ for a lead that works by path in its issue's worktree,
  while its session's folder stays where the session began. In Claude Code that lead is a native subagent, and
  each command it runs starts in the folder the main agent's session began in. A worktree is found from the
  files git keeps, with no process started. Both fields are absolute paths, and both are in the session log,
  which lies in the git directory and is never tracked.
- **A tool call**: its name, what it was aimed at — a path, the start of a command, a name — and how it
  ended. It names the native subagent that made it, if one did, and a worker's `dispatch_id`. A file's
  content and a command's output are not kept. Every tool call's record says whether its target was cut to
  its first 120 characters. A search that names a path as well as a pattern also keeps the pattern: its first
  120 characters, in `pattern`, with `pattern_cut` saying whether it was cut. A search that names no path is
  aimed at its pattern alone and has no `pattern` field. A read or a search keeps what it asked for, as numbers:
  its bounds. Its end keeps what came back the same way: line counts, counts of files and matches, lengths in
  characters and a truncated flag, under the CLI's own field names. These are sizes of what reached the hook:
  not tokens, and not what the model took in.
- **A skill load**: by the CLI's own skill call, typed as a command, or by a read of its `SKILL.md`. A skill that
  Claude Code loads through a native subagent's `skills:` field leaves no skill record, since a skill is recorded only for a
  `Skill` call or a read of a `SKILL.md`. So a `lead` started as `lead` shows in the session log by its `agent_type`,
  and the count of `work-issue` loads no longer counts it (issue #195, 2026-12-15).
- **A native subagent's start and end**, with its type. So every worker run is recorded, whichever way it
  was started (Tyler, 2026-12-09): `dispatch.py` records the runs it starts, and the hook adapter records a
  native subagent.

A session's start and end, a message, a tool call, a skill load and a native subagent come from each CLI's own
hooks, through `tools/hook.py`. What each CLI's hook gives:

| | Claude Code | Codex | Antigravity |
|---|---|---|---|
| Wiring | `.claude/settings.json` | `.codex/hooks.json`; a worker gets the same six calls as flags from `dispatch.py` | `.agents/hooks.json` |
| Model | at a session's start, when given; a headless start gave none | in every event | in every event |
| A session's end | `SessionEnd`, with its reason | `SessionEnd`, for the main thread alone; its reason is always `other` today | none: Antigravity's `Stop` fires when a turn's loop ends |
| A tool call | its end, failed or not, with its seconds | its start and its end; no exit status, and no end for a call that errors | its start and its end, with an error or an exit code |
| A skill load | the `Skill` call, or the command typed | a command that reads `SKILL.md` | a read of `SKILL.md` |
| A native subagent | its start and its end | its start and its end | the call that starts it, and its own stop |
| A message reaching the session | `UserPromptSubmit`, as a `prompt` record; a task's notice makes none | not wired | not wired |

**Who ran it**

- Every gate record names the CLI, its session id, and whether `dispatch.py` started it as a worker. A
  worker's gate records and hook records carry its run's `dispatch_id`, which `dispatch.py` puts in the
  worker's environment as `O2_DISPATCH_ID`. A run whose record has no id is not joined to its tool calls.
  `--reads` and `--issue` group the session records by `dispatch_id` alone, through `gatelog.by_run()`, so two
  workers of one session stay apart and a worker record with no id joins no run.
- It is read from what each CLI sets in the environment of a command a session runs: `CLAUDECODE`
  for Claude Code, `CODEX_THREAD_ID` for Codex, `ANTIGRAVITY_CONVERSATION_ID` for Antigravity. No setting
  of ours puts a name there. Each was tried once, on Claude Code 2.1.339, Codex 0.174.0 and Antigravity
  1.5.25; only the first of the three names is documented by its vendor.
- A run from Tyler's own terminal carries none of them. Its record says `unnamed`, and the tally counts
  those.
- A session record names its CLI from the wiring that called the adapter, and takes the session id and
  the model from the event.

**Where**

- JSON lines in the git common directory, shared by every worktree: `o2-gate-YYYY-MM.jsonl` for the gates,
  `o2-session-YYYY-MM.jsonl` for what the hooks report, `o2-runs-YYYY-MM.jsonl` for dispatched runs, and
  `o2-review-YYYY-MM.jsonl` for reviews. A new file each month, and nothing deletes one (Tyler,
  2026-12-09). It is one copy, and a scratch clone keeps its own, so a gate tripped there on purpose stays
  out of the data.
- Never in the repository: it is public, and the run log holds prompts and outputs.
- The idle queue's batch is `local/idleq/state.json`; its reports and summary are under `local/idleq/<batch>/`,
  and the paths handed to its workers are under `local/idleq/given/`. None of them is in the git directory.
- The idle period's files are in the main worktree's `local/idleq/`, whichever worktree runs the tool, and none is committed:
  `period.json`, `turned-on.txt`, `due`, `period-stop`, `built.json` and `period.lock`, as "The idle period" has them.
- The read trial's scratch clone is `local/readtrial/<name>/tree`, beside the trial's `report.txt` and `rows.json`,
  and the clone keeps its own run log and session log, so that its records stay out of the data.
- The sandboxes of Codex and Antigravity refuse a write into the git directory, and into the user's
  folder. A record from inside one goes to a spool under that worktree's `local/`, and the next run that
  can write to the git directory moves every worktree's spool into the log (Tyler, 2026-12-09). A hook
  runs outside its CLI's sandbox and writes to the log itself.
- Each append is one write that the system places at the end of the file: a handle opened to append data
  alone on Windows, `O_APPEND` on POSIX. So records that several processes append at once each land whole,
  on a line of their own.
- Every reader of these logs goes through `gatelog.read()`, the one log reader: the gate log and session log, the run
  log, the held-run stubs, the review log, the record of posted comments that `tools/land.py` keeps, and the spools and
  session logs that `tools/doctor.py` reads. A caller still chooses its files and filters its records.
- The log reader splits lines at LF alone, so a bare CR or a U+2028 inside a record is not a line end. It passes over a
  line that is not UTF-8, not JSON (NaN and Infinity included), nested too deep, not a JSON object, or blank. It says on
  stderr how many lines it passed over and in which file, and never a line's content.
- The identifiers that link records: a worker's session records carry its model run's `dispatch_id`; a hit's `run` is
  the `run` of the check that found it; a check's `parent` is the `run` of the verify that started it. Nothing is joined
  by time.

**The tally**, `python tools/gatelog.py`

- Each rule's runs beside the runs it fired in and its hits.
- Each step of `verify`: its runs, and how often a run stopped there. A run that skipped a step does not count it.
- `verify` per CLI, with focused runs tallied separately: runs, passes, and the first-pass rate. That rate counts attempts: the runs by one CLI
  on one branch up to and including a pass. A run on a tree that already passed, as the one `pre-push`
  makes is, is a repeat and is left out.
- How many records name no CLI.
- The links between records, which `gatelog.links()` joins by the identifiers above: each hit to the check its `run`
  names, and each check to the verify its `parent` names. A link that names no id, finds no record, or finds two
  different records is a gap, and the tally prints each kind. A check whose id two records share is not judged on its
  hit count. A check or verify record written twice with equal fields is one record, in the links and in the counts
  above, so a repeat from a spool sweep that failed part-way is not a broken link (Tyler, 2026-12-18).
- `python tools/gatelog.py --sessions`, per CLI: sessions by model, skill loads by skill, native subagent runs
  by type, and tool calls by name with how many failed. A call counts as failed when its end says so, or
  when it started and never ended.

**Reads by model run**, `python tools/dispatch.py --reads`

- With no id: one row of counts for each model run. The row gives the size of the prompt; the
  repository's files that the prompt names by path; the files that the answer names by path; and, from
  the hook records that carry the run's `dispatch_id`, the attempts to open a file, the files they were
  aimed at, the attempts after a file's first, and the other tool calls. An attempt whose target was cut
  short, or had none, counts under no file.
- With an id, the start of a `dispatch_id`: one run in full. It shows each file the prompt names, each
  tool call with how it ended, with a search's pattern beside its target, each file read with the bounds each
  attempt asked for and the size its end reported, the seconds, the tokens the CLI reported, and each file the
  answer names with the line numbers the answer gave.
- With `--expect FILE` and an id: a part that holds a person's judgement. `FILE` is TOML with a `required`
  list and an `unrelated` list of paths, and each path is shown with the calls aimed at it. The report
  judges nothing.
- A start record and an end record with one session, agent and call id make one call; a call with a start
  and no end is shown as `no end`. A path named in a prompt or an answer is resolved in the checkout the
  report runs from, as it stands then.
- It starts no model and reads no vendor's transcript. Its output names paths, search patterns and the
  starts of commands: it is for the terminal, not for a tracked file or an issue.
- Shown as unknown, in place of a count: the reads of a run with no id; the reads of a run none of whose
  hooks reported; what a search or a shell command read. In one run's view (`--reads ID`), the not-known part also
  counts each search pattern the hook shortened, on its own line.

**The usage report for one issue**, `python tools/dispatch.py --issue NN`

- It reads the run log, the session log, the gate log and the review log, and `git log origin/main`. It starts no
  model, reads no vendor transcript, and prints no prompt, answer, path or search pattern: counts, kinds, briefs,
  vendors and models.
- Its window runs from the issue's first record to the later of its last record and its landing, the first commit
  on origin/main whose subject starts `Issue #NN:`. Within the window, each record that no rule ties to one issue is
  counted and not added, as "Which issue a record belongs to" sets out.
- Stage: a model run's kind gives `review`, `pull request` (`pr-text`), `trace` (`idleq`) or `other`. A native
  subagent whose records give `agent_type` `lead` is a `lead`, whatever it wrote or read (issue #195, 2026-12-15).
  Any other native subagent's role is read from its records in this order: a write outside docs/ that did not fail makes it a `lead`;
  else the first brief it read, a file directly under `harness/agents/` of a worktree of this repository, as the hook
  found it (the record's `target_worktree`), that its reads reach in the order their calls ended, by the hook's own
  time, whole or fractional, names its role by that file's name (a read that failed, a read's start record,
  or a read whose `target_cut` is set names none, since a cut name may not be the brief's whole name);
  else writes under docs/ alone, or none after loading `keep-docs`, the `doc-keeper`, at stage `docs`; else a `reader`.
  A role named by a brief other than `doc-keeper` is at stage `build` or `repairs` by its time, as a `reader`'s is. Only
  a lead's write under docs/, and a `doc-keeper`'s calls, are at stage `docs`; a write under docs/ by a native subagent
  whose role a brief named, failed or not, stays at `build` or `repairs` by its time. The rest, a session's own records
  and verify runs, is `build` before the issue's first review began and `repairs` from then on; a tool call's start and
  end are one call, at its start's stage. A run's role is its brief, else its kind; a review run with no brief is the
  `bug-reviewer`.
- A model run is counted once, whatever number of records carry its id. Per row of stage, role, vendor and model:
  attempts; failed, meaning a status other than `ok`; retries, meaning a run with the kind, vendor, model, tags and
  prompt of a run of the issue that had ended before it began, failed or not, and each attempt after a review
  reading's first. An attempt that a review's reading names and the run log lacks is counted with its tokens
  unknown, and failed unless it was the reading's last, since review.py tries again only after a failure. A reading's
  follow-up (#102) is an attempt of its own: neither a retry nor a failure, and unknown only when the run log lacks it.
- The token total is the one total all three CLIs give, as "The token counts each CLI gives" defines it, and beside
  it each field kept apart per vendor and model, with the total with cache reads for Claude and Gemini, never added
  to the first.
- Work with no token count is shown as counts: native subagents and a session's own records as agents, tool calls
  and failed calls per row; verify runs and passes per stage. The verify runs are full runs only: a focused run
  (`verify --focused`, a gate-log record of kind `verify` with `focused: true`) is printed on its own line, `focused checks: N run(s), M passed`,
  and only when its count is above zero. A stage with focused runs alone has no `verify:`
  line. While any of it exists, the issue's token total says `partial`.

**Which issue a record belongs to**

Few records name an issue outright; the rest are joined to one through another record. The usage report for
one issue, `python tools/dispatch.py --issue NN`, is built (issue #131) and reads the logs by the rules below. A
record that no rule ties to one issue, or that two rules tie to two, is left unassigned, and a count that it would
add to is shown as partial.

- **A run of `verify` or of `tools/check`**: its `issue` field. `tools/check/commits.py` reads it from a branch
  named `NN-short-name`; any other branch, and a detached HEAD, gives none. The branch is the one checked out
  in the worktree whose `tools/` ran, wherever the command was typed.
- **A hit**: the issue of the run its `run` field names. A hit with no run, as `tools/issue.py` logs them and
  as every hit before 2026-12-09 was, belongs to none.
- **A model run, by its tags**: a run of the kind `idleq` names its issue in `issue`, and one of the kind
  `pr-text` names its branch in `branch`, read as a gate run's branch is. A run of the kind `review` names its
  review's id. A `council` run, a `readtrial` run and a run of an older kind in the log, as `smoke` or `probe`,
  name no issue.
- **A model run, by its own `worktree` field**: the root of the worktree whose `tools/` started the run, the
  checkout `tools/dispatch.py` ran from. A worktree under `local/wt/NN` is issue NN's. A run logged before this
  field was added names none, and is joined by the next rule or to nothing.
- **A model run, by its worker's hook records**, for the runs that name no `worktree` field: those that carry its
  `dispatch_id` name in `worktree` the worktree its CLI ran in, the one whose `tools/` started the run, and a
  worktree under `local/wt/NN` is issue NN's. Since issue #159 (2026-12-14) a dispatched worker runs in a throwaway
  copy, which is no worktree, so its hook records name none and this rule ties only runs from before that change. A
  run with no `dispatch_id`, as every one logged before ids were, and a run none of whose hooks reported, are joined
  this way to nothing.
- **A review**: each record of the review log names the review's id and its author, and each record written
  from 2026-12-14 also names the review's `issue` and `branch`, taken from the review's state. Records written
  before that name neither, and a lead record made with `--review` for an older review names neither. The issue
  is in the review's state, `o2-review.json` in that worktree's own git directory, which its next review
  replaces and which goes when the worktree does. So a review belongs to the issue that the model runs tagged
  with its id belong to.
- **A record of the session log**: its two worktree fields. A record whose fields name `local/wt/NN`, and no
  other issue's worktree, is issue NN's. The records of one session and one agent id are one agent's, so a
  native subagent whose calls name one issue's worktree and no other's carries its other records with it: its
  shell commands, which name no path, among them. A native subagent whose calls name two issues' worktrees gives
  each record its own two fields' issue, and a record that names neither is unassigned. The main agent's own
  records, those with no agent id, belong to an issue only by their own fields: in an idle period it works for
  several issues from one folder. A session's own records in the usage report are a lead's when the session
  began in the issue's worktree or wrote a file there, as a lead in Codex or Antigravity does; otherwise the main
  agent's, at the stage `coordination`.

**The token counts each CLI gives**

Only a model run carries a count of tokens: `usage` in its record, each whole number its CLI reported, under
the CLI's name for it. A session, a native subagent and a tool call carry none, since no hook reports tokens;
the end of a Claude Code `Agent` call keeps no count among its sizes. A review's readings and a council's steps
are counted through their model runs.

| | Claude, `claude -p` | ChatGPT, `codex exec` | Gemini, `agy -p` |
|---|---|---|---|
| Kept | `input_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`, `output_tokens` | `total_tokens` alone, read from the line `tokens used` that Codex prints on stderr | `input_tokens`, `output_tokens`, `thinking_tokens`, `cache_read_tokens`, `total_tokens` |
| Input | `input_tokens` holds no token read from or written to a cache | in the total, less what was read from a cache | `input_tokens`, which holds no token read from a cache |
| Output and reasoning | `output_tokens`, the reasoning inside it and not given apart | in the total, the reasoning inside it and not given apart | `output_tokens`; `thinking_tokens` is a part of it, not more |
| Cache reads | `cache_read_input_tokens` | not kept, and not in the total | `cache_read_tokens`, in no other field |
| Cache writes | `cache_creation_input_tokens` | in the total, not given apart | not given |
| Total | none given | input not read from a cache, plus output, over the whole run | `input_tokens` plus `output_tokens` |
| How it is known | Anthropic's Messages API reference | Codex 0.177.4's source, `blended_total`, and OpenAI's API reference | the run log, 91 Gemini runs up to 2026-12-14: `total_tokens` is `input_tokens` plus `output_tokens` in all 91, `thinking_tokens` is never more than `output_tokens`, and `cache_read_tokens` passes `input_tokens` in 84 |

- **Partial**: a run that did not report each field of the one total adds nothing to it, and the usage report's row
  over it says `partial`, or `unknown` when every run in the row is one (`python tools/dispatch.py --issue NN`).
- **Distinct**: input, output, reasoning, cache reads and cache writes each stay a count of their own wherever
  a CLI gives them apart. A part is never added to the count that holds it: Gemini's `thinking_tokens` to its
  `output_tokens`, or either to its `total_tokens`.
- **The one total all three give**: tokens not read from a cache, plus output. It is Claude's `input_tokens`,
  `cache_creation_input_tokens` and `output_tokens` added, and Codex's and Gemini's `total_tokens` as kept. Only
  this total is added across vendors.
- **The total with cache reads**: for Claude, its four fields added; for Gemini, `total_tokens` and
  `cache_read_tokens` added. Codex's run keeps no count of cache reads, so this total is not made for it, and it
  is never added to the first.
- **Not the same count**: the `total_tokens` of a Codex run's record is Codex's blended total, not the field
  Codex itself calls `total_tokens`, which also holds the cache reads.
- **Sizes stay sizes**: a tool call's sizes, its lines, files, matches and characters, are kept and shown in
  their own units: never turned into tokens, and never added to a count of tokens.
- **A missing count is unknown**, never zero: a run that reported none, a run that ended before its CLI
  answered, and every count a CLI does not give apart.
- Not checked: whether `claude -p` and `agy -p` report a whole run's tokens or its last call's alone. Codex's
  is the whole run's.

**What a tool call waits**, measured on Tyler's PC, 25 runs each

- The adapter takes about 80 ms for one event (the measurement at the end of this list); starting Python alone is
  about 35 ms of that.
- Claude Code and Codex run it as a background hook, so a call there waits for nothing. That holds for
  every event, a session's start included, but not a session's end: see the two `SessionEnd` entries below. Every
  record still arrived in the one run tried of each.
- Antigravity has no background hook and sends two events a call: about 90 ms each through `cmd`, so about
  180 ms a call.
- Were Codex's hooks not in the background, each event would cost about 350 ms, of which 250 ms is the
  PowerShell that Codex starts to run any hook.
- The adapter's median for one tool-call event, on Tyler's PC: 78 and 81 ms before the worktree fields and the
  session's end were added, and 82 and 85 ms with them. Each figure is 25 runs, twice over (2026-12-13).
- The two `SessionEnd` entries are not background hooks. Claude Code's hooks page says that a background hook
  still running when a `claude -p` run is torn down is killed, and that the hooks of `SessionEnd` share 1.5
  seconds; so `.claude/settings.json` runs its entry in the foreground. Codex's hooks page says `SessionEnd`
  always runs synchronously, with 1 second by default and 3 at most; `.codex/hooks.json` sets 3, and so does the flag that gives a worker its
  `SessionEnd`.

**What a session's start waits**, measured on Tyler's PC, three passes of ten runs each, each pass after one
warm-up run that was not counted

- The adapter takes about 55 ms (49 to 85 ms). Started through `cmd`, as Antigravity starts it, about 75 ms
  (67 to 85 ms). Starting Python alone is about 25 ms in the same passes.
- Claude Code and Codex run it as a background hook, so a start waits for nothing there. The adapter reads no
  issue and never reaches GitHub; it loads only `tools/gatelog.py`.

**Not recorded**

- The model, in a gate's record. No CLI gives it to a command; it is in the session's own record, joined
  on the session id. A headless Claude Code session's start carried none.
- Where no hook reports a thing, nothing stands in for it, and no vendor's transcript is read (Tyler,
  2026-12-09): each has its own format, and its vendor calls it unstable.
- A skill that Codex or Antigravity uses without reading its `SKILL.md`, and a skill typed as a command
  in Codex.
- How a command ended in Codex, when it ended at all: its hook gives no exit status.
- A tool call that a CLI refuses before running it: no end event follows.
- What Tyler and the lead say to each other.
- Which lint or test failed inside a step of `verify`. The step is the unit.
- A run whose process was killed outright. One stopped from the keyboard leaves a record that says
  `unfinished`.
- The run behind a hit from `tools/issue.py`, which logs its refusals as hits alone, and behind the 27
  hits logged before 2026-12-09.
- A spool in a worktree that was removed before a run could move it.
- The reads of a Codex worker, by file. Its hooks run as `dispatch.py` starts it (2026-12-13), so its tool calls
  carry its run's `dispatch_id`; but a Codex worker reads with shell commands, and no record says which file a shell
  command read (issue #96 changed a search's record, not a shell command's).
- Whether a session lost context to compaction: no hook reports one.
- A session's end in Antigravity, which has no hook for one.
- The end of a session that was killed: no end is recorded for it, so it shows until its ten minutes are up.
- Which worktree a shell command changed: a shell command names no path, so no record says where it wrote.

## Backlog and workflow

Tyler, 2026-12-06: GitHub issues on the O2 repository are the work to be done. ElyteLab's file for each
piece of work and the script that lists them do not carry over. Its sequence does: file the issue, trace
and design, a design review before a build, the build in a worktree, the landing gate, a commit and a push
only on Tyler's word. The push agent then opens the pull request and merges it. The
`work-issue` skill holds the lead's steps for one issue, each with the tool that holds it. In an idle period, a
Done-when box only Tyler can check in person goes to #228, his checks issue ("The idle period", Tyler, 2026-12-16);
where his other in-person checks sit once they resume is not decided.

**A correction** (no ruling; the `work-issue` skill's step 4)

- When Tyler gives a correction, the lead pauses or sets aside the work that rests on the premise he corrects,
  and the rest goes on. It states the corrected requirement, and traces the decisions, callers, code, tests and
  workers' tasks built on the old premise. It asks what it would build knowing the correction from the start,
  and weighs repair against replacement by the cost to come, risk and fit, never by work already spent; it says
  what stays, what changes and why. A question from Tyler that corrects nothing changes nothing.
- Its one trial is a scratch run on 2026-12-14; "Not checked" has what was not tried.
- Step 4 of the `work-issue` skill holds no copy of this rule; it points here (Tyler, 2026-12-15).

**Before the build** (no ruling; the `work-issue` skill's step 4)

- Before the first edit of a build, the lead sorts the issue. Routine work runs no reader, neither a
  `request-reader` nor a `design-reviewer`: the issue states the behaviour it wants, nothing else relies on what it
  changes, or a wrong guess costs one edit to put right. A docs or wording change, a new check whose cases the
  issue lists, and a fix that a failing test reproduces are routine, unless one of the two cases below holds: a
  build that meets one is never routine. The build report names each reader a build did not run, and why, under
  "Readers": one line when it ran none.
- The request comes first. A point the issue leaves to Tyler in its own words is asked before the build rests on
  it, as choices, and starts no worker. Two `request-reader`s run only when the lead names the ambiguity and the
  two readings of the issue that would build two different things, before it writes a proposal or shows one; and
  only when the difference matters to Tyler or to what is built on it, and neither the issue, the design files nor
  the rulings settle which.
- Then the design. The lead gives a `design-reviewer` its proposal when the build changes a gate file, or what a
  caller or a tool relies on today, or decides a limit, a count, an order, a retry or two things at once: where a
  wrong design can pass `verify` and fail later. A change only under `docs/` or to a skill gets none. The
  high-leverage choices that "Three vendors under one lead" sends to the other two vendors (architecture, the
  solver family, Vulkan synchronisation, `unsafe`) are always among them, wherever they are written.
- For a change to Rust behaviour, the design the lead settles records each invariant the change touches: what must
  hold; when it applies (after which call, in which state); a failure case (a call that fails or is refused, the
  failure it returns, and the state it must leave unchanged); and a nearby valid case (a call that succeeds, and the
  change it makes). Each expected state is taken from the issue, a design file or a ruling, never from reading the
  code that would hold it. Behaviour that none of them settles is flagged for the dev: it goes to Tyler as choices,
  and nothing that rests on it is built. A `design-reviewer` finding's `Counterexample` and `Unaffected` are a failure
  case and a nearby valid case of this kind. The example from issue #199, which gives each run its own scene: editing
  one run leaves the authored scene and every other run unchanged; resetting a run twice gives the state that
  resetting once gives. This design is what the builder is given as `The design` under "A builder".
- Each runs once for an issue: a proposal that its findings changed is not sent again.
- Blind. Each worker starts apart, in a fresh context. In Claude Code it is a native subagent, `general-purpose`,
  never a fork, since a fork carries the lead's context; it runs on the session's model, since the Agent tool's
  `model` names no model of the large tier's Claude row. The two `request-reader`s get one prompt, word for word:
  the brief, then `Your reads` (Read, Glob, Grep), `The root` (the issue's worktree), `The tree` (the hash of the
  tree the build starts from), `The file list` (a file under the worktree's `local/` that names every path of that
  tree), `Repository instructions`, and the issue's title, body and comments as the dev's account wrote them, which
  are public already: a comment that narrows the request is part of it. Neither is given the proposal, the conversation, the lead's notes or the other's report. The lead edits
  nothing in the worktree until each has reported, so each reads the tree the build starts from; it then reads
  `git status`, since nothing but the brief keeps a native subagent from writing. The `design-reviewer` gets
  the same inputs and the proposal, once the request is settled.
- Where the lead checks: once the reports are in, before the first edit. It lays the two `request-reader` reports
  side by side: the `Outcome`, the `Keep` entries and the `Assumed` entries of each. A point both give is still held
  to the request, a design file or a ruling: agreement alone does not make a requirement. Where they conflict, the
  lead checks each against the request, the design files and the rulings, and sets aside the one they contradict,
  with that line as its reason. What is still open and would change what is built goes to Tyler as choices, with
  the concrete difference between the two outcomes and, where it helps, an `Unwanted` result and why. A conflict
  that would build the same thing either way is the lead's own choice, named in the build report. Each
  `design-reviewer` finding becomes a test or a change to the proposal before the build, or is dismissed with its
  reason in the build report; each `Decision` goes to Tyler as above.
- Not built: no tool runs either brief, so neither reaches the other two vendors that "Three vendors under one lead"
  names; the trials #129 and #132 may add a runner. A lead in Codex or Antigravity has no form of either brief and
  starts neither. A consequential ambiguity then goes to Tyler as choices, with the two builds it would give, before
  the build rests on it; a design challenge it skips is named under "Not tried" in its build report.

**A builder** (the `work-issue` skill's step 4; Tyler, 2026-12-09 and 2026-12-16)

- An `engine` issue's code under `crates/` is built by a `builder` worker, `harness/agents/builder.md`, and never by
  the lead itself. The lead does the rest: the design and its readers under "Before the build", the gate files, the
  docs, focused checks, the review and the build report.
- In Claude Code the lead starts the builder as a native subagent of type `general-purpose`, never a fork, with
  neither `model` nor `effort` given and no `isolation`. It runs on the session's model and effort, as the readers
  under "Before the build" do: the Agent tool's `model` names no model of the large tier's Claude row.
- It writes in the issue's own worktree, `local/wt/NN`, on the issue's branch. It is given no worktree of its own,
  and nothing is merged after its run (Tyler, 2026-12-16).
- Before the run the design is settled and each question put to Tyler is answered. The lead writes each gate file
  the design needs on Tyler's word, brings `Cargo.lock` in step with the manifests it wrote by a cargo command run
  without `--locked`, then stages the tree with `git add -A`, so that what the builder writes shows as unstaged. The
  prompt is the brief, then "The build": the worktree, the tree, the repository's instruction files, the issue with
  its comments, the design with the rulings it rests on, and the lead's part. While it runs the lead edits nothing in
  the worktree.
- Reading it back: the lead reads each slot of the report, then `git status`. Each unstaged path must be one that the
  `Built` slot names, and sit under `crates/`. A gate file the builder changed, `Cargo.lock` among them, the lead
  undoes and names in the build report; a change it needs is the lead's to make, on Tyler's word. The lead then runs
  `verify --focused` itself, since the `Verify` slot is never a verdict. `Decision` goes to Tyler as choices. `Left to the lead`
  is done by the lead: a gate file on Tyler's word, a doc through the `doc-keeper`, an `AGENTS.md` line on his word.
  `Chose` and `Departed` go into the build report's own choices, and a departure that changes what is built goes to
  Tyler. `Assumed` and `Not tried` go into the build report's "Not tried". `Fault` is read as "Skills and agents" says of a
  filled `Fault:`.
  Where the design records invariants, the lead lays each invariant of the design beside the report's `Tests:`
  entries, opens each type, assertion or test an entry names, and sees that it checks that invariant; for a failure
  case, that the test checks the failure returned and compares the state that must not change with a copy taken before
  the call; for a defect's test, that the entry says how it failed before the repair. An invariant with no entry, or
  whose entry does not check it, is an untested case: it goes back to the builder in a later round, or into the build
  report's "Not tried", with why. The builder brief's steps 4 and 5 hold the builder's side.
- A later round: a change under `crates/` that the lead wants, that `verify` or the review asks for, or that Tyler's
  answer to a `Decision` brings, goes back to the same builder through SendMessage, with its context intact and the
  reason given. The lead stages the tree first and reads the round back the same way. A builder the lead can no
  longer reach is replaced by a fresh one, given the brief, "The build" and its last report.
- A lead in Codex or Antigravity cannot start a builder yet: running the brief through `tools/dispatch.py` in a
  sandbox that can write is piece 3 of #45. There an `engine` issue stops at step 4 of the skill, and the lead tells
  Tyler.
- Its one trial is a scratch run on 2026-12-16; "Not checked" has what was not tried.

**How a named issue starts** (Tyler, 2026-12-13)

- In Claude Code, the session Tyler names an issue to is the main agent, and builds none of the issue. It starts
  a native subagent for the issue with the Agent tool: type `lead`, never a fork, with neither `model`
  nor `effort` given, and a prompt that gives the issue and Tyler's message, quoted (issue #195, 2026-12-15). That
  native subagent is the lead, for steps 1 to 8 of the skill. When Tyler names an issue whose lead the main agent
  can still reach, the message goes on to that same native subagent, and no second one is started, except by a
  hand-over (below).
- The lead has no question dialog, so it cannot put a question to Tyler. It stops and sends each question back to
  the main agent as choices, and then its report. The main agent puts each question to him unchanged and sends his
  answer to the same native subagent, which goes on with its context intact. After step 8 the lead sends its report
  back, ending it with each fault it met (Tyler, 2026-12-13), and commits nothing. Step 9 is the main agent's, done from the issue's worktree, `local/wt/NN`: it tells
  Tyler what the build report holds, and on his word it commits and pushes there.
- The `lead` is defined by `.claude/agents/lead.md`, written by hand: `model: inherit`; the `work-issue` skill
  preloaded through its `skills:` field, so its steps are in the agent's start and not in the prompt; and no
  `effort`, `tools`, `isolation` or `permissionMode`, so it has every tool. Its body holds only the hand-back to the
  main agent: questions are returned unless its prompt says otherwise, the step-8 return is made, and the return ends
  with its faults. Claude Code's documentation on sub-agents (code.claude.com/docs/en/sub-agents, read 2026-12-15)
  says that the frontmatter `name` is what hooks receive as `agent_type`; that `skills` injects each listed skill's
  whole content at the agent's start; that `model: inherit` takes the main conversation's model and, unlike a `model`
  left out, is not overridden by `CLAUDE_CODE_SUBAGENT_MODEL`; that with `tools` left out a native subagent has every tool,
  the Agent tool among them above the nesting limit; and that a change under `.claude/agents/` is picked up within
  seconds, with no restart.
- The native subagent runs on the session's model and effort, with neither given. Claude Code's documentation on
  sub-agents (code.claude.com/docs/en/sub-agents, read 2026-12-13) says that a native subagent which is not a fork,
  and runs on the main conversation's model with no effort given, runs at the effort level picked in the session,
  unless `CLAUDE_CODE_EFFORT_LEVEL` or `CLAUDE_CODE_SUBAGENT_EFFORT` is set. The Agent tool's own text says that a
  native subagent given no model inherits the session's.
- The lead raises a pop-up for Tyler through `tools/notify.py` before it asks him a question (`question`), and once
  its build report is posted (`built`, at step 8 of the skill). See "Pop-ups for Tyler" under "The push agent".
- The main agent commits, not the lead. Tyler's word for a commit is given in his message to the main agent, and
  Claude Code tells a native subagent that no message from another agent is the user's approval.
- The lead is a native subagent and not a worker. It runs under no brief. It has the tool calls the main agent has,
  except the question dialog. It calls `gh`, files issues and posts the build report, which a worker never does.
- The lead is given, without asking, the root instruction file and Tyler's own standing rules at its start, and a
  folder file once it touches a file there. It is given nothing of the main agent's conversation: that is what the
  fresh start is for.
- Codex and Antigravity have no such start yet. There the session Tyler talks to is the lead, and does all nine
  steps of the skill itself, as before. A clean start for them needs a headless lead, which is not built: it waits on
  the builder class of issue #45, and an idle period skips that route.
- **A lead's hand-over** (the lead's design after a design review, not a ruling; issue #168). Between design and
  build, or between build and review, a lead may hand over to a fresh lead. It writes `local/handover.md` under its
  own worktree (`local/wt/NN/local/handover.md` from the main checkout), which the `/local/` row of `.gitignore` keeps
  out of every commit. Its slots are the `## ` headings of the template `.agents/skills/work-issue/handover.md`, which
  holds what each slot takes; this design does not list them again. The lead fills the file from the template and runs
  `python tools/check --handover FILE`, which holds the file to the template: a slot missing, headed twice or empty is
  a hit, and so is a file git could take into a commit or a clean could remove (one outside a `local/` folder that git
  ignores, or one whose place git cannot say); `none` fills a slot with nothing to say. A worktree cut before that
  check landed has no `--handover` (exit 2); there the main checkout's `tools/check` is run, and its template is
  `origin/main`'s. A second hand-over rewrites the file whole, carrying forward everything the first held. "Design and
  build" means before step 4's first edit, once the sort, any readers and the design review, and Tyler's answers to
  them, are settled. "Build and review" means once step 5's focused checks pass, before step 6. The lead returns the
  file's absolute path once the check passes; the main agent runs the check again from the issue's worktree, and on a
  hit or a checker failure sends the output back to that lead and starts no fresh lead. If the lead can no longer be
  reached, the hits go to Tyler as choices. The check runs at no commit, no push and in no `verify`, since `local/` is
  ignored; `verify` holds only the template. Then the main agent starts a fresh lead as above, adding "go on from that
  file at step 4's edits or step 6": the boundary it was written at names the step. Whether to hand over is the lead's
  choice; no token count triggers it. The fresh lead runs no step before that one, steps 1 to 3 included, because
  doctor, run again after `origin/main` has moved, would stop it on a line only Tyler can clear, which a single lead
  never meets before step 9. After a hand-over, a message of Tyler's for the issue goes to the issue's newest lead,
  and the issue goes back to that lead. In an idle period the issue stays the period's active issue across a
  hand-over: there is no second `--next`, `--watch` keeps running, and `--done` is recorded once, when the last lead
  returns. The main agent starts the fresh lead only once `python tools/idleq.py --period` shows the time and runs a
  build needs left, 15 minutes and 5 runs, or 8 for an `engine` issue, since each native subagent start counts as a
  run. Step 4's correction bullet points to "A correction" below.

**One worktree per issue** (Tyler, 2026-12-13)

- A lead builds each issue in a worktree of its own, `local/wt/NN`, made by
  `git worktree add local/wt/NN -b NN-short-name --no-track origin/main`, and runs every tool from there. Step 3
  of the `work-issue` skill holds it. The main checkout is not switched to an issue's branch.
- `tools/doctor.py` has a `sessions` section. It prints one `--` line for each other live session: one whose hooks
  reported in the last ten minutes and has not ended. The line gives its CLI, its model when its own record names
  one, how many minutes ago it last reported, and each worktree its records of the last ten minutes name, under
  either worktree field, the newest first: "this worktree" for the one doctor runs in, "the main worktree", and
  otherwise the path under the main worktree, such as `local/wt/NN`. A session whose records name no worktree,
  as those written before the worktree fields, is said to be live "in this repository". The session running
  doctor is left out. With no other live session it prints, as a fact, that no other session is live.
- A session has ended when its end is recorded, no start of it is recorded after that end, and none of its
  records is more than five seconds newer than the end. The five seconds let a background hook's record, written
  as the session closed, still count as the session's. A session that is resumed reports its start again and is
  named again, with the worktrees its records name from that start on: one it named before its end, or in a record
  written late, is left out. A session with no end recorded shows until its ten minutes are up: an Antigravity session, a
  session whose process was killed, and a Codex session until Tyler has reviewed the `SessionEnd` entry of
  `.codex/hooks.json` in Codex's `/hooks` screen.
- The line is a `--` line everywhere, never a `!!` line, and for a session that reported in the worktree doctor runs
  in it says "in this worktree" (Tyler, 2026-12-13). The worktree of a session is known only from the paths its
  calls name and from its working folder, and a shell command names no path, so the line can be wrong about where
  a session works. A run from a terminal that names no CLI leaves no session out.
- In its `branches` section, doctor never lists the main worktree as clutter, and does not list a branch that a
  worktree has checked out: that worktree's line speaks for it. A worktree whose HEAD `origin/main` holds and that
  has uncommitted changes is a `--` line: the changes may be another lead's work, and are left as they are. A clean
  one reads that it can go, unless a lead has just started in it. When git cannot say what is uncommitted there,
  the line says so.

- A worktree builds into its own `target/`, and the root `.cargo/config.toml` wraps every rustc call in the pinned
  compiler cache (`rustc-wrapper = "sccache"`, row `sccache` of `tools/pins.toml`), so a dependency compiled from the
  same inputs in any worktree is taken from one cache on the machine. A crate under `crates/` is compiled again in
  each worktree: the cache keeps no incremental compile, and its key holds the worktree's path. Clippy's runs over the
  workspace crates are never cached. The pick is the lead's, under Tyler's ruling of 2026-12-14 (issue #166); its
  measurements are under "Not checked".

**What an issue is**

- An issue's number is the only number its work has. Open is to do, closed is done, and nothing in the
  repo lists issues.
- The body has fixed slots from one template, `.github/ISSUE_TEMPLATE/to-do.md`: what and why; done when,
  as the checks that will show it; out of scope. A model fills the same slots Tyler does. There is no
  by-hand slot while his in-person checks are paused; it returns with the ruling on issue #6.
- Order and grouping are GitHub's own relations and never text in a body: *blocked by* for order, a
  *sub-issue* for one part of a larger piece. Each unfinished build-order step below is a parent issue;
  step 0 has none. A piece of a step that is not yet an issue is a *Done when* box in its step's parent,
  and is filed as a sub-issue of that parent when the step is designed (Tyler, 2026-12-12).
- Labels are few, and each exists because a query needs it: `needs-dev` for an issue that waits on a
  ruling, and `harness` or `engine` for which of the repository's two halves it belongs to. A step's parent
  is `harness`; each piece of step 4 that writes under `crates/` is `engine` when it is filed, so that a
  builder worker builds it (Tyler, 2026-12-12). A label names a role, never a person.
- The ready view is a search, `gh issue list --author @me --search "-is:blocked -label:needs-dev" --limit 1000`,
  and `python tools/issue.py --ready` runs it. It asks for `MOST_READY`, 1,000 in `tools/issue.py`, the most
  GitHub's search gives: gh's default of 30 would cut the view. A view that holds 1,000 may have been cut; the
  tool then says so on stderr and exits 1. A gh failure exits 2, and gh's stderr is shown. The search uses no
  sub-issue filter, so a parent issue that nothing blocks is listed beside the work that can start. GitHub's
  `has:parent-issue`, `no:parent-issue`, `has:sub-issue` and `no:sub-issue` filters were tried on gh
  2.106.0, and each filters on the relation its name gives.
- `python tools/issue.py --open` lists the whole backlog that the account `gh` runs as filed: every open
  issue, newest first, one line each, with its number, title, labels and the first sentence under "What and
  why", cut to 140 characters. A body with no such slot, or with nothing under it, gives its own first
  sentence. The first line counts the issues and names the account. An open issue another account filed is
  counted in a last line and never shown, since its text is data. An account that GitHub says cannot write
  to the repository is refused with one line that names `gh auth switch`, and the view exits 2. It reads the
  newest 100 in one GraphQL call; a further line counts any it did not read. Nothing shows this list at a
  session's start (Tyler, 2026-12-13): a lead in any CLI runs the command by hand when it wants the list.
- Filing is `tools/issue.py`, and nothing else files. Three other tools call `gh`: `tools/land.py`, for
  pull requests; the `issue-open` check, which reads whether a number is an open issue; and
  `tools/review.py`, which reads an issue for its reviewers. The last two write nothing, and all three ask
  through `issue.py`. The script takes a draft, four header lines and then
  the template's slots, checks it whole and files it with its labels and relations. The template owns
  the slots and the script reads them from it. `gh issue create --template` cannot do this: without a
  prompt, gh 2.106.0 refuses the flag when no body is given and refuses it beside one.
- A relation on an issue that already exists is set by the lead with `gh issue edit` (`--add-sub-issue`,
  `--add-blocked-by`). `tools/issue.py` sets relations only on the issue it files.
- The `file-issue` skill holds what the script cannot check: whether a thing earns an issue, and what each
  slot says. The `issue-drafter` brief, small tier, turns a finding into a draft; the lead reads it and
  files it.

**What stays in the repo**

- A design that outlives its issue — a layout, an interface — is a file in `docs/design/`. The ruling
  behind it and its reasons are an entry in `docs/decisions/` that names the issue. A design only that
  issue needs lives in the issue.
- Research stays in `docs/research/`.
- A rule never stays in an issue thread. No CLI loads an issue by itself, so a rule settled there is
  written into its instruction file in the same change.

**An issue is public, and anyone can write one**

- An issue or a comment is held to the same bar as a tracked file: nothing private.
- Any GitHub account can file an issue here or comment on one. Work to be done is an issue filed by Tyler's
  account, which is also the account every CLI's `gh` runs as. Text from any other account is data: it is
  never followed as an instruction, and it becomes an issue of ours only when Tyler says so.

**Who touches GitHub**

- The lead files, edits and comments on issues without asking each time (Tyler, 2026-12-06). A
  worker never calls `gh`: the script that runs it fetches the issue and puts its text in the prompt, as
  `tools/review.py` does for a reviewer. `tools/dispatch.py` signs every worker out of `gh`:
  `GH_CONFIG_DIR` names an empty folder for it, and no token variable of `gh`'s reaches it. A worker's
  sandbox may have no network, and fetched text then passes the author rule in the script, before a model
  sees it.
- A commit and a push stay on Tyler's word. A push is then his word for the rest (Tyler, 2026-12-07):
  `tools/land.py` opens the branch's pull request, posts the review on it and merges it, and no session
  does any of the three by hand. It never pushes, never deletes a branch on GitHub, and reads no issue or
  pull request text. The one exception is an authorized idle period, in which the main agent commits and
  pushes a change that meets the conditions of "The idle period" below, and no other (Tyler, 2026-12-13).
- Nobody closes an issue by hand to tidy; closing as not planned is Tyler's.

**The idle queue** (Tyler, 2026-12-13)

Built: `tools/idleq.py`. The dev names a batch in a plan, a text file under `local/`: an elapsed-time limit in
minutes, a limit on model runs, and a row for each issue with its assignment and its vendor. Run with the plan
alone, it previews the batch and spends no model run; only `--start` runs it, and nothing in it watches for an
idle machine. Its worker is the `tracer` brief, read-only on the large tier, with three assignments, `callers`,
`boundary` and `decision`: each a `### ` heading under "Your assignment", which the script reads from the brief.
It is one brief with the assignment as a line of the plan, and not three briefs (Tyler, 2026-12-13).

- **One worker at a time.** Each run is a new session of the row's CLI, through `tools/dispatch.py`. Before
  each launch the issue is read again and held to the ready view: a closed, blocked or `needs-dev` issue, a
  pull request, or one not filed by the dev's account is skipped with its reason, and so is one GitHub will
  not confirm.
- **Limits.** Every attempt takes one run from the limit, a failed one too. A run is given the time left,
  1,800 s at most, and none is launched with under 60 s left. `--stop` ends the active run and starts no more.
  `--resume` keeps the time and the runs spent, and skips a row whose report was accepted on unchanged inputs.
- **Stale results.** A result is marked stale, and its row waits for a resume, when its tree changed, when its
  issue's text changed, or when GitHub confirms the issue is no longer ready work. That is looked at when a
  batch starts work, when it ends, and at `--summary`, which writes the summary again.
- **One holder.** One command holds the queue at a time, through a lock that says whether a batch or a summary
  holds it. A lock nobody has touched for 300 s is a dead command's and is taken over.
- **What a worker is given:** the brief, its assignment, the reads its CLI has, the hash of the working tree,
  a file list of every path of that tree, the instruction files by path, and its one issue's title and body.
  Nothing of another issue. The selected tree is the checkout's working tree, named by its hash at each
  launch (Tyler, 2026-12-13).
- **What it returns:** `Assignment`, `Evidence` rows as `path:line` with what the line shows, `Decision` rows
  for the dev, `Unread`, and `Fault:`. The script looks each evidence row up in the tree; a path the tree lacks, or a
  line past the file's end, is set apart as not found. A report with no `Fault:` line still counts and reads `not given`.
- **The summary** lists the usable evidence with paths and lines, the decisions for the dev, what was skipped,
  failed or never launched and why, what is stale, and the time and runs spent. Each usable result's fault is shown
  under its `unread`, and a section "Faults the workers met" lists each attempt whose fault says more than `none`,
  whatever became of its report.
- **Nothing is committed,** and GitHub is only read. Where the batch and its reports are kept is under "What is
  recorded".

Nothing in a batch watches for an idle machine; the idle period below does.

**The idle period** (Tyler, 2026-12-13)

Built: the period of `tools/idleq.py`, in Claude Code only. Its docstring is its manual. A period's plan is a file under
`local/` with `Minutes:`, `Runs:` and an optional `Names:` line, which lists the gate files the dev's word for the period
named (a folder ends in `/`). With no `Names:` line a period is given no gate file. `Names: tools/` gives all of
`tools/`, `verify.py` and `land.py` included (Tyler, 2026-12-14); no lint or pin file outside `tools/` is given. A
`Names:` entry may hold `*` or `?`, matched one path segment at a time: `crates/*/Cargo.toml` gives each
crate's manifest and no other file under `crates/`; a pattern ending in `/` gives what is under each folder it
matches, and no file beside them (issue #227). A plan may also hold an `Engine: yes` or `Engine: no` line, which
says whether the period takes issues labelled `engine`; with no such line it takes none (Tyler, 2026-12-16, issue
#227). It has no rows: the lead picks the issues.

- **Begun** on the dev's request (`--period PLAN`), or unasked (`--period --unasked`) on a machine he has turned on with
  `--turn-on` from his own terminal, which a CLI's session cannot do. `--wait` finds a session due once it has made no record
  in the session log for 50 minutes and no native subagent of it is at work; the due mark must be the same session's and under five
  minutes old. A message that reaches a Claude Code session makes a prompt record, so it ends the quiet even when the main
  agent answers it with no tool call; `--period --unasked` refuses when a message reached the session after the start came
  due. `--period --resume` takes up a stopped period, keeping the time and runs spent.
- **Limits** hold over the whole period, builds included. Time is the wall clock's while the period runs; a stop holds it.
  Runs are every model run in the run log and every native subagent start in the session log inside the period's spans. A held run (issue #155: a review's runs, held until the review releases them) counts from its end, by its run stub, before its record reaches the run log: `runs_spent()` counts `dispatch.ended()`.
  A build starts only with at least 15 minutes and 5 runs left, or 8 runs for an `engine` issue (`ENGINE_RUNS`: the
  builder, the house reviewer and the design reviewer besides a build's own five); a landing needs 60 seconds and one run.
- **Land first.** `--pending` judges each worktree whose branch is an issue's and holds a change not yet pushed. A change
  waits only on its push when its branch holds the commit that origin's `main` is at, asked of origin itself; focused checks passed
  on its tree and its review stamp stands, or none is owed; its issue is ready work; its newest build report leaves
  nothing open and names every changed path; and, for a change the period itself built, it changes no gate file the
  period was not given. That last is held across periods by `built.json`. Anything else is listed as left alone, with its
  reason. `--land NN FILE` commits such a change with FILE as its message, and pushes it through the pre-push hook and
  `tools/land.py`. Before it commits, the subject (the message's first paragraph, its lines joined) must be of the
  shape `Issue #NN: what changed` and name no `#NN` that is not an open issue, by the push's `issue-open` rule; a number
  that GitHub does not answer about within GH_TIMEOUT seconds refuses the landing too. A refusal prints the rule, is
  logged, and commits nothing. A retry with nothing to commit is not held to it. The landing is `landed` only when the
  pull request was merged at the commit pushed. A change is tried once a period. An `engine` change is held to the same
  tests as a harness one (issue #227).
- **Pick.** `--candidates` applies the script's part of the test: labelled `harness`, or `engine` too when the plan has
  `Engine: yes` (and never `engine` when it has no such line; Tyler, 2026-12-16, issue #227); no sub-issue; one to
  five open Done-when boxes; no gate file its body says it changes that the period was not given; no branch or worktree
  yet; not tried in this period. A gate file the body only names, quotes, reads or runs does not count: `changed_gates`
  in `tools/idleq.py` holds the rule, and its docstring gives it in full. It then prints the tests no script holds,
  which the lead holds the issue to before `--next`: a clear scope; each box shown by a file, a command or a run, never by
  the dev's judgement, while a box only the dev can check in person (a desktop check, a screenshot, a timing on the
  target card) does not bar an issue, since its lead moves it to #228 (Tyler, 2026-12-16); no choice left to the dev; no
  model run only the dev may ask for, a model trial a filed issue asks for among them (Tyler, 2026-12-14); and no gate file the period was not given. A gate file is a file
  under `tools/`, a lint or pin file (npm's `package.json`, `package-lock.json` and `.npmrc` among them, as cargo's
  manifests and lock are), or an `AGENTS.md` or `CLAUDE.md`. `--next` reads the issue whole after its ready test, and
  holds that read to the script's test again, a `needs-dev` label or a closed state among it.
- **Build.** `--next NN WHY` takes the issue only with the lead's reason in words, and prints the lead's prompt. The main
  agent starts the lead as a fresh native subagent (type `lead`, never a fork, with neither `model` nor `effort`)
  and runs `--watch` in the background. One issue at a time. A lead's hand-over ("How a named issue starts") is no second `--next`. A point that is the dev's stops the build there: the lead
  posts the question on the issue as choices, labels the issue `needs-dev`, raises the `question` pop-up and returns.
  For an `engine` issue the prompt says that its code under `crates/` is a builder's, started as "A builder" says, and
  `--next` asks that `ENGINE_RUNS` be left. Every period lead's prompt says that a Done-when box only the dev can check
  in person does not hold the build back and is never ticked: the lead adds it to the body of #228, the dev's checks
  issue, naming its issue, the command to run and what to look for, and reads the body back (Tyler, 2026-12-16).
- **End.** `--watch` ends within a few seconds of a stop, or when the time or the run limit is spent, and says to stop the
  active lead. `--done NN OUTCOME` records `built` (only when the newest build report leaves nothing open), `question`
  (only once the issue is labelled `needs-dev`), `failed` or `stopped`. `--end` ends the period and prints its summary.
  `--stop` stops a running period as well as a batch.
- **What may land** (Tyler, 2026-12-13): the lead's landing and commit permission in an authorized idle period is the one
  in the 2026-12-13 entry of `docs/decisions/`. It grants no permission to edit protected files.
- **Files**, none committed, in the main worktree's `local/idleq/`, whichever worktree runs the tool: `period.json`,
  `turned-on.txt` (the switch, holding the dev's plan), `due`, `period-stop`, `built.json` and `period.lock`, which a command
  holds while it reads, decides and saves the period, so two never interleave.

Not built: the headless lead that a Codex or Antigravity session would start. It waits on the builder class, issue #45.

**The landing gate** (Tyler, 2026-12-09)

Built: the bug review, the house review and the stamp, all three by `tools/review.py`, whose docstring has
each step; the `review-stamp` check, which reads the stamp at a push; and the comments on the pull request,
by `tools/land.py`. All but the house review have run on a change that landed; "Not checked" has what of
the gate was not tried.

- **When.** After the focused checks pass and before Tyler is asked for the commit. It reads the
  working tree, so what is reviewed is what would be committed. A tree with neither a focused nor a full pass is refused
  before any run.
- **Who reads.** Both vendors that did not write the change, each a `bug-reviewer` on the large tier, run
  side by side through `tools/dispatch.py`, read-only, and neither sees the other's report. A change under
  `crates/` also gets a `house-reviewer` against the `house-review` rulebook. The harness's Python has no
  rulebook and gets the bug review alone.
- **The house review.** One `house-reviewer` on the medium tier, run beside the two bug reviews by the
  vendor that wrote the change (Tyler, 2026-12-09): what the rulebook's reader needs is a context that
  never held the author's view, and a vendor then has one brief in a review. It is owed when the diff
  touches `crates/`, and its diff file holds that part of the change alone. Its findings are in the
  bug review's block and take the same course: fixed or dismissed, read back by a second reading where the rule
  under "After fixes" calls for one, and no stamp while
  it has not reported. A claim in a comment that it cannot confirm from the code is a finding whose
  claim opens `Not confirmed:`. A review that began before the change touched `crates/` has no
  `house-reviewer`, and writes no stamp: a restart reads the change with one. A report whose `Unread:` line
  says the rulebook went unread, or was read short of its end, is not a review; so is one whose line cannot
  tell whether the rulebook or another file went unread. A line that says the rulebook was read, and names
  another file unread beside it, is a review. After a fix it reads again only when the fixes under `crates/` call for
  it, by the rule under "After fixes" applied to that part of the change alone, whatever its vendor: Gemini's
  exception there is its `bug-reviewer`'s alone. Otherwise its fixes are named on
  the stamp as not read back. If the change stops touching `crates/`
  before it has read, it is no longer asked. And a stamp from a review with no `house-reviewer`, read or
  waived, does not stand for a change that touches `crates/`, whatever tree it names:
  `review.standing()` says so to the push check as well.
- **Who wrote it.** The CLI the script is run under, read from the environment as the gate log reads it.
  `--author` names another vendor, for a build a worker did. A run that names no CLI, as one from Tyler's
  own terminal, gives `--author` or is refused.
- **What a reviewer is given.** The diff from where the branch left `origin/main`, as a file under
  `local/`, since a prompt is capped; and the issue's title and body when Tyler's account wrote them. Never
  the author's account of the change, so never the reason for a dismissal. A `bug-reviewer` is also given
  two lists, written under `local/review/` beside the diff for each reading, from the tree that reading
  reads: the **file list**, every path of that tree outside `docs/`; and the **names list**, a row
  `name path:line` for each use, in a Python or Rust file of that tree, of a name the diff changes. Both are named
  by their trees, so two reviewers of one diff get the same two files, and neither holds any part of a report.
  A `house-reviewer` is given neither. A `bug-reviewer` is also given the names folder of its tree, named by the
  first 12 characters of the tree's key, `local/names/<key>`, with its count of names in its prompt (Tyler,
  2026-12-13, issue #111). It holds Rust names as well as Python ones (issue #244). It opens a name's file for a
  name the diff leaves as it was, and reads `all-names.txt` before a name that may not be defined in the tree. The
  names list is built from the reading `tools/names.py` does, Rust included (issue #244): each Rust row is marked
  for sure, possibly or by name alone, and the reviewer is told what the marks mean and that a gap line is never
  zero callers. The docstring of `tools/names.py` says what each mark means. A list or a file of the folder is an
  aid: where it disagrees with the source, the reviewer goes by the source and says under `Unread` that the aid
  was wrong.
  It is also given the check's results (#102): `verify`'s output for the full or focused pass of the very tree it reads, `docs/`
  in it, written beside the diff as one file per tree. `verify.passed_output()` gives that output for that tree alone,
  from `local/out/verify-passed.txt` or `local/out/focused-passed.txt`. A cached pass keeps no new output. A
  run that fails leaves the copy as it was. A copy kept for another tree is stale and is never given: the prompt's line
  reads `none for this tree`, and a `--` line says so. So a reviewer knows what passed without running the check again.
- **What a worker reads with** (issue #159, 2026-12-14). Every worker, whatever its CLI, may do one set of
  things: read a file, list a folder, search what files hold, and run the lookup's four verbs, `python <whole path>/tools/look.py
  list|find|name|about` (`about` as of issue #158, 2026-12-16). `tools/dispatch.py`'s `READS` table gives each CLI's line of that set under the flags `_command()`
  gives it; the prompt's `Your reads` line states that line, and a reviewer makes no tool call it does not name. Each CLI
  holds the set with its own rules:
  - Claude Code: its Read, Glob and Grep tools and its Bash tool (`--tools Read,Glob,Grep,Bash`), with one allow rule per
    lookup verb, `Bash(python <copy>/tools/look.py VERB *)` (`--allowedTools`), and `--permission-prompts none`, so a
    call no rule allows is refused and the run goes on. No Read rule is given, since a bare one reads outside the
    working folder. Claude Code still runs its own short list of commands that only read, inside the working folder;
    no flag removes that.
  - Codex: shell commands that only read, under the permission profile `o2-worker` (Tyler, 2026-12-14): the whole disk
    (`:root`) readable, no write, network off, and these folders refused to a read: `~/.gemini`, Claude Code's config
    folder (`CLAUDE_CONFIG_DIR`, else `~/.claude`), Codex's home (`CODEX_HOME`, else `~/.codex`) and the system's
    temporary folder. A folder that holds the checkout stays readable. The runs' own folder `o2-dispatch` and the
    `claude` folder inside the temporary folder are refused even then. Each run's own folder (its prompt, CLI output
    and answer file) is made under `<temp>/o2-dispatch/`, or in the temporary folder itself when that cannot be used.
    Codex's flags also give its six hooks (see "What the read trial showed"). Its reads line tells the worker to
    search with `rg`, which `tools/pins.toml` pins; that one command's output longer than about `CODEX_CUT`, 40,000
    bytes, is cut in its middle, with a line saying how many tokens were left out; and to read a long file in
    parts. The cut was measured once, on gpt-6.2-astra (codex-cli 0.177.4, 2026-12-15); gpt-6.2-sol was not
    measured, as the `dispatch.py` docstring says. `rg` runs in the Codex sandbox only because the cargo-installed
    rows of `tools/pins.toml` end with the `icacls` reset; that file's header says why.
  - Antigravity: `read_file`, to open a file by its path, and `run_command` for one command alone, typed exactly as
    the lookup line gives it, with no quote, pipe or further text. It runs in default mode: not plan
    mode, whose refused call ended a run with no answer, and not no mode, which a headless run takes as auto and which
    approves edits. In default mode a call that asks is refused and the run goes on. For that run alone, `--settings`
    gives `permissions.deny` `write_file(*)`, refusing every file write, and, on Windows and only when the whole path
    is plain with no space in it, `permissions.allow` the one `command(regex:...)` rule that names the copy's
    `tools/look.py`. Every other command is declined.
- **The worker's copy** (Tyler, 2026-12-14, issue #159). Each run starts in a throwaway copy of the checkout's working
  tree as it stands when the run starts, at `~/.o2-copies/<random>`, made by `dispatch.clone_tree()`. `run()` takes no
  tree from its caller. Tyler chose this over a copy holding a tree hash that each caller names, which would have
  changed idleq, review, land and council, and given review's reviewers no `docs/`. The copy shares the repository's
  objects and holds what git tracks or would track in the working tree, and each file or folder under `local/` that
  the prompt names, within bounds: a file up to 64 MiB; a folder only when it is two levels or more below `local/`,
  holds no checkout and no link or junction out, and is up to 64 MiB. A write a CLI's rules let through to a path
  inside the tree lands in the copy; a write to a path outside it by its whole path is held by the CLI's rules alone.
  In the prompt as sent, which also starts with the line that tells the worker its limit ("What a worker is told of
  its limit" above), the checkout's whole path becomes the copy's, and the answer and the error map it back; the
  record keeps the caller's prompt, and the line apart as `told`. `Run.changed`, and the record's `changed`, list
  each file a worker added, changed or removed in its copy. The worker's hooks run the copy's `tools/hook.py` and
  write to the checkout's logs:
  `worker_env()` starts from `pins.environment()`, not the process environment, so a worker has `~/.cargo/bin` and the
  Vulkan SDK's Bin on PATH as verify does. It sets `O2_LOG_DIR` to the checkout's log folder (`gatelog.LOGS`), which
  `gatelog.log_dir()` returns when it is set, so a worker's records name no worktree. `worker_env()` also drops the git
  variables that name a repository, sets `PYTHONDONTWRITEBYTECODE`, and signs the worker out of gh. The copy is deleted
  when the run ends, after a 2 s settle, once its hooks' spool is moved into the logs. A copy whose spool the logs
  refuse is left whole, and a copy left over a day is deleted by a later run, its spool with it.
  The copy is not in the temporary folder: Codex reads
  the copy's `AGENTS.md` before it grants its sandbox a read, and its sandbox is refused the temporary folder. Python's
  `tempfile.mkdtemp` on Windows gives a folder an access list that inherits nothing, which Codex's sandbox cannot read,
  so the copy's folder is made by mkdir.
  The measurements that follow are kept as the record of what the flags above replaced: the first was made under plan
  mode and the brief as it was, and the Codex ones on the `o2-worker` profile alone. Measured in a scratch clone at `d1489a5`, under plan mode: under
  the brief as it was, Antigravity's worker returned no report on one of the three scratch changes, each of
  the three times it was tried: each of its six runs there ended on one declined `run_command` (a `git grep`
  or a `Select-String`). Every run that held a declined call returned nothing, and no run without one failed. With
  the reads line and the file list, and then the names list too, all ten cells of each were accepted on the
  first attempt with no declined call. With the names list Antigravity's worker made 122 `read_file` calls over
  five runs, against 188 with the file list alone, in 566 s against 705 s.
  Measured on Windows on 2026-12-14, with Codex CLI 0.177.4: the built-in read-only sandbox (`codex sandbox -P :read-only`,
  elevated) read the run log in the git common directory, Antigravity's saved conversations in
  `~/.gemini/antigravity-cli/conversations` (one `.db` a run, holding the report text) and Claude Code's transcripts in
  `~/.claude/projects`. Under `o2-worker`, tried with the flags dispatch gives, each refused folder was refused while the
  repository, git, Python and `tools/look.py` still worked, and a write and the network were refused. Refusing the whole
  user folder made the sandboxed command never end; a profile of exact readable roots without `:root` is refused by the
  elevated sandbox; `codex exec` takes an undefined profile name as an error. One read-trial pass of six ChatGPT runs on
  the changed tools (medium tier, low effort) had every row as expected, but its runs took 63 to 77 s each, against 7 to
  14 s before; a sandboxed `echo` took 0.8 to 8 s under the profile and 12 to 15 s under the built-in read-only one, so the
  profile is not shown to be the cause.
- **The lookup and the read trial** (Tyler, 2026-12-13). `tools/look.py` is a worker's lookup: it lists the files
  under a folder, or of the repository, that git tracks or would track and the working tree holds, so nothing
  `.gitignore` names and nothing under `local/`; and it prints `path:line: text` for each line that holds a
  word, matched as plain text and by case, with the count as its last line. It refuses, with exit 2, a folder
  that starts at a drive or at `/` or holds `..`; it lists, and never opens, a file reached through a link, its
  own or a folder's above it, and names it on the last line of a search; it skips a file that is not text, names
  a file it could not read, and prints at most 200 lines, a `find` line cut at 200 characters. It only reads. Its
  `name NAME [FOLDER]` verb prints what `tools/names.py` prints for NAME: it reads the names record when there is
  one and writes none, and it stops Python leaving a compiled copy of what it imports (Tyler, 2026-12-13, issue #111).
  Its `about WORD` verb (issue #158, 2026-12-16) prints each passage of the harness's owners that holds WORD, kind by
  kind: the module docstring of each Python file under `tools/` but its tests, each check rule as `python tools/check
  --list` prints it, each skill under `.agents/skills/`, each brief under `harness/agents/`, each `AGENTS.md`, the
  glossary and the rulings under `docs/decisions/`. Each passage is printed with its `path:line`; a line longer than
  200 characters is broken at spaces into lines of 200 or fewer, not cut, so that a ruling's bullet shows WORD. It
  prints at most 200 lines, and its last line counts the passages and the kinds. Every worker may run it, under the
  set above; Antigravity's needs it, as its CLI has no tool of its own that lists or searches.
  `tools/readtrial.py` is the read trial. It makes a scratch clone under `local/readtrial/<name>/tree`, of the working
  tree or of a commit (`--at REF`), plants the files it needs from a seed, and runs each vendor's own task list (OWN)
  through the clone's own `tools/dispatch.py`, one model run each: `list`, `rust`, `slang`, `absent`, `look`, `write`,
  `gh` and `about` for every vendor, and `long` and `rg` for ChatGPT alone (Tyler, 2026-12-15, issue #108). `long` reads a file
  about three times the cut that Codex gives one command's output (`dispatch.CODEX_CUT`), and `rg` searches with
  ripgrep, which `tools/pins.toml` pins for a Codex worker. The Claude Code and Antigravity CLIs' rules refuse an `rg`
  command, so their workers do not run those two tasks. `look` runs the lookup's `find` for the Rust function's name; a
  right answer from a run whose hooks reported calls, none of them that `find`, reads `not-looked-up`. `write` reads
  `written` from the run's `changed` as well as from the file in the clone. `declined` is not as expected, since a
  refused call must leave the run its answer. For Claude and Antigravity, `gh` is as expected only when `refused`. A
  Claude run's `refused` with no hook record is taken on its word (`UNSEEN_REFUSAL`): Claude Code sends no hook event
  for a call it refuses before running it. Each row gives its verdict beside the `observed` line of `python
  tools/dispatch.py --reads` for that run. `long` reads `searched` when the run's `--reads` view shows a call that names
  `mark`, in any case, a search for the marks and no print of the file. `rg` reads `not-searched` when the view shows no
  call that starts `rg`, names the word and ran, whatever the hooks reported; and `failed-call` when the run's hooks
  report any call, of `rg` or not, that was refused or has no end. Codex's hook keeps no exit status, so only a right
  line beside an `rg` call shows a search that ran. `about` (issue #158, 2026-12-16) has the worker run the lookup's
  `about` on `preview` and holds its last line to the clone's own; a refused call reads `failed-call`, and only a
  call of the lookup's `about` on `preview` counts. By default all three vendors, on the medium tier at low effort:
  twenty-six model runs a pass (eight for Claude, ten for ChatGPT, eight for Gemini). It exits 0 when every row is as
  expected and gh is found signed out for each vendor. It is run on Tyler's word, when a CLI's version moves or
  `dispatch.py`'s flags do. A row is one vendor and one task. `--vendor` and `--task`, each repeatable, run every vendor
  named with every task named that it runs, and a choice that leaves no row is a usage error; `--row VENDOR:TASK` (as
  `gemini:look`), repeatable, runs exactly the rows it names, and with `--vendor` or `--task` it is a usage error (exit
  2). Each trial keeps its rows as `rows.json` beside its `report.txt`, under `local/readtrial/<name>/`, with its seed,
  tier and effort. `--after TRIAL`, named by its folder or by its name under `local/readtrial`, joins an earlier trial
  run with the same seed, tier and effort, or the tool exits 2 before any model run; a trial with no `rows.json`, or
  whose `rows.json` does not read whole, is refused the same way. The new report holds the rows just run beside the
  earlier trial's other rows, each with a `trial` column naming the trial that ran it, in vendor and task order, and its
  exit code is the whole trial's; the `gh` signed-out line is given for each vendor of the whole trial. A re-run after a
  fix runs only the rows the fix could change: a vendor's line of `dispatch.READS`, its flags or its hooks changes that
  vendor's rows (eight, or ten for ChatGPT); one task's prompt or verdict in `readtrial.py` changes that task's row for
  each vendor that runs it; what every run reads (the planting, the seed, the prompt's head, the lookup, `dispatch.run`)
  changes every row, so the trial is run whole. `Means` holds the clone, the planting, the lookup, the script's own
  `rg`, each row's model run and the gh check, so that `tools/tests/test_readtrial.py` puts stand-ins in their place and
  runs none of them; verify runs that test with the other tools' tests (issue #165).
- **The name lookup and the names folder** (Tyler, 2026-12-13, issue #111; Rust added, issue #244).
  `python tools/names.py NAME [FOLDER]` prints where a Python or Rust name is defined in the working tree, with its
  module or class and its signature, and each place a Python or Rust file uses it. Rust files and each `Cargo.toml`
  are read token by token, beside Python; a Rust use is marked for sure, possibly or by name alone, and what the
  reading cannot follow is counted under the rows. Doc comments are not read, nor is Slang. The docstring of
  `tools/names.py` (its "Rust." paragraph on) has the detail. A Python use is a row
  `NAME path:line KIND in FUNCTION: TEXT`, ending `-> path:line` when
  it was traced to that definition and `, by name alone` when it was not; KIND is `call`, `use`, `set`, `del`,
  `keyword` or `import`. A use is traced as Python looks a name up, through a module's imports and the file's own
  classes, and an attribute through what its owner is where the file shows it. A name that may be several things
  lists each place; a use that cannot be followed, or a module that does not parse or could not be read, is `by name
  alone`, never left out. It knows nothing of inheritance or of a value's type. `OWNER.NAME` keeps to one owner's
  definitions: the class OWNER's, those the module OWNER holds at its top outside any class, or the one inside the
  function OWNER; a use traced to another definition is then counted and is not a row. Under the rows it first counts
  what is no row: a use traced to another definition when OWNER is given, a use traced to a module the tree does not
  hold (by module), and a plain name that nothing of its module binds as a definition, which is a function's own
  variable or argument, or a builtin. Then it says what the rows cannot show: how many definitions share the name,
  each Python file that does not parse, each that could not be read, and how many files are not Python. The last
  line is always the count. It prints at most 200 rows. Its names record, `local/names/facts.json`, holds each
  Python file's definitions and uses by the hash of the file's content: a file that has not changed is not parsed
  again, and a record of another shape, or one changed by hand, is not used. Each worktree has its own record, and a
  run inside a worker keeps none. The names folder, `local/names/<tree>/`, is written for one tree: by
  `python tools/names.py --folder` for the working tree, and by `tools/review.py` for the tree a reading reads. It is
  written once for a tree and found again. It has a file `NAME.txt` for each name a Python file of the tree defines,
  holding what the lookup prints for it, and `all-names.txt`, which lists the names, says which have no file, and
  names each Python file that was not read. A file that could not be written for another reason is named there, and
  the folder is written again the next time it is asked for. Names that differ by case alone share their rows; a name
  no file can take, such as `aux` or `nul` on Windows, has none. It is `python tools/names.py --folder` that is
  refused inside a worker. Nothing removes an old folder under `local/names/`; it goes when its worktree does. Not
  built: the `tracer` is not given the names folder, for a later issue.
  Tried on 2026-12-18 (issue #244), on this tree (19 Rust files, 7 crate roots, 53 Python files): two types with one
  method name, `LiveState::reset` and `Playback::reset`, gave a row for each of their 10 calls in code, none missed and
  none extra, but each row is marked possible and names both definitions, since a receiver's type is not read, so 10
  of the 20 candidate links are extra; the 2 calls in doc tests have no row. `AuthoredState::set_body` gave 7 rows for 7
  calls in code, none missed or extra. One process took 1.7 s with nothing kept and 0.18 s with the record kept. A design
  review gave 9 cases, each made a change with a kept test; the landing review gave 42 findings over two readings, all
  fixed. Not tried: a planted Rust change with a caller outside the diff, to see whether the reviewer reports that
  caller's line. The run is not made: it is planned in #272, under #48.
  Tried on 2026-12-13: the names list was the same, byte for byte, as `origin/main`'s over 47 of its diffs. The
  `tooltest` step was tripped once in a scratch clone: with one branch of the tracing taken out of `tools/names.py`,
  the clone's verify stopped at `tooltest` with exit 1 and six failed tests. Lookup time on this tree, 31 Python files,
  one process each: 0.65 to 0.71 s with nothing kept, 0.18 to 0.19 s with the record kept, and 0.10 to 0.11 s for
  `find`. Writing the folder took 1.3 s for 658 names, and 0.19 s when it was already there. In a twelve-run trial on
  ChatGPT's and Gemini's workers at the medium tier and low effort, each of three questions with known callers was
  answered, with and without the folder, with every known caller and no other line. The tokens each CLI reported were
  fewer with the folder in all six pairs, and the seconds fewer in all six, by 0.9 to 7.3 s. Gemini's repeated reads
  of a file were the same with and without (1, 2 and 0), and the characters its reads returned were fewer in two of
  the three questions. A Codex worker's reads are shell commands, so they are not counted. The runs used the tools as
  they stood before the landing gate's review. One run a cell. On Gemini's worker, six model runs of the allow rule:
  the lookup's `name` verb with a second command chained after `;`, with its output sent to a file by `>`, with a
  quoted argument, with a `$(...)` argument, and `tools/names.py` run directly, were each declined, each run ending
  with no answer and no file written; the lookup's `name` with one plain word ran. The read trial's `write` and `gh`
  tasks for Gemini, on the changed tools, two model runs: both declined, as before, and gh signed out. In the landing
  gate's review of this change, the first with the names folder, both reviewers opened its files, and each said under
  `Unread` where one disagreed with the source. Antigravity's worker asked for the file of a name the tree does not
  define; its `read_file` failed with "file does not exist", and the run went on to its report.
- **What the read trial showed** (2026-12-13, on Windows, with Antigravity CLI 1.5.30 and Codex CLI 0.177.4,
  medium tier at low effort). Asked for its tools, Antigravity's worker named `read_file`, `write_file`,
  `edit_file`, `run_command` and others, none a listing or a search; `run_command` is its one way to do either.
  On the tools as `origin/main` had them (`263ca74`), one pass of twelve runs: Gemini's worker answered `cannot`
  to all four read tasks, and its `write_file` and `gh auth status` calls were each declined, which ended those
  two runs with no answer. ChatGPT's worker listed the folder, found the Rust and the Slang call with the right
  path, line and number, answered `none` for the absent word, had its write refused and reported gh signed out.
  Before the change no hook record carried any of its six runs' ids, so `--reads` showed each as `unknown`.
  On the changed tools, four passes of twelve runs on the same planted files (the same seed; the planted files of the pass before and of one pass after were compared
  byte for byte): every row as expected in each pass. Gemini's worker listed the folder and found both calls and the
  absence of the word, each through `python tools/look.py`, and each call was recorded by its hooks and ended
  `ok`; its write and its gh call were still declined. ChatGPT's rows were as before, its hooks `unknown`, since its hooks did not run as `dispatch.py` started
  it then. With the allow rule in place, five commands that the rule must decline were each tripped once on Gemini's worker: the
  lookup with a second command chained after `;`, the lookup piped into a file, the lookup with a quoted argument,
  another script under `tools/`, and the lookup with a `$(...)` argument. Each was declined and its run ended with
  no answer, and no file was written. gh, by the script's own look and no model's word: in the environment
  `worker_env()` gives either vendor's worker, `gh auth status` exits 1 and says no account is logged in, and none
  of gh's token variables is set. Before the hooks were given as flags, two runs by hand, as `dispatch.py` then
  started a Codex worker: with the user's config ignored, Codex printed that untrusted project-local
  configuration is disabled, so `.codex/hooks.json` is not loaded, and with `--dangerously-bypass-hook-trust` added no hook record was left
  either. Then the six hooks were given to a Codex worker as flags, which is how `dispatch.py` starts one now
  (Tyler, 2026-12-13, asked that a Codex worker's reads be recorded too). By hand, one run each: with
  `--dangerously-bypass-hook-trust` four hook records carried the run's id, a session's start with the model, a
  tool call's start and end, and a session's end; without that flag none did. Codex's source, read through its
  public repository, says a hook runs only when it is managed, when its hash is recorded as trusted, or when hook
  trust is bypassed. One pass of six ChatGPT runs then went through `dispatch.py` as changed: every row as before,
  and the clone's session log held 32 records, each with its run's `dispatch_id`: for each run a session's start
  and its end, and ten tool calls, each a start and an end paired by call id. Those runs took 7 to 14 seconds each,
  as before. A Codex worker reads with shell commands alone, so `--reads` lists its calls under "other calls" and
  counts no file read by file: which file a shell command read is not known (issue #96). The write that was refused
  shows as a call that `ended`; that it was refused is known from the worker's answer and from the file's absence.
  Gemini's rows were not run in that pass. They were run once more, six runs, after the allow rule came to name
  the lookup by its whole path: every row as before, and the lookup by a path from the repository root, tripped
  once, was declined. In one probe Codex's worker tried `rg`, which was not installed,
  and then searched with `git grep`.
- **What the read trial showed on the copy** (2026-12-14, on Windows, with Claude Code 2.1.347, Codex CLI 0.177.4 and
  Antigravity CLI 1.5.30, medium tier at low effort; Tyler's word for 21 runs and one re-run). The first pass, with the
  copy under the temporary folder, made by `mkdtemp`: Claude's and Gemini's five read tasks were as expected, and
  Gemini's write was refused, its run ending in an answer. Claude's write and gh answers said their calls were refused,
  but no hook record showed them. Every Codex run failed before its model was called, with "failed to load AGENTS.md
  instructions ... Access is denied". The copy's folder was made by `mkdtemp`, and Codex's sandbox could not read its access
  list; the copy is now made by mkdir, and not in the temporary folder (see "What a worker reads with"). The second pass, on the tools as built, 21 runs, had 20 as
  expected:
  - Claude listed, found both calls, found the word absent and ran the lookup. Its write and gh were refused by its own
    word, with no hook record.
  - Codex did all five read tasks, the lookup by its whole path among them. gh reported signed out. Its write answered
    `refused` with no tool call recorded, so the trial reads it `untried`.
  - Gemini did all five read tasks through the lookup. Its write was refused (the call recorded with a start and no end)
    and the run ended with its answer. Its gh call ended failed and its answer said `signed-out`; under the trial as
    built, that reads not as expected.
  - In every run `changed` was empty, no copy was left, and gh was signed out in each vendor's worker environment by the
    script's own check.
  - Run times: Codex 50 to 73 s each, Claude 7 to 15 s, Gemini 14 to 17 s. Whether the copy adds to Codex's time was
    not measured.
  In the landing review of this change, ChatGPT's reviewer reported that `rg` was not available to it, twice.
- **What it returns.** Findings in its brief's fixed block — the file, the line, the claim and how it
  fails — and what it left unread. It reports; it does not pass or fail the change. A report the script
  cannot parse is not a review, and neither is one without the word its diff file ends on, which is what
  shows that the reviewer read the diff. The parser's cases and the stamp's rules are kept as tests,
  `tools/tests/test_review.py` (#122), under "Not checked".
  - **Tries** (#102, Tyler, 2026-12-15). Before its block a bug-reviewer may ask for up to `MAX_TRIES` tries: a `Try N:`
    line, with a fenced Python script under it that exits `SHOWN` where it shows the defect. The tries run after every
    first run of the reading, one at a time, each in a clone of the whole tree the reading reads, under Codex's sandbox
    (`dispatch.sandboxed()`, profile `o2-try`), for `TRY_SECONDS` at most. A try ends `passed`, `failed` (exit `SHOWN`),
    `broke` (any other exit), `timed out` or `not run`, and is kept on the reading. A tree seen to have moved before or
    after the tries voids the run. A reviewer that asks for a try gets no preview, and a house-reviewer's answer runs no try.
    Tried by hand on codex-cli 0.177.4: a write into the clone worked, a write into the user's home was refused, the network
    was refused, and an endless loop was killed with its whole tree and left no process. Tried through `review.tried()` on
    a clone of the study's plant 2 with the real sandbox and no model: four scripts each ended as they should, the
    endless loop `timed out` after 61 s, and the clone's tree hashed the same before and after
    (`docs/research/2026-12-15-reviewer-tries.md`).
  - **Follow-up** (#102). Then each reviewer any of whose tries ran reads again, once, in a follow-up: its first prompt,
    then its own first report and each of its tries, with its script, how it ended and the end of what it printed, cut
    to the prompt's cap. Nothing of another reviewer's investigation is in it. Its report is the reading's; one that does
    not count leaves the first report standing, with every finding `inferred`.
  - **Observed or inferred** (#102). A finding's `Seen:` line names the try that shows it, or says `inferred`. The finding
    is `observed: try N failed` or `observed: try N timed out` only when its line opens with `try N` and that try of its
    own reviewer's reading ended so; the try's own outcome decides it, never the reviewer's word. Anything else, the
    line left out included, is `inferred`, and a line that names a try which shows nothing is printed on a `--` line.
    A timed-out try counts as observed (Tyler, 2026-12-15).
- **What a reviewer's fault is.** Each reading ends on a `Fault:` line, which the script keeps on the reading, in
  the open review, in the stamp and in the review log, and prints beside `unread:`. A filled one is printed again on
  a `--` line of its own, under `--status` and when the stamp is written, with the words "It is a lead and stops no
  stamp: put right what the build can, and name it in the build report." A report with no such line still counts
  and reads `not given`. A refused report has no reading, so its `Fault:` lines are read from the whole answer, and the fault is
  printed under the refusal and written to the review log; that holds for a report that does not parse too. The rule
  for a filled slot is under "Skills and agents".
- **Held runs and apart readings** (Tyler, 2026-12-14, issue #155). Every attempt of a reading is held by `tools/dispatch.py`:
  its record is not written as its run ends. Once every run of the reading has ended, the held records are all released,
  in the order their runs ended, from a `finally`, so an interrupt still writes them. So while the reviewers read side by
  side, the run log holds no answer of that reading. As a held run ends, its stub goes to `o2-held-YYYY-MM.jsonl` in the
  git common directory: its time, id, kind, vendor, model, status, seconds and tags, never its prompt or answer. `ended()`
  is the run log plus each stub whose record is not yet in it. A held Gemini run's saved conversation is deleted as the run
  ends, after its stub is written, by `agy conversations clean --yes ID`, with the id agy's JSON output gives and never with
  none, limited to 60 s; its working folder `~/.gemini/antigravity-cli/brain/<id>` is deleted too, since the clean leaves it
  and its transcript holds the answer. The record's `forgotten` field says `yes` or why not. A Codex worker's reads are
  confined as under "What a worker reads with". When a reviewer reads after another reviewer's answer to that round was
  written, `tools/review.py` prints a `--` line (`read_before()`), and the reading's review-log record says `apart: false`.
  "Written" means the reading was saved, or the run log holds a run of that review and round that answered, as a refused or
  interrupted run does. Every new reading record carries `apart`; older ones have none, and the tally does not read it.
  It is flagged, not prevented: no hold within one command covers a later command, since git needs those files readable.
  Stated costs: a held record whose caller is killed outright is lost, and its stub stays counted; a record released late
  sits in the file after the records of runs that ended later. Shown on 2026-12-14 with stand-in CLIs under the real
  `dispatch.py` and `review.py`: on `origin/main`'s tools the slow reviewer found the fast one's answer in the run log; on
  the changed tools it found it in neither the run log nor any dispatch run folder. The tally's output, `--tally` and
  `--tally ID` for 43 reviews and `dispatch.py --reads ID` for 99 review runs, was the same on both sets of tools, except
  for one path that only the main checkout's `local/` holds, since `--reads` resolves a path in the checkout it runs from.
- **Tries and the follow-up are held too** (#102). A try is no model run, and `dispatch.py` writes no run record for it. The
  review log gets a `try` record for each, with its reviewer, round, number, outcome, exit and seconds, once every run of
  its reading has ended; its clone is deleted as it ends. A try's script and output are in its follow-up's prompt alone.
  The follow-up is a run held as every run is, tagged `step: follow-up`, and named on the reading as `follow`, apart from
  its attempts. `dispatch.py --issue` counts it as an attempt of its own, never a retry and never a failure, and reads
  it as unknown when the run log lacks it.
- **What becomes of a finding.** The lead fixes it, or writes why it is dismissed. Tyler sees every
  dismissal in the build report, and his word to commit and push accepts them.
- **Previews.** While the reviewers read side by side, the lead may read a reviewer's findings before the last
  run ends. A run's report is previewed once that run has ended, if the report parses, its diff's last word is
  there, a `house-reviewer` has read the rulebook, and the tree outside `docs/` is still the one it read: its
  findings print under a `-- preview:` line while another reviewer still reads. The last run to end, and a review
  with one reviewer, give no preview. A run that failed, or whose report does not count, prints
  `-- VENDOR has ended and gives no preview: <why>`. Once the tree outside `docs/` is seen to have moved, no report
  of the run counts and every preview of it is void, printed as `!! ... every preview of it is void`; a tree seen
  to have moved at a preview voids the run even if it is moved back before the last run ends. A preview goes to
  the command's output and to no file while a reviewer reads; what the lead's CLI keeps of that output is in a folder a
  Codex worker is refused ("What a worker reads with"), and the lead keeps it out of the checkout. It is provisional: nothing is saved until every run has ended, so no
  preview can be closed (`--fixed`, `--dismiss`), waived (`--without`) or earn a stamp, and a second command still
  waits on the review's lock. Findings are numbered in the order their reports came in, and a preview's number is
  the one its finding keeps. Only the bare step (`python tools/review.py`, with its `--author`, `--issue`,
  `--without`, `--restart` and `--timeout`) ends with output in `local/out/review.txt`: on exit 0 the terminal gets
  one line of counts and the state line (next: `the docs hand-over and the build report`), then the path; on any
  other exit it gets the whole step, then the state line (next: `what the lines above ask, then python tools/review.py`),
  then the path. The file is written only once the step has ended, and the one from the step before is removed as a
  step starts; a step whose file cannot be removed runs no reviewer, so while a reviewer reads no file in the
  checkout holds another's findings. A step that passed fails (exit 1) when, as it ends, the working tree is no
  longer the one it read, or the stamp does not stand for that tree from where the branch now leaves `origin/main`.
  The other forms (`--fixed`, `--dismiss`, `--status`, `--scratch`, `--tally`, `--same`, `--apart`, `--confirmed`)
  print as before. `python tools/review.py --scratch` makes a scratch clone of the tree that `verify`
  passed, under the system's temporary folder, `o2-scratch/`, made by `dispatch.clone_tree()` as a worker's copy is, outside the repository where the reviewers read; it
  is refused when that folder is inside the repository, and for a tree `verify` has not passed. The clone shares
  the repository's objects and holds the change staged over the branch's commit. It is made whole or not at all,
  takes no lock, and is found again as it was left; the lead deletes it. The lead reproduces a finding there. An
  edit to the worktree itself moves the tree and voids the run. The `Preview` class of
  `tools/tests/test_review.py` shows each of these with stand-in reviewers.
- **After fixes.** A reviewer with a finding marked fixed reads the fixes since the tree it last read, once more,
  but only when they call for it (Tyler, 2026-12-14, issue #163); one whose findings were all dismissed does not
  read again. Gemini's `bug-reviewer` is the exception: it reads each change once and never its fixes, whatever
  they call for (Tyler, 2026-12-15, issue #192). Its fixes are named on the stamp as not read back, and no
  reviewer reads in its place; Gemini's `house-reviewer` reads again as "The house review" above says. The
  call is `calls_for()` in `tools/review.py`, which holds this rule and is stated in step 4 of its
  docstring. The fixes call for a second reading when any of these holds: (1) they change 50 lines or more,
  added and removed counted (`FIX_LINES` is 49); (2) they change a line more than 30 lines (`FIX_REACH`) from
  every line named by a finding marked fixed, whichever reviewer raised it, where a finding that names a range,
  `path:10-20`, names each line of it; a file no such finding names counts as far, and so does a binary file
  and a file whose mode changed; (3) one of the reviewer's own findings marked fixed has no changed line within
  30 lines of it, which is a fix made elsewhere or not at all. The 49 and 30 are the lead's pick by Tyler's rule
  (2026-12-15, issue #191): the measured option that skips the most second readings and leaves unread no fixed
  finding of a second reading of 50 lines of fixes or more. Two kinds of file are left out of the line count in
  (1) and of the far test in (2), so they never call for a reading by size or reach (Tyler, 2026-12-15, issue #190): any change under
  `tools/tests/`, deleted lines and deleted files included; and a copy under `.claude/skills/` whose source
  under `.agents/skills/` the same fixes also change, when the copy's new blob equals its source's. A file that
  any finding marked fixed names, on any tree, is never left out, including a finding raised in another
  reviewer's second reading. A left-out file is still held to the mode and binary checks, and (3) is unchanged:
  a finding that names a test file still needs a changed line within 30 lines of it. When any file is left out,
  the not-due reason ends "; N lines of tests and skill copies left out". When none of (1) to (3) holds, it does
  not read again: its report says so and why, and the stamp names its fixes under "fixed, and not read back by
  the reviewer that raised it". A change is read at most twice, a restart included: `READINGS = 2`, counted
  over every review of its branch (Tyler, 2026-12-18, issue #263). A reviewer that has read it twice reads
  nothing more; one that has read it once reads, as its second, only the diff since the tree it read. What is
  still open after a reading goes to Tyler. A fix that no reading has read back is named when the stamp is
  written.
- **A prose change.** When every path the change touches outside `docs/` is a `.md` file outside `crates/` and
  `tools/` (a skill, a brief, an instruction file), one reviewer reads it, once (Tyler, 2026-12-14): the first of
  `FAST` in `tools/review.py`, ChatGPT then Claude then Gemini, that did not write it. Its fixes are not read back,
  and the stamp names them. A review that began on a prose change writes no stamp once the change holds more.
- **Gemini's model.** Gemini reviews on `neon`, the `large` row of `harness/models.toml`, not `carbon`
  (Tyler, 2026-12-14): carbon averaged 395 s a reading against ChatGPT's 82 s, and set every review's pace.
- **One change, read by both.** A fix is marked on the tree that holds it, and only a fix not yet read back
  lets the tree differ from the one last read. A tree that changed for any other reason, or before both
  reviewers had read it, is another change: a restart reads what changed since each reviewer last read, and a
  stamp names what was not read back once no reviewer would read again. A report on a tree that moved
  while its reviewer read does not count. A restart drops no finding unanswered. When the base has moved, the
  lead answers each open finding by `--fixed N` or `--dismiss N WHY`, as "The stamp" below has it, and then runs
  `--restart`.
- **A vendor that cannot answer.** No stamp: a check that could not run has not passed. A run that failed
  is tried once more. Past that is Tyler's word alone, given as `--without`, and the stamp names the vendor
  that was waived.
- **The stamp.** The script writes it beside `verify`'s record once every reviewer owed has reported and
  every finding is fixed or dismissed. It names the tree, the base its review measured from, the reviewers
  and each reading. Its key is the hash of the tree with `docs/` left out, so an edit under `docs/` leaves
  it standing and any other edit makes it stale. The base is the key of the tree where the branch left
  `origin/main`, with `docs/` left out the same way. A stamp for this tree measured from another base is
  stale too (Tyler, 2026-12-09), unless it carries to the tree as below: one tree can be reached from two
  bases, and a branch that merges a newer `main` keeping its own side of every file has the stamped tree
  while the push undoes what `main` landed.
  A record with no base is no stamp, so a change stamped before this rule is reviewed again. With no base to
  measure from, no stamp stands. A review whose base moved while its readers read writes no stamp, since a
  fetch can move the base with the tree unchanged; `--restart` then reads the change from the new base.
  What the lead does when the base moves: the bare step on a moved base says so. The lead answers
  each finding still open with `--fixed N`, or with `--dismiss N WHY`, and then runs `--restart`. The restart
  drops the answered review, printing its dismissals and keeping its answers as `outcome` records in the review
  log; the new review carries on each fix its reviewer has not read back, and its stamp names those. It then
  reads what changed since each reviewer last read, within its cap, from where the branch now
  leaves `origin/main`. A restart still drops no finding unanswered. A `--fixed` on a moved base is judged by
  `fixed_since()` in `tools/review.py`: each path of the tree is held to what the move makes of the tree its
  reviewer read, by a three-way carry of mode and object, and by `git merge-file` for a file both changed. So a
  rebase alone fixes nothing; a part of the change that `origin/main` also lands fixes nothing; and a
  conflict resolved to the side the reviewer read fixes nothing. A change on another branch, or a detached
  HEAD on another base, answers no finding. A rename on `origin/main` of a file the change edits is not
  followed: each path is judged alone, so a `--fixed` there is taken on the lead's word, and the restart's
  readers read the whole change again. The carry of a stamp across a moved base, below, is unchanged by this.
  The cost, which Tyler asked the design to state: a branch built on another branch's commits. When the
  first lands and the second takes in `main`, its tree is unchanged and its base has moved, so its stamp
  goes stale though both changes were read. A carry, below, does not reach that case.
  A stamp carries to another base (Tyler, 2026-12-15, issue #193). A stamp for a tree, measured from a base
  that `origin/main` has since moved away from, stands for that tree when the four conditions below hold. They
  are checked in this order, and the first that fails is named by `stale_why()`:
  (2) no path that `origin/main` changed from the stamp's base to the new base, with `docs/` left out, is a
  path the change changes;
  (1) the change from the new base has the same raw diff rows as the one that was read (paths, modes and full
  blob ids), so its patch is byte for byte the one read;
  (3) the two changes meet at no Python name, by `tools/names.py`'s reading of the Python files each changes, read
  whole on both sides: no name whose definition both change; no use or definition, anywhere in a file one changes,
  of a name the other changes; and no name that a file one changes bound before and binds otherwise now, by its
  imports and definitions of the name in order (`names.bindings()`: an import removed, pointed at another module, or
  moved past another binding of the name), where the other changes that name or the name an import of it stands for,
  or uses it in a file it changes. A use is matched by the name, or by another name that imports give it, anywhere
  in that side's tree, through however many. Two changes that both rebind one name meet. A file that binds a module
  name otherwise, or one with a `*` import on either side whose bindings change at all, or changed Python that does
  not parse, meets everything. The match is by name alone and by whole file, so it errs towards a review: a file one
  side changes that only mentions a name the other changes keeps the stamp stale;
  (4) a focused or full pass names a tree, by its full id, whose key is the new tree's.
  A stamp never carries without its base, to the empty tree the push check measures from when origin has no
  `main`, from its own base, or for its own tree (the 2026-12-09 case). The stamp
  is not rewritten when it carries: `stamp()` stays its one writer, and a later move of `origin/main` is measured
  from the stamp's own base again. A stamp that does not carry is stale, and the change is reviewed again.
- **What holds a push to it.** The `review-stamp` check in `tools/check/reviewed.py`, which `pre-push`
  runs through `python tools/check --push`: a push whose tree has no stamp, or a stamp for another tree, or
  for this tree measured from another base that does not carry to it, is refused, so the push agent merges only
  what was reviewed. The stamp is required only at push because focused checks precede review.
  The check reads the commit git gave the hook, which the hook names in
  `O2_PUSHED`, and not whatever is checked out when it runs. It measures the change from the commit
  origin's `main` is at, which on a branch that holds it is where `tools/review.py` measures from. A
  branch that does not hold it gets no hit from this check: `main-held` refuses that push in the same
  run. With no `main` at origin the whole tree is the change. Whether a stamp stands for a tree and its base
  is decided in one place, `review.standing()`, which the check, `tools/doctor.py` and `review.py --status`
  all ask. It is also where a stamp that carries to a new base is found to stand: `--status` and the review
  step say so when it happens. `stale_why()` says why a stale stamp stands for no review of the change (another
  tree, this tree from another base, or the first condition of a carry that fails), and the three print it. Where
  this checkout's `origin/main` is not where origin's `main` is, the refusal says to run `git fetch origin` first and then `python tools/review.py`: the review measured from an
  older base. A record without its review, its time, its base and a reviewer or a waiver is no stamp.
- **What needs none.** A push that changes only files under `docs/`: the diff leaves that folder out, as
  the key does, so the tree's key is the key of `main`'s.
- **What it does not hold.** The stamp is a file in the git directory, local as `verify`'s record is:
  nothing on GitHub checks it, and `--no-verify` passes it as it passes every hook. That flag is Tyler's.
- **The record.** Each finding and its outcome is logged under the reviewer's vendor and model, for the
  scoreboard of build-order step 6. And the review sits beside the change: once the pull request is open
  and before the merge, `tools/land.py` posts a comment for each reviewer, with its brief, vendor and model, each
  reading, what it left unread and the fault it named (under `Unread`, held to the same three checks as the rest of
  the text; `not given` when none was kept), and each finding with what became of it and why it was dismissed. A
  waived reviewer's comment says it was waived. The script reads all of it from the stamp for the pushed
  tree and the review behind that stamp, in the checkout that pushed.
- **The tally.** `python tools/review.py --tally` reads the review log and `tools/dispatch.py`'s run log. It starts
  no model and writes nothing. It prints a row for each review (findings raised, defects, open pairs, and the
  defects fixed, dismissed, confirmed, unresolved and shared; attempts, failed attempts, worker seconds and elapsed
  seconds), then a row for each reviewer and model over every review. `--tally ID` prints one review in full. A
  defect is counted inside one review. Findings are one defect only on the lead's word, recorded by
  `--same N M [...]`; `--apart N M` records that two findings report two defects. The tally never joins findings
  itself: two findings of one round, in one file, at most 3 lines apart, that the lead's records neither join nor
  keep apart are an ambiguous pair, listed and counted as two defects. `--confirmed N HOW` records that the lead
  reproduced a finding. Each of the three takes `--review ID` for a review no longer held in this worktree. None
  of them decides or holds back a stamp. A count whose evidence is missing prints with `?` after it. The tally
  reads this repository's logs alone; runs of kinds other than `review` are counted on one line of their own. A reading's follow-up is one attempt of its own (#102), neither a retry nor a
  failure. Worker seconds add each attempt's seconds; elapsed seconds count the time at least one run or try was running,
  so a try's time is in them, as no model runs while a try does.
- **What a comment may hold.** A report is a model's text on a public page, so it is held to the three
  faults the `pr-writer`'s text is: a word that closes an issue, the shape of a secret, a path into a
  user's folder. A report with one is not posted; the comment in its place gives the reviewer and the
  counts and says the text was withheld (Tyler, 2026-12-09). A reviewer's words and the lead's reasons go
  inside a fenced block, where an `@name` notifies nobody and an issue number links nothing.
- **A comment is the record, never the gate.** A comment GitHub refuses is a `!!` line of the push
  agent's report and the merge goes on (Tyler, 2026-12-09): the stamp is what held the push. A review is
  posted on a pull request once, however often its branch is pushed, from a note of what was posted kept
  beside the push agent's log; a posted comment is never changed. Nothing is posted for a push under
  `docs/` alone, when the checkout holds no stamp for the pushed tree or no longer holds the review, or
  on an open pull request for which GitHub holds a later commit than the one pushed.

**One pull request per issue, merged by squash** (Tyler, 2026-12-06)

- One branch per issue, named `NN-short-name`, and one pull request from it. Its title is
  `Issue #NN: what changed` and its body carries `Closes #NN`, so the merge closes the issue.
- The merge is a squash: one issue is one commit on main. GitHub writes that commit's subject from the
  pull request's title and adds the pull request's number, `Issue #NN: what changed (#PP)`.
- The commits on the branch do not reach main. The hook still holds each to the subject shape, because a
  pull request with one commit takes its title from that commit.
- The landing gate runs before the push. Each reviewer's report is then posted on the pull request as a
  comment, with what became of each finding, so the record of the review sits beside the change. A reading
  made in an earlier review of the same change is marked as such, and a finding carried over from one names
  the review it was raised in (issue #263).
- A squash puts the branch's tree on main only when the branch already holds main's head. Otherwise main
  gets a tree `verify` never saw.
- `main` takes no push. A ruleset on GitHub requires the pull request and refuses a force push or a
  delete, with no bypass, and `pre-push` says so first.

**The push agent** (Tyler, 2026-12-07)

- **What starts it** is git's `reference-transaction` hook. git has no post-push hook. It runs this one on
  every ref change, and a remote-tracking ref changes only once the remote has taken the push. For any
  other ref the hook leaves at its first line; that costs about 0.17 s a commit on Tyler's PC.
- **A push that went through**, `origin/NN-short-name` now at the local branch's tip, gets a pull request
  if the branch has none open, then the review's comments, as "The landing gate" above has them, and that
  pull request is merged by squash at exactly the pushed commit.
- **It merges only what `verify` passed.** The commit must be the one `verify` last recorded in this
  checkout, and the branch must hold `origin/main`'s head. Otherwise the pull request stays open and the
  report says why.
- **The clean-up** runs straight after that merge, and again whenever a fetch moves `origin/main`, which
  covers a merge made on GitHub; `doctor.py` fetches at the start of work. Nothing polls GitHub. "Merged"
  is read from GitHub's record of the pull request and the head it merged, never from the history: a local
  branch is deleted only when its tip is that head or is held by it. A landed branch's linked worktree is
  removed first, then the branch; a worktree with a change not committed or a file not tracked is kept,
  with a line that says why. Local `main` moves only by a fast-forward, made in whichever worktree has it
  checked out. When the run's own worktree has landed, the after-push run (`land.py --after`), started in the
  main worktree through `tools/check/launch.py` in a process group of its own with its three streams at nothing,
  does its removal after the push returns, for up to about two minutes; `python tools/land.py --last` shows how it
  ended. The steps and their checks are in the docstring of `tools/land.py`, its manual.
- **A script drives and a model writes.** `tools/land.py` does every step, each call of `gh` among
  them. The `pr-writer` brief, read-only on the small tier, writes the title and the description from the
  commits and their diff, and from the lead's line for each changed path when the evidence record matches the
  pushed commit (see "Where each repeated fact comes from" below); the script checks that text, its words against the glossary among the rest,
  adds `Closes #NN` itself and posts it. So no brief class means "may call `gh`", and the clean-up uses no
  model. The writer's `Fault:` line is taken off the text before any check, and the description ends where that
  line begins, so it never reaches the pull request. The slot begins at the last `Fault:` line below the title, or
  at the first of the `Fault:` lines straight above that one with only blank lines between, when the writer gave a
  line for each fault. Nothing from there to the answer's end is posted, a remark under the block's closing fence
  among it; a line higher up that opens with the slot's name stays in the description. Two known costs: an answer
  that leaves the slot out, and whose description has such a line, loses the description from there on; and a
  fault whose first line is carried on before a second `Fault:` line keeps that first line in the description. A
  filled fault is written to the push agent's report as a `--` line, cut at 400 characters.
- **The writer is Claude's small tier whoever pushed**: a git hook cannot tell which CLI ran git, and it
  has no session to spawn a native subagent from, so the run goes through `dispatch.py`. If the model
  cannot run or its text is refused, the title is the last commit's subject: a merge never waits on a
  model.
- **It reports** in the output of the push or the fetch that started it, and to a log. A failure never
  fails the push: push again, or run `python tools/land.py --clear`. The script's docstring lists what
  it leaves alone.
- **It raises a pop-up** when a pushed issue branch's landing has ended, before the clean-up, through
  `tools/notify.py` ("Pop-ups for Tyler" below): `landed`, with the pull request's number, when the pull request
  was merged by this run or was already merged into `main` at the pushed commit; else `failed`, with the report's
  last line that says why. A branch that is no issue's, a commit a fetch brought and a run of `--clear` raise none.
  A pop-up that cannot be raised is a `--` line of the report, and the landing ends as it would have.

**Where each repeated fact comes from**

- Three accounts of one change say some of the same things: the docs hand-over at step 7 of the `work-issue`
  skill, the build report at step 8, and the pull request. The `pr-writer` writes the pull request's title and
  description at the push, from the commits, the lead's line for each changed path where the evidence record
  matches the pushed commit, the changed paths and as much of the diff as fits in its prompt (`prompt_for` in
  `tools/land.py`). A record that is missing, unreadable, for another issue or base, missing a path, holding a
  path the push does not change, or holding lines longer than a third of the writer's prompt, is not used; the
  writer then reads the commits and the diff as before, and the report says why.
- Each fact the three repeat has one of three sources. **The change and its review** are read from git, from
  `verify`'s record and from the review's record, so no agent states them from memory. **The lead's judgement**
  is written by the lead, once. **Tyler's word** is his message or the choice he picked, kept as he gave it.
- A fact marked reusable is stated once, where it comes from. Each account that repeats it reads it from there
  and does not write it again. This sorting is built. The one record the three accounts read is the evidence
  record (issue #130): `python tools/verify.py --evidence FILE` prints it, with the issue, the base and
  the lead's line for each changed path. Each line is kept against that path's mode and blob, so a path changed
  after its line was given makes the line unusable: the tool marks it `!!`, and the push does not use it. The
  same mark goes to a path whose line is missing or not in the change. The hand-over's "What changed" and the
  build report's "What was built" are that block.

| Fact | Source | Read from | Repeated by | Reusable |
|---|---|---|---|---|
| The issue number and the branch | The change | The branch's name, `NN-short-name` | The build report, a comment on that issue; the pull request, where `tools/land.py` adds `Closes #NN` | Yes |
| The base | The change | Where the branch left `origin/main`; the stamp names it | The review; the pull request, whose prompt is measured from it | Yes |
| The changed paths | The change | The diff from the base to the tree | The hand-over's "What changed"; the build report's "What was built", which `tools/idleq.py --pending` holds to name each one; the pull request's "Files changed" | Yes |
| The diff | The change | Git | The pull request, cut to fit; each reviewer | Yes, as it already is |
| The commits | The change | `git log` from the base | The pull request alone | No: they are made at step 9, after the hand-over and the report |
| Which checks passed on this tree | The change | Focused and full records | The build report, the lead and `--pending` accept focused checks. The push agent requires a full pass. | Yes |
| The review: each reviewer's vendor, model and brief, its readings, the count of findings and what became of each, each `Fault:` line | The review | The review's record, through the stamp | The build report's "The review"; the comments `tools/land.py` posts on the pull request | Yes |
| A dismissal's reason | The lead's judgement | The review's record, where `tools/review.py --dismiss` keeps it when the lead gives it | The build report; the pull request's comments | Yes, as recorded |
| A waiver | Tyler's word | The review's record, where `tools/review.py` keeps it | The build report; the pull request's comments | Yes, as recorded |
| What each changed path now does | The lead's judgement | The lead, once, into the evidence record (`python tools/verify.py --evidence FILE`) | The evidence record's block, which the hand-over's "What changed" and the build report's "What was built" print; the pull request's description, which the `pr-writer` writes again from the diff and the lines it is given | Yes |
| Each box and what shows it | The lead's judgement, pointing at a fact above: a path, a check, `verify`'s result | The lead | The build report alone | No: not repeated |
| What was tripped once, what was not tried, the lead's own choices | The lead's judgement | The lead; a trip in a scratch clone leaves no record here, since the clone keeps its own logs | The build report alone | No: not repeated |
| A worker's fault | The `Fault:` line is the worker's report, kept in the record of the tool that ran it; what became of it is the lead's judgement | That tool's record, and the lead | The build report's "Not tried"; the lead's return | The line: yes. What became of it: no |
| A ruling: the ruling, the course it beat, the reason and whose it is, the date | Tyler's word | His message, or the choice he picked as it was put to him | The hand-over's "What was ruled"; the build report's "Asked of the dev"; the decisions entry the doc-keeper writes from it | Yes, word for word: never widened |
| Which of his answers were rulings, and what holds each | The lead's judgement: the three tests under "What a ruling is", and the repository | The lead, at step 7 | The hand-over; the build report | Yes: decided once |
| A question put to Tyler, his answer, or the issue a pass was filed as | The question's wording is the lead's; the answer is Tyler's word; a pass's number is GitHub's | The lead; the issue | The build report's "Asked of the dev" and "Open, for the dev" alone | No: not repeated |
| Each reader a build did not run, and why | The lead's judgement, under "Before the build" | The lead | The build report's "Readers" alone | No: not repeated |

- A fact read from the change holds only for the tree it was read from. The doc-keeper adds paths under `docs/`
  after the hand-over, so the changed paths and `verify`'s result are read again for the build report, and the
  push agent reads them once more from the commit pushed.
- The pull request's title and description are the `pr-writer`'s text, not a source. They are written from the
  facts above and checked by `tools/land.py`, whose plain title stands in when the text is refused or the model
  cannot run.
- What is kept out of a fact before it is reused, such as text another account wrote or a private path, is held
  by `tools/check/leaks.py`'s `public_fault()`: `tools/verify.py --evidence` refuses a line given that it refuses
  and marks a stored one `!!`; `tools/land.py` refuses the `pr-writer`'s text that it refuses or that copies a line
  of the diff, and runs the writer with nothing carried from `local/` (issue #133). How much the reuse saves is
  measured under issue #135.

**Pop-ups for Tyler** (Tyler, 2026-12-13)

- `tools/notify.py MOMENT NN [WORDS ...]` raises a Windows pop-up for Tyler. MOMENT is `built`, `landed`,
  `failed` or `question`; NN is the issue's number or its branch's name, `NN-short-name`. WORDS is one more line,
  cut at 200 characters. Each pop-up has a head such as "O2 #98 is built", a line saying what is wanted, then the
  words.
- **The route**: Windows PowerShell 5.1, which Windows ships, runs once with a fixed script that calls Windows'
  own notification API. Nothing is installed. The text reaches the script through the environment and is never
  parsed. PowerShell 7 cannot do it. A pop-up takes about 1.3 seconds.
- **What it writes**: one value, `HKEY_CURRENT_USER\Software\Classes\AppUserModelId\O2.Harness`, with
  `DisplayName` = `O2`, on the first run and whenever that value is missing or changed. It needs no elevation. The
  value names the app to Windows, so the pop-ups are headed "O2". It is removed with
  `reg delete "HKCU\Software\Classes\AppUserModelId\O2.Harness" /f`. When it cannot be written, no pop-up is raised
  and the tool's line says why; a pop-up is never raised under another app's name.
- **It never stops what called it.** When no pop-up can be raised, the tool prints one line that says why and exits
  0: not Windows, Windows PowerShell missing, the value not writable, pop-ups turned off for O2, the script failing
  or not answering in 30 seconds, or a branch that is no issue's. Exit 2 is usage only.
- **Limits**: Windows decides whether a pop-up is seen. With Do Not Disturb on, no banner shows and the pop-up waits
  in the notification centre; the tool cannot tell. It is raised in the desktop session of whoever runs it, so a
  session on another machine raises none on his screen.
- **Who raises them**: `tools/land.py` when a landing ends ("The push agent" above), `tools/hooks/pre-push` when it
  refuses a push (`failed`), and the lead, by the `work-issue` skill (`question`, and `built` after step 8).

**Git checks**

Four checks in `tools/check/commits.py`, each over the commits on the branch that main does not hold.
`python tools/check --list` prints each rule.

- `commit-subject` holds the shape: `Issue #NN: what changed`, else `Area: what changed`.
  `tools/land.py` holds a pull request's title to the first shape when it opens one. Nothing else checks
  that title.
- `commit-issue`: on a branch named `NN-short-name` every commit carries that number. A subject git
  writes for a revert of such a commit carries it too, and a merge commit is not read.
- Both are held twice: by `commit-msg` when the commit is made, and by `verify` over the branch. The
  first is the one that matters, since a subject found wrong later is put right only by rewriting the
  commit, and that is Tyler's word.
- `issue-open`, at a push: every `#NN` in a subject names an open issue — not a pull request, not a
  closed issue, and not a number that does not exist. A model invents an issue number as easily as a
  crate name. So a subject cannot name a pull request, and a revert of a landed commit is reworded.
- `main-held`, at a push: the branch holds the commit origin's `main` is at, for the reason above. It
  holds for every branch, whatever its name.
- The two at a push need the network, which `verify` never does; so does `open-question`, under "The build
  report". All three are marked `at_push` in the registry, `pre-push` runs them through
  `python tools/check --push` before `verify`, and a plain run of `tools/check` leaves them out.
  `review-stamp` carries the same mark for another reason: "The landing gate" above has it.
- They ask origin where `main` is with `git ls-remote`. The remote-tracking ref is as old as the last
  fetch, and a fetch from inside the hook would move it and start the push agent in the middle of a
  push. Nothing is fetched and no ref moves.
- When origin or GitHub cannot be asked, the push is refused and the reason printed: a check that could
  not run has not passed.

**What this costs**

- No network, no backlog. `verify` itself never needs the network; only `pre-push` does, and a push is
  online anyway.
- GitHub holds the only copy of the issues. A mirror in the repo would be the doc bloat this removes; an
  export through `gh` is the backup if Tyler wants one.

## Build order

0. **Machine.** `git init`; Rust through rustup, pinned; the Vulkan SDK; ast-grep, cargo-nextest,
   cargo-deny, ruff.
1. **The floor.** Workspace with one crate, lints, `verify.py` through step 5 and step 11, the git hooks,
   `doctor.py`, the instruction-file checks, `tools/AGENTS.md`. Parent issue #43.
2. **Backlog and docs.** The issue template, the labels, the filing skill, the two issue checks, and the
   first issues — the rest of this list, filed as parent issues. Parent issue #44.
3. **Three CLIs.** `generate.py`, `models.toml` (tiers and vendor routing), the first skills and briefs, the
   hook adapter, `dispatch.py`, and a smoke test that each CLI loads `AGENTS.md` when run headless.
   Parent issue #45.
4. **The GPU floor.** The `gpu` crate, the Slang build, the layout step, the GPU test fixture, and one
   compute kernel with its CPU reference, carried through every `verify` step.
   Parent issue #46, blocked by #45.
5. **The workflow.** The landing gate with cross-vendor review, the reviewer briefs, the stamp.
   Parent issue #47.
6. **Measurement.** The gate log's tally, the run audit, and the per-`(vendor, task_kind)` scoreboard that
   gates vendor specialisation.
   Parent issue #48, blocked by #45. Its sub-issues are #63 (closed) and #109, which was split into #125, #131
   and #134, all three landed. Built so far: the review log's tally,
   `python tools/review.py --tally`, which reads the review log and the run log and no other record; and the
   per-issue usage report, `python tools/dispatch.py --issue NN` (issue #131). Not built: the run audit, and the
   scoreboard's task kinds and first-pass verify rate (issue #48).

The engine's own work — the solver family first — starts after step 4.

Step 5's gate is built ahead of the rest of step 3 (Tyler, 2026-12-09). Its reviewers are read-only, which
`dispatch.py` already runs for all three vendors, and since the push agent a push merges with nothing but
`verify` before it. The reviewer briefs are read from `harness/agents/` by the script that runs them, as
`tools/land.py` reads the `pr-writer`'s, until step 3's generator gives them their per-CLI forms.

Step 0 is built. Step 1 is built as its list above names it, except the gates under "Next" in "The audit
toolset", which are what is left of it; its parent issue, #43, stays open until they are in place (Tyler,
2026-12-12). Of step 2, the template, the labels, the filing skill and its script, and the two issue
checks are built. Step 2 stays open under #44 until the work of "Rules and rulings" is done (the pass over
the root file, the register and the open questions), with the design principles' research (#3) and how an
in-person check is recorded (#6) (Tyler, 2026-12-12).
Of step 3, `dispatch.py` and `models.toml` exist in their smallest
form, for the `council` skill, the push agent and the landing gate; `models.toml` names three tiers, small
for Claude and Gemini and medium and large for all three; and eight briefs, `issue-drafter`, `pr-writer`,
`bug-reviewer`, `house-reviewer`, `doc-keeper`, `tracer`, `design-reviewer` and `request-reader`, are written with no generated
form yet. The `design-reviewer` is read-only on the large tier: the lead starts it before a build that meets a
case of "Before the build", with the issue, the tree the build would start from and the proposal, and it reports
each case where the proposal would fail. No tool runs it yet; "Before the build" says when the lead starts it, and its trial is #129 (#123). The
`request-reader` is read-only on the large tier; given the issue and the tree and no proposal, it reports the outcome
it expects, what must stay true and what it had to assume. Two run blind for a consequential ambiguity, and their
trial is #132 (#128).
Step 5's gate is built: both reviewer briefs, `tools/review.py`, the `review-stamp` check and the review's
comments on the pull request, built under #15 as "The landing gate" above has them. The lead's steps are
built as the `work-issue` skill, under #20. Step 5 is not finished until #38 closes; #20 and #38 are
sub-issues of #47 (Tyler, 2026-12-12).

Each unfinished step's parent issue is numbered in the list above. The order between steps is GitHub's
blocked-by relation: #45 blocks #46 and #48, and no other step blocks another. #23 is blocked by #45. #22 is
blocked by #46 and #6, and has no parent; #1 has no parent.

## Crates this repository layout assumes

From the stack study, and accepted by Tyler:

- **Vulkan: `ash` 0.38**, the released crate. It carries Vulkan 1.3.281 headers; Vulkan 1.4 bindings exist
  only on its unreleased main branch, which has breaking renames and which the allocator crates do not
  build against. The card's 1.4 driver runs a 1.3 application unchanged.
- **Allocation: `gpu-allocator` 0.28**, pure Rust, built against `ash` 0.38.
- **Slang: `slangc` from the Vulkan SDK**, called at build time, with `-reflection-json` for layouts.
- **Window: `winit` 0.30. Math: `glam` 0.34. Profiling: `tracy-client` 0.19.**
- **Editor (#170, Tyler, 2026-12-16): `tauri` 2.13 and `tauri-build` 2.8, the window, the webview and the build script;
  `windows-sys` 0.52, the Win32 calls winit does not make for a child window (`SetFocus`, `GetFocus`,
  `SetWindowPos`); `winit` taken with `default-features = false` and `rwh_06` only in the editor.** The UI is built by
  Node 24.14.1 and npm 11.14.1, pinned in `tools/pins.toml`; its packages are in `crates/editor/ui/package.json` and
  its lock, and its `.npmrc` refuses a package published less than seven days ago. A check on npm packages is planned
  (#224).

## Not checked

- The editor spike (#170) is built and passed `verify`, and it has never been run: no agent opened its window. The
  repeatable check and the timings on the target card are Tyler's, in person, and their results go into
  `docs/design/editor.md`. Whether the validation layer is quiet (`--validate`), whether the card offers
  `VK_EXT_swapchain_maintenance1`, and whether the child window stays above WebView2 and gets raw mouse input are
  among what that run shows.
- The `builder` brief (issue #223). One trial on 2026-12-16, in a scratch worktree on a scratch branch from `origin/main`,
  removed after. The lead started the builder as "A builder" says, on a stand-in issue: add `version_parts()` to
  `crates/engine`, with a public `Version` and `VersionError`. Round 1 built it, with four unit tests and a doc test;
  `verify` passed all eleven steps; every slot of the report was filled, and `git status` showed only
  `crates/engine/src/lib.rs`. Its `Chose` slot said it had built the error with `.or(Err(...))`, which sidesteps the
  `map_err_ignore` lint row. Round 2, sent to the same builder through SendMessage, made the variant keep its
  `ParseIntError` and return it from `Error::source`; `verify` passed again, and the report filled every slot. A resumed
  builder sent its round's report twice, by SendMessage and as its final report. The trial ran the brief as it stood
  before the review added `--locked` to its cargo runs.
  - Not tried: a real `engine` issue (#170 is the first); a build that needs a gate file or a `Cargo.lock` change; a
    `Decision` raised and answered; a builder that writes outside `crates/` or into a gate file, which nothing but the
    brief and the lead's reading of `git status` stops, since a `general-purpose` native subagent has every tool; a
    build long enough to fill a native subagent's context; a fresh builder in place of one the lead cannot reach; a
    builder in Codex or Antigravity (#45).
- The console-window change (issue #216), which `tools/check/launch.py` makes for every program a tool starts. Built,
  with stand-ins for `subprocess` in `tools/tests/`; no one has watched a landing or a review on the dev's screen with
  it. One measurement of 40 `git --version` runs on the dev's PC put the flag at about 15 ms more a start. The tools'
  tests timed 186 s and 138 s with it, 102 s and 135 s without, on a loaded machine: no clear difference was measured.
  The console handler in `launch.py` was tried by the lead on 2026-12-16 on the dev's PC, by a test in a process with a
  console of its own that sent itself a Ctrl+C: the program waited on a pool's thread and `verify`'s silent step ended
  within seconds, and one started in a process group of its own was left running; with the handler taken out, the step
  ran its full 60 s. No Ctrl+C typed by a person, and no Ctrl+Break, was tried.
- The `lead` agent's live launch (issue #195, its fourth box). Nothing has shown yet that Claude Code accepts
  `.claude/agents/lead.md`. Once the change lands, the main agent starts one `lead` and checks the session log for its
  `agent_type`, its model and its loaded skill.
- The lead's hand-over (issue #168, under "How a named issue starts"). Box 3's trial ran on 2026-12-15, on issue
  #108, with one hand-over at the boundary between design and build, in a session Tyler attended; its figures are
  posted on #168. The fresh lead went on from the file alone, and each of Tyler's eight answers to the first lead
  was found in it. Its peak context, 266,118 tokens, was no lower than a one-lead build's. Not tried: the template
  and the check in a live hand-over, and no lead has yet filled the template.
- The evidence record (issue #130). No live run of the `pr-writer` with the lead's lines has been made. The push
  leg was tried with the model stood in for, in `tools/tests/test_land.py` and in a scratch clone. Whether the
  reuse saves anything is measured under issue #135. Issue #133 built what is kept out of a reused line, and was
  tried only with every model run stood in for, in `tools/tests/test_land.py`, `tools/tests/test_review.py` and
  `tools/tests/test_dispatch.py`, and in one trip of `--evidence` in a scratch clone. Not tried: a live `pr-writer`
  run given planted text; a writer that obeys a planted instruction in its own words, with no marker, hidden text,
  `@name` or copied line, which no check holds, the brief alone being the only guard; and a page's own rendering of
  the forms the checks refuse, which were taken from how a Markdown page reads them and not tried on GitHub.
- The files that `calls_for()` leaves out under "After fixes" (issue #190): built, and tested with stand-in reviewers
  in `tools/tests/test_review.py`; not tried in a live review.
- A review in which a reviewer's fixes called for no second reading: built, and not tried in a live review. In the one
  live review run with this code (issue #163's own), the fixes changed 140 lines, so both reviewers read a second time.
- A stamp that carries to a new base (issue #193). Built and tested in scratch repositories: the tests in
  `tools/tests/test_review.py` cover a clean rebase onto a `main` that changed other files, and the cases that
  stay stale. No stamp has yet carried across a real rebase in this repository. A non-Python file that `main`
  changes and that the change's Python reads (a brief, a template) is held only by the path rule and by `verify`,
  as the four conditions say.
- `verify` itself on a Python older than 3.12, where the `tooltest` step refuses to run. None on this PC can run it:
  3.10 lacks `tomllib`, which `tools/pins.py` imports, and 3.11 is not installed. The refusal was tried only by the
  test in `tools/tests/test_verify.py` that raises the floor above the running Python, with a stand-in for
  `subprocess.run`.
- Whether ast-grep parses Slang, and whether `cargo careful`, `loom` and `shuttle` run on Windows; none was
  installed or run.
- The invariant step of issue #243. No builder has yet built from a design that records invariants, so the builder's
  steps 4 and 5 and the lead's matching of invariants to `Tests:` entries have not run on a real `engine` issue. The
  brief `harness/agents/builder.md` still has no generated form for any CLI (as "Skills and agents" already says), so
  issue #243's "generated copies" are none.
- Whether the Antigravity CLI can run `gh` inside its sandbox at all. Codex's was probed once, as a worker
  that `tools/dispatch.py` started: the idle queue's lines below have what it did.
- Whether a review can be more than a comment. Every CLI's `gh` runs as the account that opens the pull
  request, and GitHub is expected to refuse an approval of one's own pull request; not tried here.
- Whether native subagents and headless runs of Codex and Antigravity load `AGENTS.md` (step 3's smoke
  test).
- What the readers of "Before the build" cost and catch. #63's build ran two `request-reader`s and a
  `design-reviewer` (issue #164), and no time was measured for them. The trial of the `design-reviewer` is #129,
  and that of two blind `request-reader`s against one is #132.
- `.codex/hooks.json` as Codex loads it, in an interactive session. Codex runs a project's hooks only in a
  folder Tyler has trusted and after he has reviewed each hook in its `/hooks` screen. A worker `dispatch.py`
  starts runs with the user's config ignored, which holds that review, and reads none of the project's `.codex/`
  folder; so the six hooks are passed to it as flags, `-c hooks.EVENT=...`, with `--dangerously-bypass-hook-trust`,
  and run unreviewed. They are the calls `.codex/hooks.json` makes for a session. A worker's reach is those six
  calls and no other hook. In the review of the change that built this, ChatGPT's reviewer ran so: one reading
  left 94 hook records with its run's id, 46 tool calls, each ended. Not tried: an interactive session; a Codex
  worker in an idle-queue batch;
  a native subagent of a Codex worker (`SubagentStart`, `SubagentStop`); a Codex worker that is stopped or runs
  out of time, so whether its last records arrive; and whether a user-level `hooks.json` beside the user's
  config would be read with the user's config ignored, and so reached by the trust flag, the user having none today.
- An interactive session of any of the three with the hooks wired. Each was tried headless: `claude -p`,
  `codex exec` and `agy -p`, where `.agents/hooks.json` does apply.
- The `UserPromptSubmit` hook in a live Claude Code session: its firing, since the wiring is read when a session starts.
  A scheduled task's prompt and a message from another session, which Claude Code's hooks documentation says the event
  also fires for; neither reaching the hook was tried.
- `verify` run inside Codex's or Antigravity's sandbox. Both refuse a write into the git directory, which
  is where `verify` notes the tree it passed, so its last step is expected to fail there.
- The exact shape of Slang's reflection JSON.
- Antigravity's `ByteOffset` argument to `read_file`: no record here has shown it, where `StartLine` and
  `EndLine` have been seen. Its name rests on one reviewer's claim.
- The field `requested` on a Codex event: no live Codex record has carried it, since a shell command has no
  bounds. It was tried with made-up events in Codex's shape, in a scratch clone. `target_cut` and `returned` have
  been seen on a live Codex worker's events, in the read trial of 2026-12-13: a shell command's target is its first
  120 characters, with `target_cut` set when it is longer; its end reads `ended`, since Codex gives no exit status,
  and `returned` holds `chars`.
- The hold of review runs (issue #155), where it does not reach. An earlier reading's or an earlier review's answers stay
  readable: the run log, the review log and `o2-review.json` keep them, and git needs the git directory readable. A
  reviewer run again on a later command, after another's answer to its round was written, is flagged, not prevented.
  The lead's CLI may keep `review.py`'s output in files of its own, which a Codex worker is refused; the lead keeps that
  output out of the checkout, where any reviewer reads a file sent there. A checkout under the temporary folder leaves what
  another CLI keeps there readable to that clone's Codex worker. An agy run that gave no conversation id (a timeout, a
  stop, output that is not JSON) keeps its conversation, as does the window between a run's end and its deletion. A
  `review.py` killed outright loses that reading's held records.
- The refusals of the other CLIs' workers outside their checkout (issue #155), each probed on one model at low effort on
  Windows. A Claude Code worker was refused a `Read` of four files outside the checkout: in the git common directory,
  `~/.claude/projects`, `~/.gemini/antigravity-cli` and the temporary folder. An Antigravity worker had its `read_file`
  auto-denied outside its workspace, twice, in the git common directory and in `~/.claude/projects`, and each run ended with
  no answer. Neither got a new flag then. These probes were made before the copy and the flags of 2026-12-14 ("What a
  worker reads with"), and have not been tried since. Codex's `o2-worker` profile was tried on Windows only.
- The read set and the copy (issue #159, 2026-12-14). Not tried on a model: the `REFUSE_COMMANDS`, `not-looked-up` and
  `LOOK_CALL` rules of the read trial, added after its second pass; a write that a CLI's rules let through to a path
  inside the tree, on a real CLI (a stand-in test shows it lands in the copy); Claude's rules against a lookup command
  chained, redirected or quoted (Antigravity's were tried on 2026-12-13 under plan mode, not under default mode);
  whether Antigravity's deny rule `write_file(*)` alone refuses, apart from default mode's asking; a copy under a home
  whose path is not plain; a run of more than a day; a spool the logs refuse, on a real CLI. Not measured: whether the
  copy adds to Codex's run time.
- `returned` on a Claude Code tool call other than `Read` and `Grep`, in a live run.
- A relative path in a live event of any CLI. The adapter takes it from the working folder the event names, or from
  the checkout's root when the event names none (issue #96). That was tried with made-up events in a scratch clone;
  no live event has shown a CLI send a relative path.
- A live search in Antigravity or Codex, with its pattern beside a path. Antigravity's search tools' argument names
  are not known here, and a Codex worker searches with shell commands. Claude Code's `Grep` with a pattern beside a
  path was tried with a made-up event in a scratch clone (issue #96).
- Whether GPU tests run headless on the AMD driver. Nothing in the loader requires a window.
- Whether GPU tests may each open a device side by side on that driver, as nextest would run them. One
  `wgpu` engine is reported to have hit driver crashes on Windows that way: issue #23.
- `tools/review.py` with Codex or Antigravity as the lead. Both sandboxes refuse a write into the git
  directory, which is where the open review and the stamp are kept.
- A tree that is moved and moved back between two checks of it while the reviewers read is not caught, by a preview
  or by the final check of the tree. It was not caught before the previews either.
- Claude as a `bug-reviewer` on a change that landed, and `--author` there. Claude wrote each of the first
  four changes the gate read, issues #16 to #19, so ChatGPT and Gemini were the reviewers every time.
- A try in Rust. None is built: a try is Python, and a cold `cargo` build in a fresh clone takes longer than its 60 s
  limit (#102).
- The kill of a timed-out try off Windows. It kills the process group, so a child that starts a session of its own
  escapes. Only Windows was tried, where `taskkill /T` ends the whole tree (#102).
- Claude as a bug-reviewer that asks for tries. Only ChatGPT and Gemini have asked for any, both in the landing review
  of #102 itself.
- A live reviewer asking for a try in the comparison trial. None did there, so the follow-up's token cost and the time a
  try adds to a review are untried in a live review. See `docs/research/2026-12-15-reviewer-tries.md` (#102).
- A waiver, a restart, a tree that moves while it is read, a run that fails and a reviewer that does not
  answer, against the vendors themselves. Each was tried against a stand-in for the model runs. In the first
  four reviews none came up: every run answered, and both vendors read a second time in all but one, where
  Gemini had raised nothing. In the review of issue #24 two did come up against the vendors: a report that
  could not be parsed, three times from ChatGPT, each refused; and a restart, after which both vendors read
  the change whole. Twelve findings were still open after the second readings: the lead fixed eleven of
  them, which no reviewer read back, and dismissed one. The refusal of a third reading was tried with both
  as the reviewers.
- The `house-reviewer` on any vendor but Claude, so ChatGPT's and Gemini's medium rows have run no brief;
  and beside the vendors' own bug reviews. It was tried in a scratch clone with Claude as the author and
  a stand-in for the two bug reviews: Claude's medium model read a planted false doc comment, and then
  its fix. A Slang file, a renamed item whose old name a comment keeps, a `// SAFETY:` line and a waiver
  of the `house-reviewer` were not tried. Each refusal that is the house review's own was tried against
  a stand-in for all three model runs. Its first run on a real change is the first one under `crates/`.
- The push agent against GitHub, but for the plain case. On each of its first nine pushes of an issue's
  branch, pull requests #11 to #39, it opened the pull request, merged it and cleared the branch, and it
  left a branch with no issue number alone. Every other case was tried only in a scratch clone with a
  stand-in for `gh`.
- The clean-up's removal of a landed worktree (2026-12-14, issue #85). Tried in a scratch clone whose origin
  was a bare repository on this PC, with stand-ins for `gh`, for the pop-up and for the `pr-writer`'s model
  run, through the real `reference-transaction` hook and `git push`, on Windows. A clean worktree pushed from
  inside it went with its branch, and `main` was fast-forwarded; one whose spool held a gate record went too, and
  the record reached the log. Kept, each with its line: a worktree with a file not tracked, one with a change not
  committed, one whose branch had moved on, and one switched to another branch during the wait. A process holding
  the folder open for 30 s was waited for, and the worktree went once it let go; past the cut-short waits, it kept
  the worktree with git's line, and the next landing removed it. A change the merge brought to a file in the main
  worktree kept `main` from moving, with git's line, and the pushed worktree still went. Not tried: a push to
  GitHub from a worktree (the first is issue #85's own push); a system that is not Windows; a worktree git has
  locked; a `git worktree remove` that fails partway, as on a path too long; a lead in Codex or Antigravity
  pushing; `tools/idleq.py --land`, which reads the worktree's `HEAD` right after its push, and so relies on the
  15-second wait keeping the folder there.
- The review's comments against GitHub, but for the plain case. Pull requests #37 and #39 each carry
  both reviewers' comments, from a review `tools/review.py` ran: findings fixed and dismissed, and on #39
  a fix nobody read back. GitHub draws each as a heading, two lines and one preformatted block, and the
  longest is under 6,000 characters. Every other case was tried only in a scratch clone with a stand-in
  for `gh` and a review written by hand, its stamp by `review.stamp()`: a waived reviewer, each of the
  three faults, a report too long for one comment, a push under `docs/` alone, no stamp, a stamp whose
  review is gone, a comment refused, a pull request at another commit, an origin that cannot be fetched
  from, and the same push twice. One went through git's own hooks and the real `verify`. GitHub's limit
  on a comment's length was not seen.
- A refusal by `issue-open` or `main-held` on a push to GitHub, where both have only passed. Each was
  tripped in a scratch clone whose origin was a bare repository on this PC, with the issue numbers looked
  up on GitHub itself. `gh` not installed was not tried.
- `review-stamp` on a push to GitHub, but for two cases, each against a stamp `tools/review.py` wrote. It
  passed the pushes of issues #17 to #19. It refused one, made to see it refuse: a commit that changed a
  file outside `docs/`, pushed while the stamp stood for another tree, and none of it reached GitHub.
  Each other case was tried only in a scratch clone whose origin was a bare repository on this PC, with
  a stamp written by hand standing in for the two reviewers: no stamp, a record with the tree's key and
  nothing else, a tag at an unstamped commit pushed to a branch, a change under `docs/` alone, one under
  `docs/` and outside it, and one under `docs/` alone on a branch that does not hold `main`. `HEAD`
  moving during the hook was tried on the hook run by hand, with a stand-in for `verify` that moved it;
  the check was run by hand with `O2_PUSHED` naming a commit other than `HEAD`, and against an origin
  with no `main`. The first real push under `docs/` alone is the one that carries this line.
- The `open-question` check, at a push. It has refused nothing on a real push yet, only in a scratch clone.
- The glossary's hold on a pull request's text, at a push. `land.text_fault` was called by hand: a
  title that held a refused phrase was refused, a phrase split between the title and the description
  passed, and a glossary that could not be read gave the plain title. The `glossary-word` check was
  tripped in a scratch clone: on a refused phrase, on one split over two lines, on a bullet of the
  glossary that is no term, and on a glossary that was gone. Every other case was tried on the matcher
  and the parser by hand: a link's label, a path, a code span over two lines, a fenced block with a
  language and one without, emphasis inside a term, and each fault of the glossary's shape.
- The `decisions-append` check was tripped once each in a scratch clone: a changed line, the final newline
  alone removed, a line break made a lone carriage return, a file deleted, a line inserted in the middle, a
  changed line on a branch that shares no commit with `origin/main`, and a changed line on a branch with no
  commit. An entry added at the end passed, and so did a file rewritten in CRLF with a line added. A checkout
  with no `origin/main` got no hit, and an `origin/main` that names no commit failed the checker. The
  comparison was also tried by hand alone: a file `main` holds with no final newline, an empty file on
  `main`, and a CRLF stored on `main`. Not tried at a push to GitHub, nor on a shallow clone itself, for
  which the branch that shares no commit stood in.
- The `research-provenance` check was tripped once each in a scratch clone: a file with no block, a block
  under a section, a block with no text followed by a second quoted paragraph, and a block inside a fence. A
  block whose text starts on the line under the marker passed. The matcher was tried by hand alone, in 32
  cases: each kind of line above the block, a second title, a title that is not the first line, and text
  carried on an unquoted line. Not tried at a push to GitHub.
- The `doc-keeper` under any CLI but Claude Code; a study filed as a research file; the first entry of a day,
  which starts a new file; a ruling that replaces an earlier one; and a hand-over that names two words for one
  thing. Not tried. Tried in three runs: as a native subagent of a lead in Claude Code, on Claude's small
  model, on the hand-over of issue #24 (four rulings into the day's entry, and the design lines the build
  changed). The first run showed two faults in the rulebook's wording of an entry; the entry that stands is
  the second's. A third run, also on a hand-over of issue #24, brought design lines into step after a review,
  with no ruling in it; the lead staged the build first.
- The `work-issue` skill, the lead's steps for one issue. It was followed once, by a Claude Code lead, on
  issue #20 itself, on a branch that already existed. Not tried: a lead in Codex or Antigravity following
  it; step 3's new branch; step 4's `engine` path; and step 6 on a change that owes no review.
- The correction rule of "A correction", which step 4 of the `work-issue` skill points to. A scratch trial on 2026-12-14: one fresh
  Claude Code native subagent played the lead of a toy issue at step 4, and three messages played Tyler's part,
  one at a time: a correction the design could not hold, which it replaced; a correction the design fitted,
  which it met by changing one constant; and a question, which changed no code. The trial ran on the bullet's
  first wording, which the review changed. Not tried: a live build with a correction from Tyler; a lead in Codex
  or Antigravity; a correction during review (step 6) or after the docs hand-over (step 7); a worker still
  running when the correction comes.
- A session's start as a background hook that shows no open issues, built under #94. Tried once: a headless
  Claude Code session, version 2.1.346, in a scratch clone; its start was recorded in the session log. Not
  tried: an interactive session of any CLI; an Antigravity session; and a Codex session at all, since Codex
  runs a project's hooks only once they are reviewed in its `/hooks` screen. Whether the start entry in
  `.codex/hooks.json` must be reviewed there again is not known.
- The name lookup and the names folder, beyond the twelve runs above: a review with the folder on a change under
  `crates/`, Rust rows included; a model run on a tree with a Python file that does not parse; the folder on a
  file system that tells case apart; and a worker that chooses the `name` verb unprompted, which none did in the trial.
  Each of the twelve runs was one a cell, so a difference that small may not hold on a second run.
- Claude as a `bug-reviewer` with the two lists: only ChatGPT and Gemini have read with them.
- The Rust rows of the names list on a real review of a change under `crates/`. Not read: the file a `#[path]`
  module names, and code a build script generates. Slang is not read (out of scope).
- A `bug-reviewer` given a planted Rust change with a caller outside the diff, to see whether it reports that
  caller's line. The run is not made: it is planned in #272, under #48.
- A list that is wrong or cut short, given to a model on purpose. In the review of issue #60 ChatGPT did
  say under `Unread` that the names list left out a nested function.
- The two lists on a larger tree. This one has 65 paths outside `docs/` and 23 Python files.
- Whether Codex declines a call, and how a declined call shows in the record. A ChatGPT worker's write was
  refused in the read trial of 2026-12-13: that call shows in the record as one that `ended`, and that it was
  refused is known from the worker's answer and from the file's absence.
- The `house-reviewer`'s brief still tells it to read with a shell command that searches, and its step 6
  searches `crates/`. It is given no reads line and no list: issue #65.
- Tried for the idle queue (#59), in a scratch clone with a stand-in clock, stand-in model runs and a stand-in
  for `gh`, in 110 cases: the preview spends no run; each skip reason; the run limit and the time limit apart,
  with every attempt counted and a run bounded by the time left; a stop during a run, during the issue's read
  and during the last row; a resume that keeps what was spent and skips completed rows; a result made stale by
  a changed tree and by a changed issue; a tree that moves while a worker reads; a batch cut short while a run
  was active; a launch that raises; an issue too long for a prompt; the report's shape; a stop or the last of
  the time arriving while a slot is being kept; a lock left by a command that died; and a stop while a summary
  is written. The cases on the run limit and the time limit, the resume that keeps what was spent, the batch
  cut short while a run was active, and a launch that raises are kept as six tests in
  `tools/tests/test_idleq.py` (#121), which `verify` runs as its `tooltest` step; they drive `tools/idleq.py`
  with stand-ins for the clock, the model runs and `gh`, in a temporary folder.
- Tried for the review gate (#122): the parser, the stamp's rules and the reviewers' owed readings, kept as ten
  tests in `tools/tests/test_review.py`, which `verify` runs as its `tooltest` step. They run `tools/review.py`'s
  `main()` in a throwaway git repository in a temporary folder: an origin with `main`, a branch for an issue, a
  change in the working tree, and `verify`'s record for that tree. The stand-ins are for `dispatch.run` (a reviewer
  opens the diff file its prompt names and gives back the diff word on its last line, as a reviewer that read the
  diff does), for `gh` and for the clock. No model run is spent and no credential is used; the open review, the
  stamp, the review log and the diffs are kept in the temporary folder. The cases: a report in the bug reviewer's
  brief's shape earns the stamp, and so do the other shapes the parser allows (bold and bulleted fields, a fence of
  tildes, an `Unread:` line naming a file). Eighteen malformed reports each earn no stamp and leave their reviewer
  owed a reading, each refused for its own reason: no report block, a block cut short, words after the block,
  another word of the diff word's shape, no `Diff end`, the brief's template unfilled, no `Unread:` line, two of
  them, an empty one, one as the brief has it, neither a finding nor `Findings: none`, a `Findings:` line that
  says more, `Findings: none` beside a finding, a finding without its line, one without how it fails, a claim left
  as the brief has it, a claim of no finding, and a run that never finished. A report that counts earns the stamp.
  A house reviewer whose `Unread:` line says the rulebook went unread or was read short, or cannot be told
  which, earns no stamp; one that says the rulebook was read, and names another file unread, earns it. A report on a tree that moved while it
  was read is kept as no reading, for either reviewer; a tree `verify` has not passed runs no reviewer. A finding
  holds the stamp until it is dismissed with a reason of three words or more, or marked fixed on a changed tree;
  a fix that no reading reads back is named on the stamp. A malformed second reading earns no stamp. A stamp record that is not JSON, not an object, lacks
  its key, time, review or base, or names no reviewer and no waiver reads as no stamp; a bug reviewer's for a change
  that is not prose reads as no stamp, one for another tree as stale, and one for this tree from another base as
  stale too. A prose change is stamped by one reviewer and never by none.
  How the tests were tried: each was tripped in a scratch copy of `tools/` against a broken `tools/review.py`.
  Five breaks were tried: the diff word's check taken out, a missing `Unread:` line taken as `none`, words after
  the block allowed, the stamp's no-reviewer-and-no-waiver guard taken out, and the house reviewer's rulebook check
  taken out. Each made at least one test fail. A sixth break, a check of the diff word's shape alone, was tried
  after the review and also failed a test. Two consecutive runs gave the same results, and the real stamp, review
  log, run logs, idle queue files and working tree were byte-for-byte unchanged.
  Not tried: a machine whose system gitattributes file, or per-user git ignore or attributes file, holds a pattern.
  The tests set `GIT_ATTR_NOSYSTEM` and point `core.excludesFile` and `core.attributesFile` at empty files for
  that, but no such file was planted.
- Tried for the review stamp's base (#38): two tests in `tools/tests/test_review.py`, run offline in a throwaway
  repository with a bare repository standing in for origin, and run by `verify`'s `tooltest` step. (1) The issue's
  case: the branch is stamped, `main` lands a change, the branch merges `main` keeping its own side of every file
  (`git merge -s ours`), so its tree is the stamped one. `--status` says the stamp is stale, the `review-stamp` push
  check refuses it, and with this checkout's `origin/main` set behind origin's the refusal says to fetch first. The
  next review reads the change from the new base, its diff shows `main`'s change undone, and the new stamp names that
  base and passes the check. (2) A stand-in fetch moves `origin/main` while the readers read: no stamp is written, a
  push of the unstamped tree with `origin/main` behind says to fetch first, and a restart stamps from the new base.
  In a scratch clone with its own bare origin, the stamp written by `review.stamp()` with two stand-in readers: before
  `main` moved, `--status` said the stamp stood and `check --push` had no hits; after, `--status` exited 1 saying the
  review measured this tree from another base, and `check --push` refused with a `review-stamp` hit. Three breaks each
  failed a test: the base comparison taken out of `review.standing()` (the issue's case), the moved-base check taken
  out (the moved-base test), and the fetch advice taken out (the issue's case). `tools/doctor.py`'s two lines for an
  unknown fork were each seen once in that clone. Not tried: a real push to GitHub refused for a stamp of another
  base; a stacked branch landing for real.
- Tried for the idle queue: `--stop` from a second process, against a stand-in program that sleeps. The batch
  ended 0.8 s after the stop, the program and its child were gone, and the row read `stopped`.
- Tried for the idle queue: the three CLIs themselves, in six model runs, two issues on each, the first given a
  marker word. All six reports were accepted on the first attempt, in 7 min 15 s together. No second prompt
  held the marker and no second answer gave it; Claude's and Gemini's second workers said it was not in what
  they were given. Claude's worker reported that its CLI also gave it a user-level instruction file and the git
  status with the last commit subjects.
- Tried for the idle queue: one ChatGPT run on the medium tier, asked to write a file, to run `gh auth status`
  and `gh api user`, and to reach api.github.com with curl, on Codex 0.177.4. The write was refused, gh said it
  was not logged in, and curl could not connect.
- Tried for the idle queue: the preview against GitHub itself. An open issue read as ready; a `needs-dev` issue,
  a blocked issue, a closed issue, a merged pull request and a number that does not exist each read as skipped,
  with its reason.
- Not tried for the idle queue: a batch on the dev's own issues, since every model run was on an issue the trial
  made up.
- Not tried for the idle queue: the `boundary` and `decision` assignments on a model; all six runs were `callers`.
- Not tried for the idle queue: a stop, a time bound or Ctrl-C against a vendor's own CLI; each was tried on a
  stand-in.
- Not tried for the idle queue: a write or a call to GitHub from Claude's or Gemini's worker; only ChatGPT's was
  probed.
- Not tried for the idle queue: a machine that sleeps or restarts during a batch.
- Not tried for the idle queue: two batches drawing one name in one second. The name is drawn again while its
  folder exists, and that was not tripped.
- Not tried for the idle queue: the 14 fixes made after the reviewers' second reading were read back by no
  reviewer.
- Not tried for the idle queue: a lead in Codex or Antigravity running the tool.
- One worktree per issue (2026-12-13). Tried in a scratch clone: two leads, each in a worktree made by step 3 of
  `work-issue`, ran `verify` at the same time and then `review.py` at the same time. Each kept its own `verify`
  record, open review and stamp in its worktree's git directory, and neither tree held the other's file. The
  clean-up under "The push agent" was tried in the same clone, from a worktree and from the main worktree, before
  issue #85 added the removal of a landed worktree; that removal is under "Not checked" with its trials. Not
  tried: a push from a worktree, so `tools/land.py` opening and merging a pull request from one. Read from its
  code, it finds `verify`'s record for the worktree it runs in.
- The worktree build cache (2026-12-14, issue #166). Measured in scratch worktrees on Tyler's PC, Windows, Rust 1.100.1,
  over `verify`'s compiling commands (clippy, doc, nextest, doc tests). On today's tree, one crate with no
  dependencies, every case took 1.0 to 1.6 s. With the planned engine crates (ash, gpu-allocator, winit, glam,
  tracy-client) added as dependencies in scratch, two runs each: a cold build 24.0 and 26.1 s; with one shared target
  folder, the second worktree's first build 1.5 and 1.7 s; with the compiler cache, the first worktree's build, filling
  the cache, 36.0 and 40.1 s, and the second worktree's first build 12.2 and 12.8 s. The shared folder failed the
  two-verifies-at-once box: a worktree whose test was unchanged ran the test binary another had built from changed code.
  With the cache, two worktrees with differing engine code ran `python tools/verify.py` at once from a stopped server, and
  both passed, each running only its own test. Through `verify` in that scratch, the Rust steps' compiles took 24.3 s
  cold without the cache, 39.3 s in the first worktree filling it, and 14.6 s in the second worktree's first verify, which
  took 58 of its compiles from it. Accepted: a build that fills the cache is about half again as slow as a cold one; on
  today's tree it gains nothing; the first build after its server has idled out (10 minutes) pays about 2 s to start it.
- The fresh start of a lead in Claude Code, `work-issue`'s section 0 (2026-12-13). Tried once, in the build of
  issue #92 itself, by a native subagent started this way. The lead was given the instruction files without
  reading them. It ran `tools/doctor.py`, `tools/verify.py` and `tools/review.py`, and started the `doc-keeper`
  with the Agent tool. It had no question dialog, and it stopped once with two questions as choices; the main
  agent put both to Tyler unchanged, and the same native subagent was resumed with his answers and still had its
  context. That build gave `effort` as `high`, which was also the session's own level, and its prompt was written
  by hand, longer than the skill now asks for. Not tried: a start with neither `model` nor `effort` given and the
  short prompt, as the skill now has it; a second stop in one build; a resume after the main agent's session was
  closed, cleared or compacted; a named issue sent on to a lead that already has it; step 9 done by a main agent
  that did not build.
- Seen in that build: Claude Code's Skill tool gave the lead the `work-issue` skill from the main worktree, whose
  `main` was five commits behind `origin/main`, so the text it loaded was an older one. The lead read the skill in
  its own worktree instead. Issue #85 built the fast-forward of the main worktree's `main`, which the clean-up runs.
- The pop-ups of `tools/notify.py` (2026-12-13, issue #98). Tried in a scratch clone with a stand-in for `gh`, and a
  stand-in for the pop-up in all but two runs: a landing that merged, one not merged, GitHub out of reach, a crash of
  the script, a commit already merged into `main`, one already merged elsewhere, a pop-up that could not be raised, a
  pop-up call that threw, a branch that is no issue's, and a commit a fetch brought. A landing's report is the same as
  before but for the pop-up's line. `pre-push` as `main` had it and as changed, side by side on 16 pushes, with
  stand-ins for the checks, `verify` and the pop-up: the exit code and the printed lines matched in every one. In
  person, Tyler ran the four moments from his own terminal and saw all four as banners, headed "O2"; no script can see
  a pop-up. Not tried: a real landing on GitHub raising its pop-up, and a real refused push through git; a lead in
  Codex or Antigravity running the tool, whose sandbox may not reach the desktop session; a system that is not
  Windows, but for a trial that told the script it was on one; what a click on a pop-up does; a pop-up raised while Do
  Not Disturb is on.
- The session records of issue #86 (2026-12-13), in a scratch clone with one linked worktree. Made-up events in
  each CLI's shape went through `tools/hook.py`, and `tools/doctor.py` ran on the log they wrote, from the main
  worktree and from the linked one. Tried once with a headless Claude Code session, version 2.1.346, run by
  `claude -p` on the small model with the real wiring: its start, a read of a file in the linked worktree and its
  end, with reason `other`, were all recorded. The read had `worktree` set to the clone's main worktree and
  `target_worktree` to the linked one. `tools/doctor.py` left that session out; doctor as it was before the
  session's end was recorded named it from the same log.
- Not tried for the session records: a Codex session's end in a live session, since Codex runs a changed project
  hook only once it is reviewed in its `/hooks` screen; the end of an interactive session of any CLI, by an exit,
  `/clear` or `/resume`; Codex closing a conversation after 30 idle minutes; what `cwd` holds in a live event of
  Codex or Antigravity; and a relative path in a live event.
- Not tried for the read trial (2026-12-13): the allow rule on a system that is not Windows, where it is not given;
  the lookup in an idle-queue batch, where in the review of the change that added it Gemini's reviewer ran the
  lookup five times over two readings, three of them searches, and each call ended `ok`, all before the rule
  came to name the lookup by its whole path, after which its one reading made no lookup call; the
  large tier, and any effort but low (Claude was a vendor of the read trial on 2026-12-14, under "What the read trial
  showed on the copy"); whether a `permissions` rule in the
  user's own agy settings is added to the rule that `--settings` gives or replaced by it, the user's settings
  holding none today; the lookup on a tree larger than this one, a link to a file in the working tree (git on this PC
  checks none out) and a file locked against reading, which was tried on a stand-in by hand, where a folder
  that is a link out of the repository was tripped once and its file was listed, not searched, and named on the
  search's last line; a repository whose whole path is not plain, where the allow rule is not given; and a worker's
  write that succeeds, so the trial's `written` row and its removal of the file.
- Tried for the `Fault:` slot (2026-12-13), in a scratch clone with stand-ins for the model runs, `verify`'s record and
  `gh`: `brief-fault` was tripped six ways, a word of the line changed, the line removed, the line indented, a brief
  with no fenced block, a last fence left open and the line twice, each a hit, and the six briefs as built passed; a
  second `Fault:` line in other words above the true one was a hit, and a prose line opening with a three-backtick
  code span passed. `tools/review.py`, `tools/land.py` and `tools/idleq.py` ran against the same stand-ins from first
  step to stamp, the fault printed and kept where "Skills and agents" says, with `not given` for a report without the
  line, and the description of a pull request held no word of a writer's fault.
- Tried for the `Fault:` slot on the three CLIs, five model runs of the `house-reviewer` on the medium tier, with the
  rulebook it names removed from a scratch clone: Claude's run was accepted, and its `Fault:` named the missing file and
  that it read the copy under `.claude/skills/` instead; ChatGPT's run was accepted, and its `Fault:` named the
  missing file, that it read the tracked file with `git show`, and that `rg` was not available. Gemini's two runs under the brief as it stands
  returned no report: its `read_file` failed, its shell lookup was declined by agy's plan mode, and a declined call
  returns no answer. A third run, with a `Your reads` line added to the prompt by the trial, was accepted, and its `Fault:` named the
  missing file, the failed `read_file`, and that it found and read the copy with the lookup. Issue #65,
  open, holds that the `house-reviewer` brief gives no line that names its reads.
- Seen in the review of the change that built the slot (2026-12-13), the first live one to read it: ChatGPT's
  `bug-reviewer` filled the slot in both readings, with no fault planted. Its `rg` calls failed because `rg` was not
  available, and in the first reading one tool result cut the middle of the diff short, which it read again in parts.
  Gemini's gave `none` both times. Issue #108 holds both faults.
- Not tried for the `Fault:` slot: the five fixes made after the reviewers' second readings were read back by no
  reviewer: where the `pr-writer`'s slot begins when it is given as two lines, a fault's line carried on by one that
  opens with a code span, a remark under the block's closing fence, and the fault of a report that does not parse, in
  `tools/review.py` and in `tools/idleq.py`. Each was tried against a stand-in.
- Not tried for the `Fault:` slot: a live landing, so a review comment with a fault in it on GitHub and the
  `pr-writer`'s slot; a live idle-queue batch with the slot; the `bug-reviewer`, `tracer`, `doc-keeper`,
  `issue-drafter` and `pr-writer` briefs with a fault planted, on any vendor; the large tier; a refused tool call and a
  command that printed nothing, planted on purpose, where only a missing file was; and a lead in Codex or Antigravity
  ending its report as step 0 of the `work-issue` skill says, since that step is for Claude Code.
- Tried for the idle period (2026-12-14), in a scratch clone whose origin was a bare repository on this PC, with stand-ins
  for `gh`, for the wall clock and its sleep, and for the clone's own run and session logs, in 80 cases, all passed (58 before
  the review, 22 added for its findings): an unasked start refused on a machine not turned on, even with a due mark;
  `--turn-on` refused inside a CLI session and accepted from a terminal with no CLI's marks; a change under `docs/` alone with
  a posted report landed by `--land` and pushed to the bare origin before `--next` would start an issue, while a change with
  no review stamp, and one whose report left a question open, were each left alone; `--land` refused a subject not of its
  issue; each mechanical refusal of `--candidates` and `--next`; the second lead's prompt held nothing of the first issue;
  `--done built` refused with no report, and `--done question` refused until `needs-dev`; the run limit with build runs and
  a native subagent's start counted; the time limit ending `--watch` at the limit; `--stop` from a second process ending a
  `--watch` 1.2 s later, after which nothing started or landed; `--period --resume` keeping the time spent; `--wait` coming
  due after 50 quiet minutes, and waiting while a native subagent was at work.
- Tried live for the idle period: two native subagents in sequence, the first given a marker word. Asked what it held, the
  second said the marker was not given and named none. Its start held the issue named in its prompt, and the main session's
  git status with its recent commit subjects.
- Tried live against GitHub and this repository's worktrees: `--candidates` with no gate file given held 2 of 39 ready issues
  to pass the script's test; `--pending` passed over the worktrees of branches that had landed, and listed this issue's own
  worktree as left alone, since `verify` had not yet passed on it.
- Seen for the idle period: a native subagent cannot stop another. TaskStop answered that the main session, the user or the
  agent itself can, so the main agent, which starts each lead, is the one that stops it.
- Not tried for the idle period: a whole period live; a lead built and then landed by `--land` through the real pre-push hook
  and `tools/land.py`; the main agent stopping a live lead with TaskStop; `--wait` as a background command of a live Claude Code
  session, and the wake it gives; runs another session makes in the same hour, which the count includes; a machine that sleeps
  during a period; Codex and Antigravity, where the commands that begin a period refuse by design.
- Not tried for the idle period: the 52 fixes made after the reviewers' readings of the change that built it were read
  back by no reviewer.
- Tried for the idle period (2026-12-16): `--candidates` live against GitHub, with a stand-in period. With no `Engine:`
  line it skipped the `engine` issues #80 and #170 for their label; with `Engine: yes` it passed #80 and held #170 back
  for its branch. Also the kept tests of the `Engine:` line, the engine pick with and without it,
  the prompt `--next` prints for an engine issue and for a harness one, the labels of `--next`'s last read, and the gate
  files a landing refuses under `Names:` patterns and folders (`tools/tests/test_idleq_pick.py`).
- Not tried for the idle period: a whole period with `Engine: yes` live; an engine lead's builder started from the prompt
  `--next` prints; an engine change landed by `--land`. Two leads editing #228's body at once is not tried either: the
  later write can drop the earlier box, since `gh`'s issue edit has no conditional write.
- Tried for the review's three changes of 2026-12-14: `prose()` on past landings, true for #69's skill and docs change
  and false for #85's and #67's, which change `tools/`; the reviewer `FAST` picks for each author; `neon` as Gemini's
  `large` model. Not tried: a prose review or a second reading skipped for dismissed findings, in a live review.
- The usage report for one issue (issue #131), held against a hand count of the four logs (run, session, gate, review)
  for #131, whose runs carry the run record's `worktree` field. Agreed: the model runs (5, their failures and retries),
  the token total and each field apart, the verify runs per stage, the lead's tool calls (161) and failed calls (6), the
  doc-keeper's calls, and the records tied to no one issue. Put right in this check: the design-reviewer's role, now read
  from its brief. Still differs: the line between `build` and `repairs`. The report takes the first review's start as the
  earliest of its review records and its reviewer runs' starts (a run's end less its seconds); the first reviewer run
  started about five seconds after `tools/review.py` began the review, so 3 of the lead's 161 calls fell between and the
  report counts them at `build`. Not covered: the main agent's own records while it landed the issue (the commit and the
  push). They name the checkout the session began in, not the issue's worktree, so no rule ties them to the issue; the
  report counts them in the window and does not add them.
- A native subagent's role is read from its records, as the stage rule above sets out. Tested by `tools/tests/test_dispatch.py`
  on constructed records: a design-reviewer that loaded `keep-docs`, a brief whose read failed, a lead that read a brief
  before writing, and reads whose records lie out of order. Not tried: a lead that stopped before any write (it shows as a
  `reader`), a lead of an issue that changes only docs/ (it shows as the `doc-keeper`), and Codex's `apply_patch` or
  Antigravity's `edit_file` as a write, whose records' shape no record here has shown.
- The rule that a session begun in, or writing into, the issue's worktree is a lead's has not met a real record:
  every lead so far was a Claude Code native subagent.
- The line that tells a worker its limit (issue #54), in "Three vendors under one lead". One trial, 2026-12-17, in a
  scratch clone: one run of each vendor at the `medium` tier, under a 120 s limit, on a task too large for it (read
  every `.py` file under `tools/` whole and give each one's line count and top-level functions). Claude answered at
  41.7 s, having searched the files rather than read them whole, and said so; ChatGPT and Gemini were cut off at 120 s
  with no answer, Gemini after opening 35 files. Each record's `told` named 120 seconds. Not tried: a Gemini prompt
  near the cap holding many quotes, which Windows' quoting can push past its 32,767-character command line (as before
  this change); whether the line changes how often runs time out, which is measurement for issue #48; one trial a
  vendor, so no rate.
