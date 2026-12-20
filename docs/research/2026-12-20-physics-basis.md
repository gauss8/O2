# What the physics basis rests on

> **Provenance.** Claude (Mythos 5.2), 2026-12-20, as the lead for
> [issue #1](https://github.com/gauss8/O2/issues/1). Tyler ruled on the basis that day by picking one of
> the choices put to him for each question, and each choice came with a short text. He was asked four
> questions first; once this file's findings were in, the first was put to him again and three more were
> added. This file holds the published claims that those texts and the positions behind them rest on,
> and "the choices' texts" below are those of the first four. The claims were
> gathered the same day by seven Claude web-research runs, whose reports are working output and are not in
> the repository. Three further Claude runs then read each claim's source again, without the first runs'
> conclusions in hand, and the lead read the two pages on `dimforge/nexus` and Rapier's changelog itself.
> Most pages were read
> through a fetch tool that answers from the page with a small model and returns short quotes; eight PDFs
> were opened directly. Each row below says which of these it had: **read again** (the second reading
> found it at the source), **differs** (the source says something else), **snippet** (only a search
> result's excerpt was seen) or **not read** (the source could not be opened the second time, so the row
> stands on the first run alone). No solver ran, nothing was measured, and no figure here is from the
> target card.
>
> **Status: unverified.** No person and no model of another vendor has read this file. The sections "The
> eight scenes" and "What limits each choice" are one model's reading of the evidence, checked by nobody.

**Two statements in the texts of the choices did not hold at their sources, and three need a
qualification.** They are listed first. None is a ruling, and this file changes none: it says what the
sources say.

## Where the choices' texts and the sources differ

- **"Nobody has built it in compute shaders"**, said of soft step: **differs.**
  [`dimforge/nexus`](https://github.com/dimforge/nexus), by Rapier's makers, states its goal as "rapier
  on the GPU", "running compute shaders via WebGPU". Its changelog, v0.4.0 of 4 July 2026, lists "A
  rigid-body solver: TGS-soft contacts with graph-colored Gauss-Seidel sweeps", "with everything from the
  broad-phase to the constraint solver running on the device", and v0.5.0 says "The contact solver
  follows rapier's TGS-soft relax pass". It gives no step time and names no card, and its README says it
  "is still under heavy development and is still missing many features". The soft-step solver's cost on
  a GPU is still not published; that it has been built there is.
- **"Only Noita has shipped this, in 2D"**, said of one world grid that material is checked out of and
  written back to: **half found.** Noita's developers say that "each pixel in a rigid body knows that it
  belongs to that rigid body and location inside that rigid body", that destroying such a pixel makes
  the simulation recalculate the body's shape or split it, and that for a collapse "we create rigid
  bodies out of those materials and let them fall"
  ([80.lv](https://80.lv/articles/noita-a-game-based-on-falling-sand-simulation/)). Material leaving
  the grid for a body is there. Nothing read says a body's material is written back to the grid, or
  calls the grid the authoritative record. The first run marked the write-back as its own recollection
  of a talk it could not read, and a search for a transcript of that talk found none. So no shipped
  game was found, at a source, that does both halves.
- **"The impulse solver of Box3D and Rapier"**: the family holds, with different names. Box3D's README
  says "Robust _Soft Step_ rigid body solver". Erin Catto: "I'm now calling TGS Soft by the more
  appropriate name Soft Step (soft constraints + sub-stepping)". Rapier's changelog never names its
  solver so: v0.18.0 (January 2024) brought "a new non-linear constraints solver", v0.20.0 calls it
  "the substep solver", and `tgs_soft` appears once, in a removed setting's name. Its current source
  describes substeps, a relaxation pass and contact softness, which is the same family.
- **"Cloth would need a further solver"**: true of Box3D, whose README lists collision, rigid bodies,
  joints and a character mover and nothing soft. Rapier v0.36.0 (24 September 2026) added soft bodies,
  "ropes, cloth, trimeshes, volumes…", "simulated together with rigid bodies, contacts and joints", with
  tearing and cutting. Its changelog names no method for them, marks an "Experimental FEM soft-body
  solver", and says nothing of self-collision.
- **"Best resting quality in the one independent comparison"**: the comparison is
  [`three-avbd`'s own](https://github.com/sbobyn/three-avbd/blob/main/docs/COMPARISON.md), written in
  the repository of the AVBD port it measures, so it is independent of the AVBD paper's authors and not
  of the port. It ran Rapier 0.21.0 as non-SIMD WASM on one CPU core against the port on the GPU of the
  same Apple M4 Max. Its results are in "What moves rigid things" below.
- **"900,000 particles at 159 ms a frame"**, said of particle fluids: the paper's teaser caption, seen
  only as a search excerpt, reads "one million fluid particles ... an average of 159 milliseconds per
  frame". The paper itself was too large for the fetch tool and was not read.

## The claims, by ruling

"Source says" quotes the source where the second reading returned a quote. A figure from one card says
nothing certain about another, and every published figure below is from a card other than the target
card.

### Where matter is recorded: one world grid

| Claim | Second reading | Source says |
|---|---|---|
| Noita's rigid bodies are made of the grid's pixels | Read again | The 80.lv quotes above. Box2D carries the bodies: "Erin Catto's Box2D for rigid bodies" ([Game Developer](https://www.gamedeveloper.com/game-platforms/road-to-the-igf-nolla-games-i-noita-i-)). |
| Noita simulates in 64×64 chunks with dirty rectangles, in four checker passes | Read again | "the world is divided into tinier 64×64 chunks", "Each chunk keeps a dirty rect", "update the world in a checker pattern of sorts. We do this 4 times." (80.lv) |
| Noita writes a body's pixels back into the grid | Differs | Not in either article. |
| Teardown stores each object as its own voxel volume, not one world grid | Read again | "thousands of individual voxel volumes, each with anything from a couple of hundred up to millions of voxels"; "The larger levels contain roughly half a billion voxels." ([2020](https://blog.voxagon.se/2020/11/18/teardown-quicksave.html)). "every shape stores voxel data in an uncompressed, regular 3D grid" ([2024](https://blog.voxagon.se/2024/12/29/year-summary.html)). The 10 cm voxel is in neither post. |
| Teardown made destruction repeatable across machines with integer maths | Read again | "rewrite the destruction logic in fixed-point integer math"; each breakage is "a stream of deterministic commands that are replicated on all clients"; object transforms are state-synced ([2026](https://blog.voxagon.se/2026/03/13/teardown-multiplayer.html)). |
| Teardown keeps heat per voxel | Read again | "As soon as the heat of the voxel reaches a critical value, it destroys and can ignite the surrounding voxels." ([API](https://www.teardowngame.com/modding/api.html)). Water there is an entity with depth, wave and ripple values; that it is no flow simulation is an inference. |
| The Powder Toy keeps temperature per particle and air on a grid four times coarser | Read again | From [its source](https://github.com/The-Powder-Toy/The-Powder-Toy): `CELL = 4`, 153×96 cells, 612×384 pixels. With a chance set by the element's `HeatConduct`, a particle and up to eight neighbours take their heat-capacity-weighted mean temperature. An element changes type at its own temperature and pressure thresholds. |
| Donkey Kong Bananza keeps a material in every voxel | Read again | "Each voxel holds information such as density ... as well as damage, material, and wetness data"; "the terrain exceeding 100 million voxels, of which only about 7% have content", "managed in chunks of 8×8×8, with no memory allocated to empty chunks" ([CEDEC 2026 report](https://dev.classmethod.jp/en/articles/cedec-2026-voxel/)). That memory was the limit is not in it. |
| Claybook's world is one signed distance field that particles cut and shapes stamp into | Not read | The slides could not be decoded the second time. |
| Teardown has no structural integrity: a piece falls only when a search finds it detached, and that search may cover the whole level; its physics runs on the CPU | Not read | The interview transcript was not given to the second reading. |
| No shipped game keeps one 3D world grid with rigid bodies written back, or heat per cell in 3D beside moving bulk material | An absence | The first run found none. An absence cannot be read at a source. |

### What moves bulk material: MPM on the grid

| Claim | Second reading | Source says |
|---|---|---|
| Explicit MPM in CUDA moves 4 million fluid particles in about 3 ms a substep | Read again | [CK-MPM](https://arxiv.org/abs/2412.10399), RTX 3090, a 256³ grid: dam break of 4,175,808 particles, the combined transfer kernel "2.90 (87.5%)" ms, so about 3.3 ms a substep; 8,994,048 particles, "5.70 (89.3%)". |
| The same code moves Drucker-Prager sand | Read again | 511,902 particles, friction angle 30°, the transfer kernel "0.66 (72.8%)" ms. |
| CK-MPM does not say how many substeps a rendered frame takes | Read again | Its timing tables give no step size for those scenes. |
| Real-time explicit MPM has been shown at a million particles, on four cards | Read again | [Fei et al. 2021](https://arxiv.org/abs/2111.00699): "four NVIDIA Tesla V100 GPUs", snow with 1.33M particles and a fountain with 143K at "68.5 and 55.9 frame-per-second". Step sizes of 5.46e-4 s and 6.13e-4 s make about 31 and 27 substeps per 1/60 s. The first run's "up to 94" came from an offline case. |
| One V100: 389.3K sand particles in about 21 ms and 3.1M in about 122 ms a frame | Not read | The figures are in a bar chart the second reading could not open. The text confirms the particle counts and "each frame consists of 36 time-steps". |
| Sorting particles every substep costs 11.3 % to 24.8 % | Read again | The same paper. |
| In MPM the friction angle sets the slope a sand pile holds | Read again | [Klár et al. 2016](https://www.math.ucdavis.edu/~jteran/papers/KGPSJT16.pdf), Fig. 13: "A larger angle produces a taller sand pile with steeper sides." That scene is offline, 4.10 minutes a frame. |
| PB-MPM is stable at any step and ran a dam break at 30 Hz with one iteration | Read again | [EA SEED, 2024](https://media.contentapi.ea.com/content/dam/ea/seed/presentations/seed-siggraph2024-pbmpm-paper.pdf): "stable when running at only 30Hz with a single iteration, whereas an explicit implementation ... required 240Hz". It ran on "an AMD Ryzen Threadripper 32-core CPU"; the paper gives no particle count or frame time. |
| PB-MPM pays for that with softness and can lose liquid volume | Read again | "rather slow convergence, which manifests as artificial softness"; "rapid volume loss if our solver does not fully converge". |
| PB-MPM's public code is 2D, in WebGPU, with sand, and has no rigid bodies | Read again, in part | The [README](https://github.com/electronicarts/pbmpm) says WebGPU and BSD 3-Clause. Its shader works in two dimensions and has a Drucker-Prager sand branch. No shape there has a mass or takes an impulse; "no rigid bodies" is read from that absence. |
| MPM in compute shaders runs about 300,000 particles | Read again | [WebGPU-Ocean](https://github.com/matsuoka-601/WebGPU-Ocean), 3D MLS-MPM: "~300,000 particles on decent GPUs", "occasionally the simulation explodes". Its author's SPH reached 30,000 on integrated graphics, where "the bottleneck of the simulation is the neighborhood search". |
| MPM exists in Rust and Slang | Read again | [`slosh`](https://github.com/dimforge/slosh): "Cross-platform MPM physics simulation in Rust and Slang", Apache-2.0, no benchmark. Its source says it "supports two-way coupling with rigid bodies via the Rapier physics engine"; how is not described in what was read. |
| MPM exists beside a soft-step rigid solver in one compute-shader engine | Read again | `nexus` v0.5.0: "a GPU Material Point Method solver, in 2D and 3D", with "Drucker-Prager sand (with cohesion)". It left Slang at v0.4.0: "Shaders are written in Rust and compiled to SPIR-V with rust-gpu, replacing Slang." |
| A particle fluid finds neighbours for about a third of its frame | Read again | [Macklin and Müller 2013](https://mmacklin.com/pbf_sig_preprint.pdf), CUDA, GTX 680, 128k particles at 10 ms a frame: "Create Hash Grid" 8 and 6 %, "Detect Neighbors" 28 and 28 %. |
| Implicit PBF: a million particles at 159 ms a frame on an RTX 4090; PBF has the largest density error of the methods compared | Snippet | Search excerpts of the [paper](https://www.cemyuksel.com/research/papers/ipbf.pdf) only. The first run's "at matched error" does not fit the rows seen. |
| Offline GPU MPM runs 4 to 9 million particles at 6 to 38 s a frame | Read again | [Gao et al. 2018](https://people.csail.mit.edu/kuiwu/GPU_MPM/GPU_MPM.pdf), Quadro P6000: "high fidelity MPM simulations are still far from being real-time." |
| MPM contact is sticky: no slip between materials on one grid | Snippet | The paper cited for it could not be opened. Its abstract says "traditional MPM suffers from sticky numerical artifacts". |
| No published MPM runs a million particles at 60 frames a second in compute shaders or on an AMD card; no shipped game uses MPM for gameplay | An absence | The first run found none. |

### What moves rigid things: soft step

| Claim | Second reading | Source says |
|---|---|---|
| Box3D is a soft-step solver, on the CPU, in alpha | Read again | README: "Robust _Soft Step_ rigid body solver", "Extensive multithreading and SIMD", "Cross platform determinism", MIT. One release, v0.1.0 of 2026-06-30: "I consider this to be alpha software." No GPU, compute or CUDA is named in the README or on the repository's front page. |
| Catto chose this solver over the others he compared, XPBD among them | Read again | [Solver2D](https://box2d.org/posts/2024/02/solver2d/): of TGS_Soft, "I plan to use this solver in Box2D version 3"; of XPBD, "I had trouble getting friction to work well". The post shows stacking in videos and has no sentence saying soft step rests better. |
| A heavy block on light ones: the soft-step solver settles and AVBD does not | Read again | `three-avbd`'s comparison: "Rapier at 16 and 64 iterations settles and meets the contact target", "No three-avbd count does." |
| A 10,000-body pile: the soft-step solver's bodies come to rest and AVBD's do not | Read again | "three-avbd still has a few bodies moving (0.15–1.24 m/s) after 50 s, where Rapier's are still." Neither meets the file's target there, and only `three-avbd` settles the 1,000-body pile to it, at one setting. |
| A 20-link chain: the soft-step solver is more accurate at each iteration count | Read again | "Rapier is more accurate at every matched point": 0.64 mm against 3.2 mm at 16 iterations, and 0.079 ms against 6.03 ms a step. |
| A chain with a load 1000 times heavier: AVBD is better at few iterations, soft step at many | Read again | "three-avbd is more accurate at 4 iterations (120 mm against 697 mm)"; "Rapier at 64 (2.7 mm) beats every three-avbd count", at 0.26 ms. |
| At scale the CPU solver is far too slow and the GPU one is not | Read again | A ring of 110,442 bodies: Rapier 1,124 ms a step on one core, `three-avbd` 8.6 to 12.7 ms. "Both engines miss the target on these impact scenes." |
| The AVBD port needed a rule the paper lacks to keep tall walls standing | Read again | `startAtRest` was added "because the adaptive guess made tall walls creep at 4 iterations"; a 40-course ring has "0 of 9,840 bricks down with it, 8,711 without". |
| Graph colouring on a GPU has a cost of its own | Read again | `three-avbd`: "a clashing step costs about 8 times a normal one", and its default clash fallback does not repeat between runs. `nexus` v0.7.0 fixed a colouring that "never converged"; since v0.6.0 it has a deterministic setting: "two runs of the same scene give identical results on the same machine and build". |
| The AVBD authors' own timing | Read again | Real-Time Live abstract: 110,000 blocks, 4 iterations, "3.5 ms (9.8 ms including collision detection) per frame ... on an NVIDIA RTX 4090". |
| AVBD's paper shows cloth in the same solver as rigid bodies | Not read | The paper was too large for the fetch tool. Issue #1's table of 2026-12-06 has it from the paper. |
| No comparison of AVBD and soft step on equal hardware exists | An absence | The first run found none; the comparison above is one CPU core against a GPU. |

### How the two meet, and heat

None of the first four choices carried these. How a rigid body and bulk material push on each other was
ruled later the same day, as impulses at grid nodes; heat is not ruled. The test that could overturn
the basis is a coupling test.

| Claim | Second reading | Source says |
|---|---|---|
| Real-time two-way coupling of MPM and rigid bodies is published only at thousands of particles | Read again | [arXiv 2503.05046](https://arxiv.org/html/2503.05046v2), RTX 4090: 5,920 particles at 21.7 ms a step; 14,904 at "a real-time rate of 26.5%". It "requires smaller time steps when there is a large mass ratio", and a thin layer of particles can be passed through in one step. |
| The simplest scheme, forces at particles handed to an outside rigid solver, has run in real time, and failed a later paper's stiction test | Read again | [ManiSkill2](https://arxiv.org/abs/2302.04659): "penalty forces to the particles", "the first real-time MPM-based soft-body manipulation environment with 2-way coupling". The paper above: it "fails to produce the correct outcome, even with 10 times smaller time steps and 250 times more substeps". |
| A staggered exchange at grid nodes is what a multi-solver engine ships | Read again | [Genesis](https://genesis-world.readthedocs.io/en/v1.2.1/user_guide/advanced_topics/solvers_and_coupling.html): solvers advance, then "coupler.couple(f) – exchange momentum between solvers"; MPM and rigid meet by an "impulse based on grid nodes (supports CPIC)". |
| `nexus` couples its two solvers one way | Read again | "rigid-bodies can push particles but particles cannot push rigid-bodies"; its two-way setting "hands a body over to MPM entirely". |
| Alternating a fluid and a solid solve fails for light solids | Read again | [Batty et al. 2007](https://cs.uwaterloo.ca/~c2batty/papers/Batty07.pdf): an earlier method "cannot stably handle light solids (less than ∼ 0.45 the fluid density)". Batty's own coupled scene took 25 s a frame. |
| CPIC's coupling is explicit and staggered, and was shown offline | Not read | The MLS-MPM paper was too large for the fetch tool. |
| Weak coupling at a 1:10 density ratio needs a step 100 times smaller | Not read | The paper could not be opened. |
| Collision between rigid bodies stored as distance fields runs on a GPU | Read again | [Giles and Andrews 2026](http://profs.etsmtl.ca/sandrews/pdf/PG26_sdf_collision.pdf), RTX 4090, collision detection alone: 8,819 bodies in 0.5 ms, 16,000 cylinders in 2.2 ms, 16,000 bodies of 100³ fields in 20.0 ms. Rigid against rigid only. |
| Heat in MPM is solved on the grid | Read again | [Stomakhin et al. 2014](https://math.ucdavis.edu/~jteran/papers/SSJCTS14.pdf): "solving the heat equation on a background grid", with a latent-heat "energy buffer associated with each particle"; 8.4 to 29.7 minutes a frame. |
| Sums of a particle-to-grid transfer made with floating-point atomic adds do not repeat; integer sums do | Read again | [arXiv 2609.34666](https://arxiv.org/abs/2609.34666): "The first divergence in our isolated MPM test occurred in P2G grid mass and momentum"; with integer accumulation, "5/5 bit-identical". Its worked case needs 76 bits, and it reports no time cost. WebGPU-Ocean and PB-MPM's public code already add 32-bit fixed-point integers with `atomicAdd`. |

## The eight scenes

What the basis brings to each [scene](../design/physics-goal.md#the-scenes), from the rows above. This
is a reading, not a test: no scene has run.

| Scene | What moves it | What the published evidence shows | Not known |
|---|---|---|---|
| 1 Tower fall | Soft step | The family holds a heavy stack and brings a pile to rest where the AVBD port does not. One CPU core takes over a second a step at 110,000 bodies. | Its cost on the target card, on the CPU with threads or on the GPU; what colouring costs there. |
| 2 Crane and truck | Soft step | It is more accurate on a light chain at every count, and on a 1000-times load once given 64 iterations, at 0.26 ms. | Gears and wheels: nothing read covers them. |
| 3 Wash line | Soft step, with cloth and soft blocks as its bodies | Rapier moves cloth together with rigid bodies since v0.36.0, by a method its changelog does not name; Box3D has nothing soft. | Everything: self-contact, thin obstacles, volume. |
| 4 Dam break | MPM | Throughput in CUDA is ample per substep. Explicit real-time scenes take about 30 substeps per 1/60 s; PB-MPM takes far fewer and pays in softness and volume. | Whether water keeps its volume and settles flat at a substep count the target card can afford; whether a thin wall leaks. |
| 5 Sand pour | MPM with a Drucker-Prager law | The friction angle sets the slope, shown offline; the law runs in three public compute-shader codes. | Whether the pile holds, without creeping, at real-time substep counts. |
| 6 Dig | The world grid, then MPM for what is dug out | Voxel worlds of 10⁸ cells ship. No game found drops an overhang by stress; Teardown's rule, a search for detached pieces, was not read again. | Which cells and bodies wake when a support goes (#78); what bounds dug spoil once it is written back (#88); how a rigid thing rests on cells that were never checked out. |
| 7 Breach | Both movers, meeting by impulses at grid nodes | Two-way coupling in real time is published at about 15,000 particles, in CUDA, and needs smaller steps as the mass ratio grows. | The whole scene. Issue #79 is its small prototype. |
| 8 Walk-through | All of it at once | Nothing published runs a million particles at 60 frames a second in compute shaders. | The cost of everything above together on the target card. |

**What must stay identifiable when objects split or merge** (issue #76). Under the ruling a rigid body
keeps its own record and is never written back, and bulk material that settles is written back into
cells that hold a material, a temperature and a burn value. A grain's own identity does not survive
that; a broken-off body's does. The
[2026-12-13 study](2026-12-13-object-state.md) gave the test for whether that loses too much: two
histories that now store the same state must give the same answers to the same next input. It applies
to write-back as it stands, and it has not been run. The same study noted that where a method keeps a
bed as amounts in each cell, "that grid is already the packed store", and an object in it "becomes a
unit of counting". How [objects present](../design/glossary.md#the-engine) are counted after
write-back follows from that and is not settled.

**How a disturbance spreads** (issue #78). A removed support is an edit to cells. The
[2026-12-18 study](2026-12-18-object-memory-use.md) concluded "wake by region, never along contacts",
and that for material carried on a grid "a column of cells takes the place of a column of grains".
Nothing read today tests either.

**How to test two-way interaction** (issue #79). The first run proposed seven small tests, cheapest
first: a crate of half the water's density floats half under and settles, and again at a tenth; a
heavy block rests on sand without sinking or shaking; a wheel ruts sand and grips; a body holds on a
slope of grains; a thin plate does not leak; momentum is conserved over a splash; the same run twice
gives the same result. The published limits above say where to expect failure: light bodies, large
mass ratios and thin plates.

## What limits each choice

For each ruling: the stage likely to limit it, and the cheapest test that could overturn it. **Measured
on the target card:** nothing, for any row. **Published** figures are those of the tables above, from
other cards. Everything else here is an **estimate**.

| Ruling | Likely limiting stage | Published | Cheapest test that could overturn it |
|---|---|---|---|
| The world grid, with bodies kept apart | Material changes and data movement: checking out, writing back, and keeping what rigid bodies collide with in step with edited cells. Memory, for a large world, and the count of broken-off bodies, which the grid does not bound. | None for write-back in 3D. Cell counts of 10⁸ ship in games that never write back. | On the CPU: dig a settled bed, let the spoil settle, write it back, dig again. Material is neither lost nor made, the run repeats, and the two-histories test passes. |
| MPM on the grid | Solving: the transfer between particles and grid, times the substeps a step needs. No interaction search is needed for bulk material, so the cost issue #77 measures falls on rigid things alone. | The transfer is 73 to 89 % of a substep. About 30 substeps per 1/60 s when explicit; one iteration at 30 Hz for PB-MPM, with softness. | A CPU reference of a small dam break and a sand column finds the fewest substeps at which water keeps its volume and sand holds its slope. One transfer kernel timed on the target card at a million particles then says whether that many fit in a frame. |
| Soft step, on the CPU first | Contact preparation and, on a GPU, colouring; on the CPU, the solve itself at scale. | Collision detection was 6.3 of the 9.8 ms in the AVBD authors' scene (9.8 less 3.5). A clashing colour step cost 8 times a normal one in the AVBD port. One CPU core: 1,124 ms at 110,442 bodies. | Run Box3D or Rapier, built natively with threads, on the tower, the loaded chain and the heavy stack at the counts the scenes need. Run `nexus` on the target card for a first GPU figure. |
| Impulses at grid nodes | The exchange between the two movers each substep, and host waits while soft step runs on the CPU and MPM on the GPU. | Real time only to about 15,000 particles. | The seven tests above, the floating crate first. |

The interaction search (#77) and the waits were asked for by issue #1 and have no published figure for
this pairing: both rows are estimates until #77 and #79 measure them.

## Not checked

- The six sources the second reading could not open: the Implicit PBF paper, the MLS-MPM paper, Gissler
  et al. 2019, the Claybook slides, the AVBD paper and the IQ-MPM paper.
- Every absence: that no game ships a 3D world grid with write-back, that no MPM runs a million particles
  in compute shaders, that no equal-hardware comparison of AVBD and soft step exists. The search for a
  soft-step solver in compute shaders shows what an absence is worth: the first run found none, and the
  second found `nexus`.
- Patents. The first run listed three of NVIDIA's on position-based and mass-splitting solvers and found
  none on AVBD, by web search alone. None was read again, and nothing here is a legal opinion.
- Whether any of it holds on the target card.
