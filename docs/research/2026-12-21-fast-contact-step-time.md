# The rigid solver's step time before and after fast-body contact

> **Provenance.** Measured by the lead of [issue #348](https://github.com/gauss8/O2/issues/348), Claude
> (Opus 5.5) in Claude Code, on 2026-12-21, on the dev's PC: an Intel Core i9-9900KS (8 cores, 16
> threads), 32 GB of memory, Windows 11, rustc 1.100.1. What ran: two release builds of `o2-run`.
> "Before" is the tree issue #348 started from (origin/main at b5ddfa8, the solver of issue #345); "after"
> is issue #348's tree as its review read it the second time. Each row is one run of `o2-run time`, which
> reads the clock around each `LiveState::step` call and reports the median, the 99th percentile and the
> largest of those times. The two builds were run in turn, scene by scene, so each pair of rows met the
> same load. The machine was not quiet: other sessions' builds and reviews ran beside it, and the processor
> was 37 % busy when the last run ended. Checked: every figure below is copied from the lines `o2-run time`
> wrote. Not checked: a quiet machine, a second machine, and which part of a step the time goes to.
>
> **Status: unverified.** No person and no model of another vendor has read this file or repeated a run.

**No figure here is from a quiet machine.** Between repeats of one build a median moved by up to a third,
so a difference smaller than that is not shown by these runs. The frame is 1/60 s, 16.67 ms.

## The commands

From the repository's root, once for each build, each scene's file written by the before build:

```text
cargo build --release -p o2-run --locked
target/release/o2-run tower > local/tower.json
target/release/o2-run chain > local/chain.json
target/release/o2-run chain --count 10 > local/chain10.json
target/release/o2-run stack > local/stack.json
target/release/o2-run stack --count 10 > local/stack10.json
target/release/o2-run time local/tower.json --steps 600 --threads 1
target/release/o2-run time local/chain.json --steps 300 --threads 1
```

and the same `time` line for each other file, 300 steps. Each scene ran at its own substep count: the
tower 64, the chain and the stack 32. The tower's 600 steps take in its standing, the hit at step 120 and
its fall.

## The times

One thread. Times are in milliseconds for one step; each cell is before / after.

| Scene | Bodies | Run | Median | 99th percentile | Largest | Most contact points |
|---|---|---|---|---|---|---|
| Tower | 321 | 1 | 17.56 / 26.41 | 30.08 / 77.20 | 38.09 / 114.31 | 3,151 / 3,069 |
| Tower | 321 | 2 | 23.61 / 25.21 | 118.95 / 53.91 | 164.28 / 121.90 | 3,151 / 3,069 |
| Tower | 321 | 3 | 24.94 / 25.00 | 123.74 / 48.20 | 244.50 / 73.81 | 3,151 / 3,069 |
| Tower | 321 | 4 | 18.47 / 21.51 | 36.85 / 54.03 | 68.96 / 126.07 | 3,151 / 3,069 |
| Chain | 21 | 1 | 0.21 / 0.21 | 0.47 / 0.36 | 0.67 / 0.38 | 0 / 0 |
| Chain | 21 | 2 | 0.20 / 0.21 | 0.81 / 1.10 | 3.66 / 1.89 | 0 / 0 |
| Chain | 210 | 1 | 2.15 / 2.36 | 3.62 / 4.70 | 7.70 / 6.06 | 0 / 0 |
| Chain | 210 | 2 | 2.18 / 2.23 | 5.28 / 3.18 | 10.70 / 6.02 | 0 / 0 |
| Stack | 5 | 1 | 0.11 / 0.10 | 0.18 / 1.01 | 0.20 / 1.76 | 20 / 20 |
| Stack | 5 | 2 | 0.11 / 0.10 | 0.38 / 0.37 | 0.59 / 0.67 | 20 / 20 |
| Stack | 50 | 1 | 1.18 / 1.06 | 5.74 / 2.27 | 16.36 / 3.81 | 200 / 200 |
| Stack | 50 | 2 | 1.11 / 1.14 | 1.54 / 11.03 | 3.21 / 18.24 | 200 / 200 |

## What the runs show

- **The struck tower's median is up to a half higher after, or the same.** Over the four pairs, before
  gave 17.56 to 24.94 ms and after 21.51 to 26.41 ms; the after median was higher in every pair, by
  0.06 to 8.85 ms. Its 99th percentile and largest step moved both ways between pairs, and the load
  moved them as much: these runs do not say whether the fall's slowest steps got slower.
- **The chain and the stack are unchanged within the runs' spread.** A chain has no contact points,
  and a settled stack strikes no body in a step, so neither meets the new work.
- **The tower's most contact points fell from 3,151 to 3,069**: the swept test gives no contact to a
  pair that stays apart over the step.
- At 321 bodies and 64 substeps the tower was past the 16.67 ms frame before and is past it after, as
  `2026-12-20-rigid-step-time.md` found.

## What this does not show

- Which part of a step the added time goes to: `o2-run time` times a whole step.
- The same runs on a quiet machine, on threads, or at other sizes.
- Any figure for compute shaders or for the target card.
