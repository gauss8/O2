---
name: work-issue
description: The lead's steps for one issue. Use when Tyler names an issue to start, go on with or finish, or the main agent hands you one. Not for filing an issue, nor a worker's steps.
---

# Work one issue

Put each question to Tyler as choices, your recommendation first and "pass for now" among them. First,
run `python tools/notify.py question NN "QUESTION"`.

## 0. In Claude Code, start fresh

The main agent delegates the build to the `lead` agent,
`.claude/agents/lead.md`: no fork, neither `model` nor `effort`, prompted with the issue and Tyler's
message, quoted. The lead does steps 1 to 8; an issue whose newest lead still answers goes back to it.
The main agent asks Tyler each of its questions unchanged, sends on his answer, and does step 9 from the
issue's worktree. While Tyler is away, `tools/idleq.py`'s idle period runs instead.

Between design and build, or build and review, a lead may hand over, filling `local/handover.md` from this
skill's `handover.md` (the issue, settled design, Tyler's answers quoted, what is built and open), passing
`python tools/check --handover FILE` and returning its absolute path. The main agent starts a fresh lead
likewise once that passes in the worktree, adding: go on from that file at step 4's edits or step 6.

## 1. Start clean

Run `python tools/doctor.py`; tell Tyler each `--` line.

Done when it ends `0 to act on`.

## 2. Read the issue

Run `gh issue view NN`, then with `--comments`.

- `python tools/issue.py --ready` lists it; a blocked or `needs-dev` issue does not start: tell Tyler.
- List the gate files it changes; ask him by path for each his message did not name; build the rest.

Done when you can say what shows each box, and which gate files he named.

## 3. Branch

Run `git worktree add local/wt/NN -b NN-short-name --no-track origin/main`, and work only there. If the
branch exists, use or add its worktree. Repeat step 1.

Done when doctor shows that branch.

## 4. Build

- Before the first edit, sort the issue by "Before the build" in this skill's `build.md`.
- An `engine` issue's code under `crates/` is a `builder`'s: start it and read its report by "A builder" in
  `build.md`.
- A new gate is tripped once, in a scratch clone.
- An `AGENTS.md` line waits on Tyler, with its cost against the budget.
- Keep a list: what was tripped, what was not tried, readers not run and why, each choice he did not rule on.
- On a correction, follow "A correction" in `build.md`.

Done when each box that a file can show is met.

## 5. Check

Test affected code. Run `python tools/verify.py --focused` before review and after batches of fixes.
Read its `state:` line.

Done when it passes.

## 6. Review

Run `python tools/review.py`, reading previews and its `state:` line, and again after each thing it asks for.
What it leaves open goes to Tyler, as does `--without`. Steps 7 and 8 overlap a second reading: "While
the second reading runs" in `build.md`.

Done when the stamp stands, or no review is owed.

## 7. Ask, then hand over the docs

Put each waiting question to Tyler. File passes under `needs-dev`. Only Tyler passes.

Hand over the docs by `keep-docs`; read the `doc-keeper`'s report. Say which
of Tyler's answers were rulings.

Done when no question waits and "Handing over" in `keep-docs` is done.

## 8. Report the build

Write the build report under `local/`, to the public bar; run `gh issue comment NN --body-file FILE`
and `python tools/notify.py built NN`. Its slots:

- **What was built**: `python tools/verify.py --evidence` at exit 0; each box and what shows it, or why not.
  Report full verification pending until pre-push.
- **Tripped once**, **Not tried**, **Readers** and **The lead's own choices**: the list from step 4.
- **The review**: the counts, and each dismissal's reason.
- **Asked of the dev**: each question, with his ruling or its issue.
- **Open, for the dev**: `none`.

Done when the comment is posted.

## 9. Ask for the commit

Tell Tyler what the report holds, its link, and that nothing is committed. Then wait.

On his word, commit each path the report names, and run `git push -u origin NN-short-name`. The push
agent opens and merges the pull request, never by hand.

After push fixes, repeat steps 5 through 9.

Done when `python tools/land.py --last` shows the merge, or Tyler has the line saying why not.
