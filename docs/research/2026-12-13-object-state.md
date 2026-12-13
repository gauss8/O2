# What a hillside must remember

> **Provenance.** Codex, 2026-12-13, for [issue #76](https://github.com/gauss8/O2/issues/76).
> Sources are [Dig and Breach](../design/physics-goal.md#the-scenes), the
> [glossary](../design/glossary.md#the-engine) and the two references below. Codex checked the published
> descriptions, enumerated the small examples and recalculated the byte counts in Python. The hillside,
> storage choices and workloads are thought experiments. No solver ran and no frame time was measured.
>
> Claude read it the same day and added five sections: "What this study concludes", "This rests on the
> solver family", "The search for support", "Ground that was never loose" and "Does knowing what comes
> next save work?". It also gave the third design its present heading, which read "Proposal for O2". It
> recomputed both tables and the 252-bit bound in Python, and they agree. The added
> figures are arithmetic on example sizes. The card's 16 GB is the size it is sold with, not a limit read
> from the device. The 64% packing figure is the one commonly quoted and was not checked at a source.

**Keep the differences a player can expose.** The bolt on a buried brick needs a particular point on
that brick. Two identical loose grains can trade names if no later action can tell. Two *positions* in
the same pile are much harder to exchange. A shovel can pick one of them.

A test for discarding a distinction is to start with two histories that would now have the same stored
state. Give them the same next input. If they should give different material, support, motion or attachment
answers, the proposed state has lost too much. Repeat after the edit. A surface that answers the first
footstep can still fail the second dig.

## What this study concludes

- **Individual records, with quiet regions skipped, are the design to beat for loose material.** The bed
  costed below holds 2,097,152 grains in about 64 MiB as full records, on a card sold with 16 GB. Storage
  at rest does not limit a bed of that size. The widespread collapse does, and there every design
  advances the same grains while a packed design converts them first.
- **The maps stay a proposal to test, and the bed below is not the test.** They earn a trial where
  records cannot fit at all: in ground that was never loose, and in loose material once digging has made
  far more of it than the example holds.
- **The maps cannot be judged before the solver family is chosen** (issue #1).
- **The test for what may be forgotten holds whatever the storage.** A design can use it today.

## One cut that tells two histories apart

Use two columns in a box with opaque sides. Each has an identical cap over one hidden grain. Put sand
on the left and gravel on the right in pile A, then swap the buried grains in pile B. Keep the caps,
heights, mass totals by material and all velocities identical. Remove the left cap and inspect the
fresh face before anything can slide.

| Pile | Heights | Buried totals | Left face after one cut | Right face after a second cut |
|---|---|---|---|---|
| A | 2, 2 | 1 sand, 1 gravel | sand | gravel |
| B | 2, 2 | 1 sand, 1 gravel | gravel | sand |

Two hidden sites are the minimum for a swap at fixed totals. Of the four possible binary fillings,
only these two have the same summary. One bit distinguishing them suffices for this pair. A fixed
random seed common to both gives the same answer twice, wrong in one history. A different seed chosen to
encode the swap is itself retained information.

The cost of arbitrary digs grows quickly. Fill 256 sites with 128 of each material. Any two different
fillings differ at some site a player could uncover. Even with the totals known, distinguishing all
fillings takes at least 252 bits in the worst case, rounding up `log2(256 choose 128)`. One bit per
site costs only four bits more. This bound is for exact material recovery with unrestricted placement.
If the bed always has a single horizontal seam, its height alone could describe the layers.

For support, give a roof one post and a side touching a fixed wall. In A the side is bonded to the wall
strongly enough to carry the roof. In B it merely touches a smooth vertical face. Cut the post. A holds,
B falls. In a simple connectivity test, deleting the post edge leaves one path to fixed ground in A
and none in B. Even a perfect map of occupied sites and material fails this test without the bond or
a way to derive it. This test assumes adequate bond strength and no friction at the free face.

## Follow one piece of the hillside

This is one possible history. Use a rock ledge R above a tunnel, a brick B bolted to its left end at
point p, and a lake behind a thin wall. The post is the last support. Track mass in arbitrary units.
A name here means something a later action can refer to. It need never be the address of a record.

| Physical event and trigger | Identity and state that survive | What ends and what the player can still do |
|---|---|---|
| **Loss of support.** The dig removes the last post. | R and B start to fall together. Keep their shapes, motion, mass and the joint at p. Move the excavated post material into the spoil pile. | Delete the ground connection. The player can catch the falling ledge or pull on B. |
| **Fracture.** On impact a crack crosses R to a free face. | Replace R of mass 12 with L of mass 8 and F of mass 4. Give each its part of the shape, material and motion. Map p into L's local coordinates. B keeps its name. | Retire R and the bonds across the crack. Pulling B now pulls L alone. If the cut destroys p, release the joint instead. |
| **Crushing.** F is trapped under L and breaks further. | In this example four loose grains of mass 1 take F's place. Keep their material, positions and outgoing motion. | F and its cohesion end. The shovel can separate the grains and water can reach between them. |
| **Settling.** The grains lose motion and find stable support. | Four grains remain. Keep the occupied places, material at each place and whatever carries the load. B and p remain addressable even if buried. | Motion has died away. No new bond forms just because the pile is still. Dig below one side and that side can move again. |
| **Mixing.** A cut opens the lake wall and flow entrains two grains. | Two mass units stay and two travel with the water. Keep the moving grains' positions, material and motion, the water amount and its motion, and the opening. | The departing grains cease supporting the bed. They can settle downstream and be dug out there. Mixing alone destroys neither water nor stone. |

For a split, child masses sum to the parent's. Account for momentum including the impulse from the
impact and transfer between water and grains. A fragment off the centre of a spinning ledge inherits
motion from rotation too. Check the example after the flow by adding 8 on the left, 2 in the bed and
2 downstream. Count the post, wall, brick and water separately throughout.

**A storage change can happen without any of these events.** Packing four still grains together leaves
four present. Unpacking them before a cut leaves four present too. Fracture changes one object into two
even if both use the same storage as before. In a run that keeps names only for things a player can
address, newly unpacked anonymous grains can get fresh handles. A marked grain would have to keep its
own handle through the whole trip.

## Three ways to store the same bed

1. **A record per object.** Keep even a still grain's position, motion, material and identity. Keep
   connections and attachment points where needed. An index of sleeping regions lets this design skip
   quiet objects too. It assumes room for all the records. Rule it out for a scene if the full set plus
   the other scene buffers cannot fit, even at rest. Use it as the detailed comparison for the cuts.
2. **A surface and an inventory.** Keep column heights and totals by material for a settled patch.
   Refill from those totals in a fixed order when disturbed. This assumes filled columns and complete
   interchangeability below the surface. It could answer a scoop from a uniform, unbonded loose
   bed. The swap above rules it out for layered ground. A hidden tunnel also defeats a single height.
3. **The original proposal: maps in spatial order, with exceptions kept apart.** For each settled patch, try to encode the answers to three operations at a
   chosen resolution. A cut needs occupancy and material at the cut. Removing support needs the links
   that survive the cut. Pulling on something named needs its identity and local attachment. Keep the
   first two answers in spatial order and leave named or otherwise exceptional objects in individual
   records. Never fill their space a second time. This makes a buried bolt expensive only where it exists.

Two precedents narrow the claim. [OpenVDB's description of tiles](https://www.openvdb.org/documentation/doxygen/overview.html)
shows how equal values can share storage without changing a spatial lookup.
[Yue et al., *Hybrid Grains*](https://www.cs.columbia.edu/~smith/hybrid_grains/) switch between discrete
and continuum descriptions and identify clogging as a hazard for a continuum treatment. Neither result
says which details a later O2 dig can expose. The proposal here is to use the three operations to decide
what may be packed, even in a completely still patch.

### A concrete version to try

Take a slice one site thick, 16 across and 16 high. Stack slices for depth. Try four maps of 256 bits
each, indexed by site in row order. They give occupancy, one of two materials, a bond to the right and
a bond upwards. The lower or left endpoint owns the bit even at a patch boundary. A cut clears the
site and incident links, including incoming ones in neighbouring patches. A side bond to a fixed wall
can therefore survive removal of the post. Follow surviving links as far as necessary to find support.
A single local cut can affect the entire hillside. If bonds can also run into the next slice, one
more map would cost 32 bytes per patch, or 262,144 bytes across the quiet bed below.

Pack only if the objects are still and indistinguishable within a material, positions are exactly the
allowed sites, and these maps plus known boundaries reproduce every relevant connection. Mass and shape
come from the material in this example. Keep a patch detailed if a required depth bond, partial damage,
wetness, off-centre pose or contact history cannot be expressed. Do the same if an exception's interaction
with the patch cannot be recovered. Recreate moving records in fixed site order with zero initial
velocity **before** applying the disturbance. Hand off ownership once, so no grain is counted twice.

A useful failure case is a narrow drain with two different arrangements of grains inside the same
coarse sites. If one jams and the other drains, snapping both to the same maps would erase the result.
Refuse that conversion. If realistic settled beds almost always require refusal, or conversion costs
more than the memory it saves is worth, drop this design. The four maps are a deliberately limited
example, with no claim to be sufficient for arbitrary terrain.

### This rests on the solver family

The maps need each packed grain to sit exactly on a site. Whether a settled bed can do that depends on
the choice in issue #1, which this study does not make.

- **Free particles.** A bed that settles under a particle method is a random packing. Equal spheres
  touching on a cubic lattice fill π/6 of space, about 52%. Poured and settled, they fill more, up to
  about 64%. Snapping such a bed to sites changes its volume by up to a fifth and moves every contact.
  The rule above would refuse nearly every patch, and the drain shows why it should.
- **Material carried on a grid.** Where the method itself keeps the bed as amounts in each cell, that
  grid is already the packed store. A second set of maps adds nothing, and an object in the bed becomes
  a unit of counting: the cell's mass over the mass of one grain.

The maps answer an open question only for a method that keeps free particles and still rests them on
sites.

## What it could cost

**Estimates, in bytes.** Isolate the loose bed after crushing. Use 8,192 full patches of 256 grains
at the same resolution in every design. No named exceptions in this count. Hold the total fixed by
following displaced grains. Suppose an edit wakes four patches, or the whole bed in the collapse.
For a comparable worst case within each woken patch, advance every grain in it individually once.
These counts describe the step that wakes them, with the set of affected patches already known.

| Step | Objects present | Objects actively simulated | Groups processed | Bytes read + written to advance grains |
|---|---:|---:|---:|---:|
| At rest, no input | 2,097,152 | 0 | 0 | 0 |
| Local dig | 2,097,152 | 1,024 | 4 | 65,536 |
| Widespread collapse | 2,097,152 | 2,097,152 | 8,192 | 134,217,728 |

A group here is one source patch visited to schedule work. Assume a list of affected patches and
16 bytes of bookkeeping per patch in all three designs. Reading one such entry per visit adds 0, 64
or 131,072 bytes respectively. A design that polls every entry at rest instead processes 8,192 groups
and reads 131,072 bytes even with zero active objects. These figures exclude finding contacts,
following support paths, sorting, drawing or running the water.

Allow 32 bytes per detailed grain for six 32-bit position and velocity components, a 32-bit handle
and a 32-bit material and flags word. The last column above assumes one read and one write of that
record. Give the surface design 32 bytes per quiet patch for 16 one-byte heights, two four-byte
counts and eight spare bytes. The maps take 128 bytes. Exclude links for the loose detailed grains,
which have none. This is payload accounting, independent of any shader layout.

| Storage | Rest | After local wake | All awake | Extra traffic to wake four | Extra traffic to wake all |
|---|---:|---:|---:|---:|---:|
| Individual records | 67,239,936 | 67,239,936 | 67,239,936 | 0 | 0 |
| Surface and inventory | 393,216 | 425,856 | 67,239,936 | 32,896 | 67,371,008 |
| Four maps | 1,179,648 | 1,211,904 | 67,239,936 | 33,280 | 68,157,440 |

For `g` awake patches and `s` bytes per quiet patch, live bytes are
`8192 × 16 + (8192 − g) × s + g × 256 × 32`. Use `s = 8192` for permanent records.
Each converted patch costs a read of `s` and 256 record writes. Packing back costs the same volume
in reverse if every patch fills again, plus the work of checking eligibility. A local wake and return
with maps therefore moves 66,560 extra bytes, slightly more than one step on those grains. Permanent
records only need scheduling changes. The cheap surface row fails the cut test regardless of cost.

Live bytes understate the capacity needed for a sudden collapse. If all maps survive until all output
is ready, the two coexist in 68,288,512 bytes including bookkeeping. Reserving enough space up front
for that case can erase the allocation saving. The most promising use of the maps is a large,
rarely disturbed bed whose interior a dig can still expose. **Keep individual records as the comparison.**
If both designs skip the bed at rest and most of it moves together, they do the same number of active
updates. The maps add a conversion at the busiest moment. These estimates cannot establish 60 frames
a second.

### The search for support

**Estimate, not measured.** The tables leave out the search that follows a cut, and for a local dig it
can be the larger cost. Each neighbour of the removed sites must be shown to reach fixed ground through
surviving links. A search from that neighbour ends in one of two ways.

- **It runs out of sites.** The piece is cut off and falls. The search visited the whole piece, and
  every site of it has to be woken anyway.
- **It reaches fixed ground.** The piece holds. The cost is the path to the anchor, and nothing moves.

The second is the dear one. Take a ledge 4 m by 2 m by 1 m, held only at its far end: 8,000,000 sites at
a centimetre. A cut at the near end can visit most of them to learn that nothing changed, where the
local dig in the table advances 1,024 grains. A stored answer avoids the walk: each site, or each patch,
keeps which way its support lies. A cut can make that answer stale, so it joins what a settled patch
must remember, and it has a repair cost of its own.

A connected ledge need not hold either: rock can break under its own weight. Dig asks only that an
overhang falls when its support goes, and a test of connection meets that.

## Ground that was never loose

**Estimates, in bytes, on an example size.** The bed above is rubble that was simulated and came to
rest. Most of a hillside has never moved. Take one 100 m by 100 m and 20 m deep. No site size is chosen
for O2: how fine the ground breaks is open in the goal.

| Site size | Sites | One 32-byte record each | Four maps, four bits a site |
|---|---:|---:|---:|
| 1 cm | 200,000,000,000 | 6,400,000,000,000 | 100,000,000,000 |
| 10 cm | 200,000,000 | 6,400,000,000 | 100,000,000 |

At a centimetre neither fits a 16 GB card, and the maps miss by about six times. The bound from the cut
test says why: ground that differs freely from site to site takes about a bit for each site and each
property. Real ground does not differ freely. Rock is one material for metres and bonded to every
neighbour. Storage that shares equal values, as OpenVDB's tiles do, spends bytes only where a dig could
find a difference: at the surface, a seam, a broken bond or a named thing. The three operations apply
here unchanged, and here they decide whether the scene fits at all.

Digging turns that ground into objects. A tunnel 2 m square and 20 m long removes 80,000,000 sites at a
centimetre. As one record each, the spoil takes 2,560,000,000 bytes, about 38 times the bed costed
above. The count of loose objects is set by how much the player digs and how fine the ground breaks, and
a long session can outgrow any fixed buffer. Something has to bound it: a coarser break, spoil that
packs once it rests, or a cap. None is chosen. Spoil at that volume is where packing settled material
would earn its conversion cost.

The glossary counts objects at the scene's stated resolution. Counted that way, ground that has never
moved makes this hillside 200 billion objects present, a number that says nothing about the work. The
three counts are of use only together, with the site size stated.

## Does knowing what comes next save work?

The issue asks whether knowing what an object can become lets the engine do less. From the trace and
the costs:

- **It saves state.** Each stage needs only what its next interactions can use. A site inside bonded
  rock needs its links and no velocity of its own, since the piece carries the motion. A loose grain
  needs velocity and no links. A record can hold one stage's fields, never all of them.
- **It bounds the count, if the chain runs one way.** Mass sets a ceiling: the ledge of mass 12 can
  become at most 12 grains of mass 1. Where rock only ever breaks down, buffers can be sized once from
  that ceiling. The hillside above shows the ceiling is far too high to reserve at a centimetre.
- **It shows no saving in the collapse.** In this study's accounting, once material moves, every design
  advances the same objects.

The trace covers changes of structure only. It does not follow a change of material: sand that wets and
holds a steeper slope, a bed that saturates into mud, spoil that compacts until a tunnel through it
holds. Each runs the chain backwards, from loose to bound, and adds state at each site, such as how wet
it is. The packing rule above already treats wetness as a reason to keep a patch detailed. None of
these is explored here.
