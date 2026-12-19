# What the target card reports, and a Gemini brief on tuning for it

> **Provenance.** Two sources, kept apart below.
>
> 1. **The card, read directly.** `vulkaninfo` run on the dev machine on 2026-12-09: an AMD Radeon RX 9070
>    XT on AMD's proprietary driver 26.11.2, reporting Vulkan 1.4.359. These values are primary, and true
>    for that driver alone. The engine asks the device at start-up and never copies a number from here.
> 2. **A Gemini brief**, "Rust, Vulkan 1.3 & Slang for a High-Performance Physics Engine", three pages,
>    shared by Tyler as a PDF on 2026-12-09. It cites no source for anything. **Unverified**, except where
>    the readout settles a point. Its table of the card's hardware was not compared with AMD's own figures.

## What the card reports

| | |
|---|---|
| Subgroup size | 64 by default; 32 at the least, 64 at the most |
| A required subgroup size | allowed, for the fragment, compute, task and mesh stages; full subgroups in compute are supported |
| Invocations in a workgroup | 1024 at most, and 1024 on each axis |
| Workgroups in a dispatch | 4294967295 × 65535 × 65535 at most |
| Shared memory in a workgroup | 32768 bytes |
| Push constants | 256 bytes |
| Queue families | graphics, compute and transfer: 8 queues. Compute and transfer with no graphics: 8 queues. Transfer alone: 1 |
| Features on | 16-bit floats, 64-bit integers, 64-bit atomics on buffers and on shared memory, timeline semaphores, buffer device addresses |
| Extensions present | `VK_KHR_ray_query`, `VK_KHR_acceleration_structure`, `VK_KHR_cooperative_matrix` (compute stage only), `VK_EXT_descriptor_indexing`, `VK_EXT_shader_atomic_float` and its second version |

Not read: whether `ash` 0.38 has a name for each of those extensions. Also seen and not looked into: the
loader added implicit layers that other software on the machine installs, so a GPU test may need them
switched off to be a clean run.

## The brief, held against the readout

- **"Lock compute to Wave32."** The card permits a required size of 32, and its default is 64. The brief
  gives no measurement for either. `2026-12-06-ai-rust-tendencies.md` lists a subgroup size fixed at 32 on
  an AMD card as a habit carried from CUDA. Which size suits a kernel is for a profile to say.
- **Shared memory.** The brief gives 64 KB for each compute unit and says to stay at or under 16 KB a
  workgroup. The driver's limit for one workgroup is 32 KB.
- **Thresholds with no source**: at most 96 vector registers, push constants under 13 DWORDs, a
  power-of-two shared array padded by one element, workgroup sizes in multiples of 64, a thousand or more
  workgroups in a heavy pass. Each is a guess for the profiler to test. A Slang author does not choose a
  kernel's register count; the Radeon GPU Profiler shows it.
- **Already ruled**, and in `docs/design/harness.md` as it then stood (since 2026-12-18: the root `AGENTS.md`
  and `docs/research/2026-12-18-harness-cut.md`): `ash` 0.38 on Vulkan 1.3, Slang with layouts from
  its reflection, the workspace split, the validation layer, the Radeon tools and RenderDoc.
- **Not in the stack**: `egui` for a debug UI, and shader hot reload "on day one". Hot reload runs `slangc`
  while the engine runs, which the build-time rule does not cover. Both are Tyler's to decide.

## Leads for the solver question, issue #1

- **Order by a Morton curve, pack tightly.** Sort what is simulated along a 3D Morton curve now and then,
  in structure-of-arrays buffers with 16-bit or quantised values where they are precise enough, so the
  active part of a scene fits the card's cache. The brief gives that cache as 64 MB; not checked.
- **Ray queries from a compute kernel**, for collision and terrain. It is a Khronos extension and the card
  has it. The cost the brief does not weigh: an acceleration structure rebuilt or refitted every frame for
  millions of moving things, and for ground that is dug away.
- **The compute-only queue family**, for simulation work that overlaps the frame's rendering.
