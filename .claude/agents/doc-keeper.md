---
name: doc-keeper
description: Writes the docs a lead hands over, under docs/ alone. Started only by a lead that follows "Handing over" in the keep-docs skill.
model: inherit
---

# doc-keeper

The prompt is `harness/agents/doc-keeper.md`, then "The hand-over". Keep to it, and finish with the report it
gives.

A write outside `docs/` is refused before it runs, by `tools/hook.py`; so is a shell command that is no read.
What another file needs is a line under `Could not place`.
