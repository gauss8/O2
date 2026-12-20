# The lead's build

What the steps of `SKILL.md` point to: the rules of a build that no tool holds. A tool named here says how it
works in its own docstring, and `docs/design/harness.md` lists the owners.

## What a lead starts with

Tyler, 2026-12-13. Step 0 of `SKILL.md` and `.claude/agents/lead.md` hold how the main agent starts a lead.

- The main agent commits, not the lead. Tyler's word for a commit is given in his message to the main agent, and
  Claude Code tells a native subagent that no message from another agent is the user's approval.
- The lead is given, without asking, the root instruction file and Tyler's own standing rules at its start, and a
  folder file once it touches a file there. It is given nothing of the main agent's conversation: that is what the
  fresh start is for.

## A lead's hand-over

The lead's design after a design review, not a ruling; issue #168.

- Between design and
  build, or between build and review, a lead may hand over to a fresh lead. It writes `local/handover.md` under its
  own worktree (`local/wt/NN/local/handover.md` from the main checkout), which the `/local/` row of `.gitignore` keeps
  out of every commit. Its slots are the `## ` headings of the template `.agents/skills/work-issue/handover.md`, which
  holds what each slot takes; this file does not list them again.
- The lead fills the file from the template and runs
  `python tools/check --handover FILE`, which holds the file to the template: a slot missing, headed twice or empty is
  a hit, and so is a file git could take into a commit or a clean could remove (one outside a `local/` folder that git
  ignores, or one whose place git cannot say); `none` fills a slot with nothing to say. A worktree cut before that
  check landed has no `--handover` (exit 2); there the main checkout's `tools/check` is run, and its template is
  the main checkout's own. A second hand-over rewrites the file whole, carrying forward everything the first held.
- "Design and build" means before step 4's first edit, once the sort, any readers and the design review, and Tyler's answers to
  them, are settled. "Build and review" means once step 5's focused checks pass, before step 6.
- The lead returns the file's absolute path once the check passes; the main agent runs the check again from the issue's worktree, and on a
  hit or a checker failure sends the output back to that lead and starts no fresh lead. If the lead can no longer be
  reached, the hits go to Tyler as choices. The check runs at no commit, no push and in no `verify`, since `local/` is
  ignored; `verify` holds only the template. Then the main agent starts a fresh lead as step 0 of `SKILL.md` says, adding "go on from that
  file at step 4's edits or step 6": the boundary it was written at names the step.
- Whether to hand over is the lead's choice; no token count triggers it. The fresh lead runs no step before that one, steps 1 to 3 included, because
  doctor, run again after `origin/main` has moved, would stop it on a line only Tyler can clear, which a single lead
  never meets before step 9. After a hand-over, a message of Tyler's for the issue goes to the issue's newest lead,
  and the issue goes back to that lead.
- In an idle period the issue stays the period's active issue across a
  hand-over: there is no second `--next`, `--watch` keeps running, and `--done` is recorded once, when the last lead
  returns. The main agent starts the fresh lead only once `python tools/idleq.py --period` shows the time and runs a
  build needs left, 15 minutes and 5 runs, or 8 for an `engine` issue, since each native subagent start counts as a
  run.

## Before the build

No ruling. Step 4 of `SKILL.md` points here.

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
  high-leverage choices (architecture, the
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
- Blind. Each worker starts apart, in a fresh context. In Claude Code it is a native subagent of type `reader`,
  never a fork, since a fork carries the lead's context; it runs on the session's model, since the Agent tool's
  `model` names no model of the large tier's Claude row. The two `request-reader`s get one prompt, word for word:
  the brief, then `Your reads` (Read, Glob, Grep), `The root` (the issue's worktree), `The tree` (the hash of the
  tree the build starts from), `The file list` (a file under the worktree's `local/` that names every path of that
  tree), `Repository instructions`, and the issue's title, body and comments as the dev's account wrote them, which
  are public already: a comment that narrows the request is part of it. Neither is given the proposal, the conversation, the lead's notes or the other's report. The lead edits
  nothing in the worktree until each has reported, so each reads the tree the build starts from; it then reads
  `git status`, since only a worker started as `reader` is kept from writing ("A worker's type"). The `design-reviewer` gets
  the same inputs and the proposal, once the request is settled.
- Where the lead checks: once the reports are in, before the first edit. It lays the two `request-reader` reports
  side by side: the `Outcome`, the `Keep` entries and the `Assumed` entries of each. A point both give is still held
  to the request, a design file or a ruling: agreement alone does not make a requirement. Where they conflict, the
  lead checks each against the request, the design files and the rulings, and sets aside the one they contradict,
  with that line as its reason. What is still open and would change what is built goes to Tyler as choices, with
  the concrete difference between the two outcomes and, where it helps, an `Unwanted` result and why. A conflict
  that would build the same thing either way is the lead's own choice, named in the build report. Each
  `design-reviewer` finding becomes a test or a change to the proposal before the build, or is dismissed with its
  reason in the build report; each `Decision` goes to Tyler as above. Before settling the design, follow
  "Weigh the findings" below.
- Not built: no tool runs either brief, so neither reaches the other two vendors;
  the trials #129 and #132 may add a runner. A lead in Codex or Antigravity has no form of either brief and
  starts neither. A consequential ambiguity then goes to Tyler as choices, with the two builds it would give, before
  the build rests on it; a design challenge it skips is named under "Not tried" in its build report.

## A builder

Tyler, 2026-12-09 and 2026-12-16. Step 4 of `SKILL.md` points here.

- An `engine` issue's code under `crates/` is built by a `builder` worker, `harness/agents/builder.md`, and never by
  the lead itself. The lead does the rest: the design and its readers under "Before the build", the gate files, the
  docs, focused checks, the review and the build report.
- In Claude Code the lead starts the builder as a native subagent of type `builder`, never a fork, with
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
  Tyler. `Assumed` and `Not tried` go into the build report's "Not tried". `Fault` is read as
  "A worker's fault" below says.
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
- Two rounds at most (Tyler, 2026-12-20): the build and one later round, whatever asks for the second, a timing run
  or a failing test included. A third round is never started, and a hand-over names the rounds spent under "What is
  built". What is still open then goes to Tyler as choices: land as it stands with what is open named in the build
  report, where the checks pass; cut the scope; or set the issue aside.
- A lead in Codex or Antigravity cannot start a builder yet: running the brief through `tools/dispatch.py` in a
  sandbox that can write is piece 3 of #45. There an `engine` issue stops at step 4 of the skill, and the lead tells
  Tyler.
- The guard of `tools/hook.py` holds a `builder`'s file writes to `crates/`, a manifest, a lock and an instruction
  file there apart, and its `git` and `gh` to what reads. A shell command that writes elsewhere is stopped by the
  brief and the lead's reading of `git status` alone. Its brief has no generated form for any CLI yet (piece 1 of
  #45).

## A worker's type

Tyler, 2026-12-19. The guard is `tools/hook.py`'s, and its docstring says what each type is held to.

- In Claude Code the lead starts each worker as one of three agent types, defined under `.claude/agents/`: its
  builder as `builder`, its doc-keeper as `doc-keeper`, and every other worker as `reader`, an `issue-drafter`
  and a worker that sorts or traces among them. A `reader` changes nothing: a write, an edit and a shell command
  that is no read are each refused before they run.
- No hook names the agent that started another, so the guard holds a worker by its type, and holds a `lead` to
  these three: its start of any other type, `general-purpose` and a fork among them, is refused.
- Where Claude Code says there is no such type, the session's checkout is behind `main`, where the definitions
  are. The lead starts no worker as another type in its place: it returns that fault to the main agent, which
  brings the checkout up to `main`, and goes on once the type is there.
- A call the guard refused is in the worker's `Fault:` slot. It is no reason to start the worker again as another
  type: what a worker could not change is the lead's to change.

## Waiting

Tyler, 2026-12-20, issue #301. The guard is `tools/hook.py`'s (`foreground-sleep`), and it holds every agent.

- A lead waits on a worker by ending its turn once the worker is started: a native subagent runs in the
  background, and its end, by its hand-back, wakes the lead.
- It waits on a long command by running it with `run_in_background` (in Claude Code) and ending its turn: the
  command's end wakes it. It waits on a condition by an `until` loop run in the background, or by Monitor for a
  stream of events.
- It never waits by sleeping in the foreground: a sleep in a loop, of any length, or sleeps over 10 s in all are
  refused, for every agent, the main agent among them.
- A lead's end of turn to wait is no return. It returns to the main agent only by its hand-back
  (`SubagentHandback`); Claude Code tells the main agent that a lead which stopped with work of its own running
  is waiting on its own background work.

## A test for a defect

Issue #243.

For Rust, a test written for a defect is shown twice, by the same command.
Before the repair (or with the defect put back, in a scratch clone), the test is run by its exact name, for example
`cargo test -p CRATE --locked -- --exact MODULE::NAME`, and its output shows one test ran and failed, with a message
that names what the defect does. After the repair the same command passes, and so does the nearby valid case. A build
that fails does not reproduce the defect: `cargo test` exits 101 on it, as on a failing test, so the exit code alone
cannot tell the two apart. Nor does a run in which the test never ran: a name that matches no test runs none and exits
0. The builder's `Tests:` slot says how the test failed before the repair, and the build report's "Tripped once" names
the two runs. The kept Python test and the kept proptest case already follow this for their own cases.

## The full check

Issue #309, which replaced #299's full run by the lead; bringing `main` in, Tyler, 2026-12-19. Step 8 of `SKILL.md`
points here.

- The full check, `python tools/verify.py`, is the pre-push hook's, run on every push: an agent's full run
  anywhere else is refused (`tools/verify.py`, `full-at-push`). A lead runs the focused checks alone, and no test
  file by hand, since `--focused` runs the test files of the tools the change touches. Its build report says full
  verification is pending until pre-push.
- Once step 7 is done, the `doc-keeper`'s report read back, the lead runs `git fetch origin`. Where origin/main has
  moved past where the branch left it, the lead brings `main` in itself with `git merge --ff-only origin/main`,
  which makes no commit. It then runs the focused checks on the merged tree, and the review where
  `python tools/review.py` says one is owed again; the stamp carries to the moved base once the new tree has
  passed them (`tools/check/reviewed.py`). A merge moves the base, so the evidence record's lines are set aside:
  the lead gives them again, `python tools/verify.py --evidence FILE`, before step 8's report.
- Where git refuses the merge, as when both sides changed one path, `main` is brought in at step 9 as before, by
  the main agent after the commit. Before the push it runs the focused checks on the merged tree, and the review
  where one is owed again.

## A correction

No ruling. Step 4 of `SKILL.md` points here, and holds no copy of the rule (Tyler, 2026-12-15).

- When Tyler gives a correction, the lead pauses or sets aside the work that rests on the premise he corrects,
  and the rest goes on. It states the corrected requirement, and traces the decisions, callers, code, tests and
  workers' tasks built on the old premise. It asks what it would build knowing the correction from the start,
  and weighs repair against replacement by the cost to come, risk and fit, never by work already spent; it says
  what stays, what changes and why. A question from Tyler that corrects nothing changes nothing.

## Weigh the findings

No ruling; issue #331. Step 6 of `SKILL.md` and "Before the build" point here.

Use the reports already in hand. Start no extra reader or council for this step.

- Before settling a consequential design in step 4, name the assumption that would change it if false.
  Check it against the request, design files and rulings even when every reader agrees. If the choice
  still turns on Tyler's intent, put the two outcomes to him before building either.
- In step 6, once the reading ends, compare the findings by the case each describes. Keep distinct
  failures even on the same line. Where claims conflict, use the smallest example that tells them
  apart and check the expected result against the requirement. Check a lone finding just as closely.
  Another reviewer's silence says nothing about that case.
- Combine compatible fixes and check that each case is covered. Still answer each finding separately.
  When a disagreement, a shared assumption or a lone finding changes the outcome, give the case, the
  evidence and what changed in one line: for design, in step 4's list, which a hand-over carries, for
  "Readers"; for fixes, under "The review". For a premise still untested, name the check that would
  settle it under "Not tried".

## While the second reading runs

No ruling; issue #300. Step 6 of `SKILL.md` points here.

- A second reading takes minutes, and neither the docs nor the build report's draft is in what it reads: the tree
  a reviewer reads and the stamp leave out `docs/`, and the draft is under `local/`. So once every finding of the
  first reading is answered and the focused checks pass on the fixes, the lead runs the review's next step as a
  background command (in Claude Code, `run_in_background`) and, while it runs, starts step 7's hand-over and step
  8's draft. A step that writes the stamp without reading again leaves both as they are, and step 7 goes on.
- The hand-over is by "Handing over" in `keep-docs`, staged first: the evidence record of the tree being read, and
  each answer of Tyler's given so far. The draft is the build report in step 8's slots, its "The review" slot
  left open.
- Until the step ends the lead edits nothing outside `docs/` and `local/`, since a moved tree voids the run, and
  neither the hand-over nor the draft holds a finding of any reading: a reviewer still reading may open a file
  of the checkout.
- Once it ends, the lead answers the second reading's findings, then settles both against its fixes. Each fix
  that changes what any doc must state, a doc not yet written among them, and each answer of Tyler's given since
  go to the same `doc-keeper` through SendMessage, with the evidence record refreshed; a lead in another CLI,
  which wrote the docs itself, makes the change itself. The draft's "The review" is filled, and each other line
  its fixes touch is brought into step. The hand-over is done by the "Done when" of `keep-docs`, and step 7 then
  puts its questions as ever.
- A step that wrote the stamp while a doc changed still ends saying the tree changed while it ran, since that
  last check takes in `docs/`: the stamp stands all the same. Once the docs are settled and the focused checks
  pass, the review is run once more, and it says the stamp stands for the tree.

## A worker's fault

- **A filled `Fault:` is a lead, never a verdict** (Tyler, 2026-12-13). It stops no stamp and fails no report.
  The lead reads it, puts right what the build can, and names each fault in its build report under "Not tried",
  with what became of it. A fault the lead cannot put right in the build is filed as an issue the first time, unless
  an open issue or "Not checked" in `docs/design/harness.md` already holds it; the build report then names that one. The lead is told by
  the printed line of the tool that reads the report: `tools/review.py` for a reviewer, `tools/idleq.py` for a
  tracer, `tools/land.py` for a pr-writer. A `doc-keeper`'s or an `issue-drafter`'s report reaches the lead through
  no tool, so this section is what tells the lead.

## What else the lead holds

- Work with no issue is reported in the session alone.
- An `AGENTS.md` line: the lead says what the line is, why no lower rule tier holds it and what it costs against
  the budget, and waits for Tyler's word.
- A design that only its issue needs stays in the issue; one that outlives it, a layout or an interface, is a
  design file.
- What the `doc-keeper` reports as missing from an owner outside `docs/` (a tool's docstring, a check's rule, a
  skill, a brief) is the lead's to write there before the build report; the focused checks and the review then
  follow as after any fix.
- `docs/design/harness.md` takes no account of a build. Where a build tries a thing its "Not checked" lists, the
  lead takes that entry out itself, and adds none: what the build leaves untried is in its report's "Not tried".
- A rule never stays in an issue thread. No CLI loads an issue by itself, so a rule settled there is written into
  its instruction file in the same change.
- While the reviewers read side by side, what the lead's own CLI keeps of `tools/review.py`'s output stays out of
  the checkout, where a reviewer could open another's findings.
