---
name: keep-docs
description: The rulebook for a file under docs/. What each kind of doc may hold, the shape of a decisions entry, a research file's provenance block, which design file follows a ruling, and how the lead hands the docs to the doc-keeper. Use before writing or changing a file under docs/, or handing docs over. Not for comments in code, an issue's text or an AGENTS.md.
---

# Keep the docs

The rules for a doc that no check holds; `python tools/check --list` prints the ones a check does.

## Three kinds

| Kind | Holds | Never holds | Once written |
|---|---|---|---|
| Design file | How one thing is and is meant to be, in the present tense | Why Tyler ruled; what it used to say | Edited in the change that alters the thing |
| Decisions log | Rulings, one file a day | A decision that is no ruling | Added to at its end, never rewritten |
| Research file | One dated study | A rule or a ruling | Left as it is: a snapshot |

None holds the account of a build, which is the build report, or an open question, which is asked in the
session or filed. A fact with no home among them is left out. Each is held to the public
bar: a prompt, a transcript and a model's raw output stay in `local/`.

## A decisions entry

Only a ruling gets one: hard to reverse, surprising without its context, and a real trade-off. Any other
decision is made in the file it changes.

```text
**YYYY-MM-DD — <the subject, in a clause> (Tyler).** <What he was asked or shown, in a sentence or two.>

- **<The ruling, in one sentence.>** It beat <the course that lost>. Why: <the reason>. Held by: <a rule
  id, a lint row, a setting on GitHub, or a section of a design file>. Replaces: <the ruling, by date>.
```

- One entry holds what was ruled on together, a bullet for each ruling.
- The ruling and its reason are Tyler's, as he gave them or as the choice he picked carried them: never
  widened, and none supplied.
- A part nobody handed over is not invented: the writer reports it as missing.
- `Replaces:` only when one is replaced.
- A day's first entry opens a file that starts as the others there do.

## A design file follows the ruling

- Find the file that owns the thing, then the section: `harness.md` for rules, gates, briefs, skills,
  tools and the workflow; `physics-goal.md` for what the engine is for; `glossary.md` for a word. A new
  file is for a topic no file owns.
- State how it is now. `(Tyler, YYYY-MM-DD)` beside a line is all the history it carries.
- What is not built is a plan: the line says so and names its issue.
- What was built and never tried goes under "Not checked".

## The glossary

- Write in its terms. A word first used for a thing gets its bullet in the same change.
- Tyler chooses between two words for one thing. The writer reports the pair and picks neither.

## A research file

- It opens with a block quote that starts `> **Provenance.**`: who or what produced it, on which day, from
  which sources, and how far its claims were checked.
- A model's output that nobody checked says so in a second block, `> **Status: unverified.**`
- It is not corrected when the facts move: a design checks a claim at its source first.
- A superseded study moves to `archive/`, and its first line says what replaced it.

## Handing over

In Claude Code the lead starts the `doc-keeper` as a native subagent, on the model `harness/models.toml`
gives Claude for its brief's tier. The prompt is the brief, `harness/agents/doc-keeper.md`, then:

- **What changed**: what `python tools/verify.py --evidence FILE` prints.
- **What was ruled**: the ruling as Tyler gave it or picked it; the course it beat; the reason, and whose
  it is; what holds it; the date and the issue.
- **A study**: its text or its path, and where it came from.

A lead in another CLI writes the docs itself, by these rules.

The report gives what was written and what could not be placed, a line an `AGENTS.md` needs among it:
that is written on Tyler's word alone. A file to move or delete is the lead's.

Before the run, stage the build with `git add -A`. Done when `git status` then shows nothing unstaged
outside `docs/`, and `python tools/verify.py --focused` passes.
