# Citing passages: `cite` beside `about` and `find` on ten fixed questions

What the lookup's `cite` verb finds, misses and costs beside its `about` and `find` verbs, on ten questions whose
answering sources were named before the run. Measured for issue #271.

> **Provenance.** Measured by the lead of issue #271, Claude in Claude Code, on 2026-12-19, on the dev's PC
> (Windows 11, Python 3.14.4, SQLite 3.50.4), while other sessions worked on the same machine. Sources: a scratch
> clone, outside the repository, of the issue's working tree as it stood once its review's stamp stood, with the
> passages index in a scratch folder of its own; the tools as issue #271 built them. No model was run. The lead
> chose the ten questions, the words given to each verb and the sources that answer each, from reading the
> files, before the run; one script then ran every command as its own process and counted from what each
> printed. The script is not kept. Checked: every count below is that script's, and every time is one whole
> command from the start of its process to its exit. Not checked: nobody but the build's lead chose the
> questions or the words; a source counted as "not expected" was not read to see whether it helps; and no worker
> ran `cite`, so whether a model reads the caveats it prints is not known.

## What was compared

- **The three verbs.** `python tools/look.py cite WORD ...` was given two to four words; `about WORD` and
  `find WORD` take one, so each was given the one word of the question the lead judged most telling.
- **The sources.** The index held 2,759 passages of 82 sources: the owners `about` reads, and every Markdown
  file under `docs/`.
- **The score.** An expected source is one passage, named by its file and a piece of its text. `cite` and
  `about` find it when they print an entry at that passage's first line; `find` finds it when it prints a line
  inside the passage. "Not expected" is every other entry, or line, that a verb printed: it measures how much
  else comes with the answer, and some of it bears on the question.

## The ten questions

Each cell under a verb is "expected sources found, entries or lines not expected".

| Kind | Words for `cite` | Word for `about`, `find` | Expected | `cite` | `about` | `find` | Rank in `cite` | Characters printed: `cite` / `about` / `find` |
|---|---|---|---|---|---|---|---|---|
| mixed research evidence | `subgroup size` | `subgroup` | 2 | 2, 4 | 0, 2 | 2, 14 | 3, 4 | 7,057 / 1,580 / 2,255 |
| a ruling and its owner | `lead worktree local/wt/NN` | `local/wt/NN` | 2 | 1, 4 | 2, 5 | 2, 10 | 3 | 3,617 / 3,890 / 1,834 |
| a passage moved out of `harness.md` | `compiler cache worktree` | `sccache` | 1 | 1, 4 | 0, 5 | 1, 13 | 1 | 5,631 / 3,363 / 2,188 |
| a design file | `scenes scale frame rate` | `scenes` | 1 | 1, 1 | 0, 4 | 1, 27 | 2 | 563 / 1,819 / 5,302 |
| a design file | `version written Cargo.toml` | `version` | 1 | 1, 1 | 0, 22 | 0, 200 | 2 | 766 / 10,861 / 7,468 |
| a ruling | `box dev check person` | `person` | 2 | 2, 1 | 2, 20 | 2, 46 | 1, 2 | 2,574 / 15,669 / 6,664 |
| a tool's docstring | `reads index deleted` | `o2-reads.sqlite` | 1 | 1, 3 | 1, 1 | 1, 2 | 2 | 4,463 / 1,537 / 364 |
| a skill and a check rule | `research file provenance block` | `Provenance` | 2 | 2, 4 | 2, 2 | 1, 35 | 1, 3 | 4,267 / 4,453 / 4,281 |
| a glossary term | `passage lookup` | `passage` | 1 | 1, 6 | 1, 11 | 1, 199 | 1 | 5,319 / 15,214 / 23,262 |
| an instruction file | `unsafe crate boundary` | `unsafe` | 1 | 1, 4 | 1, 10 | 1, 151 | 1 | 7,008 / 4,864 / 17,300 |

## What it shows

- **Missed.** Of the 14 expected sources `cite` printed 13, `about` 9 and `find` 12.
  - `about` missed five, all in files it does not read: the two of the target card study, the passage moved to
    `docs/research/2026-12-18-harness-cut.md`, and the two design files.
  - `find` missed two. One is past its limit: `version` is on 965 lines and 200 are printed. The other is the
    check rule: `find` prints the rule's source lines, which lie below the line the registry cites, and the
    script counted that as a miss.
  - `cite` missed one, in the example of a ruling and its owner. `lead worktree local/wt/NN` found the ruling,
    third, and not step 3 of the `work-issue` skill, whose passage does not hold the word "lead": every word is
    asked for before any. `about local/wt/NN` found both. Tried after the run and no part of the ten:
    `cite worktree local/wt/NN` printed both, the skill's step second and the ruling fifth of seven.
- **Not expected.** 32 of the 45 entries `cite` printed were not expected, 82 of `about`'s 91, and 697 of
  `find`'s 710 lines.
- **Where the answer ranks.** In each of the ten questions an expected source was among `cite`'s first three
  entries, and in five it was the first.
- **Citation accuracy.** 44 of `cite`'s 45 entries, and 89 of `about`'s 91, start on the line they cite. The
  others are check rules: a rule is cited at the line its `@check` opens, and these name the rule on the next
  line. Each of `find`'s 710 lines is the line it names.
- **Output size.** The ten answers together were 41,265 characters from `cite`, 63,250 from `about` and 70,918
  from `find`; the largest one answer was 7,057, 15,669 and 23,262. No `cite` answer passed its budget of 80
  lines and a last line: the longest was 71 lines.
- **Mixed research evidence.** `cite subgroup size` printed the card's table under the heading "What the card
  reports" and the brief's "Lock compute to Wave32" under "The brief, held against the readout", third and
  fourth of six, with the study's provenance block once: two sources, the second unverified. The reader tells
  the two apart by the heading and the block; `cite` does not say which source a passage rests on. `about
  subgroup` printed neither, and `find subgroup` printed their lines among 16, with no heading and no
  provenance. Three studies' provenance blocks are most of that answer's 7,057 characters.

## What it costs

Each time is the median of nine runs of the whole command, five for the two index commands, with the least and
the most.

| Command | Median | Least to most |
|---|---|---|
| `cite subgroup size`, the index fresh | 0.26 s | 0.25 to 0.27 s |
| `cite subgroup size`, no index | 0.87 s | 0.85 to 0.95 s |
| `about subgroup` | 0.91 s | 0.83 to 0.99 s |
| `find subgroup` | 0.19 s | 0.19 to 0.21 s |
| `python tools/dispatch.py --passages --rebuild`, a build from nothing | 1.02 s | 1.00 to 1.05 s |
| `python tools/dispatch.py --passages`, nothing changed | 0.29 s | 0.29 to 0.32 s |
| `python tools/dispatch.py --passages`, one file edited | 1.08 s | 1.02 to 1.09 s |

- A refresh after an edit is a whole build of the checkout's snapshot, so it costs what a build costs.
- With no index, `cite` reads the same files, loads the check registry in a Python of its own and makes the
  table in memory: about 0.6 s more than through the index, and the same passages in the same order.
- The index file was 1,761,280 bytes with one snapshot. After five refreshes, each following an edit, it was
  3,497,984: SQLite keeps the pages a dropped snapshot leaves and uses them again, and the file is not made
  smaller.

## What it does not show

- Ten questions are a reading and not a rate, and the build's lead chose them knowing how `cite` ranks.
- A worker chooses its own words. The one miss shows what a word too many costs; how often a model adds one
  was not observed.
- The times are from one machine with other work running on it.
