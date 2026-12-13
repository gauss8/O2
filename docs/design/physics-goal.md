# The physics goal

What O2's physics is for. The solver family (issue #1) is chosen against this, not against "a physics
engine".

**2026-12-06 — first statement (Tyler).** Given as answers to four questions, after the council on issue #1
had to assume what the game was. It is a first cut, not yet a set of scenes that can be tested.

- **What it is for:** a physics sandbox. The world is the toy: players build, break and combine things, so
  how widely things interact matters more than any one effect.
- **Headlines, all four:** destruction and piles; machines and vehicles; soft bodies and cloth; fluids and
  granular material. None is a visual effect laid over the others.
- **Terrain:** destructible, tunnels and overhangs included. The ground is something players break and
  dig through, not only what things rest on. Added by Tyler on 2026-12-07: no headline implied it.
- **Scale:** the heavy scene holds millions of objects present, and the engine simulates only what needs
  to interact, even when millions of objects interact at once. The target is 60 frames a second on the
  RX 9070 XT. Whether that must hold with millions active at once is not decided; it waits on issue #77.
  A particle of water or sand counts as one object, as a brick does. The target is one total across all
  kinds, and terrain counts by the glossary's rule for objects present. (Tyler, 2026-12-13)
- **Multiplayer:** not decided. Until it is, a choice should not close off matching results across
  machines where keeping it open is cheap.
- **Performance:** as fast as it can be made while meeting everything above. A method of our own design
  is welcome where it does that better than a published one. Added by Tyler on 2026-12-07.

## What counts at scale

For the walk-through, report [objects present, objects actively simulated and groups processed](glossary.md#the-engine)
separately. State how fine the particles are and what one group covers. A quiet pile can contain millions
of objects. Its size alone tells us little about the work when the ground gives way under all of them.

Research comes first (issue #76, Tyler, 2026-12-13). Trace what materials can become and which interactions
must still work after each change. Test how much work that knowledge can save. The goal leaves the choice
of transformations and how to store the objects open.

## The scenes

The goal as eight scenes, set by Tyler on 2026-12-07. Each names what is in it and what he looks for.
Scenes 1 to 7 are judged on how they look, at a modest size, from a fixed set-up with scripted inputs.
Scene 8 alone carries the scale and the frame rate.

1. **Tower fall** — a brick tower, hit at the base by a heavy ball. It stands dead still before the hit
   and breaks where it is hit; the pile comes to rest and stays there; no brick sinks into another or
   flies off.
2. **Crane and truck** — a truck with suspension, a crane lifting a heavy load on a chain, a gear train.
   Joints do not stretch; the chain holds a load far heavier than its links; wheels grip; gears turn
   without slipping or shaking.
3. **Wash line** — cloth draped over objects and pulled; soft blocks dropped and stacked. Cloth never
   passes through itself or a thin object, and its folds look right; soft blocks keep their volume and
   settle.
4. **Dam break** — a reservoir released down a channel with obstacles. The water keeps its volume,
   splashes and settles flat; nothing leaks through a wall.
5. **Sand pour** — sand poured through a funnel onto a pile. It piles at a slope and holds it, where
   water would flatten; it flows where the slope is too steep.
6. **Dig** — a hillside: tunnel in, leave an overhang, then blast its support. The tunnel and the
   overhang hold; the overhang falls when its support goes; what is dug out becomes loose material; a
   thing on the ground falls when the ground under it is gone.
7. **Breach** — a lake above a tunnel, dug through, with crates and rubble in the way. Water finds the
   new opening at once; wood floats and stone sinks; the flow pushes crates and carries loose material.
8. **Walk-through** — a world holding all of the above at once, at full scale, which Tyler walks through
   as a character he controls, watching, digging and breaking things as he goes. It holds 60 frames a second on the RX 9070 XT at the target
   count, and nothing in scenes 1 to 7 breaks when it all runs together.

## What this changes

- The council on issue #1 (20261206-202009) backed AVBD on the assumption that fluids do not lead. They do,
  so its result answers a narrower question than the one now asked. AVBD's paper covers rigid bodies,
  joints and soft bodies, and no fluid.
- With all four as headlines, the question is no longer one solver family. It is which family carries
  solids, which carries fluids and granular material, and how the two act on each other.
- Destructible terrain rules out a ground that is baked once as a static mesh. Its representation has to
  change while the simulation runs, and every family has to collide with it as it does.
- Tunnels and overhangs rule out a heightfield, which holds one height per point of the map. The ground
  is a volume. Which volume — voxels, a signed distance field, particles — is not chosen.
- The choice in issue #1 is not only among published families: a new design is a candidate. It has no
  paper to be checked against, so the design principles carry more of the weight: an independent CPU
  reference first, then speed by measurement.
- Scene 8 needs a character: a body the player steers, standing on ground that can be dug from under it,
  which digs and breaks what it reaches.

## Still open

- How far the world acts on the character in scene 8: whether water carries it and debris knocks it.
- How a run of scene 8 is timed when it is played by hand and not scripted.
- The terrain's representation, how fine it breaks, and whether what breaks off becomes rigid debris,
  granular material or both.
- Which headline is built first.
- Multiplayer.
- How Tyler's in-person checks are recorded, as `AGENTS.md` already says.
