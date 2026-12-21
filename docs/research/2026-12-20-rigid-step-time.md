# The rigid solver's step time as a scene's body count grows

> **Provenance.** Measured by the lead of [issue #345](https://github.com/gauss8/O2/issues/345), Claude
> (Mythos 5.2) in Claude Code, on 2026-12-20, on the dev's PC: an Intel Core i9-9900KS (8 cores, 16
> threads), 32 GB of memory, Windows 11, rustc 1.100.1. What ran: a release build of `o2-run` from the
> tree of issue #345 as it stood before landing, the solver of `docs/design/rigid-solver.md`. Each row is
> one run of `o2-run time`, which reads the clock around each `LiveState::step` call and reports the median,
> the 99th percentile and the largest of those times. The machine was not quiet: other programs (browsers,
> a game launcher, another session's builds) held 49 % of all cores when the runs began and 86 % when they
> ended, about ten minutes later. Three sizes were run again afterwards, back to back, three times each,
> and their medians moved by up to a half between repeats. Checked: every figure below is copied by a
> script from the lines `o2-run time` wrote. Not checked: a quiet machine, a second run of each row, a
> second machine, and which part of a step the time goes to.
>
> **Status: unverified.** No person and no model of another vendor has read this file or repeated a run.

**No figure here is from a quiet machine, so each is a rough upper mark, not a floor.** The frame is
1/60 s, 16.67 ms: one step of a run.

## The commands

From the repository's root, for each row, with the scene's own command in place of `tower`:

```text
cargo build --release -p o2-run --locked
target/release/o2-run tower --courses 20 > local/scene.json
target/release/o2-run time local/scene.json --steps 600 --threads 1
```

The tower ran 600 steps, which takes in its standing, the hit at step 120 and its fall; the chain and the
stack ran 300. A scene's file holds its substep count; to time it at another, the `substeps` number in the
file was edited. The tower's sizes are 10, 20 and 40 courses of 8 bricks; a chain is 21 bodies and a stack
5, and `--count` sets how many stand side by side.

## One thread

Times are in milliseconds for one step.

| Scene | Written by | Bodies | Substeps | Median | 99th percentile | Largest | Most contact points |
|---|---|---|---|---|---|---|---|
| Tower | `o2-run tower --courses 10` | 81 | 64 | 3.81 | 17.97 | 38.74 | 799 |
| Tower | `o2-run tower --courses 20` | 161 | 64 | 13.48 | 45.65 | 55.20 | 1,652 |
| Tower | `o2-run tower` | 321 | 64 | 24.32 | 78.76 | 136 | 3,151 |
| Chain | `o2-run chain` | 21 | 32 | 0.14 | 0.23 | 0.24 | 0 |
| Chain | `o2-run chain` | 21 | 64 | 0.30 | 1.69 | 3.74 | 0 |
| Chain | `o2-run chain --count 10` | 210 | 32 | 1.42 | 2.53 | 2.61 | 0 |
| Chain | `o2-run chain --count 10` | 210 | 64 | 3.54 | 6.25 | 15.47 | 0 |
| Chain | `o2-run chain --count 100` | 2,100 | 32 | 20.91 | 107 | 136 | 0 |
| Chain | `o2-run chain --count 100` | 2,100 | 64 | 47.18 | 100 | 143 | 0 |
| Stack | `o2-run stack` | 5 | 32 | 0.11 | 0.20 | 0.46 | 20 |
| Stack | `o2-run stack` | 5 | 64 | 0.20 | 0.31 | 0.32 | 20 |
| Stack | `o2-run stack --count 10` | 50 | 32 | 1.07 | 1.82 | 6.57 | 200 |
| Stack | `o2-run stack --count 10` | 50 | 64 | 2.28 | 7.02 | 8.13 | 200 |
| Stack | `o2-run stack --count 100` | 500 | 32 | 12.72 | 21.22 | 38.68 | 2,000 |
| Stack | `o2-run stack --count 100` | 500 | 64 | 24.22 | 60.52 | 109 | 2,000 |
| Stack | `o2-run stack --count 1000` | 5,000 | 32 | 249 | 408 | 451 | 20,000 |
| Stack | `o2-run stack --count 1000` | 5,000 | 64 | 383 | 584 | 687 | 20,000 |
| Tower | `o2-run tower` | 321 | 16 | 7.48 | 11.15 | 13.86 | 2,951 |
| Tower | `o2-run tower` | 321 | 32 | 13.53 | 26.39 | 42.55 | 3,052 |

## By thread count

The median of a step, in milliseconds, at each scene's own substep count. Threads split the narrow phase
alone; the solve runs on one thread.

| Scene | Bodies | Substeps | 1 thread | 2 | 4 | 8 | 16 |
|---|---|---|---|---|---|---|---|
| Tower | 81 | 64 | 3.81 | 3.22 | 4.22 | 4.21 | 5.13 |
| Tower | 161 | 64 | 13.48 | 11.80 | 14.18 | 14.06 | 20.86 |
| Tower | 321 | 64 | 24.32 | 22.08 | 17.15 | 17.30 | 19.05 |
| Chain | 21 | 32 | 0.14 | 0.14 | 0.15 | 0.14 | 0.20 |
| Chain | 210 | 32 | 1.42 | 1.45 | 1.45 | 1.52 | 1.53 |
| Chain | 2,100 | 32 | 20.91 | 17.59 | 20.07 | 21.27 | 19.95 |
| Stack | 5 | 32 | 0.11 | 0.23 | 0.35 | 0.44 | 0.41 |
| Stack | 50 | 32 | 1.07 | 1.58 | 1.37 | 1.79 | 2.15 |
| Stack | 500 | 32 | 12.72 | 12.36 | 13.43 | 13.78 | 11.82 |
| Stack | 5,000 | 32 | 249 | 244 | 255 | 221 | 217 |

## At which count a scene no longer fits its frame

By the median, on one thread:

- **Tower, at its 64 substeps:** it fits at 161 bodies (13.48 ms) and not at 321 (24.32 ms), the size the
  tests run. At 321 bodies it fits at 16 substeps (7.48 ms) and at 32 (13.53 ms).
- **Chain, at its 32 substeps:** it fits at 210 bodies (1.42 ms) and not at 2,100 (20.91 ms). The later
  repeats gave 7.9 to 11.2 microseconds a body at both sizes, so its time grows with its count; at that
  rate 16.67 ms is between 1,500 and 2,100 bodies, which is an estimate and no run.
- **Stack, at its 32 substeps:** it fits at 500 bodies (12.72 ms; 8.28 to 12.27 ms in the repeats) and
  not at 5,000 (249 ms).

By the 99th percentile, on one thread: the tower is past the frame at every size run, 81 bodies among them
(17.97 ms); the chain fits at 210 bodies (2.53 ms) and not at 2,100 (107 ms); the stack fits at 50 bodies
(1.82 ms) and not at 500 (21.22 ms).

By the largest step, on one thread: the tower is past the frame at every size run (38.74 ms at 81 bodies);
the chain fits at 210 bodies (2.61 ms) and not at 2,100; the stack fits at 50 bodies (6.57 ms) and not at
500 (38.68 ms). The machine's load and the tower's fall both raise a run's slowest steps, and these runs do
not tell the two apart.

At the largest substep count any of the three needs, 64, which is what one world holding all three would
pay: the chain takes 3.54 ms at 210 bodies and 47.18 ms at 2,100; the stack 2.28 ms at 50 bodies, 24.22 ms
at 500 and 383 ms at 5,000.

## What else the runs show

- **Threads change little.** At most sizes the medians at 2 to 16 threads are within the spread between
  repeats of one row. The 321-body tower is the one case that moved more: 24.32 ms on one thread, 17.15 on
  four. A chain has no contact points, so there is nothing for threads to split. Small scenes are slower
  with threads: the 5-body stack takes 0.11 ms on one and 0.44 on eight, since threads are started afresh
  each step.
- **Substeps cost in proportion.** The 321-body tower takes 7.48, 13.53 and 24.32 ms at 16, 32 and 64.
- **The stack's time grows faster than its count** between 500 and 5,000 bodies: in the back-to-back
  repeats, 16.6 to 24.5 microseconds a body at 500 and 31.1 to 47.5 at 5,000. The cause was not looked for.
  The chain's does not: 7.9 to 10.9 microseconds a body at 210 and 8.8 to 11.2 at 2,100.

## What this does not show

- The same solver on a quiet machine, or with the solve on threads, or with SIMD: none was run.
- Any figure for compute shaders or for the target card: nothing here ran on a GPU.
- Which stage of a step costs most: `o2-run time` times a whole step.
- The scenes of `docs/design/physics-goal.md` at their full size, or the Walk-through's frame rate.
