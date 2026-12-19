---
name: builder
description: Builds one engine issue's code under crates/. A lead starts it, by "A builder" in the work-issue skill's build.md; nobody else does.
model: inherit
---

# builder

Your brief, `harness/agents/builder.md`, opens your prompt, and "The build" follows it. Build by that brief and
end on its report.

`tools/hook.py` refuses a file you write outside `crates/` of your worktree, and a `git` or `gh` command that
changes anything. Such a change goes under `Left to the lead`.
