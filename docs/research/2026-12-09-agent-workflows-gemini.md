# What a Gemini survey of agent workflows adds here

> **Provenance.** Gemini Deep Research report, "Agent Coding Workflows for Rust Game Engine Development",
> shared by Tyler on 2026-12-09 at <https://share.gemini.google/H4NeoTOYOyI9>. A plain fetch cannot read the
> share page, so the report was read whole from a PDF export on the same day. It is not copied here: this
> file keeps the pieces that bear on O2 and says what it left out.
>
> **Status: unverified.** No source the report cites was opened, and nothing it names was installed or run.
> Each kept piece gives the source the report gives. What was checked is this repository: whether a piece is
> already in `docs/design/harness.md`, a lint table or a check. Check a claim at its source before a design
> rests on it.

## What the report is

A survey of how teams run coding agents on Rust game engines: a faster build loop, headless verification,
instruction files, MCP servers, lints, and a table of the ways an agent fails. Its engines are `wgpu` and
Bevy ones, on Linux and macOS. It has nothing on Slang, on GPU compute, on physics, or on testing a kernel
against a CPU reference.

## Kept: three pieces the design did not have

**1. Ban reading the wall clock (issue #21).** The report's sample `clippy.toml` has a `disallowed-methods`
row for `std::time::Instant::now`, with the clock read from a value handed in, so that simulation state is
"a pure function of (seed, inputs, fixed_dt)". Its sources are its own sample and two small engines it
names, rusty and Praxis. Here `clippy.toml` bans `HashMap` and `HashSet` for the same reason and has no row
for the clock, so that half of "a run is repeatable" is prose alone.

**2. A perceptual difference against an approved frame (issue #22).** The report layers three image checks
over a headless render to an offscreen target: plain pixel invariants; exact hashes, kept for one fixed
machine; and a perceptual difference against an approved frame, with FLIP (the `nv_flip` crate) or `dssim`,
that writes an image of where the two differ when it fails. It turns off temporal anti-aliasing and
unseeded effects so a frame repeats. Here the design says how a scene looks is no script's to judge. That
stands: a difference cannot say a frame looks right. It can say a frame no longer matches the one Tyler
approved. The approved frames and the threshold would decide a pass, so they need the lock of issue #2.

**3. GPU tests, one at a time (issue #23).** The report says of Sunlit Earth, a `wgpu` engine, that
"concurrent per-test device creation triggers driver crashes on Windows", and that it keeps one instance
behind one lock. It names no driver. Here `verify`'s GPU step will run under `cargo nextest`, which runs
tests side by side, and whether the target card's driver takes that is not known.

## Kept as a reviewer's list: where an agent goes wrong in raw `ash`

The report argues for `wgpu` over `ash`. The stack is ruled and that argument is not taken up, but the
faults it lists are the ones a reviewer of `crates/gpu/` should look for. It says agents "frequently omit
memory access masks" on image barriers, "reuse unreset fences", and break the order Vulkan objects must be
destroyed in when a stack unwinds. No source it cites measures any of the three. The validation layer
catches the first two on a path a test takes. The third, on an error path no test takes, is under "No tool
covers" in the design.

## Already here

| The report's piece | Where O2 has it |
|---|---|
| A rule a machine can hold is a check and not prose | the harness's rule tiers |
| `HashMap` and `HashSet` banned where a run must repeat | `clippy.toml` |
| A test that a frame allocates nothing | the allocation counters, waiting on unit tests |
| Host structs checked against the shader's layout | `verify`'s layout step, from Slang's reflection |
| Validation errors fail a test | `verify`'s GPU step |
| nextest, with the doc tests run apart | `verify`'s test step |
| Miri and `loom` for `unsafe` and for queues | the slow tier |
| No crate added unreviewed; `cargo deny` | the `deps` rule, and issue #5 |
| Merges land one at a time | `tools/land.py`, a squash per issue |
| API notes pinned to the versions in use | `2026-12-06-rust-stack-facts.md`, and the `tool-pins` rule |
| A small root file, a file per folder, skills on demand | the instruction-file checks |

## Leads, not taken up

- `rust-analyzer.cargo.targetDir`, so that an editor and an agent do not undo each other's build cache. The
  report gives one benchmark, from Corrode: a check after a save fell from 30 s to under 4 s.
- Typestate for a GPU object's states, and coordinate types tagged with their space. Both fit "let the
  compiler hold it". They are a design question for the `gpu` and math crates and not a harness piece.

## Left out, and why

- **Another stack.** `wgpu`, Bevy, naga, WESL, the Bevy MCP servers and the shader-binding generators for
  WGSL.
- **Another system.** The mold and wild linkers, worktrees cloned by reflink or `clonefile`, and the Landlock
  and Seatbelt sandboxes do not run on Windows. Nor do the Valgrind benchmark gates, and a count of CPU
  instructions says nothing of a kernel's time on the GPU.
- **Against a ruling.** A `GEMINI.md` bridge, which the `instruction-bridge` check refuses, and `wgpu` in
  place of `ash`.
- **Facts that age.** Model prices, market shares and rankings of coding tools.

## How far to trust it

- Much of it rests on one post, one blog or one small repository, and it calls such engines production
  ones. A figure from one source becomes a range: one post's 40.8 GB `target/` folder is given as what a
  workspace "routinely" holds.
- It was not proofread. Citation markers are left in its tables, one citation's title names a repository
  its link does not, and a count it gives as 268 is 265 in the title of its own source.
- It leads with an agent giving up on the borrow checker. `2026-12-06-ai-rust-tendencies.md` finds that
  better attested in folklore than in measurement, and puts an agent that changes what is checked first.
  The report has no word on locking tests, tolerances or approved frames.
- It names `glam::camera::rh::proj` paths for projections. `glam` is not a dependency yet, so the path was
  not checked against the version this layout assumes.
