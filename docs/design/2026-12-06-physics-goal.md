# The physics goal

What O2's physics is for. The solver family (issue #1) is chosen against this, not against "a physics
engine".

**2026-12-06 — first statement (Tyler).** Given as answers to four questions, after the council on issue #1
had to assume what the game was. It is a first cut, not yet a set of scenes that can be tested.

- **What it is for:** a physics sandbox. The world is the toy: players build, break and combine things, so
  how widely things interact matters more than any one effect.
- **Headlines, all four:** destruction and piles; machines and vehicles; soft bodies and cloth; fluids and
  granular material. None is a visual effect laid over the others.
- **Scale:** hundreds of thousands of simulated objects, or more, in a heavy scene at 60 frames a second on
  the RX 9070 XT. Scale is part of the spectacle.
- **Multiplayer:** not decided. Until it is, a choice should not close off matching results across
  machines where keeping it open is cheap.

## What this changes

- The council on issue #1 (20261206-202009) backed AVBD on the assumption that fluids do not lead. They do,
  so its result answers a narrower question than the one now asked. AVBD's paper covers rigid bodies,
  joints and soft bodies, and no fluid.
- With all four as headlines, the question is no longer one solver family. It is which family carries
  solids, which carries fluids and granular material, and how the two act on each other.

## Still open

- The goal as scenes: a short list of named scenes, each with what must be in it and what Tyler looks for.
  Until those exist, nothing can be said to meet the goal.
- Which headline is built first.
- Multiplayer.
- How Tyler's in-person checks are recorded, as `AGENTS.md` already says.
