# What `harness.md` held that no owner holds, as it was cut on 2026-12-18

> **Provenance.** Moved here on 2026-12-18 from `docs/design/harness.md`, by the lead of issue #157, which cut
> that file to the repository's layout, its owners and what is not checked. Every passage below is word for
> word as that file held it at commit `edcf04e`, whose lines the italic lines count; the name lookup's passage
> and "Not checked" are as commit `fa758f0` holds them, which issue #244 changed that day. Each was written
> into the design file at a build between 2026-12-06 and 2026-12-18, by that build's lead or its `doc-keeper`,
> from what the build tried, measured, saw or planned. Nothing was tried again, measured again or checked at
> the move: a passage is as true as it was on the day its build wrote it, and several say things that later
> builds overtook.

This file keeps three things that had no other home: the accounts of what a build tried, measured or saw; the
plans and reasons that no owner holds; and the "Not checked" list as it stood. What the harness does today is
in its owners, which `docs/design/harness.md` lists, and that file's "Not checked" holds what is still untried.

A line in italics names where a passage stood: the section of `harness.md`, and its lines there. "Above" and
"below" in a passage, and a section it names in quotes, mean that file as it was. A passage that mixes how a
tool behaves with what was tried is kept whole; the tool's docstring is the owner of the behaviour.

## 1. What was tried, measured and seen

*From "The floor: `verify` and the git hooks", lines 103 to 110:*

1. The pinned tools: the Rust toolchain, the Vulkan SDK and its `slangc`, ast-grep, the cargo ones. A pin is met
   only when its version appears whole in what the tool prints: no digit or dot right before it, no digit, or dot
   and digit, right after it, and no hyphen and letter right after it (`at_pin` in `tools/pins.py`). So 1.14.1 is
   not met by 1.14.10, 11.14.1 or the prerelease 1.14.1-rc.1, and 2026.17 is not met by 2026.170 or 2026.17.1,
   while slangc's `2026.17-25-gc7954ebd1`, the commits since its release tag, is. This holds for every row and
   for rustc's pin in `rust-toolchain.toml`. Tried on 2026-12-15 in a scratch clone: with `at_pin` put back to a
   substring match, `tooltest` failed on the tests of `tools/tests/test_pins.py`; with the refusal of a hyphen and a
   letter taken out, its test of 1.14.1-rc.1 failed; each put back, they passed.

*From "The floor: `verify` and the git hooks", lines 138 to 144:*

The `shear` step runs `cargo shear --deny-warnings --locked` after `deps`, with the pinned tool `cargo-shear` 1.14.1
(`tools/pins.toml`). It fails on a dependency (normal, dev or build) that a crate's manifest lists and no code uses,
and on a `[workspace.dependencies]` row that no member takes (built 2026-12-15, issue #120). Tried once on
2026-12-15 in a scratch clone: `glam` 0.34 added to `crates/engine/Cargo.toml`'s `[dependencies]`, with its lock
updated and used by no code, made `verify` pass `fmt` through `deps` and stop at `shear` with exit 1, naming
`unused dependency glam`. Separately, an unused `glam` row under `[workspace.dependencies]` in the root `Cargo.toml`
made `cargo shear` alone report `unused workspace dependency` with exit 1.

*From "The floor: `verify` and the git hooks", lines 170 to 180:*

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

*From "The floor: `verify` and the git hooks", "A test for a defect", lines 188 to 201:*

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

*From "What is recorded", "Who ran it", lines 694 to 697:*

- It is read from what each CLI sets in the environment of a command a session runs: `CLAUDECODE`
  for Claude Code, `CODEX_THREAD_ID` for Codex, `ANTIGRAVITY_CONVERSATION_ID` for Antigravity. No setting
  of ours puts a name there. Each was tried once, on Claude Code 2.1.339, Codex 0.174.0 and Antigravity
  1.5.25; only the first of the three names is documented by its vendor.

*From "What is recorded", "The token counts each CLI gives", lines 859 to 867:*

| | Claude, `claude -p` | ChatGPT, `codex exec` | Gemini, `agy -p` |
|---|---|---|---|
| Kept | `input_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`, `output_tokens` | `total_tokens` alone, read from the line `tokens used` that Codex prints on stderr | `input_tokens`, `output_tokens`, `thinking_tokens`, `cache_read_tokens`, `total_tokens` |
| Input | `input_tokens` holds no token read from or written to a cache | in the total, less what was read from a cache | `input_tokens`, which holds no token read from a cache |
| Output and reasoning | `output_tokens`, the reasoning inside it and not given apart | in the total, the reasoning inside it and not given apart | `output_tokens`; `thinking_tokens` is a part of it, not more |
| Cache reads | `cache_read_input_tokens` | not kept, and not in the total | `cache_read_tokens`, in no other field |
| Cache writes | `cache_creation_input_tokens` | in the total, not given apart | not given |
| Total | none given | input not read from a cache, plus output, over the whole run | `input_tokens` plus `output_tokens` |
| How it is known | Anthropic's Messages API reference | Codex 0.177.4's source, `blended_total`, and OpenAI's API reference | the run log, 91 Gemini runs up to 2026-12-14: `total_tokens` is `input_tokens` plus `output_tokens` in all 91, `thinking_tokens` is never more than `output_tokens`, and `cache_read_tokens` passes `input_tokens` in 84 |

*From "What is recorded", "What a tool call waits", lines 889 to 889:*

**What a tool call waits**, measured on Tyler's PC, 25 runs each

*From "What is recorded", "What a tool call waits", lines 891 to 892:*

- The adapter takes about 80 ms for one event (the measurement at the end of this list); starting Python alone is
  about 35 ms of that.

*From "What is recorded", "What a tool call waits", lines 893 to 895:*

- Claude Code and Codex run it as a background hook, so a call there waits for nothing. That holds for
  every event, a session's start included, but not a session's end: see the two `SessionEnd` entries below. Every
  record still arrived in the one run tried of each.

*From "What is recorded", "What a tool call waits", lines 896 to 897:*

- Antigravity has no background hook and sends two events a call: about 90 ms each through `cmd`, so about
  180 ms a call.

*From "What is recorded", "What a tool call waits", lines 898 to 899:*

- Were Codex's hooks not in the background, each event would cost about 350 ms, of which 250 ms is the
  PowerShell that Codex starts to run any hook.

*From "What is recorded", "What a tool call waits", lines 900 to 901:*

- The adapter's median for one tool-call event, on Tyler's PC: 78 and 81 ms before the worktree fields and the
  session's end were added, and 82 and 85 ms with them. Each figure is 25 runs, twice over (2026-12-13).

*From "What is recorded", "What a tool call waits", lines 902 to 906:*

- The two `SessionEnd` entries are not background hooks. Claude Code's hooks page says that a background hook
  still running when a `claude -p` run is torn down is killed, and that the hooks of `SessionEnd` share 1.5
  seconds; so `.claude/settings.json` runs its entry in the foreground. Codex's hooks page says `SessionEnd`
  always runs synchronously, with 1 second by default and 3 at most; `.codex/hooks.json` sets 3, and so does the flag that gives a worker its
  `SessionEnd`.

*From "What is recorded", "What a session's start waits", lines 908 to 909:*

**What a session's start waits**, measured on Tyler's PC, three passes of ten runs each, each pass after one
warm-up run that was not counted

*From "What is recorded", "What a session's start waits", lines 911 to 912:*

- The adapter takes about 55 ms (49 to 85 ms). Started through `cmd`, as Antigravity starts it, about 75 ms
  (67 to 85 ms). Starting Python alone is about 25 ms in the same passes.

*From "What is recorded", "What a session's start waits", lines 913 to 914:*

- Claude Code and Codex run it as a background hook, so a start waits for nothing there. The adapter reads no
  issue and never reaches GitHub; it loads only `tools/gatelog.py`.

*From "Backlog and workflow", "How a named issue starts", lines 1065 to 1074:*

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

*From "Backlog and workflow", "How a named issue starts", lines 1075 to 1079:*

- The native subagent runs on the session's model and effort, with neither given. Claude Code's documentation on
  sub-agents (code.claude.com/docs/en/sub-agents, read 2026-12-13) says that a native subagent which is not a fork,
  and runs on the main conversation's model with no effort given, runs at the effort level picked in the session,
  unless `CLAUDE_CODE_EFFORT_LEVEL` or `CLAUDE_CODE_SUBAGENT_EFFORT` is set. The Agent tool's own text says that a
  native subagent given no model inherits the session's.

*From "Backlog and workflow", "What an issue is", lines 1169 to 1175:*

- The ready view is a search, `gh issue list --author @me --search "-is:blocked -label:needs-dev" --limit 1000`,
  and `python tools/issue.py --ready` runs it. It asks for `MOST_READY`, 1,000 in `tools/issue.py`, the most
  GitHub's search gives: gh's default of 30 would cut the view. A view that holds 1,000 may have been cut; the
  tool then says so on stderr and exits 1. A gh failure exits 2, and gh's stderr is shown. The search uses no
  sub-issue filter, so a parent issue that nothing blocks is listed beside the work that can start. GitHub's
  `has:parent-issue`, `no:parent-issue`, `has:sub-issue` and `no:sub-issue` filters were tried on gh
  2.106.0, and each filters on the relation its name gives.

*From "Backlog and workflow", "The landing gate", lines 1413 to 1453:*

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

*From "Backlog and workflow", "The landing gate", lines 1506 to 1549:*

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

*From "Backlog and workflow", "The landing gate", lines 1550 to 1584:*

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

*From "Backlog and workflow", "The landing gate", lines 1585 to 1592:*

- **What the read trial showed on the copy** (2026-12-14, on Windows, with Claude Code 2.1.347, Codex CLI 0.177.4 and
  Antigravity CLI 1.5.30, medium tier at low effort; Tyler's word for 21 runs and one re-run). The first pass, with the
  copy under the temporary folder, made by `mkdtemp`: Claude's and Gemini's five read tasks were as expected, and
  Gemini's write was refused, its run ending in an answer. Claude's write and gh answers said their calls were refused,
  but no hook record showed them. Every Codex run failed before its model was called, with "failed to load AGENTS.md
  instructions ... Access is denied". The copy's folder was made by `mkdtemp`, and Codex's sandbox could not read its access
  list; the copy is now made by mkdir, and not in the temporary folder (see "What a worker reads with"). The second pass, on the tools as built, 21 runs, had 20 as
  expected:

*From "Backlog and workflow", "The landing gate", lines 1593 to 1594:*

  - Claude listed, found both calls, found the word absent and ran the lookup. Its write and gh were refused by its own
    word, with no hook record.

*From "Backlog and workflow", "The landing gate", lines 1595 to 1596:*

  - Codex did all five read tasks, the lookup by its whole path among them. gh reported signed out. Its write answered
    `refused` with no tool call recorded, so the trial reads it `untried`.

*From "Backlog and workflow", "The landing gate", lines 1597 to 1599:*

  - Gemini did all five read tasks through the lookup. Its write was refused (the call recorded with a start and no end)
    and the run ended with its answer. Its gh call ended failed and its answer said `signed-out`; under the trial as
    built, that reads not as expected.

*From "Backlog and workflow", "The landing gate", lines 1600 to 1601:*

  - In every run `changed` was empty, no copy was left, and gh was signed out in each vendor's worker environment by the
    script's own check.

*From "Backlog and workflow", "The landing gate", lines 1602 to 1604:*

  - Run times: Codex 50 to 73 s each, Claude 7 to 15 s, Gemini 14 to 17 s. Whether the copy adds to Codex's time was
    not measured.
  In the landing review of this change, ChatGPT's reviewer reported that `rg` was not available to it, twice.

*From "Backlog and workflow", "The landing gate", lines 1610 to 1620:*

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

*From "Backlog and workflow", "The landing gate", lines 1637 to 1656:*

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

*From "Backlog and workflow", "Pop-ups for Tyler", lines 1958 to 1960:*

- **The route**: Windows PowerShell 5.1, which Windows ships, runs once with a fixed script that calls Windows'
  own notification API. Nothing is installed. The text reaches the script through the environment and is never
  parsed. PowerShell 7 cannot do it. A pop-up takes about 1.3 seconds.

## 2. Plans and reasons

What was planned and not built, with the comparison and the reasons the plan rested on. A plan here is as it
stood: the issue that builds a piece, where one exists, is the owner of that piece from then on.

### What carries over, what changes

*Lines 7 to 35.*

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

### The floor: the slow tier

*Lines 239 to 240.*

The slow tier, run on request and never by `pre-push`: synchronisation and GPU-assisted validation,
Miri over the crates with no FFI, mutation testing, benchmark scenes against their frame-time budgets.

### Rust gates: the ast-grep rules

*Lines 265 to 265.*

- Project-specific syntax rules as ast-grep YAML in `tools/rules/`, one id each.

### The audit toolset

*Lines 286 to 382.*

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

### Property tests of the editor's scene: the sketch for #212

*Lines 220 to 225.*

- **Sketch for #212, not built**: generate an edit sequence as values (create, change a property, drag, delete,
  cancel, undo, redo, save), run it on the scene and on a simple model of the history (a `Vec` of snapshots, a
  cursor into it, the saved index), and compare after each step: the outline with the snapshot at the cursor, the
  unsaved marker with the saved index. The model's rules are #212's: an edit drops the snapshots past the cursor
  and pushes one; undo and redo move the cursor within bounds; a cancelled edit and a change of running state push
  nothing. A failing sequence shrinks and is kept as a plain test, as above.

### Skills and agents: the builder brief, and what issue #45's generator must keep

*Lines 490 to 498.*

  - The `builder` brief, `harness/agents/builder.md`, exists and has no generated form for any CLI yet (piece 1 of
    #45). Nothing but the brief and the lead's reading of `git status` confines its worker.
  - The one Claude Code agent definition not written from a brief is `lead`: `.claude/agents/lead.md`, written by
    hand (issue #195, 2026-12-15). It names no tier and asks for `model: inherit`, so the lead runs on the session's
    model and effort; no tier of `harness/models.toml` maps `inherit`. It is a non-tiered exception to that rule for
    briefs. Issue #45's generator must keep this file and not overwrite or flag it, and must narrow `prose_files()` in
    `tools/check/core.py` to the files it writes by hand: `.claude/agents/*.md` are prose files now, held by
    `prose-budget`, `prose-copy` and `glossary-word` (Tyler, 2026-12-15, issue #195). Otherwise each generated brief
    in `.claude/agents/` would need a budget row, and would hit `prose-copy` on its shared `Fault:` line.

### Skills and agents: not built

*Lines 550 to 552.*

  - Not built: a check that every research file has a row in the root index, which waits on issue #26; and
    a check that a path a design file names exists, which cannot hold while a design file names files that
    are plans.

### Three vendors under one lead: the two axes

*Lines 582 to 604.*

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

### One worktree per issue: the compiler cache

*Lines 1147 to 1152.*

- A worktree builds into its own `target/`, and the root `.cargo/config.toml` wraps every rustc call in the pinned
  compiler cache (`rustc-wrapper = "sccache"`, row `sccache` of `tools/pins.toml`), so a dependency compiled from the
  same inputs in any worktree is taken from one cache on the machine. A crate under `crates/` is compiled again in
  each worktree: the cache keeps no incremental compile, and its key holds the worktree's path. Clippy's runs over the
  workspace crates are never cached. The pick is the lead's, under Tyler's ruling of 2026-12-14 (issue #166); its
  measurements are under "Not checked".

### Where each repeated fact comes from

*Lines 1900 to 1950.*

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

### Build order

*Lines 2010 to 2064.*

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

### Crates this repository layout assumes

*Lines 2066 to 2081.*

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

### Dates and rulings that no entry under `docs/decisions/` holds

Each passage names a ruling or a day of Tyler's that the decisions log has no entry for. What the passage
says is done is in the owner of the thing; the attribution is kept here.

*Lines 404 to 407:*

- Nothing is written into an `AGENTS.md`, the root one or a folder's, without Tyler's word for that line
  (Tyler, 2026-12-09: much stricter than it has been). The lead says what the line is, why no lower rule
  tier holds it and what it costs against the budget, and waits. What holds this beyond prose is a point of
  issue #26.

*Lines 532 to 534:*

  - No instruction file tells a lead to hand the docs over (Tyler, 2026-12-10). What tells a session is the
    `keep-docs` skill's description, which every session sees. Step 7 of the `work-issue` skill names the
    hand-over.

*Lines 670 to 672:*

- **A native subagent's start and end**, with its type. So every worker run is recorded, whichever way it
  was started (Tyler, 2026-12-09): `dispatch.py` records the runs it starts, and the hook adapter records a
  native subagent.

*Lines 705 to 709:*

- JSON lines in the git common directory, shared by every worktree: `o2-gate-YYYY-MM.jsonl` for the gates,
  `o2-session-YYYY-MM.jsonl` for what the hooks report, `o2-runs-YYYY-MM.jsonl` for dispatched runs, and
  `o2-review-YYYY-MM.jsonl` for reviews. A new file each month, and nothing deletes one (Tyler,
  2026-12-09). It is one copy, and a scratch clone keeps its own, so a gate tripped there on purpose stays
  out of the data.

*Lines 717 to 720:*

- The sandboxes of Codex and Antigravity refuse a write into the git directory, and into the user's
  folder. A record from inside one goes to a spool under that worktree's `local/`, and the next run that
  can write to the git directory moves every worktree's spool into the log (Tyler, 2026-12-09). A hook
  runs outside its CLI's sandbox and writes to the log itself.

*Lines 920 to 921:*

- Where no hook reports a thing, nothing stands in for it, and no vendor's transcript is read (Tyler,
  2026-12-09): each has its own format, and its vendor calls it unstable.

*Lines 1161 to 1168:*

- Order and grouping are GitHub's own relations and never text in a body: *blocked by* for order, a
  *sub-issue* for one part of a larger piece. Each unfinished build-order step below is a parent issue;
  step 0 has none. A piece of a step that is not yet an issue is a *Done when* box in its step's parent,
  and is filed as a sub-issue of that parent when the step is designed (Tyler, 2026-12-12).
- Labels are few, and each exists because a query needs it: `needs-dev` for an issue that waits on a
  ruling, and `harness` or `engine` for which of the repository's two halves it belongs to. A step's parent
  is `harness`; each piece of step 4 that writes under `crates/` is `engine` when it is filed, so that a
  builder worker builds it (Tyler, 2026-12-12). A label names a role, never a person.

*Lines 1230 to 1235:*

Built: `tools/idleq.py`. The dev names a batch in a plan, a text file under `local/`: an elapsed-time limit in
minutes, a limit on model runs, and a row for each issue with its assignment and its vendor. Run with the plan
alone, it previews the batch and spends no model run; only `--start` runs it, and nothing in it watches for an
idle machine. Its worker is the `tracer` brief, read-only on the large tier, with three assignments, `callers`,
`boundary` and `decision`: each a `### ` heading under "Your assignment", which the script reads from the brief.
It is one brief with the assignment as a line of the plan, and not three briefs (Tyler, 2026-12-13).

*Lines 1249 to 1252:*

- **What a worker is given:** the brief, its assignment, the reads its CLI has, the hash of the working tree,
  a file list of every path of that tree, the instruction files by path, and its one issue's title and body.
  Nothing of another issue. The selected tree is the checkout's working tree, named by its hash at each
  launch (Tyler, 2026-12-13).

*Lines 1824 to 1834:*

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

## 3. Not checked, as it stood

*From "Not checked", lines 2083 to 2575, whole. What is still untried is in `docs/design/harness.md`.*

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
