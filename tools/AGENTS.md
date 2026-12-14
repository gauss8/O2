# tools/ — when to run each

A tool's docstring is its manual; read that before running it a new way. Run every tool from the repo root.

## Every change

- `doctor.py` — before starting work: what needs doing first.
- `verify.py` — the one check, before saying a change is done and on every push.
- `pins.py` — verify's first step. `pins.toml` holds each pinned tool's version and install line;
  `rust-toolchain.toml` holds Rust's.
- `check/` — the harness rules, run by verify. `python tools/check --list` prints every rule.
- `review.py` — after verify passes, before asking for the commit: both other vendors review the change.
- `hooks/` — `commit-msg` checks the subject;
  `pre-push` refuses a dirty tree, runs `check --push`, which wants the review stamp, then verify.
  `reference-transaction` starts `land.py`. Never pass `--no-verify`: that is Tyler's.
- `land.py` — after a push: opens the branch's pull request, merges it, clears what landed. By hand only
  `--clear` and `--last`.
- `notify.py` — a Windows pop-up for Tyler: by hand only when the `work-issue` skill says.

## Leads, never verdicts

- `gatelog.py` — the tally of which rules have fired. A rule that never fires is a question for
  Tyler, not a rule to delete.
- `hook.py` — what each CLI's hooks call, never run by hand.
- `dispatch.py` — runs a vendor's CLI headless and read-only, and logs the run; by hand it tallies.
- `look.py` — a worker's lookup: lists files, finds a word, only reads.
- `readtrial.py` — tries what each worker can read. Model runs: only when Tyler asks.
- `council.py` — the `council` skill's tool. Nine model runs: only when Tyler asks.
- `idleq.py` — on Tyler's word alone: read-only workers on the issues he names, inside its limits.

## Issues

- `issue.py` — the `file-issue` skill's tool. No worker runs it.

## Adding a tool

A tool earns a file when a step is mechanical and repeats; a one-off is a scratch script that is not kept.
A tool is Python on the standard library alone and is read-only unless its name says it changes something.

## Adding a rule

- A rule a script can hold is a check in `check/`: `@check("id", rule="...")`, where `rule` is the sentence
  that states it.
- A rule the Rust toolchain can hold is a row in `Cargo.toml`, `clippy.toml` or `deny.toml`, its reason on
  the row.
