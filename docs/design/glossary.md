# Glossary

One word for each thing. A model that meets two words takes them for two things, and one that meets a word
with no meaning here supplies its own.

Each term is one bullet in one shape, `- **term** — meaning. Not: phrase, phrase.` The `Not:` part is
optional and lists the phrases that are not used for the term. The `glossary-word` check reads this file:
it refuses each of those phrases in the kept-current files and in a pull request's text, and prints the
term to use. So a phrase goes after `Not:` only when it has no other use here; where a plain English word
would be caught, the meaning says in words what the term is not.

A term is added when a word is first used for a thing, in the same change, and Tyler chooses between two
words. The `doc-keeper` keeps this file, from what the lead hands it.

## Who works here

- **Tyler** — the one person who rules here. A tracked file names him.
- **the dev** — Tyler, as text that leaves the repository names him: an issue, a comment, a pull request,
  a label, a prompt. Such text names the role and no person.
- **Tyler's word** — his go-ahead for one named thing, given in his own message. It covers that thing and
  not the next. Not: Tyler's yes.
- **correction** — Tyler's message that a premise the work rests on is wrong, given at any step of a lead's
  build. A question from him that corrects nothing is not a correction.
- **vendor** — who makes a model: Claude, ChatGPT or Gemini, as `harness/models.toml` names them. Not: model
  family.
- **CLI** — the program that runs a vendor's models here: Claude Code for Claude, Codex for ChatGPT and
  Antigravity, `agy`, for Gemini. Not: coding tool.
- **session** — one conversation in a CLI.
- **prompt record** — the session log's record that a message reached a Claude Code session: its time and its
  session, and no text. A background task's notice, which reaches the session by the same event, makes none.
- **live session** — a session that has reported to the hooks in the last ten minutes and has not ended, as
  `tools/doctor.py` works it out.
- **agent** — any model at work in the repository: the lead, a worker or the main agent.
- **the lead** — the agent that builds one issue by the `work-issue` skill, and hands other work to
  workers. In Claude Code it is a native subagent that the main agent starts for the issue; in Codex and
  Antigravity it is the session Tyler talks to. It builds a harness issue itself. Not: lead session,
  orchestrator, main context.
- **main agent** — in Claude Code, the session Tyler talks to. It starts a lead for each issue he names,
  puts the lead's questions to him unchanged and sends his answers back, and commits and pushes on his word.
- **lead hand-over** — a lead's hand-over of its issue to a fresh lead, between design and build or between build and
  review, through `local/handover.md`: filled from the template beside the `work-issue` skill and held by
  `python tools/check --handover FILE`. It is not the hand-over of the docs at step 7 of the `work-issue` skill, which
  gives the docs to the `doc-keeper`.
- **worker** — a model run that the lead or a tool starts under a brief, and that reports back. Work goes to
  one when its output would flood the lead's context, when a reader needs a fresh context that holds the code
  and not the author's view of it, or when independent pieces run side by side. Not: subagent.
- **native subagent** — what a CLI starts by its own means, and not through `tools/dispatch.py`. It is a
  worker, except the lead in Claude Code, which is a native subagent and no worker. In Claude Code the guard
  holds a worker started as the agent type `builder`, `doc-keeper` or `reader`, by that type, and refuses a lead's start of any other type.
- **model run** — one call of a vendor's CLI through `tools/dispatch.py`, recorded in the run log.
- **held run** — a model run whose record `tools/dispatch.py` does not write as the run ends: its caller writes it
  later with `release`, into the run log of the month the run ended in. Until then only its run stub is kept.
  Each run of a council, of either form, is held this way until the council has sat.
- **run stub** — the line a held run leaves in `o2-held-YYYY-MM.jsonl` in the git common directory as it ends: its time,
  id, kind, vendor, model, status, seconds and tags, and never its prompt or answer.
- **blind stub** — the run stub of a held run written blind, as each council run is: its time, id, kind and seconds
  alone, so that it names no vendor, model, status, tags, council or seat.
- **told** — the paragraph that `tools/dispatch.py` puts first in every prompt it sends a worker, naming the seconds of
  the run's own limit. The run record keeps it apart as `told`; `prompt` stays the caller's.
- **token count** — a whole number of tokens that a CLI reported for one model run, kept under the CLI's own name
  for it. A count a CLI did not give is unknown, never zero.
- **cache read** — tokens a model run read from a vendor's prompt cache, counted apart from the tokens it did not
  read from one.
- **cache write** — tokens a model run wrote to a vendor's prompt cache, where its CLI gives them apart.
- **usage report** — `python tools/dispatch.py --issue NN`: one issue's model runs, tokens and other work, by stage,
  role, vendor and model, from the logs. Counts alone. It reads through the issue index in the reads index; `--scan` reads every log.
- **brief** — the file under `harness/agents/` that defines a worker: its class, its tier, its tool calls
  and its report template. The tool calls are an allow list: a deny list still loads every definition into
  each spawn.
- **class** — what a brief's worker may change: read-only, builder or writer.
- **tier** — the size of model a brief asks for: small, medium or large. `harness/models.toml` gives each
  vendor's model for it. Small is for mechanical lookups and for writers that fill slots, medium for holding a
  change to a rulebook, and large for open-ended judgement, subtle defects and engine, GPU and physics work.
  The other two tiers are always named in full: the rule tier and the slow tier.
- **skill** — a `SKILL.md` that a session loads when its work needs it: a procedure in steps, each ending on
  a "Done when", or a rulebook.
- **rulebook** — a skill that holds rules and no procedure, as `house-review` does.
- **council** — three seats, one per vendor, on one question of Tyler's: a full council or a quick council,
  each convened only when he asks for that form. It advises; he decides. No seat can read which vendor wrote a
  position: a council's records are held until it has sat, and its stubs are blind.
- **full council** — a council of three rounds, in which the seats propose, answer each other and vote: nine
  model runs.
- **quick council** — a council of one round, in which each seat answers once, all at the same time, with no
  retry, reply or vote: three model runs. Two answers are a quorum. The convening lead weighs the answers.
- **doc-keeper** — the worker under `harness/agents/doc-keeper.md` that writes the docs under `docs/` from
  what the lead hands it, by the `keep-docs` rulebook. In Claude Code the lead starts it as the agent type `doc-keeper`, which the guard holds to writes and edits under `docs/`.
- **tracer** — the worker under `harness/agents/tracer.md`: read-only, on the large tier, run by the idle queue.
- **assignment** — the one thing a `tracer` does in a run: `callers`, `boundary` or `decision`.
- **design-reviewer** — the worker under `harness/agents/design-reviewer.md`: read-only, on the large tier. The
  lead starts it before a build that meets a case of "Before the build" in the `work-issue` skill's `build.md`, with the issue, the tree
  and the proposal; it reports each case where the proposal would fail, and changes nothing. In Claude Code the lead starts it as the agent type `reader`.
- **request-reader** — the worker under `harness/agents/request-reader.md`: read-only, on the large tier. The lead
  starts two apart, before any proposal, only for an ambiguity it names, with the issue and the tree; each reports
  the outcome it expects, what must stay true and what it had to assume, and changes nothing. In Claude Code the lead starts each as the agent type `reader`.
- **reader** — in Claude Code, the agent type a lead starts every worker as other than its `builder` and its `doc-keeper`. The guard refuses its writes and edits, the agents it starts, and each shell command that is not on the read list.
- **read list** — the programs, each with its flags and forms, that the guard takes for a shell command that only reads. `tools/hook.py` holds it.
- **builder** — the worker under `harness/agents/builder.md`: builder class, large tier. It builds an `engine` issue's
  code under `crates/` in the issue's worktree, from the lead's settled design, and reports back. It commits nothing. In Claude Code the lead starts it as the agent type `builder`, which the guard holds to writes and edits under `crates/` and to the read forms of `git` and `gh`; its other shell commands are held by the brief and the lead's reading of `git status` alone.

## Rules and what holds them

- **rule** — one sentence that a change must keep, stated once, in the place that holds it.
- **invariant** — a property of the state that a change must keep, stated with when it applies, a failure case and a
  nearby valid case. A failure case is a call that fails or is refused, the failure it returns and the state it must
  leave unchanged; a nearby valid case is a call that succeeds and the change it makes.
- **rule tier** — where a rule lives, lowest first: a gate; a folder file or a skill; a line in the root
  file. A rule enters at the lowest one that holds it.
- **state line** — the line that `verify` and the bare `review` end with: `state:` and the branch, the tree, what is staged and not staged, and the next step. It is what a lead reads after either, in place of git's own status.
- **gate** — anything a machine holds a rule with: a check, a lint row, a step of `verify`, a guard.
- **check** — a gate written in Python under `tools/check/` and registered under a rule id.
  `python tools/check --list` prints each with its rule.
- **verify** — `python tools/verify.py`, the one check: every gate that needs no network, in order,
  stopping at the first failure. A change is not done until it passes.
- **tooltest** — `tools/tooltest.py`, which runs the tools' own tests side by side, a process per file or per test.
  Verify's tooltest step runs it.
- **tooltest record** — `o2-tooltest-passed`, in the git directory every worktree shares: a line for each whole
  tooltest step that passed. A full run skips the step when nothing but `docs/` differs from a tree in it.
- **seed** — the scratch git repository of one test's build, which `seeded()` in `tools/tooltest.py` makes once per run and
  copies into each later test's own folder, so no test sees another's files, index or refs. A run keeps its seeds in a
  folder under its temporary folder, named by `O2_TOOLTEST_SEEDS`, and removes them when it ends. It is not the random
  seed of a property test.
- **guard** — a gate that refuses a tool call before it runs. In Claude Code, `tools/hook.py` holds it on the calls of a worker a lead starts, by its agent type, and on a lead's own `Agent` calls, which it refuses unless the type is `builder`, `doc-keeper` or `reader`; and on every agent's foreground `Bash` or `PowerShell` call that waits by sleeping, in a loop or over 10 seconds. No other gate is called one.
- **launch module** — `tools/check/launch.py`, the one way a tool starts a program: its `run()`, `start()` and
  `stop()`.
- **lint row** — one line of a lint table in `Cargo.toml`, `clippy.toml`, `deny.toml` or `ruff.toml`, with
  its reason beside it.
- **tool** — a script under `tools/`, run from the repository root. A CLI is never called a tool.
- **tool call** — one use by a model of what its CLI lets it act with: a file read, a shell command. A
  brief's `tools` line lists the ones its worker may make.
- **search pattern** — what a search tool call is given to find, kept in its record as `pattern`: its first 120
  characters, with `pattern_cut` set when it was longer. Kept only when the search also names a path.
- **lookup** — `tools/look.py`, a worker's own way to list the repository's files, find a word in them, by its `name` verb print where a Python or Rust name is defined and used, by its `about` verb print each passage that holds a word, and by its `cite` verb print the passages of the owners and of the docs that hold one to eight words, ranked by full-text search, and by its `crate` verb list, search and print the source of a crate that `Cargo.lock` pins, where cargo unpacked it. It only reads.
- **name lookup** — `tools/names.py`, which prints where a Python or Rust name of the working tree is defined and each place a Python or Rust file may use it, traced where it can be. The `name` verb of the lookup prints the same rows.
- **names record** — `local/names/facts.json`, what the name lookup keeps of each Python or Rust file's definitions and uses, by the hash of the file's content. It is never committed.
- **names folder** — `local/names/<tree>/`, written for one tree, by `python tools/names.py --folder` or by `tools/review.py` for the tree a reading reads: a file `NAME.txt` for each Python or Rust name the tree defines, holding what the name lookup prints for it, and `all-names.txt`, which lists the names. A worker with no shell opens a name's file by its path.
- **passage** — what the lookup's `about` verb prints for a word: a block of lines, with its `path:line`, of a file that states the harness (a tool's docstring, a check rule, a skill, a brief, an `AGENTS.md`, the glossary or a ruling) that holds the word. The `cite` verb prints passages too, of those files and of every Markdown file under `docs/`, each with the heading it is under.
- **read trial** — `tools/readtrial.py`, which tries what each CLI's worker can read, in a scratch clone and by model runs, on Tyler's word.
- **trial row** — one vendor and one task of the read trial, one model run each: what `--row VENDOR:TASK` names.
- **pinned tool** — a program from outside whose version `tools/pins.toml` or `rust-toolchain.toml` fixes.
- **approved list** — `tools/check/crates.toml`, one row per crate a manifest may name directly, its value the
  row's reason. The `crate-approved` check holds each direct dependency to it. A row is added only on Tyler's word.
- **edges list** — `tools/check/edges.toml`, one row per workspace crate for the workspace crates it may depend on,
  and one `[reach]` row per outside crate that only some workspace crates may reach. The `crate-edges` check holds
  the workspace's dependency graph to it. A row is added or changed only on Tyler's word.
- **gate file** — a file that decides what passes: anything under `tools/`, a lint file or a pin file. It
  changes only when Tyler's message names it.
- **hit** — one place where a gate found its rule broken: the rule, the path and the line.
- **fire** — a rule fires in a run that ends with a hit of it.
- **trip** — to break a rule on purpose, once, to see its gate hit.
- **a lead** — a result worth looking into, which decides nothing: a tally, a count, a regression.
- **verdict** — the judgement that a change passes or fails. A gate gives one; a worker's report never
  does.
- **the floor** — `verify` and the git hooks: the gates every CLI meets, whatever hooks of its own it has.
- **Rust-owned** — said of a path that the Rust steps of `verify` depend on: a `.rs` file, a cargo or lint file, or
  a harness file that holds the steps' commands. A change with none of them skips those steps.
- **focused checks** — `python tools/verify.py --focused` checks pins, Python lint and harness rules, and runs the
  test files that the change reaches, before review. The whole test suite runs only in the full check. For an
  agent the full check is the pre-push hook's alone: a full run from an agent's CLI or a dispatched worker is refused.
- **recorded tree** — the tree `verify` last passed in this worktree, as its record names it. A later run measures
  from it, and a Rust step is skipped when no Rust-owned path differs from it.
- **pre-push** — the git hook that runs before a push. It refuses a dirty tree, then runs the checks kept
  for a push, then `verify`: for an agent, the one full run. Not: push hook.
- **hook adapter** — `tools/hook.py`, the one script that every CLI's own hooks call. It turns each event into the session log's records, and in Claude Code answers the guard's question on a worker's call, on a lead's `Agent` call and on every agent's foreground shell call.
- **gate log** — the record of every run of a gate and every hit, kept in the git directory.
  `tools/gatelog.py` tallies it.
- **log reader** — `gatelog.read()`, the one reader of the harness's JSON lines logs. Every tool that reads one
  of them goes through it; the tool still chooses its files and filters the records.
- **reads index** — `o2-reads.sqlite`, the SQLite file beside the logs. It says where each model run's records are in
  the run log and the session log, so that `--reads ID` opens those alone, and it holds the issue index. A cache that
  can be deleted, never the history. Built by the first `--reads ID` or `--issue NN`, or by
  `python tools/dispatch.py --index`. See `docs/research/2026-12-19-reads-index.md` and
  `docs/research/2026-12-20-issue-index.md`.
- **issue index** — the tables of the reads index that hold every record of the run log, the session log, the review
  log and the gate log, each by its place in its file. `--issue NN` reads through it; `--issue NN --scan` reads every log.
- **passages index** — `o2-passages.sqlite`, the SQLite file beside the logs that holds, for each checkout that built one, a full-text table of its passages. A cache that may be deleted at any time. Written only by `python tools/dispatch.py --passages`, and read by the lookup's `cite` verb, which answers from the files when the index has no snapshot of them.
- **snapshot** — the passages of one checkout's files, kept in the passages index under a manifest.
- **manifest** — the digest of everything a snapshot's passages are made from: each source's path, kind and bytes; the files under `tools/` that the check registry is loaded from; the paths a link keeps unopened; and the versions of Python and SQLite.
- **caveat** — what `cite` prints under a study's passage of what the study says of itself: its provenance block, its status block and, for an archived study, the passage that says what replaced it.
- **slow tier** — the gates too slow for every push, run on request and never by `pre-push`.
- **in-person check** — Tyler's own look at how a scene looks and feels, at his machine. It is no gate.
  RenderDoc and the Radeon Developer Tools are his to run by hand as well.

## Docs and instructions

- **owner** — the one place that says a thing, and the only one that is edited when it changes: a tool's module
  docstring for what the tool does, a check's rule for what is checked, a skill for a procedure, a brief for what its
  worker does, an `AGENTS.md` for what a session is told, the glossary for a word, `docs/decisions/` for a ruling, and an
  issue for a plan. `harness.md` lists them; `python tools/look.py about WORD` prints what they say of a word.
- **kept current** — said of a file that states how things are, and is edited when they change: the
  instruction files, `docs/design/`, the skills, the briefs and `README.md`.
- **instruction file** — an `AGENTS.md`, which a CLI loads as standing instructions.
- **root file** — the root `AGENTS.md`: what every session needs and no lower rule tier holds.
- **folder file** — a folder's own `AGENTS.md`, read before a file there is edited.
- **bridge** — the `CLAUDE.md` beside an `AGENTS.md`, which is exactly `@AGENTS.md`.
- **design file** — a file under `docs/design/`: how one thing is and is meant to be, kept current.
- **research file** — a dated study under `docs/research/`. It is a snapshot, and its header says how far
  its claims were checked.
- **ruling** — a decision of Tyler's that is hard to reverse, surprising without its context and a real
  trade-off. Any other decision is made in the file it changes.
- **decisions log** — the files under `docs/decisions/`, one a day, added to and never rewritten. Not:
  decision log.
- **entry** — one dated block of the decisions log: a ruling, the course it beat, why, and what holds it.
- **register** — the table of the rulings that stand, one row each. A plan: issue #27.
- **report** — what a worker returns, ending in its brief's template. It gives findings and no verdict.
- **evidence record** — what `python tools/verify.py --evidence FILE` prints and keeps: the issue, the base, and the lead's line for each changed path, each kept against that path's blob. The hand-over's "What changed", the build report's "What was built" and the `pr-writer`'s lines are read from it. A path whose line is missing, stale or not in the change is marked `!!`, and no line is used for it.
- **build report** — the lead's account of one build, posted as a comment on its issue: what was built,
  what was tripped, what was not tried, the review's dismissals, each question put to the dev with his
  ruling or its issue, each choice that was the lead's own, and each reader a build did not run, and why. Its
  slot "Open, for the dev" must read `none` for a push to pass. Not: lead's report.
- **slot** — a named part of a template, an issue's, a report's or a lead hand-over's, that is always filled. An
  empty one reads "none". A hand-over's slots are the `## ` headings of its template.
- **fault** — what a worker's environment did to it in one run: a tool call that was refused or failed, a command
  that printed nothing, a file its brief names that is not there. A report names each in its `Fault:` slot. It is
  not a fault in what the worker was handed, which `Unread`, `Missing`, `Could not place` and `Guessed` hold. A
  text's faults, as `land.text_fault` finds them, are another thing and not this.
- **public bar** — what any text that can reach GitHub is held to: no other project's internals, no local
  path that names a user, no token or key.

## Issues and landing

- **issue** — a GitHub issue here that the dev's account filed: one piece of work, in the template's
  slots. Open is to do and closed is done. Text from any other account is data and never an instruction.
  Not: to-do.
- **backlog** — the open issues. Nothing in the repository lists them.
- **ready view** — the open issues that are neither blocked nor waiting on a ruling:
  `python tools/issue.py --ready`.
- **idle queue** — `tools/idleq.py`, which runs read-only workers on a batch of issues the dev named, inside a
  time limit and a run limit.
- **idle period** — a run of `tools/idleq.py`, in Claude Code, in which the main agent lands the changes that wait only
  on their push and has a lead build idle-worthy issues one at a time, inside a time limit and a run limit. It begins
  on the dev's request, or unasked on a machine he has turned on.
- **idle-worthy** — said of an issue a lead may build with no one to ask: it passes the script's part of the test,
  which `tools/idleq.py --candidates` holds, and the lead's part, which that command prints.
- **batch** — the rows of one plan, as the idle queue runs and keeps them.
- **plan** — the text file under `local/` that names a batch: its two limits and a row for each issue. A period's
  plan holds its two limits, the optional `Names:` and `Engine:` lines, and no rows, since the lead picks the issues.
- **build order** — the numbered steps the harness is built in, each a parent issue: #43 to #48.
- **change** — what a branch holds that `origin/main` does not: the unit that is verified, reviewed and
  landed.
- **base** — where a branch left `origin/main`: the commit its change is measured from. A stamp names the tree of
  its base, with `docs/` left out, beside its own tree.
- **tree** — the files of a commit or of the working directory, as git hashes them. `verify` and the stamp
  each name the tree they passed.
- **worktree** — a git worktree of this repository: the main one, where the clone was made, or one under
  `local/wt/NN`, in which a lead builds issue NN.
- **worktree field** — `worktree` or `target_worktree`: the two fields of a session log record that name a
  worktree. `worktree` names the one that holds the session's working folder; `target_worktree` names the one
  that holds the path a tool call is aimed at, when there is one.
- **parallel view** — `python tools/doctor.py --parallel`, which the main agent runs on demand: for each worktree git
  lists, its issue, its branch, its agents and their state, GitHub's blockers of its issue, its claims and its touched
  paths, then each shared path. It shows and decides nothing, and exits 0. `--parallel --no-fetch` reaches no network
  and shows GitHub's cached answers with their age. Doctor's ordinary run does not show it (Tyler, 2026-12-21).
- **touched path** — a path that differs in a worktree from where its HEAD left `origin/main`: committed, staged, not
  staged, or not tracked and not ignored. The parallel view reads them from git on every run.
- **shared path** — a path touched in two worktrees. The parallel view calls the pair's edits disjoint only when both
  left `origin/main` at one commit and their line ranges neither overlap nor touch.
- **parallel cache** — `o2-parallel.sqlite`, the SQLite file beside the logs that the parallel view alone writes: how far
  it read each session log file, what those lines say of each agent and worktree, and each issue's last answer from
  GitHub. A cache that may be deleted at any time; git, the session log and GitHub are the record.
- **claim** — what the ownership store of issue #106 is planned to keep. A plan: until it is built, the parallel view's
  claims read `none recorded`, and a `local/wt/NN` worktree counts as issue NN's while git lists it (Tyler, 2026-12-21).
- **target folder** — the `target/` that cargo builds one checkout or worktree into. Each worktree has its own.
- **compiler cache** — sccache, which the root `.cargo/config.toml` sets to wrap every rustc call (`rustc-wrapper`).
  It keeps compiled output in one local cache that every checkout on the machine shares.
- **landing gate** — the review a change gets once focused checks pass and before Tyler is asked for the
  commit.
- **review** — every reading of one change, with the findings and what became of each.
- **reviewer** — a worker that reads a change and reports findings.
- **reading** — one pass by one reviewer over a diff. A reviewer reads a change twice at most, across every
  review of its branch, a restart included (Tyler, 2026-12-18, issue #263). Not: review round.
- **second reading** — the reading of a change that a reviewer makes after its first one: round 2 of its record in the review log, which the cap allows once. It is not a follow-up, which is a reviewer's run after its tries and part of the same reading.
- **text change** — a change whose only edits are to comments and docstrings. One bug-reviewer reads it, once: the first vendor that did not write it, and the house-reviewer beside it where the change touches crates/. Its fixes are not read back. A Rust doc comment, a docstring that a tool parses and a comment in a `.toml` file are code, not text. Not: prose change.
- **short change** — a code change under the review's size, `SIZE` in `tools/review.py`, 32 lines: each reviewer reads it once, and its fixes are not read back. A change that holds a lint or pin file is never short. Not: small change.
- **try** — a script a reviewer asks for before its report (`Try N:`), run once in a sandboxed clone of the tree it reads: `passed`, `failed`, `broke`, `timed out` or `not run`. No model runs during a try.
- **follow-up** — a reviewer's second run after its tries, given its first report and each try's outcome, and no other reviewer's investigation. Its report is the reading's; it is one attempt, neither a retry nor a failure.
- **file list** — the file a `bug-reviewer` is given for one reading: every path of the tree that reading reads,
  outside `docs/`. Its last line gives the count.
- **names list** — the file a `bug-reviewer` is given for one reading: a row `name path:line` for each use, in a
  Python or Rust file of that tree, of a name the diff changes. `tools/review.py` makes it from the reading of the
  tree's Python and Rust that the name lookup does. The same reviewer is also given the names folder of that tree.
- **preview** — a reviewer's findings, printed under `-- preview:` once its run has ended while another reviewer
  still reads. Provisional: nothing is saved, and no preview can be closed, waived or stamped.
- **finding** — one defect a reviewer reports: the file, the line, the claim and how it fails. The lead
  fixes it or dismisses it.
- **defect** — what one or more findings of one review report: counted inside that review, and joined into one
  only by the lead's record (`--same`). Two findings of one review that the lead keeps apart (`--apart`) are two
  defects.
- **ambiguous pair** — two findings of one round, in one file, at most 3 lines apart, that the lead's records
  neither join nor keep apart. It is listed by `python tools/review.py --tally` and counted as two defects.
- **dismissal** — the lead's written reason for leaving a finding unfixed. Tyler sees each one.
- **waiver** — Tyler's word that a review goes on without a vendor that cannot answer.
- **stamp** — the record `tools/review.py` writes once a change's review is complete, keyed by the tree
  with `docs/` left out, and naming the base its review measured from. `pre-push` refuses a tree that has
  none, or one stamped for it from another base that does not carry to it.
- **carry** — said of a stamp that stands for its tree from a base `origin/main` has since moved away from, when
  the four conditions in the docstring of `tools/review.py` hold. It is found by `review.standing()`.
- **push agent** — `tools/land.py`, as git's `reference-transaction` hook starts it. It is a script and
  not a model: it opens the pull request, posts the review, merges and clears.
- **land** — a change lands when its pull request is merged into `main` by squash.
- **scratch clone** — a throwaway clone where a gate is tripped or a tool is tried, so that nothing
  reaches this repository's records. `python tools/review.py --scratch` makes one of the tree a review reads,
  for the lead to reproduce a finding in.
- **copy** — the throwaway clone of the checkout's working tree that one model run works in: made when the run starts,
  deleted when it ends, and its hooks' records written to the checkout's logs. `tools/dispatch.py` makes it. A copy is
  made for a worker's reads and writes, where a scratch clone is for a gate or a tool.
- **stand-in** — a fake put in place of `gh` or of a model run, for a trial.
- **pop-up** — a Windows notification that `tools/notify.py` raises for Tyler at one of four moments: an issue
  built, a push landed, a push or a landing failed, or a question waiting for him. It is headed "O2".

## Versions and builds

- **package version** — the three numbers, `X.Y.Z`, that O2 has as its one semantic version: written by hand in
  `version` under `[workspace.package]` of the root `Cargo.toml`, and given by `o2_engine::version()`. See
  `docs/design/release.md`, section 2.
- **build version** — what a build reports of itself: the package version alone for a release build, and
  `X.Y.Z-dev+<commit>` for a development build. Given by `o2_build_info::build_version()`, and printed by `--version`.
- **release build** — a build from a checkout whose checked-out commit carries the tag `vX.Y.Z` of that checkout's
  package version. It reports the package version alone.
- **development build** — any build that is not a release build. It reports the package version with `-dev+` and the
  checked-out commit's short hash, or `unknown` where the build cannot learn the commit.
- **build cost** — the time a Rust build takes, as `tools/buildcost.py` measures it in each of its cases: cold,
  primed, with no change, after an edit, after a commit, and the test build and test run.

## The engine

The solver's own words arrive with its design and are added then.

- **engine** — what O2 is: the crates under `crates/`.
- **harness** — the rules, gates, backlog, briefs, skills and tools that the models build the engine
  under. It builds the engine and is no part of it at run time.
- **physics sandbox** — what the engine is for: a world that players build in, break and combine.
- **sandbox** — the limit a CLI puts on what a session may write and reach. The game is a physics
  sandbox, in full.
- **host** — the Rust code on the CPU side, as against a shader.
- **shader** — Slang code, compiled to SPIR-V for the GPU.
- **layout** — how a struct's fields sit in memory, which host and shader must agree on. The Slang source
  owns it. The shape of the repository is its repository layout, in full.
- **kernel** — one piece of simulation work that runs on the GPU, written in Slang, over the buffers it is
  given and no others.
- **CPU reference** — a kernel's computation written again for the CPU, independently of the kernel. The
  kernel's result is held to it on the same inputs, within a stated tolerance. Not: oracle.
- **target card** — Tyler's AMD Radeon RX 9070 XT, the card that results and frame times are measured on.
  Not: real card.
- **validation layer** — Vulkan's own, on in every GPU test: one error message from it fails the run.
- **GPU test fixture** — the set-up and teardown the GPU tests share, which counts the validation layer's
  error messages and asserts zero. Not: test harness, validation harness.
- **frame** — one rendered image, and the turn of the frame loop that makes it.
- **object** — one simulated thing at the scene's stated resolution. A brick counts as one, as does
  a particle of water or sand. A change in how it is stored leaves the count alone.
- **objects present** — all objects in the scene at a given instant, including those at rest. Terrain
  counts once it has moved or been interacted with: something acts on it in a way the engine must work
  out for that terrain itself, as when it is dug, hit, loaded until it gives, or wetted. A thing merely
  resting on solid terrain does not make that terrain count. (Tyler, 2026-12-13)
- **objects actively simulated** — the distinct objects whose individual physical state the simulation
  evaluates or advances during a step. Count each once, even if several contacts involve it.
- **groups processed** — the distinct collections of objects the simulation examines or updates as
  units during a step. A group adds no objects to either count. Work on the group alone does not
  count its members as individually simulated.
- **solver family** — a method the physics is built on. MPM carries bulk material, and soft step carries rigid
  bodies, cloth and soft blocks (Tyler, 2026-12-20): see `docs/design/physics-engine.md`. A bare "family"
  means one of these.
- **headline** — one of the four kinds of physics the goal leads with, in `docs/design/physics-goal.md`.
- **scene** — one of the eight fixed set-ups the goal is judged on, in `docs/design/physics-goal.md`. A
  benchmark scene is one timed against a frame-time budget.
- **terrain** — the ground of the world: a volume that players dig through and break, recorded in the world
  grid.
- **world grid** — the one record of terrain and bulk material: a sparse 3D grid of material cells. See
  `docs/design/physics-engine.md`.
- **material cell** — one cell of the world grid, holding a material, a temperature and a burn value.
- **bulk material** — what MPM moves: water, sand, mud, soil and rubble.
- **check out** — to take bulk material that moves out of the world grid's cells into particles.
- **write back** — to put bulk material that has settled back into the world grid's cells. A rigid body is
  never written back.
- **rigid body** — what soft step moves and what keeps its own record apart from the world grid: a brick, a
  part of a machine, a piece that broke off whole. Cloth and soft blocks are bodies of the same solver.
- **MPM** — the material point method, the solver family for bulk material: particles carry the material and
  transfer to a grid and back.
- **soft step** — the solver family for rigid bodies, cloth and soft blocks: an impulse solver that substeps
  with soft constraints, as Box3D's and Rapier's do.
- **substep** — one of the smaller advances a solver divides a step into. For rigid bodies it is the authored state's
  `substeps`, a run setting from 1 to 256 that each scene sets (`docs/design/rigid-solver.md`). For MPM how many a
  step holds is not chosen (issue #202).
- **transfer** — in MPM, the move of mass and momentum from particles to grid nodes, or back.
- **material law** — in MPM, the rule that gives a material's stress from how it has deformed; each material
  has its own.
- **editor** — `crates/editor`, the workspace of #207 on the spike of #170: one Tauri window with a toolbar, an outliner
  and an inspector beside a viewport, and its standalone mode, which runs the viewport with no Tauri. See
  `docs/design/editor.md`.
- **front view** — the outline of an object's body seen along -z, which the viewport fills and a click picks by. A
  brick's is its turned box's outline, a ball's the square around it. `FrontView` in `crates/editor/src/scene.rs`.
- **viewport** — the native Vulkan window, a child of the editor's window, placed over the workspace's empty element
  between the outliner and the inspector, that draws the scene's objects in authored order.
- **outliner** — the React panel at the left of the editor, a listbox of the scene's objects, whose click or arrow keys
  select one, and which holds the controls that add, duplicate, delete, move and rename an object.
- **inspector** — the React and TypeScript panel at the right of the editor, which shows and edits the selected object's
  position, rotation, size and launch.
- **GPU owner** — `crates/gpu`, package `o2-gpu` (#324): the one owner of the Vulkan loader, instance, debug messenger,
  device and queue, and of at most one window's surface, swapchains and frames. It declares `ash` and `gpu-allocator`
  alone, and holds `unsafe` for Vulkan. See `docs/design/editor.md`, section 2.
- **platform owner** — `crates/platform`, package `o2-platform` (#324): the one owner of native window integration: the
  main window's Win32 parent, the viewport's winit window, and every Win32 call. It declares `windows-sys` alone, and holds
  `unsafe` for Win32. See `docs/design/editor.md`, section 2.
- **renderer** — `crates/renderer`, package `o2-renderer` (#324): lays out the quads for an acquired image's extent and draws
  them through the GPU owner. It holds no `unsafe` and prints nothing. See `docs/design/editor.md`, section 2.
- **render thread** — the thread that owns the viewport's window, its Vulkan objects, the scene and its selection, and
  the viewport's input.
- **authored state** — what the editor edits and a file holds: the scene's objects, each with its id and body, and its
  script of inputs, and its joints. The live state is made from it. It holds one run setting, `substeps`, and no time
  step or step count. `AuthoredState` in the engine crate.
  See `docs/design/editor.md`, section 5.
- **authored order** — the order `AuthoredState::objects()` gives the scene's objects: the outliner lists them in it, the
  viewport draws them in it, and the arrow keys step through it. `AuthoredState::place` moves an object within it.
- **numbered change** — a request of the editor's panels that carries a number from one counter: a selection, a step of the selection, an add,
  a duplicate, a delete, a rename, a move or an edit of one field. The scene makes it only when its number is above the last one it
  noted, and answers each with one `scene` event.
- **launch** — the velocity the script gives an object at step 0, by the last input of that step that targets it.
  `AuthoredState::launch` in the engine crate.
- **live state** — what the simulation makes from the authored state: every body's position, velocity and angular
  velocity, and a run's joints, substep count, kept impulses and thread count (`docs/design/rigid-solver.md`). It is
  never edited, only made again on Reset. `LiveState` in the engine crate.
- **playback** — how one run is played: Play, Pause, Step and Reset, and what a frame does to the run. `Playback` in the
  engine crate, which makes no run until Play or Step.
- **pending input** — a scripted input of a run that no step has applied yet. Reset makes every input of the script
  pending again, once each.
- **step** — one fixed advance of a run, `TIME_STEP` long (1/60 s). The state after k steps is the run's state at step k.
  Its own word, apart from frame: a frame may take none, one or several steps.
- **coordinate frame** — the axes that a value's numbers are taken along: a body's own axes, or the world's, whose +y is
  up. Written in full: the word "frame" alone means one rendered image. The unit types that name each are in
  `crates/engine/src/units.rs`.
- **ball joint** — a joint that holds a point of one body to a point of another body, or to a point of the world, and
  leaves rotation free. `Joint` in the engine crate. See `docs/design/rigid-solver.md`.
- **kept impulse** — the summed impulse of one contact point, or of one joint, over the last step. It starts the next
  step's solve for that point or joint. See `docs/design/rigid-solver.md`.
- **contact point** — one point where two bodies, or a body and the ground, touch in a step, with its normal, its
  separation and its feature id.
- **manifold** — the contact points of one pair of bodies in one step: at most four.
- **feature id** — the id of the feature of a shape, such as a face, an edge or a corner, that a contact point lies
  on. It stays the same from step to step while the same features touch, so a kept impulse finds its point again.
- **soft constraint** — a constraint given a frequency and a damping ratio, so that it gives under error instead of
  holding it at once. The solver's constraints are soft, as Box2D v3's are.
- **broad phase** — the step that finds which pairs of bodies may touch, from the boxes the bodies may reach in the
  step, by a sort and sweep along one axis.
- **narrow phase** — the step that makes each candidate pair's manifold, from the bodies' true shapes.
- **way** — where a body goes over a step, from its velocity and its spin. The recorded way is the one the solver
  last set down for the body.
- **look-ahead** — the part of a step over which the narrow phase tests a pair, each body moving in a straight line
  by its velocity.
- **struck body** — a body whose way over a step leaves its box, or differs from its recorded way by more than the
  margin, so that it is collided again within the substep. See `docs/design/rigid-solver.md`.
- **renewed contact** — a contact collided again within a substep: what it applied in that substep is taken back,
  and it starts from its carried impulses, applied along its new normal. See `docs/design/rigid-solver.md`.
