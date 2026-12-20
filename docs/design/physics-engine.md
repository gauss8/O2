# The physics engine

What O2's physics is built on: where matter is recorded, what moves it, and how the movers meet. The goal
it serves is in [physics-goal.md](physics-goal.md). None of it is built: each line below is a plan, and
names the issue that builds or tests it. What the published evidence says of each choice, and what could
overturn it, is in `docs/research/2026-12-20-physics-basis.md`.

## Where matter is recorded

- **The world grid is the one record of terrain and bulk material** (Tyler, 2026-12-20). It is a sparse 3D
  grid of material cells, each holding a material, a temperature and a burn value. A plan: issue #202
  brings the grid with the first build.
- **Bulk material that moves is checked out of the grid into particles, and written back when it
  settles** (Tyler, 2026-12-20). That covers water, sand and dug spoil. A plan: issue #202.
- **A rigid body keeps its own record and is never written back** (Tyler, 2026-12-20): a piece that breaks
  off as a rigid body, a machine, a placed brick. The grid therefore does not bound the count of
  broken-off bodies. Writing a settled body back into the grid is not planned, and can be added later. A
  plan: issue #345.

## What moves bulk material

- **MPM on the grid** (Tyler, 2026-12-20): water, sand, mud, soil and rubble are particles that transfer
  to a grid and back, by one method with a material law for each material. A plan: issue #202, water and
  sand first.
- Not chosen, and settled in the design of issue #202: which MPM method; whether MPM's grid is the world
  grid's own cells, and the cell size; how many substeps and transfers a step holds; how the sums of a
  transfer are made repeatable; when material is checked out and when it counts as settled; and how
  written-back material counts as objects present.

## What moves rigid bodies

- **Soft step** (Tyler, 2026-12-20): the impulse solver family of Box3D and Rapier, which substeps with
  soft constraints, moves bricks, joints, vehicles and chains. A plan: issue #345.
- **On the CPU first** (Tyler, 2026-12-20). The solver is written for the CPU, which is also the CPU
  reference a GPU kernel of it would land with. It moves to compute shaders when a scene measured on the
  target card needs it. A plan: issue #345 makes that measurement.
- **Cloth and soft blocks are bodies of the same solver** (Tyler, 2026-12-20), so they meet bricks and
  joints through it. Wash line is the test. A plan: the solver is issue #345; no issue builds cloth or
  soft blocks yet.

## How the movers meet

- **Impulses at grid nodes** (Tyler, 2026-12-20): each substep a rigid body is written into MPM's grid as
  moving solid cells, and the momentum the grid loses there is returned to the body as an impulse. A plan:
  issue #79 is its small test.
- Where soft step runs on the CPU and MPM on the GPU, each exchange crosses between the host and the
  device. What that costs is not measured: issue #79.

## The order of building

- **Bulk material is first** (Tyler, 2026-12-20): water and sand as MPM on the world grid, toward Dam
  break and Sand pour. Issue #202 builds the first interaction from it; issue #345, the rigid solver, is
  blocked by it.
