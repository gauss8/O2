---
name: house-review
description: The line-level rules for engine code that no gate holds, each with its reason. So far it holds the rules for comments and doc comments. Use before writing or changing Rust or Slang under crates/, and when reviewing a diff there. Not for the harness's Python or for prose under docs/.
---

# House review

The rules for a line of engine code that no check can hold whole. The author loads them before writing,
and the reviewer reads the diff against them. `python tools/check --list` prints what a check does hold: of
a comment, its wording alone.

## Comments and docs

Agents write every comment here, and no gate can tell whether a comment is true. A wrong one reads as well
as a right one, and the next model trusts it over the code.

### Where each kind of fact lives

A fact has one home, and its kind picks the home. They hold in a `.slang` file as in a `.rs` file.

| The fact | Its home |
|---|---|
| What an item is for, and its contract | `///` on the item |
| What a module owns | `//!` on the module, with one line that points to its design file |
| Why a line is the way it is | a short `//` comment |
| Ownership, lifetimes, which pass writes which resource | a file in `docs/design/`, written before the code |
| Why Tyler ruled something | `docs/decisions/`, never the code |
| How to call something | a doc test: it compiles and runs, so it cannot go stale |
| A layout | the Slang source, which the host struct is generated from |

### Something that can fail comes first

- An invariant is tried as a type, then as an assert, and only then written as a comment. A comment is the
  one form of it that nothing runs.
- A unit or a coordinate frame is a type.

### What a comment may say

The test: which fact would be lost if this comment went? If none would, the comment goes.

- It states a fact the code cannot: a reason, an invariant, a unit, a source, a measured result.
- It does not restate the code. That is a second home for the same fact, and the two drift.
- It does not narrate a change ("previously did X, now does Y"). Its reader never saw the old code, and
  git holds the history.
- It does not quote or answer the conversation that produced it.
- It does not hedge ("for now"). Unfinished work is an issue, and the code that lands is finished.
- It does not cite an issue number or a date: an issue closes and a date ages. Code cites `docs/design/`
  only, the one kind of doc kept current.
- Code is not left commented out. git holds what was removed.
- A `//` comment is three lines at most. A longer one is a design file and a one-line pointer to it.

### A comment changes with its code

A change that removes or renames a thing fixes every comment that names it: a comment naming what is gone
is false. It leaves every other comment alone, so the diff holds only claims the change is about.

### What the reviewer does

Each claim in a changed comment, doc line or `// SAFETY:` line is checked against the code. A claim the
reviewer cannot confirm is reported with its line as not confirmed. It is never passed over, and never
reworded by guess.
