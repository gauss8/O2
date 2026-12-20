# Versions and releases

How O2 is versioned, what a build reports of itself, and how a release is cut. Each section says which of three
kinds it holds: **Ruled** (Tyler's, with the date), **Built** (in the code, with the test or step that holds it) or
**Proposed** (the lead's reading; nothing decided). The reasons for each ruling are in `docs/decisions/`. The words are
those of `docs/design/glossary.md`: package version, build version, release build, development build.

## 1. One version (Ruled, 2026-12-18; Built, #273)

- O2 has one semantic version, `X.Y.Z`, for the engine and the editor together (Ruled, 2026-12-18).
- It is written by hand in one place: `version` under `[workspace.package]` in the root `Cargo.toml` (Ruled, 2026-12-18:
  the root workspace version is the source of truth). Every package of the workspace takes it with
  `version.workspace = true`: `o2-engine` and `o2-editor` (Built, before #273), `o2-build-info` and `o2-run` (Built, #278).
- Nothing else is edited by hand for a new number (Built, #273). `crates/editor/tauri.conf.json` has no `version` key,
  so Tauri takes the app's version from the editor crate's package version. `crates/editor/ui/package.json` and its lock
  have no `version` for the UI package, which is private and never published. The tests
  `tauri_takes_the_app_version_from_the_package` and `the_release_number_is_written_in_no_file_of_the_editor` in
  `crates/editor/src/main.rs` fail if either copy comes back.
- `Cargo.lock` repeats the number for each package of the workspace. Cargo writes it; every cargo step of verify runs
  `--locked`, so a bump refreshes the lock with one cargo command (section 4).
- The number is `0.0.0` now and stays so until the first usable sandbox (Ruled, 2026-12-18: keep `0.0.0` for now).
- A save file's `format` number (`crates/engine/src/authored/file.rs`) is independent of this version: it moves only
  when the file format changes (the issue's "Out of scope", issue #273).
- The harness has no version of its own: it is identified by the repository's commit until it ships independently
  (Ruled, 2026-12-18).

## 2. What a build reports (Built, #273; where it is worked out Ruled, 2026-12-19, and Built, #278)

- The package version: the three numbers. `o2_engine::version()` gives it.
- The build version: what a build reports of itself. A release build reports the package version alone, `X.Y.Z`. A
  development build reports `X.Y.Z-dev+<commit>`, for example `0.0.0-dev+edcf04e`. The form is the issue's (Ruled,
  2026-12-18: a development build carries the short commit).
- A release build is a build from a checkout whose checked-out commit carries the tag `v` + that checkout's package
  version. Every other build is a development build: no tag; a tag for another version; the right tag on another
  commit; a tag without the `v` or with a suffix.
- `<commit>` is the checked-out commit's short hash, seven hex digits or more, as `git rev-parse --short=7 HEAD`
  prints it. It is `unknown` where the build cannot learn it: git is not on the path, the source is in no repository,
  the repository git finds does not track the crate's manifest, or it has no commit yet. The build still passes, with
  one warning line.
- The base is the number written in that checkout. So before the first release it is `0.0.0`; after a release `X.Y.Z`,
  every later commit reports `X.Y.Z-dev+<commit>` until the next bump. The `-dev` marks a build that is not the release;
  it does not order builds. The commit does.
- Uncommitted changes are not marked: a development build names the commit checked out, not edits on top of it.
  Whether to mark them is open, in issue #279.
- A source first built with no repository of its own keeps `-dev+unknown` until its build script runs again: making the
  copy a repository afterwards does not, by itself, run it. Whether it should is open, in issue #279.
- Where it is reported: `o2-run --version` prints `o2-run <build version>`; `o2-editor --version` prints
  `o2-editor <build version>` and opens no window; the editor and its standalone window print
  `version: <build version>` as their first line at start. `o2_build_info::build_version()` gives it, the one value
  both report (Ruled, 2026-12-19). Where stdout refuses the line, `o2-editor --version` ends with exit code 1 and one
  line on stderr, as `o2-run` does.
- How it is worked out (Ruled, 2026-12-19; Built, #278): one small crate, `o2-build-info` (`crates/build-info`), holds
  the workspace's one build script that asks git. Its `src/build_version.rs` holds the rule and the git questions; the
  build script compiles that file, writes the string into a generated source file, and the library includes it as
  `o2_build_info::build_version()`. `o2-run` and `o2-editor` take the crate by path. The engine does not, and has no
  build script, so a commit or a tag change compiles `o2-build-info` and the executables that report it again, and
  leaves the engine's compiled library fresh. The editor's build script runs Tauri's build alone, and the editor takes
  the engine by path for the authored state (#209). `deny.toml` holds `allow-wildcard-paths = true` (Ruled,
  2026-12-19), so a path dependency with no version passes; wildcards from crates.io stay denied. Git's own environment
  variables (`GIT_DIR` and its kin) are removed before git is asked, so a hook's variables do not move the answer. The
  tags on the checked-out commit are asked with `git for-each-ref`, so a column setting in the user's git config does
  not join two tags on one line; a line of git's output is read whole but for its line end.
- The build script runs again when the checked-out commit or the tags change: it watches `HEAD`, the ref `HEAD` names (or
  the folder that would hold it), `packed-refs` and `refs/tags` in the repository's git folder. Not checked: a repository
  in git's reftable layout.
- What holds it: the rule's cases and the watched paths, the unit tests in `crates/build-info/src/build_version.rs`;
  the build version's form, the unit test in `crates/build-info/src/lib.rs`; each binary's `--version` line against
  `o2_build_info::build_version()`, `crates/run/tests/version.rs` and `crates/editor/tests/version.rs`; the editor's
  start line, made from that same value, the unit test `the_start_line_reports_the_shared_build_version` in
  `crates/editor/src/main.rs` (Ruled, 2026-12-20); that the engine takes no crate of the workspace, the rule
  `crate-edges`, through the engine's row of `tools/check/edges.toml`; and the one test in
  `crates/run/tests/scratch_checkout.rs`.
- That test copies the checkout's build inputs into a scratch checkout and builds there one package at a time, never
  the editor. It builds `o2-engine` alone first, which compiles neither executable nor `o2-build-info`. Then it builds
  `o2-run` across: no commit; a first and an empty second commit; a `GIT_DIR` that names another repository; a clock
  step back within the margin; packed refs; a bump of the root version; a build with nothing changed; mismatched,
  lightweight and annotated tags; and a copy with no repository of its own. It reads cargo's JSON `compiler-artifact`
  messages, so it shows the engine's library fresh after each commit, the `GIT_DIR` case, the clock step, the packed
  refs, each tag and the copy with no repository, and compiled again after the bump; `o2-build-info` compiled again
  after the first and the second commit; and the build with nothing changed compiling nothing.
- The test sets every copied file's modified time to its start less a margin, `MARGIN`, 10 minutes (Ruled,
  2026-12-20; the value is the lead's). Cargo finds a crate stale when a source's modified time is after its last build
  began, so a clock stepped back after the copy would make every later build compile the workspace's crates again; a
  step back of less than the margin leaves the copy older than every later build. The test's own target folder starts
  empty each run, so that no artifact an earlier run left, built less than the margin before, looks fresh for sources
  changed since; the compiler cache still serves the dependencies. That folder is the nested build's build directory
  too (`CARGO_BUILD_BUILD_DIR`): cargo judges freshness by the fingerprints there, which a caller's environment or
  cargo config could otherwise put outside the emptied folder, where an earlier run's would outlive it.
  The clock-step case moves every copied file 43.552 s ahead, `STEP_SEEN`, the step seen in a timing run, and shows
  the engine's library still fresh and the build version unchanged. The files a case edits, the root `Cargo.toml` of the bump and the rewritten `crates/build-info/build.rs`,
  are written at the current time, so the rebuilds those cases expect still happen.
- `tools/buildcost.py` measures this test's run, in its `test-run-first` and `test-run` cases, with the nested
  cargo builds counted in it.

## 3. When each part moves (Proposed: the lead's reading of semantic versioning for O2. Tyler has ruled that the version is semantic and that the first usable sandbox is `0.1.0`, and nothing further, Ruled 2026-12-18.)

- `0.1.0` is the first usable sandbox (Ruled, 2026-12-18). What that milestone holds is its own issue's to say; cutting
  and publishing it is not part of #273.
- Before `1.0.0`: the middle number moves for a release that adds to or changes what a user can do, or that breaks
  something the last release did (a scene file it wrote, an engine call a game makes, a line `o2-run` writes); the last
  number moves for a release that only repairs. Moving the middle number sets the last to 0.
- `1.0.0` is Tyler's to call. From then on, semantic versioning's own rule: the first number for an incompatible change,
  the middle for an addition that breaks nothing, the last for a repair.
- The number moves in the change that makes the release, not ahead of it. This follows the ruling that it stays `0.0.0`
  until the first usable sandbox bumps it (Ruled, 2026-12-18).

## 4. Cutting a release (Built as a procedure, #273; no release has been cut)

Each step, in order. A commit, a push and a tag are made only on Tyler's word.

1. On the release's branch, set `version` in the root `Cargo.toml` to `X.Y.Z`. Run `cargo update --workspace` once, so
   `Cargo.lock` follows: only the workspace packages' `version` lines change there. Edit nothing else.
2. Land it as any change: `python tools/verify.py --focused` before the review, then the review and the push. The
   pre-push hook runs the full check: an agent's CLI is refused a full run anywhere else, and Tyler's own terminal
   may run it by hand. The push agent merges the pull request.
3. Tag the merge commit on main and push the tag: `git fetch origin`, `git tag -a vX.Y.Z origin/main -m "O2 X.Y.Z"`,
   `git push origin vX.Y.Z`. The pre-push hook lets a tag push through: it carries no new tree.
4. Check it, in a clean checkout of the tag: `cargo run -p o2-run --locked -- --version` prints
   `o2-run X.Y.Z`, and `cargo run -p o2-editor --locked -- --version` prints `o2-editor X.Y.Z`. A line that ends
   `-dev+...` means the tag is not on the commit checked out, or does not match the root `Cargo.toml`.
5. A release is built from a clean checkout of its tag.

## 5. Identifying a development build (Built, #273)

- Ask the binary: `--version` on either, or the editor's first line. The part after `+` is the commit:
  `git show <commit>` in the repository shows the source it was built from.
- A report of a run or a timing quotes that line, so it can be traced to its source.
- The harness: quote the repository's commit (`git rev-parse --short HEAD`).

## Not checked

- The `version:` line at the start of the editor and of the standalone window, as the built editor writes it: the
  editor writes it just before it opens its window, so reading it from the built binary opens one, and no agent opens
  one. A unit test holds the line's text to the shared build version (section 2; Ruled, 2026-12-20).
- A build with git absent from the path: the code reports `-dev+unknown`; no test removes git.
- A clock stepped back by more than the scratch test's margin during its run: the copy then looks newer than later
  builds, cargo compiles the workspace's crates again, and the test fails. The margin hides a smaller step only (Ruled,
  2026-12-20).
- A repository in git's reftable layout: the build script watches loose ref files and `packed-refs`, and a commit there
  would not run it again.
- Tauri's Windows resource with no version in `tauri.conf.json`: by the builder's reading of the pinned sources
  (`tauri-build` 2.8.0 `src/lib.rs`, `tauri-winres` 0.3.7 `src/lib.rs`) the file and product versions default to the
  crate's package version; nobody has looked at a built binary's properties.
- No release has been cut by the procedure of section 4.
