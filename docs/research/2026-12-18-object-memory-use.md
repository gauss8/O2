# What a gravel bed's memory is for

> **Provenance.** Claude (Opus 5.5), 2026-12-18, as the lead for
> [issue #80](https://github.com/gauss8/O2/issues/80), in an idle period. Sources are
> [Dig and Breach](../design/physics-goal.md#the-scenes), the [glossary](../design/glossary.md#the-engine),
> the [2026-12-13 study](2026-12-13-object-state.md), whose bed and byte accounting this one reuses, and four
> web pages read the same day through a fetch tool that returned quotes and a summary:
> [Box2D's simulation documentation](https://box2d.org/documentation/md_simulation.html) (its first 100,000
> characters only), and Wikipedia's [Angle of repose](https://en.wikipedia.org/wiki/Angle_of_repose),
> [Preconsolidation pressure](https://en.wikipedia.org/wiki/Preconsolidation_pressure) and
> [Dynamic connectivity](https://en.wikipedia.org/wiki/Dynamic_connectivity). Every figure in the tables
> was computed by one Python script from the sizes stated beside it. The bed, the wheel, the digs and the
> water are thought experiments. No solver ran and nothing was measured: every cost below is an estimate.
> These inputs are assumptions, checked at no source: the 30-frame sleep delay, six contacts a grain,
> 20 bytes a kept contact, the settling times, the gravel's bulk density and the wheel's mass.
>
> **Status: unverified.** No second model or person has read the reasoning or the traces. The arithmetic
> was rechecked only by the script that produced it.

**Three questions, three short answers.** Can the engine answer a wheel's first contact from the stored
surface of a settled bed? Not without losing the rut: a fresh bed has carried only its own weight, and the
wheel presses far harder. Which detail must the engine recover for a dig underneath? The grains within
reach of the removed support, set by the material's angle of repose: here 36 columns, 36,864 grains, under
2% of the bed. Can the flow reuse that work? It reuses the records the dig moved and the answers rebuilt
when the dig settled. It cannot reuse the dig's contacts, which went stale once the crater slept.

## What this study concludes

- **Wake by region, never along contacts.** In a settled bed every grain touches its neighbours, so a
  wake that spreads from grain to grain through contacts can reach the whole bed from one wheel. Waking
  only the columns a load or an edit can reach advances about 140 times fewer grains on one wheel pass than
  such a wake, and about 130 times fewer than the comparison, which advances every grain.
- **The original proposal: keep a few answers for each sleeping column, each stored with the condition
  that keeps it true.** The answers are the surface, what the column rests on, the largest load it has
  carried since it last settled, and a count of changes to its records. They cost 163,840 bytes for the bed,
  0.24% of its records. They pay for themselves when a column is loaded again before anything changes it.
  A second wheel pass at the same load then advances no grain at all.
- **Invalidate at the edit, before anything moves.** A dig under the bed edits no gravel record, so a rule
  that waits for a record to change never wakes the gravel above the hole. Marking every answer within
  reach of the removed support costs 144 bytes for the dig below and is what lets the wheel fall.
- **Do not keep contacts for sleeping material.** Six contacts a grain at 20 bytes make 125,829,120
  bytes, 1.87 times the records they describe. Keep them only while grains are awake, and only for a
  solver family that starts each step from the last one's contact results.
- **In a widespread collapse nothing kept saves work.** Every approach advances the same grains, and the
  proposal adds one rebuild of its answers, 0.24% of the collapse's traffic.
- **None of this chooses a solver family** (issue #1). The section "This rests on the solver family" says
  which parts depend on one.

## The bed and what each approach starts from

**Example sizes, chosen for this study.** The bed is the 2026-12-13 study's 2,097,152 grains, 8,192 patches
of 256 grains and 32-byte records, given a shape. Grains sit 2 cm apart, 512 by 256 across and 16 deep:
10.24 m by 5.12 m by 0.32 m of crushed gravel on rock. A patch is 8 by 8 grains across and 4 deep. Four
patches stacked make a **column**, 1,024 grains, and the bed has 2,048 columns. In this study a column is
the group: the unit that is woken, put to sleep and answered for. The engine is assumed to take one step a
frame, so each frame counted here is one step of 1/60 s.

**The starting information is the same for every approach:** a record for each grain, its position,
velocity, handle, material and flags, and the 16 bytes of bookkeeping per patch that let a sleeping
patch be skipped. That is the design the 2026-12-13 study found to beat for loose material: 67,239,936
bytes. Anything else an approach keeps is derived from these records, and is counted as extra.

**The sequence.** A wheel of 0.3 m radius and a 10 cm by 10 cm footprint rolls the bed's length at 2 m/s:
307 frames at 60 frames a second, 3.3 cm a frame. It makes a second pass on the same track. A tunnel in
the rock is then dug up through the bed's floor, opening a hole 32 cm square, two columns by two, under
the bed's centre. The gravel drains into the tunnel and settles. A second dig cuts into the heap in the
tunnel. Water from Breach then runs down the tunnel and carries gravel away. Last, as a separate case,
the rock under the whole bed gives way.

### The comparison and four approaches

- **Full detail, the comparison.** Nothing sleeps and nothing is answered from a group: every grain is
  advanced every frame. It is the case each approach is held to, not an approach.
- **1. Answer from the group.** Each sleeping column keeps its surface, 64 one-byte heights, one for each
  grain column. A contact with a sleeping column is answered from that surface, as if the column were one
  fixed body. A column wakes only when one of its own records changes.
- **2. Recover detail locally.** A load or an edit wakes the columns it can reach, and only those. A
  wheel wakes the columns under its footprint. An edit that removes support wakes every column within
  the material's reach of it: here, a horizontal distance of the bed's depth divided by the tangent of
  the angle of repose. Wikipedia's table gives 45° for crushed gravel. A sleeping column next to a woken
  one acts as a fixed wall, and wakes in turn if a moving grain strikes it harder than a threshold. A
  column sleeps after its grains have been still for 30 frames.
- **3. Reuse earlier results.** As approach 2, and each contact keeps the result it ended the last step
  with, so the next step starts from it. Box2D's documentation says it "tries to re-use the contact
  impulse results from a time step as the initial guess for the next time step." The saving is fewer
  solver iterations. Kept for sleeping grains too, those results are there when a column wakes.
- **4. The original proposal: answers that carry their conditions.** As approach 2 for waking. Each
  sleeping column also keeps an 80-byte entry, rebuilt from its records whenever it falls asleep:

  | Field | Bytes | Answers | Holds while |
  |---|---:|---|---|
  | Surface | 64 | Where a contact meets the column | The count of changes is unchanged |
  | Preload | 4 | Whether a load can be carried without rearranging grains | The load is below it, and the count is unchanged |
  | Rests on | 4 | Which support it needs: rock, a neighbour, the tunnel floor | That support is not edited |
  | Count of changes | 4 | Whether the other answers are current | Bumped by any change to a record in the column |
  | Spare | 4 | | |

  The preload is the largest vertical pressure the column has carried since it last settled. The idea is
  borrowed from soil mechanics. Wikipedia's page calls it the preconsolidation pressure, "the maximum
  effective vertical overburden stress that a particular soil sample has sustained in the past". It says
  this is the largest pressure a soil can carry "without irrecoverable volume change". The page speaks of
  soil under a static load. Whether gravel under a rolling wheel behaves so is what the comparison below
  tests. A load below the preload is answered from the surface. A load above it wakes the column, which
  then records the larger load when it falls asleep again.

## The trace

Each table gives what one step reads, derives, updates and can skip, in each approach. The comparison
reads, derives and updates everything every frame, and skips nothing.

### 1. The wheel's first contact

The wheel is assumed to carry 100 kg on its footprint: about 98 kPa. Crushed gravel of an assumed bulk
density of 1,600 kg per m³ presses about 5 kPa at the bed's floor under its own weight, and nearly
nothing near its surface.

| Approach | Reads | Derives | Updates | Skips |
|---|---|---|---|---|
| 1. Group | The surface of the 2 to 4 columns under the footprint | The contact with a fixed surface | The wheel alone | Every grain. No rut forms: wrong |
| 2. Local | The records of the columns under the footprint | Contacts among their grains and with the wheel | Those grains and the wheel | Every other column |
| 3. Reuse | As 2, and their kept contacts | As 2, from a warm start | As 2, and the kept contacts | As 2 |
| 4. Proposal | The entries under the footprint, then, the load being far above the preload, their records | As 2 | As 2 | As 2 |

### 2. The rest of the pass, and a second pass on the same track

| Approach | Reads | Derives | Updates | Skips |
|---|---|---|---|---|
| 1. Group | Surfaces only | Contacts with fixed surfaces | The wheel | All grains, every pass. The track stays flat |
| 2. Local | Columns under the wheel and those still settling behind it: at most 16 at once | Their contacts, every frame | Those grains; each column sleeps 30 frames after the wheel leaves | Everything off the track. Pass 2 costs the same as pass 1 |
| 3. Reuse | As 2, and kept contacts | As 2, from a warm start; on pass 2, from contacts kept since pass 1 | As 2 | As 2 |
| 4. Proposal | Pass 1 as 2. As each column falls asleep, its records, to rebuild its entry. Pass 2: the entries under the wheel | Pass 1 as 2. Pass 2: the load against each preload, then the contact with the surface | Pass 1: grains, and 128 entries, each now holding the wheel's load as its preload. Pass 2: the wheel alone | Pass 2: every grain, unless a column's preload is below the load |

### 3. The dig under the bed

The tunnel's roof is cut through, and the floor under four columns is gone. No gravel record changes in
the frame of the cut.

| Approach | Reads | Derives | Updates | Skips |
|---|---|---|---|---|
| 1. Group | Nothing: no record of its own changed | Nothing | Nothing | Everything. The gravel hangs over the hole, and so does a wheel parked on it: wrong |
| 2. Local | The edit's footprint; the records of the columns within reach, 0.32 m here | Which columns can fail: 36. Their contacts | 36,864 grains. About 16,600 drain into the tunnel, the rest form a crater at 45° | The other 2,012 columns |
| 3. Reuse | As 2, and the kept contacts of the 36 columns | As 2, from a warm start in the first frame only: then the contacts change | As 2 | As 2 |
| 4. Proposal | As 2, and the "rests on" field of the columns near the edit | As 2 | Bumps the count of changes of all 36 in the frame of the cut, so no answer there is used again. Then as 2 | As 2 |

### 4. Settling

| Approach | Reads | Derives | Updates | Skips |
|---|---|---|---|---|
| 1. Group | Nothing woke | Nothing | Nothing | Everything |
| 2. Local | The moving grains | Their contacts, until each column is still for 30 frames | The grains, then each column's sleep flag | Each column as it falls asleep |
| 3. Reuse | As 2 | As 2 | As 2, and the contacts kept as each column sleeps | As 2 |
| 4. Proposal | As 2, and each column's records once as it falls asleep | A new entry: the crater's surface, the tunnel heap's columns resting on the tunnel floor, each preload reset to the column's own weight | 36 entries rewritten, and new ones for the heap | The rut's entries outside the reach: their count of changes did not move, so their preload stands |

### 5. The second dig

The player digs into the heap in the tunnel. The heap was holding up the gravel above it. Taking it away
removes that support again, and the crater drains further.

| Approach | Reads | Derives | Updates | Skips |
|---|---|---|---|---|
| 1. Group | As in the first dig: nothing | Nothing | Nothing | Everything: wrong again |
| 2. Local | The records of the heap columns dug and the columns within reach of the new void | Which columns can fail, from where the grains now are | Those grains | The rest |
| 3. Reuse | As 2, and contacts kept since the crater settled | As 2 | As 2 | As 2 |
| 4. Proposal | As 2, and the "rests on" field of each entry rebuilt at settling, which names the heap | The columns resting on the dug heap, and those within reach of them | Bumps their counts, then as 2 | As 2 |

### 6. The water

The flow is not modelled here; its own representation is not chosen. The bed sees it as a speed at each
wetted surface. A grain whose surface speed exceeds a threshold for its material is carried; the
threshold is assumed known for each material, and is not stored per column. Carrying off the heap
removes the crater's support a third time.

| Approach | Reads | Derives | Updates | Skips |
|---|---|---|---|---|
| 1. Group | Surfaces, as fixed walls for the water | Nothing | Nothing | Every grain: the water carries no gravel, which Breach forbids |
| 2. Local | The flow speed at each wetted column's surface; the records where it is over the threshold | Which grains leave; contacts in the woken columns | Grains carried, and grains settling downstream | Dry columns, and wet ones under the threshold |
| 3. Reuse | As 2 | As 2: the contacts change every frame, so the warm start helps little | As 2 | As 2 |
| 4. Proposal | As 2, and the entries of wetted columns | As 2 | Bumps the count of each column a grain leaves or lands in, and of each column wetted | As 2 |

Wetting is a change of material, and the rule that bumps the count of every wetted column is there for
that reason. The same Wikipedia table gives dry sand 34°, wet sand 45° and water-filled sand 15° to 30°.
A reach computed for a dry column is wrong once it is wet.

### 7. Widespread collapse

The rock under the whole bed gives way. Every column loses its support in one frame.

| Approach | Reads | Derives | Updates | Skips |
|---|---|---|---|---|
| 1. Group | Nothing | Nothing | Nothing | Everything: the whole bed hangs in the air |
| 2. Local | All 2,097,152 records | Every contact | Every grain | Nothing |
| 3. Reuse | As 2, and all kept contacts | As 2: every kept contact is stale | As 2 | Nothing |
| 4. Proposal | As 2, then each column's records once as it falls asleep | As 2 | Bumps all 2,048 counts in the frame of the collapse; rebuilds all 2,048 entries at rest | Nothing |

## How a later edit invalidates an earlier answer

| Answer | Kept by | Made stale by | Noticed | Rebuilt from |
|---|---|---|---|---|
| Surface | 1, 4 | A grain in the column moving, arriving or leaving | 1: never, if the change is to the support. 4: at the edit | The records, when the column next falls asleep |
| Preload | 4 | A load above it; any change to the column's records | At the contact, or by the count of changes | The largest pressure during the last wake. Reset to the column's own weight when its grains rearranged |
| Rests on | 4 | An edit to what it names | At the edit: the dig reads the "rests on" field of the columns near what it removes | The records and the support under them |
| Kept contacts | 3 | Any motion of either grain | Each frame, by the solver | The next step |

The difference that matters is the third column. An answer that notices only changes to its own records
misses every edit to what is under them. Each answer the proposal keeps names what it depends on, so the
editor can reach it at the edit.

**What must survive settling and a second dig.** Identity and position survive in every approach, since
the records are the starting information and no approach discards one. The answers must also stay
true. Three places this can fail:

- **A column rebuilt only when next touched.** After the first dig, the crater's entries would still
  hold the flat surface and the floor as their support. The second dig would compute its reach from a
  bed that is not there. Rebuilding as each column falls asleep is the proposal's rule for this reason.
- **A preload that outlives a rearrangement.** A track column inside the crater's reach was compacted by
  the wheel, then loosened by the drain. If it kept the wheel's load as its preload, a later pass over
  the crater's rim would be answered from the surface where it should rut. Any bumped count resets the
  preload.
- **A preload outside the reach reset for no reason.** Resetting every preload after any dig is safe but
  wakes the whole track on the next pass. A track column the dig never reached keeps its count, and
  keeps its preload.

## What it costs

**Estimates, in bytes, from the sizes above.** As in the 2026-12-13 study, one grain advanced for one
frame, a grain-step, counts one read and one write of its 32-byte record: 64 bytes. That leaves out
finding contacts and the solver's iterations. A solver multiplies the per-grain-step cost by a factor its
family sets. The factor is the same in every approach that advances the same grains, except that kept
contacts can lower it. Objects actively simulated are given at their peak in one frame. Groups processed
are columns: those visited in one frame at most.

**Kept, in bytes.**

| Approach | Records and bookkeeping | Extra kept | Total |
|---|---:|---:|---:|
| Comparison | 67,239,936 | 0 | 67,239,936 |
| 1. Group | 67,239,936 | 131,072 | 67,371,008 |
| 2. Local | 67,239,936 | 0 | 67,239,936 |
| 3. Reuse, contacts kept for the wheel's track only | 67,239,936 | 7,864,320 | 75,104,256 |
| 3. Reuse, contacts kept for the whole bed | 67,239,936 | 125,829,120 | 193,069,056 |
| 4. Proposal | 67,239,936 | 163,840 | 67,403,776 |

**Repeated contacts: one wheel pass of 307 frames.** The track covers 128 columns: 64 along, and 2 across
where the footprint straddles a column boundary.

| Approach | Objects actively simulated | Groups processed | Grain-steps | Bytes read and written |
|---|---:|---:|---:|---:|
| Comparison | 2,097,152 | 2,048 | 643,825,664 | 41,204,842,496 |
| Wake along contacts | 2,097,152 | 2,048 | 706,740,224 | 45,231,374,336 |
| 1. Group | 0 | 4 | 0 | 62,080 |
| 2. Local, each pass | 16,384 | 16 | 4,925,440 | 315,228,160 |
| 3. Reuse, each pass | 16,384 | 16 | 4,925,440 | 315,228,160, fewer iterations |
| 4. Proposal, first pass | 16,384 | 16 | 4,925,440 | 319,510,304 |
| 4. Proposal, a later pass at the same load | 0 | 4 | 0 | 77,600 |

"Wake along contacts" is the bed under a wake that spreads through touching grains: the whole bed for
the 307 frames and 30 more. The proposal's first pass adds 77,600 bytes of entry checks, 4,194,304 bytes
of records read to rebuild 128 entries, and 10,240 bytes written.

**A single edit: the first dig, 120 frames of settling and 30 to fall asleep.**

| Approach | Objects actively simulated | Groups processed | Grain-steps | Bytes read and written |
|---|---:|---:|---:|---:|
| Comparison | 2,097,152 | 2,048 | 314,572,800 | 20,132,659,200 |
| Wake along contacts | 2,097,152 | 2,048 | 314,572,800 | 20,132,659,200 |
| 1. Group | 0 | 0 | 0 | 0, and wrong |
| 2. Local | 36,864 | 36 | 5,529,600 | 353,894,400 |
| 3. Reuse | 36,864 | 36 | 5,529,600 | 353,894,400, fewer iterations in the first frame |
| 4. Proposal | 36,864 | 36 | 5,529,600 | 355,077,072 |

The proposal adds 144 bytes to bump 36 counts, 1,179,648 bytes of records read to rebuild 36 entries and
2,880 bytes written. Kept contacts for the 36 columns would be 2,211,840 bytes.

**Widespread collapse: 180 frames of falling and settling, and 30 to fall asleep.**

| Approach | Objects actively simulated | Groups processed | Grain-steps | Bytes read and written |
|---|---:|---:|---:|---:|
| Comparison, 2, 3 | 2,097,152 | 2,048 | 440,401,920 | 28,185,722,880 |
| 1. Group | 0 | 0 | 0 | 0, and wrong |
| 4. Proposal | 2,097,152 | 2,048 | 440,401,920 | 28,253,003,776 |

The proposal adds 8,192 bytes to bump every count, 67,108,864 to read every record once at rest and
163,840 to write the entries: 0.24% more. Kept contacts, 125,829,120 bytes of them, are all stale in the
first frame.

### Support in ground that does not drain

Gravel's support is a reach set by its angle, and the bed above needs no search. Bonded rock does, and
the 2026-12-13 study costed its search: a cut in a ledge that still holds can visit most of the ledge
to learn that nothing changed. "Rests on" extends there as a parent for each site, pointing one step
toward fixed ground. The parents form a forest; a cut invalidates only the sites whose path ran through
it. Each of those looks among its six neighbours for one whose path is still sound. This is the
replacement-edge search that Wikipedia describes for dynamic connectivity, where the structure of Holm,
de Lichtenberg and Thorup takes amortized O(lg² n) per update.

**Estimates, on that study's ledge**: 4 m by 2 m by 1 m at 1 cm, 8,000,000 sites, held at its far end. A
notch 10 cm from the free end strands at most the 200,000 sites beyond it, and their search reads
1,200,000 neighbours. A search from the notch toward the anchor can read 48,000,000, six for each site.
A cut near the anchor strands nearly the whole ledge, and saves nothing. The parents cost a byte a site,
8,000,000 bytes here: twice that study's four maps at four bits a site. Whether a parent per site, per
patch or per tile is the right size is not explored.

## When keeping beats recomputing

An answer is worth keeping when the work it saves, over the times it is used before it goes stale,
exceeds what it costs to build, to invalidate and to hold.

- **The proposal's entries on a track.** A later pass saves a column 2,462,720 bytes of grain-steps. Its
  rebuild reads 32,768. One repeat pays for the entry 75 times over, in bytes. It loses only when a column
  is loaded again before it falls asleep, since then no entry was built: a wheel returning within half a
  second does the work of approach 2.
- **Kept contacts.** They are used when a grain is awake. Kept for a sleeping bed they cost more than the
  bed's records, and in the dig and the collapse they are stale after the first frame. They win only for
  grains awake from frame to frame, and only if the family warm-starts.
- **The surface alone, approach 1.** It costs least and is wrong in every event that rearranges grains.
  Its one correct use is a load below what the bed has already carried, which is the proposal's preload
  test.
- **Parents for support.** They win where cuts that leave the ground standing are common and the search
  toward the anchor is long. For ground that is rarely dug, they are pure storage.
- **Nothing kept wins in a collapse.** The work is the grains' own.

## This rests on the solver family

The approaches compare what is stored and what is recomputed. Each assumption below is one a family
decides, and issue #1 chooses the family.

- **The preload needs a load.** A family that reports the force each contact carries gives it directly.
  One that carries the material as a continuum gives a stress in each cell. A family that reports neither
  leaves the preload empty, and the proposal then wakes a column on every contact, as approach 2 does.
- **Kept contacts help only a family that warm-starts.** A family that starts each step from nothing
  gains nothing from them.
- **The reach by angle of repose is for dry, cohesionless grains.** A continuum family finds where the
  material fails in its own cells, and the reach then bounds only which cells are worth evaluating.
- **A family that carries granular material on a grid already has a group.** The 2026-12-13 study noted
  that such a grid is already the packed store. A column of cells takes the place of a column of grains,
  and the entries attach to it unchanged.
- **The cost factor per grain-step is the family's.** The tables compare approaches only by how many
  grains each advances and what each keeps.

## A case that exposes a wrong shortcut

**A wheel resting on gravel that has just lost its floor.** In the comparison, removing the floor takes
away every contact holding the bed and the wheel up, and all of it starts to fall in the same frame. It
takes about 3 frames for the wheel to drop 1 cm, and 15 to fall the bed's depth.

- Approach 1 shows the wheel resting on nothing, forever. No record of the gravel changed.
- A wake that passes from a grain to the one above it only when their contact ends shows the top of the
  bed, and the wheel, starting to fall late, by an estimate of a frame for each layer: 16 frames for 16 layers. The
  wheel hangs for a quarter of a second.
- The proposal marks every column within reach in the frame of the cut. The wheel's contact can no longer
  be answered from a surface, and the wheel falls with the gravel in the same frame.

**A second wheel pass answered from the preload.** In the comparison, gravel under a second pass may
deepen its rut. The proposal shows none.

### The smallest repeatable comparison

**Set-up.** A bed of 64 by 64 grains, 16 deep: 1.28 m by 1.28 m by 0.32 m, 65,536 grains, 64 columns. One
seeded arrangement, settled once, and its records saved. Every run, of the comparison and of each
approach, starts from those saved records. Runs are repeatable: the same inputs give the same result. The
comparison's own spread is found by running it again from the saved bed with one grain moved by a
millionth of a metre, four times. A difference inside that spread is not a failure.

**Run A, the floor.** The wheel rests on the bed's centre, settled and asleep. At frame 0 the floor under
the central 2 by 2 columns is removed. Run 180 frames. Compare:

- **What is seen:** the frame at which the wheel's centre has dropped 1 cm. The comparison's is about 3. An
  approach more than one frame later fails: a wheel that hangs where its support has gone breaks Dig.
- The count of grains below the bed's floor at frame 180, against the comparison's spread.
- The final height of each of the 4,096 grain columns, as a mean difference from the comparison.

**Run B, the passes.** No hole. The wheel crosses the bed's middle three times at 2 m/s, 38 frames a pass,
waiting 60 frames between passes so the track falls asleep: twice at its load, then once at one and a half
times it. Compare:

- **What is seen:** the rut's mean depth under the track after each pass.
- After pass 2, a proposal that answered from the preload shows no deepening. It fails if the
  comparison deepens the rut by more than its spread and by at least half a grain, 1 cm at this size.
- Pass 3 must wake every track column in the proposal, and its rut must match the comparison's.

**Cost.** Count grain-steps and bytes for each run as the tables above do. Time each run on the target
card: the times are what turns these estimates into measurements.

### What would change the recommendation

- **The preload goes if run B fails.** Repeated passes must then wake their columns, and the entry keeps
  only the surface, "rests on" and the count of changes. Those still serve the digs.
- **The entries go if a rebuild costs more than it saves.** A later pass saves a track column 38,480
  grain-steps, 75 times the bytes of its rebuild. The entries go if, timed on the target card, the rebuild
  takes longer than those grain-steps, or if the sleep delay proves so long that columns rarely fall
  asleep between loads.
- **Invalidating at the edit stays whatever the cost.** It is 144 bytes for the dig here, and run A is the
  visible failure without it.
- **Kept contacts for sleeping grains would earn a place** only if a family's first frames after a wake
  need so many more iterations from a cold start that they cost more than holding 60 bytes for every
  sleeping grain.

## Not covered

- The water's own representation, and the entrainment threshold's value.
- Any cohesive or wet material, beyond the note that wetting invalidates a column's answers.
- How the reach behaves at the bed's walls and at the boundary between a woken and a sleeping column.
- The parent forest's size per site, patch or tile, and its cost when ground first becomes loose.
- Drawing, finding contacts and the solver's own iterations, as in the 2026-12-13 study.
