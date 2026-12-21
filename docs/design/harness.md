# The harness

Where the harness's files are, which owner says what, and what was built and never tried. This file says
nothing an owner says: a tool's behaviour is in its docstring, a checked rule in its check, a procedure in its
skill, a ruling in `docs/decisions/`. `python tools/look.py about WORD` prints what the owners say about a word.

## Repository layout

A plan wherever a row names a file that does not exist yet.

```text
AGENTS.md                  # root rules for all three CLIs; index of folder files
CLAUDE.md                  # @AGENTS.md
Cargo.toml, Cargo.lock     # workspace, [workspace.lints]
rust-toolchain.toml        # pinned stable
clippy.toml, deny.toml, ruff.toml, .gitattributes, .gitignore
.cargo/config.toml         # the publish age a release must reach, and the compiler cache
sgconfig.yml               # planned: ast-grep's config
README.md, LICENSE         # what O2 is and how to run the check; MIT

crates/                    # the engine; planned: each crate with its AGENTS.md, CLAUDE.md bridge and README.md map
  editor/                  # the editor's workspace (#207) on the spike of #170: Tauri, a React and TypeScript UI in `ui/`, a native Vulkan viewport drawn through `gpu/` and `renderer/`; holds no `unsafe`
  engine/                  # the crate a game links against: the authored state, the live state of a run, the playback
  gpu/                     # the GPU owner (#324): Vulkan, allocation, synchronisation, one window's surface; one of the two crates that hold `unsafe`; the floor #46 extends
  platform/                # the platform owner (#324): native window integration and the Win32 calls; holds `unsafe`
  renderer/                # the renderer (#324): lays out quads and draws them through `gpu/`; `forbid`
  shaders/                 # planned: Slang sources, their build step, generated host bindings
  physics/                 # planned
  sandbox/                 # planned: the runnable app

harness/                   # neutral sources the per-CLI files are generated from
  agents/<name>.md         # one brief each: class, tier, tools, body, report template
  models.toml              # each vendor's models, each tier's row, each vendor's default effort
  hooks.toml               # planned: which check runs on which event

.agents/skills/<name>/SKILL.md   # skills: the source; Codex and Antigravity read it here
.agents/skills/<name>/<file>     # a skill may hold files beside its SKILL.md: each has a copy under .claude/skills/
.claude/   .codex/   .agents/    # each CLI's own: agents, skill copies, hook wiring, settings; generated once #45 is built

tools/                     # Python, standard library only; AGENTS.md says when to run each
  verify.py                # the one check
  check/                   # the checks: one module per concern, one registry; launch.py starts every program
  pins.py, pins.toml       # the pinned tools: verify's first step
  rules/                   # planned: ast-grep rules for Rust and Slang
  hooks/                   # git commit-msg, pre-push and reference-transaction
  doctor.py  dispatch.py  hook.py  gatelog.py  council.py
  generate.py              # planned (#45): writes each CLI's files from the neutral sources
  issue.py                 # files an issue from a draft; lists the open issues and the ready ones
  land.py                  # opens a pushed branch's pull request, merges it, clears what has landed
  review.py                # the landing gate: runs the reviewers on a change and stamps the tree
  idleq.py                 # the idle queue, read-only workers on a batch; the idle period, landings and builds
  notify.py                # a Windows pop-up for Tyler: built, landed, failed or question
  look.py                  # a worker's lookup: lists files, finds a word, prints a name's rows, a word's passages, the ranked passages of a few words (`cite`), or a pinned crate's source (`crate`); only reads
  names.py                 # where a Python or Rust name is defined and what may call it; writes the names folder
  readtrial.py             # the read trial: what each CLI's worker can read; model runs, on Tyler's word
  tooltest.py              # the tools' own tests, run side by side: verify's tooltest step
  buildcost.py             # what a Rust build costs, measured on request in a scratch clone; writes local/buildcost/
  tests/                   # the tools' own tests, on the standard library's unittest; verify runs them through tooltest.py

.github/ISSUE_TEMPLATE/to-do.md  # the fixed slots of an issue; the backlog itself is GitHub's issues

docs/
  design/                  # how things are now, kept current; a plain topic name each
  decisions/               # Tyler's rulings: one file per day, added to and never rewritten
  research/                # studies, a dated snapshot each; archive/ holds the superseded ones

local/                     # git-ignored: working output and private notes, never tracked
```

The `repo-layout` check holds the top level and the three folders under `docs/`. A file with no place in
this tree gets one here first, on Tyler's word.

## Owners

Each thing the harness says has one owner, named here with what it holds. A change is written in its owner,
in the build that makes it, and this file changes only when the layout or an owner does.

What every session reads:

- `AGENTS.md` — what applies to every session and no lower rule tier holds: the non-negotiables, the
  engine's stack, the design principles, how instruction files are kept, and the index of folder files and
  research.
- `tools/AGENTS.md` — when to run each tool, and how a tool or a rule is added.
- `docs/design/glossary.md` — each working word, once: what it means here and the phrases not used for it.

What a tool does, in its module docstring, its manual:

- `tools/verify.py` — the one check: its steps and their order, what skips the Rust steps, what skips the
  tooltest step on a docs-only change and the shared record that skip reads (`o2-tooltest-passed`), `--focused`,
  `--if-changed`, the records of a pass, the evidence record (`--evidence`), what reaches the terminal.
- `tools/tooltest.py` — the tools' own tests: how each file's tests are found, which run in a process of their
  own and why, how a run ends and what a failed process reports. Verify's tooltest step runs it.
- `tools/pins.py`, `tools/pins.toml` — the pinned tools, when a pin is met, and each tool's install line.
- `tools/check/` — the check registry (`__main__.py`, `core.py`) and one module per concern. A rule's
  sentence is in its `@check`, and `python tools/check --list` prints them all; what a check reads and passes
  over is in its module's docstring. `launch.py` is the one way a tool starts a program.
- `tools/hooks/` — the three git hooks, each with its order in its own comments: `commit-msg`, `pre-push`
  and `reference-transaction`.
- `tools/review.py` — the landing gate: who reads a change and what each is given, tries and the
  follow-up, previews, what fixes call for, a text change, a short change, the stamp, its base and its carry, the tally.
  `tools/check/reviewed.py` — what holds a push to the stamp.
- `tools/land.py` — the push agent: the pull request, the review's comments, the squash merge, the
  clean-up, what it leaves alone.
- `tools/dispatch.py` — a model run: each CLI's flags, a worker's reads, its copy and its limit, the run
  log, held runs, reads by model run (`--reads`), the reads index and in its file the issue index (`--index`), the
  passages index (`--passages`, with `--rebuild`), the usage report for one issue (`--issue`, through the issue
  index), and the gate log's slow, repeated and possibly flaky checks with earlier fixes (`--checks`).
- `tools/hook.py` — the hook adapter: what each CLI's event becomes in the session log; and in Claude Code the
  guard on what a worker a lead starts may change, and on every agent's foreground wait by sleeping, in a loop or
  over 10 seconds (`foreground-sleep`). `.claude/settings.json`, `.codex/hooks.json` and `.agents/hooks.json` are the wiring.
- `tools/gatelog.py` — the gate log, the one log reader, where the logs are kept, and the tally.
- `tools/idleq.py` — the idle queue and the idle period: plans, limits, the pick, landings, the files it
  keeps.
- `tools/doctor.py` — what it looks at before work starts, and what its lines mean; the parallel view
  (`--parallel`), its blocks and shared paths, and the parallel cache it keeps (`o2-parallel.sqlite`).
- `tools/issue.py` — filing an issue from a draft, and the open and ready views.
  `.github/ISSUE_TEMPLATE/to-do.md` owns an issue's slots.
- `tools/look.py`, `tools/names.py` — a worker's lookup, its `cite` verb and the passages index that `cite` reads, its `crate` verb that reads the source of a crate `Cargo.lock` pins, the name lookup and the names folder.
- `tools/readtrial.py` — the read trial: its tasks, its rows and when a row is as expected.
- `tools/council.py` — the council's steps. `tools/notify.py` — the pop-ups for Tyler.
- `tools/buildcost.py` — the build cost of a Rust build: its cases, each timed over at least three runs in a
  scratch clone with its own target folder and compiler cache, and the folder it writes. No verify step runs it.

What the Rust toolchain holds, each row with its reason:

- `Cargo.toml` — `[workspace.lints]`: the rustc, clippy and rustdoc rows.
- `clippy.toml` — the banned types and methods. `deny.toml` — advisories, licences and sources.
- `.cargo/config.toml` — the publish age a release must reach, and the compiler cache.
- `tools/check/crates.toml` — the approved crates. `tools/check/lintrows.py` — the crates that may lift
  `unsafe_code`. `tools/check/budgets.toml` — the word budgets. `tools/check/cratedeps.py` and
  `tools/check/edges.toml` — which way the workspace's crates may depend on each other, and the crates only
  some of them may reach.

What a session or a worker follows:

- `.agents/skills/work-issue/SKILL.md` — the lead's steps for one issue. `build.md` beside it — the rules
  those steps point to: how a named issue starts, a lead's hand-over, the sort before a build and its
  readers, a builder, a test for a defect, a correction, weighing the findings, a worker's fault, waiting,
  the build report and an open question. `handover.md` — the hand-over's slots.
- `.agents/skills/file-issue/SKILL.md` — whether a thing earns an issue, and what each slot says.
- `.agents/skills/keep-docs/SKILL.md` — what each kind of doc holds, a decisions entry's shape, and the
  hand-over to the `doc-keeper`.
- `.agents/skills/house-review/SKILL.md` — the line-level rules for engine code that no gate holds: comments
  and doc comments. `build-cost.md` beside it, part of the same rulebook — what a change under `crates/` costs
  the Rust build: the rules, how to measure each cost, and a worked review.
- `.agents/skills/council/SKILL.md` — when and how a council is convened.
- `harness/agents/<name>.md` — one brief each, with what its worker is given, does, never does and reports:
  `bug-reviewer`, `house-reviewer`, `design-reviewer`, `request-reader`, `builder`, `doc-keeper`,
  `issue-drafter`, `pr-writer`, `tracer`.
- `.claude/agents/lead.md` — the lead's agent definition in Claude Code. `.claude/agents/builder.md`,
  `.claude/agents/doc-keeper.md` and `.claude/agents/reader.md` — each a worker's agent type, which the guard
  holds the worker by.
- `harness/models.toml` — each vendor's models, each tier's row, and each vendor's default effort.

What was ruled, studied and planned:

- `docs/decisions/` — each ruling of Tyler's, with the course it beat and why.
- `docs/research/` — dated studies. For the harness: `2026-12-06-three-vendor-orchestrator.md`,
  `2026-12-06-ai-rust-tendencies.md`, `2026-12-06-rust-stack-facts.md`, `2026-12-15-reviewer-tries.md`,
  `2026-12-18-harness-cut.md`, `2026-12-19-reads-index.md`, the reads index's cost by a scan and through it
  (#270), `2026-12-20-issue-index.md`, the usage report's cost by a scan and through the issue index (#313), and
  `2026-12-19-passage-lookup.md`, the `cite` verb beside `about` and `find` on ten questions, and its
  cost (#271). `2026-12-21-parallel-view.md`, the parallel view's cost through its cache and by a direct read
  (#318). `2026-12-18-harness-cut.md` holds what this file held on that day that no owner does: what each build
  tried, measured and saw; the plans and their reasons, among them the audit toolset, the slow tier, the two
  axes of tier and vendor, the build order as it stood and the crates the layout assumes; and "Not checked" as
  it stood.
- GitHub issues — what is not built. The build order is its parent issues: #43 the floor's gates, #44 the
  backlog and the docs, #45 three CLIs from one source, #46 the GPU floor, #47 the workflow, #48
  measurement. #45 blocks #46 and #48. A build's own trials are in its build report, a comment on its issue.
- `docs/design/editor.md` — the editor, and the GPU owner, the platform owner and the renderer (its section 2).
  `docs/design/physics-goal.md` — what the engine is for. `docs/design/physics-engine.md` — what its physics is built on. `docs/design/rigid-solver.md` — the rigid solver as built.

## Not checked

What was built and never tried, or is not known. How each thing was tried, by which build and on which day, is
in that build's report on its issue; `docs/research/2026-12-18-harness-cut.md` holds the accounts up to that day
and this list as it stood then. The lead of a build that tries an entry takes it out, and none is added: what a
later build leaves untried is in its build report, under "Not tried".

**A lead's build**

- A lead in Codex or Antigravity: following the `work-issue` skill, running `tools/review.py` (both sandboxes
  refuse a write into the git directory, where the open review and the stamp are kept), running `verify`
  inside the sandbox, running `tools/notify.py`, the idle queue or the correction rule, and ending its report
  with its faults.
- A lead's second stop in one build; a resume after the main agent's session was closed, cleared or compacted;
  a named issue sent on to a lead that already has it.
- The correction rule in a live build with a correction from Tyler; during review or after the docs hand-over;
  with a worker still running.
- A builder's `Decision` raised and answered; a build that fills a native subagent's context; a fresh builder in
  place of one the lead cannot reach.
- No builder has built from a design that records invariants (#243): the builder's steps 4 and 5 and the lead's
  matching to `Tests:` entries are unrun on an `engine` issue.
- The `doc-keeper` on a ruling that replaces an earlier one, and on a hand-over that names two words for one
  thing.
- The `Fault:` slot: the `bug-reviewer`, `tracer`, `doc-keeper`, `issue-drafter` and `pr-writer` briefs with a
  fault planted, on any vendor; a refused tool call and a command that printed nothing, planted on purpose; the
  large tier; a filled `pr-writer` fault in a live landing; a live idle-queue batch with the slot.
- The evidence record: a live `pr-writer` run with the lead's lines is confirmed by no record (#130); a live run
  given planted text, and a writer that obeys a planted instruction in its own words, which the brief alone
  guards; GitHub's own rendering of the forms the checks refuse (#133).

**The landing gate**

- No review stamp has carried across a real rebase in this repository (#193). When one carries, a non-Python
  file that `main` changes and the change's Python reads is held only by the path rule and by `verify`.
- A real push to GitHub refused for a stamp measured from another base; a stacked branch landing for real.
- Against the vendors themselves: a waiver, a tree that moves while it is read, a run that fails and a reviewer
  that does not answer. A second reading skipped for dismissed findings, in a live review.
- A tree that is moved and moved back between two checks of it while the reviewers read is not caught, by a
  preview or by the final check.
- A skill copy among a live review's fixes, which `calls_for()` leaves out (#190).
- The `house-reviewer` by ChatGPT or Gemini on a real change; on a Slang file, on a renamed item whose old name
  a comment keeps, on a false `// SAFETY:` line; and waived.
- Tries (#102): a try in Rust, which is not built, since a cold `cargo` build outlasts a try's limit; the kill of
  a timed-out try off Windows, where a child that starts a session of its own escapes the process group; Claude
  as a `bug-reviewer` that asks for one; the token cost of a follow-up and the time a try adds to a review.
- Where the hold of review runs does not reach (#155): an earlier reading's answers stay readable in the run
  log, the review log and `o2-review.json`; the lead's CLI may keep `review.py`'s output in its own files; a
  checkout under the temporary folder leaves another CLI's files there readable; an agy run with no conversation
  id keeps its conversation; a `review.py` killed outright loses that reading's held records.
- The review gate's tests on a machine whose system gitattributes, or per-user git ignore or attributes file,
  holds a pattern.
- The file list and the names list on a tree much larger than this one; a list that is wrong or cut short, given
  to a model on purpose. The names folder on a tree with a Python file that does not parse, and on a file system
  that tells case apart; a worker choosing the `name` verb unprompted. Each of the name lookup's twelve trial runs
  was one a cell. The Rust rows of the names list and of the names folder in a real review of a change under
  `crates/` (#244); not read there: the file a `#[path]` module names, and code a build script generates.
- Fixes that no reviewer read back: 14 to the idle queue, 52 to the idle period and 5 to the `Fault:` slot, each
  made after the reviewers' last readings.

**The push**

- Whether `issue-open`, `main-held` and `open-question` have refused a real push: the gate log holds hits of
  each, and does not say whether the hook or a run by hand made them. The push checks with `gh` not installed.
- `review-stamp` at a real push has passed and refused once: no stamp, a tag at an unstamped commit and a moving
  `HEAD` are tried in a scratch clone alone.
- `decisions-append` and `research-provenance` have refused nothing at a push to GitHub; `decisions-append` is
  not tried on a shallow clone itself. `land.text_fault` has refused no real pull request's text.
- The push agent's cases beyond the plain one, a waived reviewer's comment, a comment GitHub refuses and a
  report too long for one comment are tried with a stand-in for `gh` alone. GitHub's limit on a comment's length
  has not been met. Whether a review can be more than a comment: GitHub is expected to refuse an approval of
  one's own pull request.
- The clean-up of a landed worktree off Windows; on a worktree git has locked; when `git worktree remove` fails
  partway.
- The pop-ups: whether one of a live landing or of a refused push showed as a banner, since no record keeps the
  pop-up's line; what a click on one does; one raised while Do Not Disturb is on; a system that is not Windows.
- The console-window change (#216): no one has watched a landing or a review on Tyler's screen with it; no
  Ctrl+C typed by a person and no Ctrl+Break was tried; whether `CREATE_NO_WINDOW` slows the tools' tests.

**Workers and what they read**

- The refusals of a Claude Code or Antigravity worker outside its checkout have not been probed since the copy
  and the flags of 2026-12-14; Codex's `o2-worker` profile is tried on Windows only.
- Not tried on a model: the `REFUSE_COMMANDS`, `not-looked-up` and `LOOK_CALL` rules of the read trial. Not tried
  on a real CLI: a write its rules let through to a path inside the tree; a spool the logs refuse; Claude's rules
  against a lookup chained, redirected or quoted; whether Antigravity's deny rule `write_file(*)` alone refuses.
- A worker's copy under a home whose path is not plain; a run of more than a day; whether the copy adds to
  Codex's run time.
- The read trial: its allow rule on a system that is not Windows, or in a repository whose whole path is not
  plain, where the rule is not given; the large tier, and any effort but low; whether a `permissions` rule in
  the user's own agy settings is added to the rule `--settings` gives or replaced by it; a worker's write that
  succeeds, so the `written` row and its removal of the file.
- The lookup in an idle-queue batch; on a much larger tree; on a link to a file in the working tree; on a file
  locked against reading.
- Whether Codex declines a call, and how a declined call shows in the record: a refused write shows as a call
  that `ended`. Whether the Antigravity CLI can run `gh` inside its sandbox.
- A Gemini prompt near the cap that holds many quotes, which Windows' quoting can push past its
  32,767-character command line. Whether the line that tells a worker its limit changes how often runs time
  out.

**The records**

- `.codex/hooks.json`: a Codex worker's hooks in an idle-queue batch; a native subagent of a Codex worker; a
  Codex worker stopped or out of time, so whether its last records arrive; whether a user-level `hooks.json` is
  read with the user's config ignored; whether the start entry must be reviewed again in Codex's `/hooks` screen.
- An interactive Antigravity session with the hooks wired. The `UserPromptSubmit` hook's firing in a live Claude
  Code session; a scheduled task's prompt, or another session's message, reaching it.
- A Codex session's end in a live session; Codex closing a conversation after 30 idle minutes; the end of an
  interactive session of any CLI, by an exit, `/clear` or `/resume`.
- What `cwd` holds in a live event of Codex or Antigravity; a relative path in a live event of any CLI (#96); a
  live search in Antigravity or Codex with its pattern beside a path.
- Antigravity's `ByteOffset` argument to `read_file` is in no record. No live Codex record has carried
  `requested`. `returned` on a Claude Code tool call other than `Read` and `Grep`, in a live run.
- The usage report for one issue: its line between `build` and `repairs` differs from a hand count, since calls
  between `review.py`'s start and the first reviewer run count at `build`; the main agent's own commit and push
  records name its starting checkout, so no rule ties them to the issue; Codex's `apply_patch` and Antigravity's
  `edit_file` as a write, and a session begun in the issue's worktree as a lead's, have met no real record.

**The idle queue and the idle period**

- The idle queue: a batch on the dev's own issues; the `boundary` and `decision` assignments on a model; a
  `--stop` or Ctrl-C against a vendor's own CLI; a machine that sleeps or restarts during a batch; two batches
  drawing one name in one second.
- The idle period: the main agent stopping a live lead with TaskStop; `--wait` as a background command of a live
  Claude Code session, and the wake it gives; runs another session makes in the same hour, which the count
  includes; a machine that sleeps during a period; an `engine` change landed by `--land`.
- Two leads editing #228's body at once: the later write can drop the earlier box, since `gh`'s issue edit has
  no conditional write.

**The engine's floor**

- `verify` on a Python older than 3.12, where `tooltest` refuses to run: tried only by a test with a stand-in.
- Whether ast-grep parses Slang; whether `cargo careful`, `loom` and `shuttle` run on Windows; the exact shape
  of Slang's reflection JSON.
