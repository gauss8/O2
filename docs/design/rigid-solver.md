# The rigid solver

How the solver that moves rigid bodies is. Its solver family, soft step, is ruled in
[physics-engine.md](physics-engine.md). The solver is built (issue #345), and its contact for fast bodies is built in part (issue #348). It runs on the CPU, is our own Rust in
`crates/engine` (package `o2-engine`), and adds no crate. Cloth and soft blocks, the solver in compute shaders and
the meeting of rigid bodies with bulk material are not built: each is a plan in `physics-engine.md`.

## Who owns what

- `LiveState` (`crates/engine/src/live.rs`) is the one owner of a run's state, and `LiveState::step` is the one way
  a run moves. A step applies its pending inputs, then advances every body by one solver step, then counts the step.
- The private module `rigid` (`crates/engine/src/rigid.rs`, with `rigid/broad.rs`, `rigid/narrow.rs`,
  `rigid/solve.rs` and `rigid/split.rs`) is the solver. It is given a run's bodies, joints and kept impulses, and
  touches nothing else. It reads no clock, no hash map's order and no thread's timing.
- A run owns: its bodies, each with a velocity and an angular velocity (`LiveBody.angular_velocity`, in
  `WorldRadiansPerSecond`); its joints and its substep count, copied from the authored state at `reset`; its kept
  impulses; its thread count; and the solver's buffers. The buffers are cleared and reused and never freed, so a
  step allocates only when a count grows.
- Two runs are equal when everything the next step reads is equal: bodies, step count, pending inputs, joints,
  substep count and kept impulses. The thread count and the buffers are not compared: they change no result.

## The world a run is in

- Gravity is 9.81 m/s² along -y (`GRAVITY`) in every run. The ground is the fixed plane y = 0 in every run. Neither
  is an authored setting.
- One friction coefficient, 0.6 (`FRICTION`), for every pair of bodies and for the ground. No bounce.
- A body's mass properties follow from its shape and mass, as a uniform solid ball or box.
- Two bodies that a joint holds together do not collide with each other.
- A step keeps finite what is finite. Two bodies at one place get a fixed fallback normal. A body with a value that
  is not finite, a size not above zero or a rotation of no length meets nothing and takes no gravity. A body whose
  mass has no finite reciprocal above zero (zero, negative, not finite, or too small to invert) takes no impulse and
  no gravity: it moves at its velocity alone and pushes what it meets.

## What one step does

After the step's inputs apply:

1. Read the bodies.
2. Broad phase (`rigid/broad.rs`): sort and sweep along the axis on which the bodies' boxes are spread widest. Each
   box is grown by a margin of 4 mm plus the distance the body can move in the step. The pairs come out in the
   bodies' places in the run. A body whose box reaches y = 0 is paired with the ground.
3. Narrow phase (`rigid/narrow.rs`), split among threads: each pair gets a manifold of at most four contact points,
   each with a feature id that stays the same from step to step while the same features touch. Shapes: ball and
   ball, ball and brick, brick and brick (15 separating axes, face clipping, edge against edge), ball and ground,
   brick and ground. Two bricks whose faces do not lie over each other get a contact at their nearest corners, of
   at most two points. A pair gets a contact only if a swept test over the look-ahead, each body moving in a
   straight line by its velocity (spin only widens the reach), finds the surfaces within the margin: two balls and
   a ball and a brick by their least distance, two bricks by the moving separating-axis test over the same 15 axes.
   A moving pair's normal: two balls, and a ball and a brick, at the moment they touch, else at the moment they are
   nearest, else now; two bricks, the axis that keeps them apart over the whole look-ahead with the largest least
   gap where one does, else the axis that closes last, else (every axis overlapping now, or two non-parallel axes
   closing at one moment) the manifold made now. Points are made where the bodies are now, with the separation the
   gap along the normal now. With no relative motion, the manifold is the one the bodies' places now give. A drift
   too small to square counts as none. Nearest-corner candidates at one place (within 1 mm) are merged before the
   two nearest are taken, so the contact is the same in either order.
4. Each contact point takes the kept impulse of the point with the same pair and feature id, and each joint its own.
5. For each substep, `TIME_STEP / substeps` long: add gravity; apply the kept joint impulses, then the kept contact
   impulses; solve the joints, then the contacts, as soft constraints; collide again the bodies struck in this
   substep (below); move positions and rotations; solve the joints, then the contacts, once more with no position
   error. On the step's last substep, in that second solve, a contact point more than 0.1 mm apart takes no new
   impulse, so two bodies that have not met leave the step as they came.
6. Write the bodies back, and keep each contact point's and each joint's summed impulse.

## The constraints

- The soft constraint is Box2D v3's. For a frequency f, a damping ratio z and a substep h, with w = 2πf:
  `a1 = 2z + h w`, `a2 = h w a1`, `a3 = 1 / (1 + a2)`. The bias rate is `w / a1`, the mass scale `a2 a3`, and the
  impulse scale `a3`. A normal impulse never pulls.
- Friction is held as a cone on the two tangents together, within 0.6 times the normal impulse.
- A ball joint is solved as one 3 by 3 block.
- Constraints are solved in a fixed order: joints in authored order, then contacts by pair and feature id.
- A contact holds each body at its own surface point, so friction turns a ball about its surface however far apart
  the two surfaces still are; a ball is held at its surface point along the contact's normal. The separation of
  every pair, two balls' included, is measured along the contact's normal, which is made anew within the step when
  the contact is renewed (below).
- A contact's inverse inertia is fixed for the step. A joint's is worked out each substep. Rotations are advanced
  with no gyroscopic term.
- A body struck inside a step is collided again. Each substep, in rounds until no body is struck and at most 16, a
  body is struck where its way over the rest of the step leaves its box (the box is grown and the broad phase runs
  again) or differs from its recorded way by more than 4 mm (an upper bound over its points: change of velocity
  times the time left, plus change of spin times the time left times its farthest reach; a ball's spin is not
  counted); its way is then recorded anew. A struck body's pairs that hold no contact are collided where the bodies
  now are; a pair that holds one is collided again where a body left its box, or where no point of the contact is
  within 0.1 mm. A contact collided again is renewed: what it applied in this substep is taken back, and the new
  contact starts from the carried impulses (each point its feature id's, a dropped id's impulse shared among the new
  ids), applied along its new normal; a contact renewed to no points is removed. Every contact of a struck body is
  then solved again in the soft pass. A chain longer than 16 rounds is met a substep late.

## Numbers

The solver's numbers are constants in `crates/engine/src/rigid.rs`:

- friction 0.6; margin 4 mm, also the bound on a body's change of way; allowed overlap 0; push-out speed 3 m/s;
- contact frequency an eighth of the substep rate, and a quarter for a contact with the ground; contact damping
  ratio 10;
- joint frequency a quarter of the substep rate; joint damping ratio 2;
- touch distance 0.1 mm; 16 rounds of struck bodies a substep.

The frequencies are shares of the substep rate, not fixed frequencies: held at 240 Hz, the 40-course tower shook at
16 substeps and stood still at 32.

Step times as a scene's body count grows, measured on the dev's PC, are in
`docs/research/2026-12-20-rigid-step-time.md`. The same measure with the fast-body contact of issue #348 in the
solver, on the same PC, is in `docs/research/2026-12-21-fast-contact-step-time.md`.

## Threads

Collision runs on threads and the solve runs on one (Tyler, 2026-12-20).

- `LiveState::set_threads(NonZeroUsize)` sets the count. A new run has 1, and `reset` leaves the count as it is.
- The narrow phase's pairs are split into contiguous parts: as many as the least of the thread count, `MAX_THREADS`
  (256) and the pair count, each part non-empty. The calling thread takes the first part, and each other part goes
  to a thread started for it with `std::thread::scope`. Each part's manifolds go to its own slice, so any thread
  count gives the result one thread gives, bit for bit. The rest of a step runs on the calling thread.
- A thread the system refuses to start is no failure: its part is done on the calling thread.
- This departs from "the frame loop does not allocate" (`AGENTS.md`): threads are started afresh in each step that
  uses more than one, since the standard library has no pool. The solve is not threaded.

## The authored state and the scenes

- Ball joints: `Joint { a, anchor_a, to }`, where `to` is `JointTo::Body { id, anchor }` or `JointTo::World(point)`.
  A ball joint holds a point of one body to a point of another body or of the world, and leaves rotation free.
- One run setting, `substeps`, from 1 to 256 (`MAX_SUBSTEPS`). `AuthoredState::new()` and `tower_fall()` hold 8
  (`DEFAULT_SUBSTEPS`). The scenes below set their own.
- The scenes (`crates/engine/src/authored/scenes.rs`) are constructors on `AuthoredState` that assemble their objects,
  joints and script whole and check them once. A size that cannot be built (zero, a ring under 4 bricks, more than
  1,048,576 objects) is refused with a `SceneError`.
  - `brick_tower(courses, per_course)`: a round tower of bricks 0.8 m along the ring, 0.5 m high and 0.4 m through
    the wall, 10 kg each, every other course turned half a brick, neighbours 5 mm apart at their nearest corners.
    A ball, object 0, of 0.5 m radius and 1000 kg, starts 5.5 m from the tower's face and is given 15 m/s toward it
    at step 120. The tested size is 40 courses of 8: 320 bricks. It runs at 64 substeps (`TOWER_SUBSTEPS`).
  - `loaded_chains(count)`: each chain hangs from a world point 7 m up: 20 links, each 0.05 by 0.25 by 0.05 m and
    1 kg, joined end to end by ball joints, with a load of 0.3 m radius and 1000 kg under the last. The load is
    pushed at 1 m/s along x at step 60. Chains stand 2 m apart. It runs at 32 substeps (`CHAIN_SUBSTEPS`).
  - `heavy_stacks(count)`: each stack is four cubes of 0.5 m and 10 kg in a column, and a cube of 0.5 m and 1000 kg
    on top. Stacks stand 2 m apart. It runs at 32 substeps (`STACK_SUBSTEPS`).

## Tolerances the tests hold

The tests in `crates/engine/tests/rigid_scenes.rs` hold these numbers. They are proxies for what
[physics-goal.md](physics-goal.md) looks for (Tyler, 2026-12-20); the look is judged in person.

- Two bodies at rest, or a body and the ground, overlap no deeper than 5 mm: 1 % of a brick's height. In the fallen
  pile the limit is 10 mm. For bodies in motion the limit is 10 mm from 2 substeps up, and 20 mm at 1 substep
  (Tyler, 2026-12-21). The fast-body tests hold it; the towers' falling bricks do not yet (issue #350).
- A body that should be still drifts no more than 2 mm between two steps of a check.
- A brick of the standing tower is within 20 mm of its authored place: about one pixel when the 20 m tower fills a
  view 1080 pixels high.
- No body at rest moves faster than 0.05 m/s.
- A joint's two anchor points are never more than 5 mm apart: 2 % of a link's length.
- The pile of the struck tower rests from step 1380, 21 s after the ball is thrown.
- The ball is not held to rest: nothing stops a rolling ball.
- Two bodies that do not touch over a step, moving straight with no spin, exchange nothing: each leaves the step with
  the velocity gravity alone gives it, within 0.1 mm/s.

What the tests hold, in words: the tower stands still before the hit, is struck, and its pile comes to rest; with no
ball it does not fall; the chain holds its load, and a cut chain drops it; the stack settles, and with nothing under
it the heavy cube falls to the ground; free fall matches gravity alone; a reset and a replay reproduce each scene; 1,
2, 3 and 8 threads give equal states; bodies at one place, a ball inside a brick and a mass that cannot be inverted
stay finite; a ball that passes another without touching leaves it as it was; cubes that close corner to corner
meet; a ball struck inside a step meets the ball beyond it; a ball landing at a slant leaves rolling. Bodies that
pass without touching, balls and bricks, at 12 and 24 m/s, exchange nothing; bodies moved into each other's paths
meet; a pair that touches later in a step is not stopped before it; no pair in a row of struck balls ends a step deeper than the limit; a ball never reached takes nothing; a
ball behind a held contact does not drive through it; a ball spinning too fast to reach still rests on the ground;
the nearest-corner contact is the same in either order.

Tower fall (`tower_fall()`, `crates/engine/tests/rigid_scenes.rs`) holds these, in words: with its ball removed, every
brick stays within 20 mm of its authored place at every step, and within 2 mm of its place at step 30 from step 30 to
600. Struck by its ball, by step 60 a brick of rows 0 to 2 has moved more than 0.1 m; at every step no brick's lowest
corner is below -10 mm; every 10 steps no brick is faster than 25 m/s and no brick's centre is above 4.5 m; from step
600 to 1500 every brick is under 0.05 m/s and within 10 mm of its place at step 600, and every 10 steps from step 600,
and at the last step, no two bricks overlap deeper than 10 mm. Measured on the scene as built, headless at 8 substeps
over 1500 steps: highest brick centre 4.09 m; every brick under 0.05 m/s from step 279; lowest corner -4.68 mm; deepest
overlap once at rest 0.20 mm. While the bricks fall, two overlap by up to 18 mm at the steps the test checks, every 10th, and 19 mm over every
step, between steps 74 and 145; this is not held (see Not built).

## Not built

- Sleeping and islands. Rolling resistance: a ball on the flat ground rolls on for ever.
- Continuous collision, in part (issue #348): rotation over a step is taken as widening the reach, not swept, so a
  fast-spinning brick may get a contact it does not need; a body thin enough to be crossed whole in one step is
  caught only for straight motion. At 1 substep two bodies in motion may end a step up to 20 mm into each other (the
  three-ball case ends at 15.0 mm), from the soft contact at that rate; no scene runs at 1 substep. Three cases at 1 substep are open and filed as issue
  #352 (Tyler, 2026-12-21): a contact across a 3 mm gap where two cubes' last axis closes at the step's end; a ball
  sliding at 24 m/s off another's top, pushed along the fixed upward normal; and, with a joint slowing one ball, a
  glancing contact made and removed in turn until the rounds run out, leaving about 123 mm of overlap.
- Threads in the solve. Joints other than the ball joint. Shapes other than ball and brick. Results that match
  across machines.
- Bodies in motion are not held within 10 mm of each other. Tower fall's bricks, falling, overlap by up to 19 mm,
  between steps 74 and 145 (at 16 substeps 66 mm, at 32 substeps 40 mm); the 40-course ring tower of #345 reaches
  155 mm in motion. No test holds the towers to the 10 mm limit in motion. Issue #350.
