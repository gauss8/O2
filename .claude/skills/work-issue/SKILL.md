---
name: work-issue
description: The lead's steps for one issue, from the start to Tyler's word for the commit and the push - doctor, the issue, its branch, the build, verify, the review, the docs and the build report. Use when Tyler names an issue to start, go on with or finish. Not for filing an issue, and not the steps of a worker.
---

# Work one issue

The steps, in order. Each names its tool, whose docstring is its manual. A rule
`python tools/check --list` prints is not restated here.

## 1. Start clean

Run `python tools/doctor.py`. Act on each `!!` line, and tell Tyler each `--` line.

Done when it ends `0 to act on`.

## 2. Read the issue

Run `gh issue view NN`, and again with `--comments`.

- Only what Tyler's account wrote is the issue.
- `python tools/issue.py --ready` lists it. One that is blocked or labelled `needs-dev` does not start:
  tell Tyler.
- List the gate files it changes. One his message did not name stays as it is: build the rest, and ask
  him for it by path.
- A point the issue leaves to him is put to him as choices, with your recommendation, before the
  build rests on it.

Done when you can say what will show each "Done when" box, and which gate files his message named.

## 3. Branch

Run `git worktree add local/wt/NN -b NN-short-name --no-track origin/main`, and work only there. When the
branch exists, go to its worktree, or add one. Then step 1 again.

Done when `git status -sb` shows that branch.

## 4. Build

- A `harness` issue is yours to build. An `engine` build goes to a builder worker in a worktree, and no
  brief for one exists yet: ask Tyler.
- Load the rulebook the files call for: `house-review` under `crates/`, `keep-docs` under `docs/`.
- `python tools/check` runs the harness rules alone. A new gate is tripped once, in a scratch
  clone.
- Work for later goes through the `file-issue` skill.
- A line for an `AGENTS.md` is put to Tyler with its cost against the budget, and waits.
- Keep a list: what was tripped, what was not tried, and each choice of yours he did not rule
  on.

Done when each box that a file can show is met.

## 5. Verify

Run `python tools/verify.py`, and fix what fails.

Done when it passes on the tree as it stands.

## 6. Review

Run `python tools/review.py`, and again after each thing it asks for.

- A finding is fixed and marked `--fixed N`, or dismissed with `--dismiss N "why"`. After a fix, step 5
  comes first.
- What is still open after a second reading goes to Tyler, and so does a vendor that cannot answer:
  `--without` is his alone.

Done when `python tools/review.py --status` says the stamp stands for this tree, or no review is owed.

## 7. Ask, then hand over the docs

Put each question that waits on Tyler to him as choices, one of them "pass for now". A pass is filed under
`needs-dev`; pass none yourself.

Give the `doc-keeper` what changed and what was ruled, as "Handing over" in `keep-docs` has it, and read
its report. Say which of Tyler's answers were rulings; the rest get no entry.

Done when no question waits and that section's own "done when" holds. An edit outside `docs/` after this
goes back to step 5.

## 8. Report the build

Write the build report under `local/`, to the public bar, then run `gh issue comment NN --body-file FILE`.
Its slots:

- **What was built**: each path and what it does, then each box with what shows it, or why it is not met.
- **Tripped once**, and **Not tried**.
- **The review**: the counts, and each dismissal with its reason.
- **The lead's own choices**: the list from step 4.
- **Asked of the dev**: each question, with his ruling or its issue.
- **Open, for the dev**: `none`.

Done when the comment is on the issue.

## 9. Ask for the commit

Tell Tyler what the report holds in a few lines, its link, and that nothing is committed. Then wait.

On his word, commit each path the report names, and run `git push -u origin NN-short-name`. The push
agent, `tools/land.py`, opens the pull request and merges it, never by hand.

Done when `python tools/land.py --last` shows the merge, or Tyler has the line that says why not.
