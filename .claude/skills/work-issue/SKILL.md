---
name: work-issue
description: The lead's steps for one issue, from doctor to the push. Use when Tyler names an issue to start, go on with or finish, or the main agent hands you one. Not for filing an issue, and not a worker's steps.
---

# Work one issue

Before asking Tyler, run `python tools/notify.py question NN "what is asked"`.

## 0. In Claude Code, start fresh

The session Tyler names an issue to, the main agent, builds none of it. It starts a native subagent:
`general-purpose`, no fork, neither `model` nor `effort`, and a prompt giving the issue, this skill and
Tyler's message, quoted. It is the lead, for steps 1 to 8; an issue whose lead still answers goes
back to it. It sends back each question for Tyler as choices, then its report. It ends its report with
each fault it met. The main agent asks him unchanged, sends on his answer, and does step 9 from the
issue's worktree. While Tyler is away, `tools/idleq.py`'s idle period runs instead.

## 1. Start clean

Run `python tools/doctor.py`: act on each `!!` line, tell Tyler each `--` line.

Done when it ends `0 to act on`.

## 2. Read the issue

Run `gh issue view NN`, and again with `--comments`.

- `python tools/issue.py --ready` lists it; a blocked or `needs-dev` issue does not start: tell Tyler.
- List the gate files it changes. One his message did not name stays: build the rest, and ask him for it
  by path.
- A point the issue leaves to him is put to him as choices, your recommendation first, before the
  build rests on it.

Done when you can say what will show each box, and which gate files his message named.

## 3. Branch

Run `git worktree add local/wt/NN -b NN-short-name --no-track origin/main`, and work only there. When the
branch exists, use its worktree, or add one. Then step 1 again.

Done when `git status -sb` shows that branch.

## 4. Build

- A `harness` issue is yours to build. An `engine` build is a builder worker's, and no brief for one
  exists: ask Tyler.
- A new gate is tripped once, in a scratch clone.
- A line for an `AGENTS.md` is put to Tyler with its cost against the budget, and waits.
- Keep a list: what was tripped, what was not tried, each choice he did not rule on.

Done when each box that a file can show is met.

## 5. Verify

Run `python tools/verify.py`; fix what fails.

Done when it passes.

## 6. Review

Run `python tools/review.py`, and again after each thing it asks for.

- A finding is fixed and marked `--fixed N`, or dismissed with `--dismiss N "why"`.
- What is still open after a second reading goes to Tyler, as does a vendor that cannot answer:
  `--without` is his alone.

Done when `python tools/review.py --status` says the stamp stands, or no review is owed.

## 7. Ask, then hand over the docs

Put each question that waits on Tyler to him as choices, "pass for now" among them. A pass is filed under
`needs-dev`; pass none yourself.

Give the `doc-keeper` what changed and what was ruled, as "Handing over" in `keep-docs` has it, and read
its report. Say which of Tyler's answers were rulings; the rest get no entry.

Done when no question waits and that section's own "done when" holds. An edit outside `docs/` after this
goes back to step 5.

## 8. Report the build

Write the build report under `local/`, to the public bar; run `gh issue comment NN --body-file FILE`
and `python tools/notify.py built NN`. Its slots:

- **What was built**: each path and what it does, then each box and what shows it, or why not.
- **Tripped once**, and **Not tried**.
- **The review**: the counts, and each dismissal with its reason.
- **The lead's own choices**: the list from step 4.
- **Asked of the dev**: each question, with his ruling or its issue.
- **Open, for the dev**: `none`.

Done when the comment is on the issue.

## 9. Ask for the commit

Tell Tyler what the report holds, its link, and that nothing is committed. Then wait.

On his word, commit each path the report names, and run `git push -u origin NN-short-name`. The push
agent opens and merges the pull request, never by hand.

Done when `python tools/land.py --last` shows the merge, or Tyler has the line that says why not.
