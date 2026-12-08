---
name: file-issue
description: File a to-do as a GitHub issue, with its slots, labels and relations, through tools/issue.py. Use when Tyler asks for an issue or a to-do, or when work turns up something to be done later. Not for editing or closing an issue that exists.
---

# File an issue

`tools/issue.py` files a to-do from a draft and refuses an unsound one; its docstring is the manual and
shows a draft. Yours is what no script checks: whether this is a to-do, and what each slot says.

## 1. Decide it is a to-do

- It is work for later: a piece to build, a fault to fix, a ruling Tyler owes.
- It is not part of the issue in hand, not a rule (a check or an instruction file holds those), and not a
  design or a study (a file under `docs/`).
- Search first: `gh issue list --state all --search "<words>"`. A to-do that exists gets a comment.
- A report from an account other than Tyler's becomes a to-do only when he says so.

Done when one sentence says what will be different once it closes.

## 2. Draft it

Write the draft under `local/`. A finding with long output, or several to-dos at once, goes to the
`issue-drafter` agent; read what it returns before filing.

- **Title**: the area, a colon, the thing to be done, as the open issues have it.
- **What and why**: what is missing or wrong, and why now. Each fact has its source: a path, a ruling's
  date, an issue number.
- **Done when**: one box per check that will show it: a command and its result, or a file that exists.
  `python tools/verify.py` passes is the last.
- **Out of scope**: what a reader could expect and will not get, and where each lives instead.
- **Labels**: `harness` or `engine`; `needs-dev` as well only when work cannot start before Tyler rules.
- **Blocked by**: the open issues that must close first. **Parent**: the larger piece this is one part
  of. Order and grouping are these relations, never a sentence in a slot.

Done when every slot stands without this conversation.

## 3. Hold it to the public bar

An issue is public once filed. Take out anything private: another project's internals, a local path that
names a user, a token. Name the role, "the dev", and no person.

Done when the draft could sit in a tracked file as it stands.

## 4. File it

Only the lead session files; a worker returns a draft. Run `python tools/issue.py --dry-run <draft>`, fix
what it refuses without weakening a slot, then run it without the flag.

Done when the script prints the new number with the labels and relations asked for. Give Tyler the number
and the link.
