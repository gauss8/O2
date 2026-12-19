# Neural networks for real-time graphics in O2

**Research date: 19 December 2026**  
**Target: AMD Radeon RX 9070 XT · Vulkan · Rust `ash` 0.38 · Slang**

> **Provenance.** Codex on `gpt-6.3-astra` at high effort, 2026-12-19, asked by the dev, with live web
> search, four subagents of its own and read-only file access; it changed nothing in the repository. It was
> kept here under [#304](https://github.com/gauss8/O2/issues/304), as it wrote it but for this block and the
> notes headed **O2 rule**, which were added then and mark where the study runs into a rule of the root
> `AGENTS.md`. Its own account follows; it named the model "GPT-6", corrected here.
>
> - **Author:** OpenAI Codex, `gpt-6.3-astra`, assisted by four subagents covering rendering, assets, simulation and independent citation verification.
> - **Tools:** Live web search, primary-source inspection, PDF reading, public source-code and licence inspection.
> - **Primary evidence:** Research papers, Khronos specifications, AMD and Intel integration manuals, published source code, developer benchmarks and presentations from shipped games.
> - **Secondary evidence:** Identified explicitly where used, principally for historical source releases and driver reports.
> - **Inference:** Engineering recommendations, predicted costs and proposed experiments are distinguished from published measurements.
> - **Verification limits:** No code was compiled, no drivers were inspected locally, and nothing was executed on the RX 9070 XT. No files were created or modified. Performance on other GPUs and APIs is evidence of feasibility, not a measurement of O2.
> - **Important date sensitivity:** AMD's October 2026 SDK release substantially changed Vulkan support for FSR. Older research stating that FSR 4 is DirectX 12 exclusive is now outdated.

> **Status: unverified.** No other model or person checked the study's sources, figures or citations: its
> independent citation verification was one of its own subagents. Nothing it proposes was built, compiled or
> run on the target card. Its open questions for the dev, in section 9, stand until he rules.

---

## Executive conclusion

Neural graphics is worth pursuing for O2. The strongest opportunities are **reconstructing expensive results from cheaper rendering, adding visual detail to coarse physics, and approximating expensive lighting calculations**.

The RX 9070 XT has suitable hardware for all three. There is also published evidence that a small, fully fused neural network can execute in well under one millisecond on this exact GPU.

The principal engineering challenge is feeding those networks efficiently. A model that looks inexpensive on paper can become prohibitively expensive through intermediate allocations, memory traffic, divergent execution or an unsuitable driver implementation.

Three findings particularly affect O2's architecture.

1. **FSR 4 now has an official Vulkan integration.** AMD's ML upscaler and frame generator are immediately relevant. Its neural denoiser and radiance cache remain DirectX 12 exclusive. [AMD FSR SDK 2.4](https://gpuopen.com/amd-fsr-sdk/)
2. **Portable neural inference is technically achievable with the existing toolchain.** `ash` 0.38 exposes `VK_KHR_cooperative_matrix`, and current Slang supports the corresponding SPIR-V operations. [ash documentation](https://docs.rs/ash/latest/ash/khr/index.html) · [Slang cooperative matrices](https://docs.shader-slang.org/en/latest/external/core-module-reference/types/coopmat-04/index.html)
3. **The most promising physics application is learned visual refinement.** Preserve a coarse simulation for interactions and use neural networks to generate the appearance that would otherwise require orders of magnitude more simulation detail. Shipped cloth systems and published smoke and fluid research support this approach. [EA Swish](https://media.contentapi.ea.com/content/dam/ea/seed/presentations/seed-swish-cloth-simulation-madden-nfl.pdf) · [tempoGAN](https://ge.in.tum.de/publications/tempogan/) · [Real-Time Neural Six-way Lightmaps](https://arxiv.org/pdf/2604.03748)

> **O2 rule.** Finding 1 meets the root `AGENTS.md`: nothing may depend on CUDA or any other single-vendor
> GPU stack. FSR 4's ML model is AMD's alone, so it is allowed only beside a portable fallback that renders
> without it. Finding 3 meets "a run is repeatable": a learned effect stays out of simulation state, on the
> visual side of the coarse simulation, so the same inputs still give the same simulation.

---

## What I would try first

The following ranking balances potential visual improvement, implementation effort, portability and probability of producing a useful result.

**Estimated budgets are engineering targets for experiments.** Published measurements are identified separately.

| Rank | Experiment | Expected GPU cost per frame | Why |
|---:|---|---|---|
| 1 | FSR 4 temporal upscaling | **1.316 ms measured** at 4K Performance on RX 9070 XT | Reduces the cost of practically every resolution-dependent rendering pass. |
| 2 | Portable fused neural inference | **0.2–0.8 ms target** for a substantial batch of small-network queries | Establishes reusable infrastructure for lighting, materials and simulation. |
| 3 | Learned smoke lighting and detail | **0.5–2 ms target** for a selectively evaluated effect | Smoke and explosions are visually expensive, tolerate approximation and suit the sandbox. |
| 4 | Learned spray, foam and cloth detail | **0.1–0.5 ms target** per bounded effect workload | Adds apparent simulation complexity without increasing the main solver's resolution. |
| 5 | Neural radiance or visibility caching | **1–3 ms target** including bounded training | Could eliminate expensive secondary rays and improve noisy indirect lighting. |
| 6 | Neural material approximation | **Under 0.5 ms incremental target** for selected objects | Potentially valuable for elaborate layered materials. |
| 7 | ML frame generation | **2.2 ms measured** at 4K on RX 9070 XT | Useful once genuinely rendered frames are already fast and stable. |

Sources for the measured figures and principal feasibility estimates are [AMD Upscaling](https://gpuopen.com/manuals/fsr_sdk/techniques/super-resolution-ml/), [AMD Frame Generation](https://gpuopen.com/manuals/fsr_sdk/techniques/frame-interpolation-ml/), [Evolve's RX 9070 XT neural benchmark](https://www.evolvebenchmark.com/blog-posts/neural-radiance-caching-linear-algebra/) and [Neural Visibility Cache](https://jcgt.org/published/0014/02/01/paper-lowres.pdf).

> **O2 rule.** Ranks 1 and 7 are AMD's ML models, a single-vendor path: each is allowed only beside a
> portable fallback, by the root `AGENTS.md`. Ranks 3 and 4 are learned effects over the simulation: each
> stays out of simulation state, since a run is repeatable.

### First experiments

**1. Establish a reconstruction benchmark.** Render a repeatable destruction scene at native 4K, 1440p reconstructed to 4K and 1080p reconstructed to 4K. Include airborne debris, thin geometry, transparent smoke, water, camera cuts and rapidly moving lights. Compare native TAA, an open analytical temporal upscaler and FSR 4.

**2. Build a small inference benchmark before committing to a neural rendering architecture.** Evaluate identical networks using ordinary FP32 arithmetic, packed FP16, INT8 dot products and cooperative matrices. Test widths of 16, 32 and 64 neurons, with two and four hidden layers.

**3. Train one model to improve a coarse smoke simulation.** Compare learned density residuals or learned shading against procedural turbulence and conventional low-resolution volumetric lighting. Hold the underlying simulation constant.

**4. Train one model to generate secondary water effects.** Compare its splash placement, droplet velocity and foam lifetime against curvature and vorticity heuristics at an identical particle budget.

**5. Introduce online learning only after the inference benchmark succeeds.** Begin with learned light selection in newly exposed areas of the screen. Expand to indirect radiance caching if secondary-path tracing is a demonstrated bottleneck.

---

# 1. Reconstruction, upscaling and denoising

## 1.1 AMD FSR 4

### Current availability

The most consequential development for O2 is **AMD FSR SDK 2.4**, released in October 2026.

| Technology | Current SDK version | Vulkan support | Suitable for RX 9070 XT |
|---|---:|---|---|
| FSR ML Upscaling | 4.1.2 | Yes | Yes |
| FSR ML Frame Generation | 4.0.2 | Yes | Yes |
| FSR Frame Generation Swapchain | 4.0.0 | Yes | Yes |
| Analytical Super Resolution | 3.1.6 | Yes | Yes |
| FSR Ray Regeneration | 1.2.1 | No | Hardware capable, DX12 required |
| FSR Radiance Caching | Preview | No | Hardware capable, DX12 required |

Source: [AMD SDK documentation](https://gpuopen.com/amd-fsr-sdk/) and [SDK 2.4 release announcement](https://gpuopen.com/learn/amd-fsr-sdk-2-4-rx-6000-ryzen-apus/).

The official Vulkan integration targets Vulkan 1.2. O2's Vulkan 1.3 bindings are sufficient for that API requirement.

An existing Vulkan integration of FSR 3.1 does not automatically receive the initial ML upgrade through the driver. O2 must integrate the newer SDK.

### What the ML model does

FSR 4 reconstructs a higher-resolution image using current rendered information and temporal information from previous frames.

AMD documents a model trained on high-quality game data using AMD Instinct accelerators. The current hardware variants are:

| Hardware | Model |
|---|---|
| Radeon RX 9000 | Full FP8 |
| Radeon RX 7000 | Full INT8 |
| Radeon RX 6000 | Full INT8 |
| Selected integrated GPUs | Full or lightweight INT8 |

The RX 9070 XT therefore uses the full FP8 model. [AMD's explanation of the model variants](https://gpuopen.com/learn/amd-fsr-sdk-2-4-rx-6000-ryzen-apus/).

**Unconfirmed:** I could not verify an authoritative, complete specification of the current 4.1.2 network architecture, parameter count, training corpus or training procedure. AMD's quality claims should be evaluated against O2's own content.

### What is open

This distinction matters for an engine that requires portability.

- AMD publishes integration headers, documentation and sample code. The SDK samples are MIT licensed. [SDK repository documentation](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/blob/main/docs/getting-started/index.md)
- The current ML effects are distributed as prebuilt, signed binaries. AMD requires applications to use those binaries. [AMD distribution requirements](https://gpuopen.com/amd-fsr-sdk/)
- The supplied binary licence restricts redistribution to binary form and prohibits reverse engineering, decompilation and disassembly. [SDK licence](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/blob/main/Kits/FidelityFX/docs/license.md)
- Previous analytical FSR implementations have genuinely open-source releases, including FSR 2 and FSR 3. [FSR 2](https://gpuopen.com/fidelityfx-superresolution-2/) · [FSR 3](https://gpuopen.com/fidelityfx-super-resolution-3/)

There was an accidental publication of FSR 4 source material in August 2025, subsequently removed by AMD. This history is documented by [Tom's Hardware, a secondary source](https://www.tomshardware.com/pc-components/gpus/amds-already-taken-down-mistakenly-released-fsr-4-source-code-but-the-internet-never-forgets-forked-github-repositories-remain-accessible).

I would exclude that historical release from O2's production plan. It does not establish an officially maintained, open version of the current FP8 model.

### Performance and memory

AMD publishes the following **vendor reference measurements** for the RX 9070 XT.

| Output resolution | Internal resolution, Performance mode | Upscaling time | GPU working set |
|---|---:|---:|---:|
| 1920×1080 | 960×540 | 0.352 ms | 81 MB |
| 2560×1440 | 1280×720 | ~0.60 ms estimated | ~142 MB estimated |
| 3840×2160 | 1920×1080 | **1.316 ms** | **318 MB** |

The 1440p estimates are interpolated by pixel count. AMD does not provide that exact measurement for the 9070 XT in the cited table. The published timing table also does not establish that these are Vulkan measurements.

Source: [FSR Upscaling 4.1.2 performance and memory requirements](https://gpuopen.com/manuals/fsr_sdk/techniques/super-resolution-ml/).

Quality mode uses a 1.5× scaling factor per dimension. Performance mode uses 2×.

At 4K output:

| Mode | Pixels rendered internally | Fraction of native |
|---|---:|---:|
| Native | 8.29 million | 100% |
| Quality | 3.69 million | 44.4% |
| Performance | 2.07 million | 25% |

This is potentially a much larger optimization than replacing any individual shader with a neural network.

For example, if O2 spends 8 ms on rendering work that scales approximately with pixel count, Performance mode would reduce that work to approximately 2 ms. Adding AMD's measured reconstruction cost gives 3.316 ms, saving roughly **4.7 ms per frame**.

That is a hypothetical calculation. Geometry, physics, acceleration-structure construction and other fixed-resolution costs will behave differently.

### How O2 should integrate it

The official Vulkan interface uses the AMD FSR API and signed DLLs.

- `amd_fidelityfx_loader_vk.dll`
- `amd_fidelityfx_upscaler_vk.dll`
- Optionally `amd_fidelityfx_framegeneration_vk.dll`

Rust can access the C interface through a small FFI layer. The API accepts Vulkan device information, a device procedure-address function, Vulkan command buffers and resource descriptions. [AMD FSR API integration documentation](https://gpuopen.com/manuals/fsr_sdk/getting-started/ffx-api/).

> **O2 rule.** These DLLs carry an AMD-only model, so by the root `AGENTS.md` they are an optional path
> beside a portable fallback, such as the analytical reconstruction of section 6.5, never a dependency.
> Whether a closed binary may ship with O2 at all is the study's open question 3, for the dev.

O2 should produce the following resources regardless of which upscaler is selected:

| Resource | Required handling |
|---|---|
| Scene colour | Linear HDR where possible |
| Depth | Correctly describe reversed and infinite depth |
| Motion vectors | Current position to previous position |
| Camera jitter | Apply to rendering and communicate offsets |
| Exposure | Supply explicitly or enable automatic exposure |
| History reset | Trigger for camera cuts and invalid temporal state |
| Reactive information | Retain for analytical fallback and transparent effects |

FSR 4 no longer requires the application to generate the reactive and transparency/composition masks required by earlier approaches. The API can query which resources are needed. [AMD input resource documentation](https://gpuopen.com/manuals/fsr_sdk/techniques/super-resolution-ml/).

**O2-specific recommendation:** Treat motion vectors as a fundamental part of every renderable object's interface. A newly fractured object needs a sensible previous transform. A deforming cloth mesh needs previous vertex positions. Smoke and spray need explicitly considered history behaviour.

These issues will affect reconstruction quality more than minor tuning of the upscaler.

### Compatibility uncertainty

AMD's main SDK page specifies Adrenalin 26.10.1 or later for new Vulkan support. Its release article and getting-started manual say the shipped DLLs supply Vulkan support without requiring a particular driver version.

Those official sources disagree. I would initially validate against 26.10.1 or newer and test older drivers separately.

I also could not confirm an official native Linux distribution of the current ML Vulkan effects.

Sources: [AMD SDK requirements](https://gpuopen.com/amd-fsr-sdk/) · [AMD getting-started manual](https://gpuopen.com/manuals/fsr_sdk/getting-started/).

---

## 1.2 Intel XeSS

Intel XeSS Super Resolution is another viable optional neural reconstruction backend.

Intel distributes a cross-vendor implementation alongside its Intel-specific implementation. The cross-vendor route uses ordinary shader capabilities, with accelerated integer dot products recommended.

The Vulkan integration explicitly supports other vendors' GPUs with the necessary functionality, including:

- Vulkan 1.1 or newer.
- `shaderStorageImageWriteWithoutFormat`.
- Mutable descriptor types.
- Additional extensions and features returned by the SDK's capability queries.

Sources: [XeSS-SR developer guide](https://github.com/intel/xess/blob/main/doc/xess_sr_developer_guide_english.md) · [XeSS Vulkan API header](https://github.com/intel/xess/blob/main/inc/xess/xess_vk.h).

The API provides queries for required instance extensions, device extensions and device features. O2 would need to perform those queries before finalizing Vulkan device creation.

### Limitations

- The implementation is distributed in binary form under the Intel Simplified Software License. Redistribution requires compliance with its terms. [XeSS licence](https://github.com/intel/xess/blob/main/LICENSE.txt)
- The documented Windows Vulkan path does not establish native Linux support.
- XeSS Frame Generation and Xe Low Latency have separate integration requirements. The current frame-generation guide specifies DirectX 12. [XeSS-FG developer guide](https://github.com/intel/xess/blob/main/doc/xess_fg_developer_guide_english.md)
- I found no reliable, directly comparable XeSS Vulkan timing on the RX 9070 XT at 1440p or 4K.

**Recommendation:** Support XeSS-SR through the same reconstruction abstraction if additional vendor coverage justifies maintaining another binary dependency. Prioritize FSR 4 on the target card.

---

## 1.3 Neural frame generation

Frame generation estimates intermediate images between genuinely rendered frames.

It can improve motion smoothness when physics, CPU submission or GPU rendering limits the original frame rate. It cannot increase the number of simulation updates, and it introduces additional presentation and latency considerations.

### AMD's measured costs

| GPU | Output | ML frame generation |
|---|---|---:|
| RX 9070 XT | 3840×2160 | **2.2 ms** |
| RX 9060 XT | 2560×1440 | **2.1 ms** |

The 1440p result belongs to the **9060 XT**. I could not confirm an equivalent published 9070 XT measurement.

AMD also reports the following memory usage on the RX 9070 XT using DirectX 12.

| Resolution | Total | Aliasable |
|---|---:|---:|
| 1440p | 313 MB | 284 MB |
| 4K | 410 MB | 360 MB |

These figures exclude swapchain overhead.

Source: [AMD FSR Frame Generation 4.0.2 manual](https://gpuopen.com/manuals/fsr_sdk/techniques/frame-interpolation-ml/).

### Integration cost

The Vulkan implementation replaces the application's swapchain and returns replacement functions for image acquisition, presentation and associated operations.

O2 would need an alternative swapchain implementation that can:

- Handle the SDK's queue requirements.
- Route acquisition and presentation through replacement functions.
- Provide HUD-less imagery or compose the UI separately.
- Control CPU submission latency.
- Recreate or disable the generated-frame swapchain cleanly.

[AMD frame-generation swapchain documentation](https://gpuopen.com/manuals/fsr_sdk/techniques/frame-interpolation-swap-chain/).

> **O2 rule.** ML frame generation is AMD's alone: by the root `AGENTS.md` it is allowed only beside a
> portable fallback, here O2's own swapchain presenting only rendered frames.

IllFonic's account of shipping *Halloween: The Game* with FSR Upscaling 4.1.2 and Frame Generation 4.0.2 identifies swapchain ownership as a practical integration issue. Its published performance increase combines upscaling and frame generation, so it cannot establish the isolated gain from either effect. [IllFonic developer account](https://gpuopen.com/learn/illfonic-halloween-the-game-threadripper-fsr/).

### O2 risks

Physics sandboxes are challenging material for interpolation:

- A wall becomes hundreds of fragments between frames.
- An explosion illuminates previously dark geometry.
- A droplet appears, merges or disappears.
- A moving tool or cursor requires immediate feedback.
- A user pauses, rewinds or advances the simulation one step.

I would enable frame generation as an optional presentation feature after establishing a stable base of approximately 60 genuinely rendered frames per second. That threshold is my recommendation.

The editor, debugging overlays, physics inspection and precise manipulation tools should be able to bypass it.

---

## 1.4 Neural ray-tracing denoising

Denoising is particularly promising because a successful denoiser can allow the renderer to trace substantially fewer rays.

The main difficulty is preserving the correct temporal behaviour of indirect illumination, reflections, shadows and newly revealed surfaces.

### AMD FSR Ray Regeneration

AMD's current implementation is a standalone ML denoiser.

These are **AMD's own RX 9070 XT DirectX 12 reference measurements**, using render resolution.

| Signals denoised | 1080p | 1440p |
|---|---:|---:|
| Direct and indirect diffuse and specular | 3.74 ms | 7.15 ms |
| Indirect diffuse and specular | 3.08 ms | 6.01 ms |
| Indirect specular | 2.57 ms | 5.27 ms |
| Dominant light visibility | 0.36 ms | 0.57 ms |

The full 1440p combination consumes approximately 634 MB, including 306 MB persistent and 328 MB aliasable memory.

Source: [AMD Ray Regeneration 1.2.1 performance tables](https://gpuopen.com/manuals/fsr_sdk/techniques/denoising/).

These figures are instructive. A complete neural denoising solution can consume nearly the entire 8.33 ms budget of a 120 Hz renderer.

There is currently **no official Vulkan implementation of this effect**.

### Open research worth studying

| Approach | Published result | Availability |
|---|---|---|
| Weight-sharing kernel prediction | 6.58 ms at 720p, RTX 2080 Ti | MIT research code, CUDA-specific operations |
| Neural bilateral grid | 9.407 ms at 720p for one grid, RTX 2080 | MIT research code, linked pretrained example |
| AMD joint neural denoising and supersampling | Demonstrated reconstruction from noisy 1080p to 4K | Research publication, production weights unconfirmed |
| Intel Open Image Denoise | Established production-quality CNN | Apache-2.0 code and pretrained weights |

Sources: [Weight-sharing kernel prediction paper](https://diglib.eg.org/server/api/core/bitstreams/acfab87f-70c5-4584-8966-dcdef526c460/content#page=9) · [implementation](https://github.com/Rendering-at-ZJU/weight-sharing-kernel-prediction-denoising) · [Neural bilateral grid paper](https://quan-zheng.github.io/publication/DenoisingNBG-paper.pdf#page=10) · [implementation](https://github.com/xmeng525/RealTimeDenoisingNeuralBilateralGrid) · [AMD I3D 2025 research](https://gpuopen.com/learn/neural_supersampling_and_denoising_for_real-time_path_tracing/) · [OIDN weights](https://github.com/RenderKit/oidn-weights).

Intel Open Image Denoise supports RDNA 4 through HIP, alongside other backends. Its documented ray-tracing filter is temporally unstable, and its Vulkan integration consists of external-memory interoperability rather than a native Vulkan inference backend.

It is useful as a reference for offline comparisons. It does not meet O2's runtime requirements without substantial additional work. [OIDN documentation](https://www.openimagedenoise.org/documentation.html) · [OIDN repository](https://github.com/RenderKit/oidn).

### The classical baseline O2 should beat

NVIDIA's NRD is a useful cross-vendor reference despite its name. Its denoisers have SPIR-V implementations and support Vulkan integration.

NVIDIA reports these native 1440p measurements on an RTX 4080:

| Denoiser | Cost |
|---|---:|
| REBLUR diffuse and specular | 2.55 ms |
| RELAX diffuse and specular | 3.25 ms |
| SIGMA shadow | 0.4 ms |

[NRD repository and measurements](https://github.com/NVIDIA-RTX/NRD) · [NVIDIA RTX SDK licence](https://github.com/NVIDIA-RTX/NRD/blob/master/LICENSE.txt).

AMD's open-source [FidelityFX Denoiser](https://gpuopen.com/fidelityfx-denoiser/) supplies MIT-licensed analytical shadow and reflection filtering techniques.

### Recommendation

Start with an analytical spatiotemporal denoiser.

A worthwhile O2 research project would subsequently train a very small network to predict:

- Temporal history confidence.
- Spatial filter radius.
- Edge-stopping weights.
- Whether another ray is needed.
- Whether a pixel should reject previous illumination.

This reduces the network's output to a handful of parameters. Conventional shader code performs the actual filtering.

The initial acceptance criterion should be an equal-quality reduction in the **combined ray-tracing and denoising cost**.

---

# 2. Neural rendering of light

## 2.1 Neural radiance caching

Neural Radiance Caching, or NRC, is one of the most compelling neural rendering techniques for a dynamic engine.

A path tracer normally follows light paths through several surface interactions. NRC learns a function that estimates the outgoing radiance at a surface:

\[
L_o \approx f_\theta(x,n,\omega,r,\rho,\ldots)
\]

Inputs can describe position, normal, viewing direction, roughness and material properties.

A small proportion of paths continue tracing to generate training examples. Other paths terminate early and query the network for the remaining illumination.

The network updates continuously as the camera, lights and geometry change.

[Original NRC paper, Müller et al., 2021](https://tom94.net/data/publications/mueller21realtime/mueller21realtime.pdf).

### What the original results actually show

The paper reports these mean timings at 1080p on an RTX 3090.

| Method | Tracing | Cache query | Cache update/training | Total |
|---|---:|---:|---:|---:|
| Path tracing + ReSTIR | 12.29 ms | — | — | 12.29 ms |
| Neural radiance caching | 9.16 ms | 1.59 ms | 1.11 ms | 11.86 ms |
| DDGI | 9.46 ms | 0.58 ms | 1.37 ms | 11.41 ms |

Source: [NRC paper, performance evaluation](https://tom94.net/data/publications/mueller21realtime/mueller21realtime.pdf#page=12).

These results demonstrate feasibility while also showing that an analytical cache can be competitive or faster. The potential benefit includes improved reconstruction of complex indirect illumination and a reduction in noisy long paths.

The original implementation uses CUDA and processes 65,536 training records per frame.

### Evidence on the actual RX 9070 XT

The most useful recent result I found is Evolve's 2026 neural radiance caching benchmark.

The implementation uses a fully fused, four-hidden-layer network, 32 features wide, with FP16 inputs and weights.

At 1440p output, inference runs across:

- A 1280×720 diffuse GI pass.
- A 1280×720 reflection pass.
- An 80×45 self-propagation pass.

The work is compacted to valid queries.

| RX 9070 XT implementation | Median inference cost |
|---|---:|
| Ordinary vector arithmetic | 1.546 ms |
| DirectX LinAlg thread scope | 1.377 ms |
| DirectX LinAlg wave scope | **0.379 ms** |

Source: [Evolve, Neural Radiance Caching with Linear Algebra](https://www.evolvebenchmark.com/blog-posts/neural-radiance-caching-linear-algebra/).

This is a **third-party primary benchmark on the correct GPU**, using DirectX 12 and driver 26.20.12.04. The authors said that driver was not yet generally offered through AMD's usual distribution channels at publication.

The measurements exclude training, ray generation and other rendering costs.

The result is nevertheless extremely encouraging. It establishes that the card's matrix hardware is capable of evaluating a commercially relevant small neural network approximately four times faster than the benchmark's ordinary arithmetic implementation.

### Can O2 use an existing NRC implementation?

NVIDIA's RTXGI repository includes Vulkan integration for NRC, but the neural backend requires NVIDIA Tensor Cores. Its alternative Spatially Hashed Radiance Cache, SHaRC, is vendor-independent. [RTXGI repository](https://github.com/NVIDIA-RTX/RTXGI).

AMD now has its own online radiance-caching implementation. The documentation describes continuously training from camera paths and using predictions to shorten subsequent paths. Its preview implementation currently requires DirectX 12. [AMD Radiance Caching documentation](https://gpuopen.com/manuals/fsr_sdk/techniques/radiance-cache/).

O2 would therefore need its own neural implementation.

### O2 implementation proposal

1. Trace direct illumination and one indirect bounce conventionally.
2. Compact eligible secondary hits into a query buffer.
3. Gather a fixed number of longer paths for training.
4. Run batched neural inference in a compute shader.
5. Train using a bounded number of gradient steps.
6. Combine predictions with an analytical confidence estimate.
7. Trace additional rays or use a spatial cache in unreliable regions.

For a physics sandbox, invalidate or reduce trust in predictions near:

- Newly opened walls.
- Moving large objects.
- Explosions and fires.
- Newly exposed interior surfaces.
- Abrupt light changes.

The failure mode is particularly visible when a wall is destroyed and learned indirect lighting continues to behave as though the wall still exists.

**Verdict:** Worth developing once O2 already has a reasonably efficient ray-traced lighting system and a measured secondary-ray bottleneck.

---

## 2.2 Neural global illumination and probe compression

An alternative is to learn a representation of indirect lighting offline.

### Shipped example — Call of Duty's Neural Light Grid

Activision's 2024 SIGGRAPH presentation describes a deployed neural representation for precomputed indirect lighting.

The system learns how to reconstruct lighting from a compact grid. The developers report approximately **33% less memory than their previous system**.

An important implementation detail is that the expensive evaluation is amortized by resampling into an auxiliary texture. Shading then accesses the reconstructed data conventionally.

[Neural Light Grid, Iwanicki, SIGGRAPH 2024, slides 80–82](https://advances.realtimerendering.com/s2024/content/Iwanicki/Advances_SIGGRAPH_2024_Neural_LightGrid.pdf#page=81).

This strategy transfers particularly well to O2. The neural model can populate a texture or grid at a lower frequency than the final shading pass.

### Neural Irradiance Volume, 2026

A more recent research method learns irradiance as a function of position and surface normal.

Published inference results on an RTX 4090 at 1080p include:

| Network | Full-resolution time | Quarter-pixel-count time | Model memory |
|---|---:|---:|---:|
| Width 64, two grid levels | 0.31 ms | 0.088 ms | 0.16 MB |
| Width 64, four grid levels | 0.67 ms | 0.18 ms | 1.2 MB |
| Width 64, eight grid levels | 1.06 ms | 0.37 ms | 5.4 MB |

Training reportedly takes approximately five minutes for Cornell Box and thirty minutes for a medium-sized Sponza scene on the RTX 4090.

[Neural Irradiance Volume, 2026, Table 1](https://arxiv.org/html/2602.12949v1).

Dynamic objects can receive illumination from the learned volume. Their introduction does not automatically update the baked illumination field to account for their contribution to the scene.

### Applicability to O2

Good candidates:

- Distant terrain.
- Static building exteriors.
- Large scenery outside the editable region.
- Background environments.
- A low-frequency lighting prior for a dynamic cache.

Poor candidates:

- Fully destructible interiors.
- User-created buildings edited continuously.
- Arbitrary moving light sources.
- Scenes where indirect illumination from moving objects dominates.

For O2, an offline neural irradiance volume could serve as a compact background layer beneath a dynamic analytical or neural lighting system.

---

## 2.3 Learned importance sampling

The objective here is to learn **where tracing a ray is most useful**.

Instead of estimating the final light value directly, the network predicts a useful light source or direction. A conventional ray then determines the actual contribution.

This is attractive for O2 because opportunities for approximation remain bounded by genuine visibility tests.

### Neural Visibility Cache, 2025

The [Neural Visibility Cache paper](https://jcgt.org/published/0014/02/01/paper-lowres.pdf) is particularly relevant to AMD hardware.

The authors implemented a small network with two 32-wide hidden layers and a spatial hash encoding. It learns visibility information and incorporates it into light selection.

On an **AMD Radeon RX 7900 XT**, using DirectX 12, at 1080p with 32 lights:

| Operation | Cost |
|---|---:|
| Neural inference | 1.32 ms |
| Inference plus weighted reservoir sampling | ~1.8 ms |
| Training | ~0.75 ms |
| Training-data generation | 0.34–0.43 ms |

The paper reports meaningful image-error reductions against screen-space ReSTIR in selected scenes after convergence.

It also documents cases where the neural approach loses. In its Subway example, the clustered neural method costs 7.37 ms against 4.48 ms for ReSTIR and produces higher error.

The same work investigates applying the network specifically to disoccluded pixels.

### Why that matters for O2

A destruction event exposes surfaces for which temporal reservoirs contain poor information.

A learned visibility predictor could accelerate selection on precisely those pixels:

1. Detect newly visible surface regions.
2. Evaluate the network there.
3. Generate candidate lights.
4. Trace a conventional shadow ray.
5. Reuse ordinary ReSTIR elsewhere.

Retaining a nonzero probability of exploring other lights protects against the network permanently excluding an important contribution. The sampling estimator must account for the actual proposal distribution.

### More general path guiding

[Neural Path Guiding with Distribution Factorization, EGSR 2025](https://arxiv.org/html/2506.00839v1) demonstrates the usefulness of combining learned directional distributions with conventional BSDF sampling. Its experiments allocate up to 120 seconds per image on an RTX 3080, including a 36-second learning period.

That is valuable algorithmic evidence, but insufficient evidence of game-frame performance.

An important classical comparison is [ReSTIR Path Guiding, SIGGRAPH Asia 2025](https://research.nvidia.com/labs/rtr/publication/zeng2025restirpg/), which extracts useful directional information from already resampled paths.

**Verdict:** Begin with targeted learned light selection. General neural path guiding remains a research project.

---

# 3. Neural assets

## 3.1 Neural texture compression

Traditional texture compression represents small blocks independently using formats such as BC1, BC5 and BC7.

Neural texture compression can instead learn correlations between:

- Albedo.
- Surface normals.
- Roughness.
- Metallic properties.
- Ambient occlusion.
- Other material channels.

A small feature pyramid and network jointly reconstruct the material at a requested texture coordinate.

### Compression versus execution cost

NVIDIA's neural texture compression research reports the following test on an RTX 4090 at 3840×2160, using a fullscreen GGX-shaded surface, eight texture channels and one light.

| Texture method | GPU time |
|---|---:|
| Conventional trilinear BC7 | 0.49 ms |
| Stochastic neural texture sampling | 1.15–1.92 ms |

Full neural trilinear sampling was considerably more expensive than the stochastic approximation.

[Random-Access Neural Compression of Material Textures, §6.5.2](https://research.nvidia.com/labs/rtr/neural_texture_compression/assets/ntc_medium_size.pdf#page=10).

The opportunity is principally memory and bandwidth reduction.

### Three deployment strategies

The current [RTX Neural Texture Compression SDK](https://github.com/NVIDIA-RTX/RTXNTC) illustrates the trade-off using an example texture set.

| Method | Disk size | Resident GPU memory |
|---|---:|---:|
| BCn baseline | 12 MB | 12 MB |
| NTC decompressed on load | 2.5 MB | 12 MB |
| NTC decoded at sampling time | 2.5 MB | 2.5 MB |

A third practical strategy is decoding requested virtual texture pages into a conventional compressed texture cache.

For O2, this last strategy is particularly interesting. It amortizes the neural decode across many subsequent samples and preserves hardware filtering.

### Portability

The current NVIDIA SDK supports Vulkan 1.3 decompression and lists support for AMD GPUs.

However:

- Its encoder requires NVIDIA hardware and CUDA.
- The optimized Vulkan cooperative-vector implementation uses `VK_NV_cooperative_vector`.
- The ordinary shader fallback is described as very slow for sampling-time inference.
- The current repository lists an AMD issue with its feedback-mode sample.

[RTXNTC requirements and known issues](https://github.com/NVIDIA-RTX/RTXNTC) · [SDK licence](https://github.com/NVIDIA-RTX/RTXNTC/blob/main/LICENSE.txt).

This prevents adoption of its complete pipeline under O2's requirements.

### A more promising open alternative

Intel's [Texture Set Neural Compression SDK](https://github.com/intel/tsnc) is MIT licensed and describes a fallback based on Shader Model 6.2 capabilities.

Its documentation also acknowledges a training-quality issue on AMD hardware. I could not confirm a production-ready Vulkan implementation.

[TSNC programming guide](https://github.com/intel/tsnc/blob/main/docs/programming_guide/what_is_tsnc.md).

**Recommendation:** Investigate neural texture compression when O2 is demonstrably constrained by texture streaming or VRAM. Prioritize background page transcoding over inline per-pixel decoding.

---

## 3.2 Neural materials and BRDFs

A neural material can approximate a complicated material function involving:

- Multiple material layers.
- Clear coats.
- Fibres and fabrics.
- Anisotropy.
- Complex measured reflectance.
- Spatially varying surface structure.

This is one of the few areas where a neural network has demonstrated a substantial execution advantage over a complicated conventional shader.

### Published performance

The neural appearance research from NVIDIA compares neural material networks against layered MaterialX materials.

On an RTX 4090 at 1080p, one sample per pixel and up to six path vertices:

| Representation | Mean full-frame time |
|---|---:|
| Layered MaterialX | 14.54 ms |
| Two hidden layers × 16 neurons | 3.51 ms |
| Two hidden layers × 32 neurons | 4.40 ms |
| Three hidden layers × 64 neurons | 8.89 ms |

[Neural Appearance Models for Elastic Heterogeneous Materials, performance tables](https://research.nvidia.com/labs/rtr/neural_appearance_models/assets/nvidia_neural_materials_author_paper.pdf#page=14).

The smaller models sacrifice accuracy. The research also uses NVIDIA-specific acceleration techniques.

It does not establish that a neural material will outperform a conventional single-lobe GGX shader.

### O2 approach

An offline process could sample an expensive material graph and train a small network to approximate:

\[
f(\mathrm{UV},\omega_i,\omega_o,\text{material parameters})
\]

For a path tracer, the representation also needs appropriate sampling and probability-density functions.

The best candidates are materials that are both expensive and frequently visible:

- Painted, scratched metal with multiple coatings.
- Wet and muddy surfaces.
- Carbon fibre.
- Fabric.
- Complex automotive paint.
- Layered rock and terrain materials.

A particularly useful sandbox extension would train parameters describing damage, wetness and dirt accumulation, allowing the material to respond continuously to changing conditions.

**Risk:** A poor fit can introduce incorrect grazing-angle reflections, energy gain, broken sampling distributions or visually unstable highlights.

**Recommendation:** Train one hero material and compare it against the original shader across a sweep of viewing and lighting angles. Keep the conventional material available.

---

## 3.3 Neural level of detail

The central problem of level of detail is preserving the appearance of geometry that becomes too small or too expensive to render explicitly.

Neural LOD methods can learn representations of:

- Aggregate visibility.
- Apparent surface opacity.
- Direction-dependent scattering.
- Surface normals.
- Geometric distance.

[Neural Prefiltering for Correlation-Aware Levels of Detail](https://weiphil.s3.eu-central-1.amazonaws.com/neural_lod.pdf) learns visibility and scattering properties for voxelized geometry. The method is especially interesting for foliage and complex collections of small surfaces.

The researchers report up to a fivefold speed difference between their coarsest and finest internal LOD levels on an RTX 3080. They also acknowledge that the resulting implementation is slower than ordinary real-time path tracing.

Its [reference implementation](https://github.com/WeiPhil/neural_lod) depends on tiny-cuda-nn.

### O2 opportunity

Consider a destroyed building containing hundreds of thousands of fragments.

At distance, users care about the apparent rubble pile, holes, silhouettes and aggregate shadows. Individual fragment triangles may no longer be useful.

A learned aggregate representation could potentially replace:

- Distant debris collections.
- Dense vegetation.
- Gravel and loose stones.
- Complex distant industrial structures.

The safer initial experiment would bake the learned representation into conventional textures, impostors or sparse voxel bricks. Evaluate the model only when an aggregate region becomes dirty.

This is an inference from the research. I found no shipped general-purpose neural LOD system suitable for arbitrarily destructible Vulkan scenes.

---

## 3.4 Neural implicit geometry

Neural implicit representations describe the surface through a function, commonly a signed distance estimate:

\[
d=f_\theta(x,y,z)
\]

The surface occurs where \(d=0\).

The [Neural Geometric Level of Detail](https://research.nvidia.com/labs/toronto-ai/nglod/) work uses an octree of learned features and small decoders to represent several levels of implicit surface detail. It supports continuous interpolation between LODs.

[NGLOD paper](https://research.nvidia.com/labs/toronto-ai/nglod/assets/nglod.pdf) · [MIT-licensed implementation](https://github.com/nv-tlabs/nglod).

### Benefits

- Compact representations of complex static shapes.
- Continuous levels of geometric detail.
- Potentially useful distance and gradient queries.
- Useful input for procedural surface generation.

### Problems for a physics sandbox

Each surface intersection can require multiple neural evaluations during sphere tracing. Arbitrary edits can invalidate the learned representation. Collision detection also benefits from predictable and conservative geometry.

I would investigate:

- Offline compression of static decorative assets.
- Decoding learned SDF bricks into a conventional distance-field cache.
- Generating ordinary collision proxies and rendering meshes.
- Neural detail synthesis over a conventional editable surface.

I would retain explicit collision geometry for user-modifiable objects.

---

## 3.5 Gaussian splatting

Gaussian splatting is closely associated with neural rendering, although the original technique requires no neural network during ordinary display.

A scene consists of optimized anisotropic Gaussian primitives containing position, covariance, opacity and view-dependent colour information.

The original 2023 work reports real-time rendering at 1080p on an NVIDIA A6000, achieving at least 30 FPS on the evaluated scenes.

[3D Gaussian Splatting for Real-Time Radiance Field Rendering](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/3d_gaussian_splatting_low.pdf).

### How to rasterize it in Vulkan

A portable implementation can use standard compute and graphics operations.

1. Frustum-cull Gaussian primitives.
2. Project their 3D covariance into screen-space ellipses.
3. Determine which screen tiles each primitive overlaps.
4. Produce references containing tile and depth information.
5. Radix-sort those references.
6. Determine the range belonging to each tile.
7. Blend the Gaussian contributions, rejecting negligible opacity and terminating sufficiently opaque pixels.

The original implementation uses 16×16 screen tiles.

An alternative uses GPU sorting followed by instanced quads and conventional alpha blending. A detailed Vulkan example is available in NVIDIA's [Gaussian rasterization discussion](https://nvpro-samples.github.io/vk_gaussian_splatting/deep-dives/rasterization_of_3d_gaussian_splatting/).

That [Apache-2.0 sample](https://github.com/nvpro-samples/vk_gaussian_splatting) currently lists NVIDIA hardware or a fully Vulkan 1.4-capable GPU. Its overall application is therefore not directly compatible with O2's stated Vulkan bindings without adaptation. The core rasterization algorithm can be implemented using older Vulkan functionality.

### A Rust-compatible training pipeline

[Brush](https://github.com/ArthurBrussee/brush) is particularly relevant to O2.

It is an Apache-2.0 Rust Gaussian reconstruction implementation using WebGPU-compatible technology and the Burn machine-learning framework. It explicitly supports AMD, Intel and NVIDIA GPUs.

The original INRIA implementation has a [non-commercial research licence](https://github.com/graphdeco-inria/gaussian-splatting/blob/main/LICENSE.md). The licence of reconstructed data and its source photography must also be considered separately.

### Limitations

- Captured illumination is often baked into the representation.
- Sorting errors can cause popping and transparency artefacts.
- Large models can occupy hundreds of megabytes.
- The original paper reports approximately 30–500 MB of additional rasterization storage depending on the scene.
- Relighting, destruction and collision need additional representations.

**Best O2 application:** Realistic distant scenery, scanned architectural surroundings, immovable background objects and environment capture.

It is a poor initial choice for the main editable world.

---

# 4. Simulation-facing graphics

This is the area in which O2 has the greatest opportunity to develop something distinctive.

The engine's explicit preference for convincing visual results over physical accuracy makes it unusually suitable for learned approximations.

There are three fundamentally different ways to apply them.

| Approach | Network responsibility | Risk | Recommendation |
|---|---|---|---|
| Full surrogate | Predict the next simulation state | Accumulating errors and unfamiliar inputs | Limited effects |
| Hybrid solver | Predict expensive components of a physical update | Stability and coupling complexity | Research selectively |
| Visual refinement | Produce additional visible detail from coarse state | Visual artefacts without solver instability | **Prioritize** |

> **O2 rule.** Two rules of the root `AGENTS.md` meet this section. A run is repeatable, so a learned
> effect stays out of simulation state: visual refinement reads the simulation and writes only what is drawn,
> while a full surrogate or a hybrid solver would put a network inside it. And the physics solver family is
> not decided: the grids, particles and meshes this section assumes for smoke, liquids and cloth are the
> study's, and the dev rules on the family.

## 4.1 Smoke, fire and volumetric effects

### Learned density super-resolution

A high-resolution smoke simulation is expensive because increasing the linear resolution of a three-dimensional grid by four multiplies its cell count by 64.

A 128³ grid contains approximately 2.1 million cells. A 512³ grid contains approximately 134 million.

The [tempoGAN research](https://ge.in.tum.de/publications/tempogan/) demonstrates learned super-resolution of volumetric fluids. It trains a generator using both spatial and temporal discriminators. Velocity and vorticity provide additional information about physically plausible small-scale structure.

The [reference code](https://github.com/thunil/tempoGAN) is Apache-2.0, although the original implementation uses CUDA and an older TensorFlow stack. Rights to independently distributed checkpoints require separate verification.

The principal lesson is that temporal coherence must be part of training. A network trained entirely on individual smoke volumes may generate attractive still images while producing boiling or flickering animation.

### O2 implementation proposal

Maintain coarse simulation fields:

- Density.
- Velocity.
- Temperature.
- Fuel or combustion state.
- Distance to nearby geometry.

For each visible, active region, evaluate a network that generates detail such as:

\[
\rho_{\text{display}}=
\max(0,\rho_{\text{coarse}}+\Delta\rho_\theta)
\]

The residual can depend on coarse density, local velocity derivatives, vorticity, temperature and advected coordinates.

Evaluate only active bricks near the visible plume and preserve low-frequency density through explicit normalization.

Compare this with conventional procedural turbulence, curl noise and wavelet-style detail generation.

This is a proposed design. I found insufficient evidence that directly running the published tempoGAN architecture on a 512³ domain would satisfy O2's real-time budget.

### Learned smoke illumination

A more promising immediate application is replacing expensive volumetric lighting.

The 2026 paper [Real-Time Neural Six-way Lightmaps](https://arxiv.org/pdf/2604.03748) predicts directional smoke lighting from inexpensive guide buffers generated from the physical simulation.

Its detailed performance breakdown reports:

| Stage | Cost |
|---|---:|
| Velocity simulation, 100³ | 4.0 ms |
| Density advection, 400³ | 11.5 ms |
| Guide-map generation, 512² | 2.0 ms |
| Neural lightmap prediction | 1.2 ms |
| Final rendering | Under 0.3 ms |
| Optional rigid-body shadows | 0.8 ms |

The reported test machine used a Threadripper 3970X and an unnamed GPU with 16,384 cores and 24 GB of memory.

The implementation uses CUDA, TensorRT and OpenGL.

**Measurement caveat:** The same paper separately states approximately 3 ms for inference in a comparison against another method. Its detailed breakdown gives 1.2 ms. Both figures are reported here because I could not reconcile the difference.

Training used fourteen sequences and approximately sixty GPU-hours.

The important distinction is that its sub-four-millisecond rendering claim excludes the main fluid simulation.

### Why this is attractive

A learned directional lighting texture is a two-dimensional output. Its evaluation can therefore be considerably cheaper than applying a network throughout a large three-dimensional simulation domain.

O2 could use a small network to approximate:

- Internal smoke scattering.
- Light attenuation through dense plumes.
- Ambient directional shading.
- Fire illumination of surrounding smoke.
- Approximate soft shadows inside a volumetric effect.

The primary risk is generalization to unfamiliar lighting and shadow configurations.

**Priority:** High. I would investigate learned smoke lighting before full volumetric neural upsampling.

---

## 4.2 Liquid simulation, waves, foam and spray

### Learned fluid fields

[Deep Fluids, Kim et al.](https://cgl.ethz.ch/Downloads/Publications/Papers/2019/Kim19a/Kim19a.pdf) demonstrates convolutional networks that generate fluid velocity fields from compact input parameters.

The authors report these evaluation throughputs on a GTX 1080 with 8 GB of memory.

| Example | Grid | Network evaluation | Model |
|---|---|---:|---:|
| Smoke around an obstacle | 64×96×64 | 0.999 ms per field, batch 5 | 30 MB |
| Liquid drops | 96×48×96 | 1.372 ms per field, batch 3 | 30 MB |

These are batched throughput figures. They exclude subsequent simulation and rendering work and do not establish single-frame latency.

Training took 74 and 134 hours respectively for the cited examples.

The paper also documents failure cases such as insufficiently enforced boundaries and droplets suspended unnaturally in the air.

This makes the approach suitable for bounded, repeatable effects:

- Fountains.
- Exhaust.
- Repeated impacts into a known container.
- Water flowing through fixed machinery.

It is less suitable for arbitrary player-built fluid systems.

> **O2 rule.** A generated velocity field that the simulation then moves things by is simulation state, and
> by the root `AGENTS.md` a learned effect stays out of it, since a run is repeatable. Kept to that rule, such a
> field drives only what is drawn.

### Learned pressure projection

The classic [Real-Time Fluid Simulation with CNNs](https://proceedings.mlr.press/v70/tompson17a/tompson17a.pdf) work replaces an expensive pressure projection with a trained convolutional network.

At 128³ on an NVIDIA Titan X with 12 GB:

| Method | Projection cost |
|---|---:|
| 34 Jacobi iterations | 47.6 ms |
| Full CNN | 39.9 ms |
| Smaller CNN | 16.9 ms |

The smaller model failed to preserve an important large vortex in the reported example.

This demonstrates the principle. It also illustrates the danger of selecting a model by execution speed alone.

A reasonable later experiment would have a neural model predict an initial pressure estimate, followed by a few conventional correction iterations. The existing solver then remains responsible for removing unacceptable errors.

> **O2 rule.** This puts a network inside the solver, so it meets two rules of the root `AGENTS.md`: a
> learned effect stays out of simulation state, since a run is repeatable; and a pressure projection assumes
> a grid solver, while the physics solver family is the dev's to decide.

### Learned secondary water effects

[MLFLIP](https://ge.in.tum.de/download/2018-mlflip-um/2018-mlflip-um.pdf) is especially relevant to O2's design philosophy.

It learns from higher-resolution fluid simulations to identify splash events and estimate velocity changes for newly generated droplets.

The objective is to reproduce small visible events that a coarse fluid simulation would miss.

The published method is an offline research implementation. Its authors acknowledge that carefully tuned heuristics can be competitive. There is no verified real-time Radeon timing for it.

### Proposed O2 water pipeline

Use the ordinary solver for bulk liquid behaviour.

For compacted surface-particle candidates, derive:

- Local speed.
- Surface normal.
- Curvature.
- Velocity divergence.
- Vorticity.
- Local neighbourhood density.
- Distance to solid boundaries.
- Recent collision impulse.

A small MLP predicts:

- Probability of spray.
- Foam generation amount.
- Droplet velocity residual.
- Droplet size.
- Lifetime.

Generate a bounded number of cosmetic particles using stable identifiers and deterministic random samples.

The network is evaluated only near interesting surface events. Those effects remain separate from the primary fluid mass.

For a classical comparison, a [2026 GPU fluid–rigid coupling paper](https://www.mdpi.com/2227-7390/14/11/1845) demonstrates a stream-compacted heuristic foam, spray and bubble system in a four-million-particle simulation at over 54 FPS on an RTX 3070 Ti.

That result is an important reminder that an efficient analytical solution may already be sufficient.

### Hybrid neural particle solvers

[Hybrid Neural-MPM, 2025](https://arxiv.org/html/2505.18926v1) combines learned graph-network updates with conventional material point simulation.

Its reported 2D water-and-sand example takes 80 ms per frame against 114 ms for its reference approach. The exact runtime hardware was not confirmed. Training its 3D water model required approximately 19.71 GPU-hours on an RTX 4090.

This remains research material for O2. I would avoid building the main sandbox solver around it at present.

> **O2 rule.** A learned update inside the solver is simulation state, which a learned effect stays out of
> by the root `AGENTS.md`; and MPM is a solver family, which the dev decides.

---

## 4.3 Cloth and deformable objects

This application has unusually strong shipped-game evidence.

### EA Swish — Madden NFL 21

EA trained a compact neural model using simulated cloth examples to reconstruct player jersey deformation.

The system uses:

- 32 joint-rotation inputs.
- Five hidden layers of 32 neurons.
- Approximately 20–30 principal-component coefficients.
- A database of normal information for fine wrinkles.

The measured per-model costs were:

| Stage | Time |
|---|---:|
| CPU neural inference | 0.020 ms |
| GPU deformation | 0.115 ms |
| GPU wrinkle normal maps | 0.005 ms |

Platform: an unnamed game console.

The normal-map database required approximately 3 MB per asset. Generating simulation data took approximately 6–48 hours per model, while network training took about five minutes.

[EA Swish paper, Table 1](https://media.contentapi.ea.com/content/dam/ea/seed/presentations/seed-swish-cloth-simulation-madden-nfl.pdf).

This is strong evidence for compact learned deformation where the permitted range of motion is well defined.

The technique lacks true general-purpose dynamics. An arbitrary object striking a jersey is outside the pose-driven model's central assumption.

### Dynamic cloth super-resolution

[Neural Garment Dynamic Super-Resolution](https://arxiv.org/html/2412.06285v1) learns fine garment motion from coarse cloth simulation.

The authors report measurements using a 12th-generation Core i7 and RTX 3090.

| High-resolution garment | Coarse simulation | Neural refinement |
|---|---:|---:|
| 14,528 vertices | 45 ms | 14 ms |
| 43,257 vertices | 83 ms | 32 ms |

The [reference implementation](https://github.com/MengZephyr/Neural-Garment-Dynamic-Super-resolution) is AGPL-3.0.

These numbers exceed a practical O2 budget, but the architecture provides a useful starting point for a smaller representation.

### O2 recommendation

Keep a coarse cloth mesh for:

- Collision.
- Wind response.
- Attachment points.
- Stretching.
- Tearing.
- Large folds and silhouettes.

Use learned refinement for:

- Small wrinkles.
- Local normal detail.
- Fine folds around contact points.
- Compression patterns.
- Fabric-specific appearance.

A compact model could predict a handful of deformation coefficients per cloth patch. The renderer could then reconstruct detailed normals or displacements from a learned basis.

This is preferable to independently evaluating a large neural network for every vertex.

---

## 4.4 Destruction and fracture

Arbitrary fracture is particularly difficult for learned simulation because it changes topology.

The engine must account for new surfaces, detached bodies, collision shapes, connectivity and future interactions.

### Current evidence

[DeepFracture, 2025](https://onlinelibrary.wiley.com/doi/full/10.1111/cgf.70002) learns how an impact fractures a particular shape using a segmented signed distance field.

At its lower reported resolution, the authors give mean timings of approximately:

| Operation | Time per fracture |
|---|---:|
| Neural prediction | 0.27 seconds |
| Reconstruction, including prediction and geometry processing | 6.19 seconds |

The full animation workflow takes substantially longer. The authors explicitly state that their method misses real-time requirements.

The runtime hardware for these particular figures was not confirmed.

The [code](https://github.com/nikoloside/TEBP-DeepFracture) and [published pretrained weights](https://huggingface.co/nikoloside/deepfracture) are MIT licensed.

### What O2 can take from it

The useful idea is learning the relationship between impact conditions and visually convincing fracture patterns.

I would separate structural fracture from visual fracture.

| Structural event | Learned visual refinement |
|---|---|
| A concrete wall breaks | Predict secondary crack patterns and dust emission |
| A glass pane shatters | Select or parameterize a plausible fracture pattern |
| A vehicle panel dents | Predict high-frequency deformation details |
| A rock splits | Generate surface roughness, chips and fine fragments |
| A building collapses | Estimate debris distribution and smoke emission |

### Proposed implementation

Generate fracture variants offline for frequently used materials and shapes.

At runtime, a compact model receives impact direction, energy, position, material properties and nearby constraints. It selects or blends a prepared fracture representation and predicts cosmetic secondary effects.

The main solver creates only the physically relevant fragments. Much smaller debris can be GPU particles or visual-only instances.

A second option is training a network to approximate the residual deformation left by a coarse finite-element or shape-matching solver.

> **O2 rule.** If that residual feeds back into the bodies the solver moves, it is simulation state, which a
> learned effect stays out of by the root `AGENTS.md`, since a run is repeatable; and finite elements or
> shape matching is a solver family, which the dev decides.

**Unconfirmed:** I found no primary evidence that a general neural fracture system currently produces arbitrary, repeatedly destructible, collision-ready geometry within a few milliseconds on a consumer Radeon GPU.

---

## 4.5 Training simulation-facing models

The greatest practical advantage O2 would have is access to its own simulation.

The engine can generate matched training data without manually labelling examples.

```text
                 Identical scene and initial conditions
                                 |
                  +--------------+--------------+
                  |                             |
          Coarse simulation             Expensive simulation
                  |                             |
          Runtime features               Reference detail
                  |                             |
                  +----------- Training --------+
                                 |
                         Compact neural model
                                 |
                    Slang inference at runtime
```

I would generate training examples over a distribution of:

- Object scales and material parameters.
- Impact speeds and directions.
- Moving boundaries.
- Wind and gravity.
- Camera distances.
- Unusual combinations of the above.

The test set should contain complete unseen scenes and interaction sequences. Randomly separating adjacent frames would exaggerate the model's ability to generalize.

For temporal effects, train against several complementary objectives:

\[
\mathcal L =
\lambda_s\mathcal L_{\text{spatial}}+
\lambda_t\mathcal L_{\text{temporal}}+
\lambda_b\mathcal L_{\text{boundary}}+
\lambda_c\mathcal L_{\text{consistency}}
\]

This is a proposed O2 loss structure, inspired by temporally coherent fluid refinement and the failure cases documented in [tempoGAN](https://ge.in.tum.de/publications/tempogan/) and [Deep Fluids](https://cgl.ethz.ch/Downloads/Publications/Papers/2019/Kim19a/Kim19a.pdf).

The network's eligible output range should be bounded. If its input is unfamiliar or its result is invalid, fade toward an analytical result.

---

# 5. Running neural networks in Vulkan and Slang

## 5.1 What RDNA 4 provides

The RX 9070 XT contains 128 AI accelerators and 16 GB of graphics memory.

AMD publishes the following peak theoretical figures.

| Arithmetic | Advertised peak |
|---|---:|
| FP32 vector | 48.7 TFLOPS |
| FP16 vector | 48.7 TFLOPS |
| FP16 matrix | 195 TFLOPS |
| FP8 matrix | 389 TFLOPS |
| INT8 matrix | 389 TOPS |
| FP8 matrix with structured sparsity | 779 TFLOPS |
| INT8 matrix with structured sparsity | 779 TOPS |

Source: [AMD RX 9070 XT hardware specifications](https://www.amd.com/en/products/graphics/desktops/radeon/9000-series/amd-radeon-rx-9070xt.html).

**These are vendor peak marketing specifications.** They are useful for understanding relative hardware capability. They cannot predict application execution time directly.

### WMMA instructions

RDNA 4 implements Wave Matrix Multiply Accumulate instructions. A group of lanes collectively operates on a small matrix.

The hardware computes operations of the form:

\[
D=A B+C
\]

The [RDNA 4 instruction-set reference, Table 41](https://gpuopen.com/download/rdna4-instruction-set-architecture.pdf#page=100) documents instructions including:

| Inputs | Matrix dimensions | Accumulation |
|---|---|---|
| FP16 | 16×16×16 | FP16 or FP32 |
| BF16 | 16×16×16 | BF16 or FP32 |
| INT8 | 16×16×16 | INT32 |
| FP8/BF8 | 16×16×16 | FP32 |

AMD's [RDNA 4 matrix-core programming article](https://gpuopen.com/learn/using_matrix_core_amd_rdna4/) explains how matrix fragments are distributed between wavefront lanes and how the register layout changed from RDNA 3.

O2 should access these capabilities through Vulkan's standardized abstractions.

---

## 5.2 `VK_KHR_cooperative_matrix`

This is the most important extension for O2's neural compute work.

It allows a subgroup of shader invocations to collectively load matrices, multiply and accumulate them, and store the result.

[Khronos cooperative matrix specification](https://docs.vulkan.org/refpages/latest/refpages/source/VK_KHR_cooperative_matrix.html).

### Compatibility with ash 0.38

The published `ash` 0.38.0 bindings use Vulkan 1.3.281 headers and already include:

```rust
ash::khr::cooperative_matrix
```

[ash 0.38 KHR extension reference](https://docs.rs/ash/latest/ash/khr/index.html).

O2 does not need to adopt Vulkan 1.4 names to begin using this extension.

### Capability discovery

At physical-device selection, O2 should:

1. Enumerate device extensions.
2. Check `VK_KHR_cooperative_matrix`.
3. Query `VkPhysicalDeviceCooperativeMatrixFeaturesKHR`.
4. Query the Vulkan memory-model feature.
5. Query FP16, INT8 and applicable storage features.
6. Obtain `VkPhysicalDeviceCooperativeMatrixPropertiesKHR`.
7. Enumerate the actual supported matrix configurations through `vkGetPhysicalDeviceCooperativeMatrixPropertiesKHR`.
8. Enable the supported, required features during device creation.
9. Select matching shader variants.

Sources: [Feature structure](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceCooperativeMatrixFeaturesKHR.html) · [Matrix enumeration](https://docs.vulkan.org/refpages/latest/refpages/source/vkGetPhysicalDeviceCooperativeMatrixPropertiesKHR.html) · [Matrix property structure](https://docs.vulkan.org/refpages/latest/refpages/source/VkCooperativeMatrixPropertiesKHR.html).

Every configuration specifies:

- `MSize`, `NSize`, `KSize`.
- A and B component types.
- Accumulator and result types.
- Scope.
- Saturating accumulation behaviour.

Checking the extension name alone is insufficient.

### Driver support

Mesa 25.1 explicitly included enabling cooperative matrix support for GFX12 on RADV. [Mesa release notes](https://docs.mesa3d.org/relnotes/25.1.0.html).

For AMD's Windows driver, public reports from RX 9070 XT users show successful discovery of KHR cooperative matrix capabilities. Some reports also describe incorrect execution or crashes with specific workloads and drivers.

These are **user-submitted driver observations**, rather than controlled graphics benchmarks. [llama.cpp issue 32447](https://github.com/ggml-org/llama.cpp/issues/32447) · [issue 34131](https://github.com/ggml-org/llama.cpp/issues/34131).

I could not independently establish the exact supported matrix-type tuples on the owner's installed driver.

O2 should include an optional startup or diagnostic correctness test against known matrix products and retain a runtime switch for disabling accelerated inference.

### Shader-stage limitation

The current Vulkan specification limits `cooperativeMatrixSupportedStages` to compute.

[Khronos physical-device cooperative matrix properties](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceCooperativeMatrixPropertiesKHR.html).

This has a major architectural consequence.

**A portable KHR cooperative matrix implementation should be designed around compute shaders.**

A fragment shader can still execute a small neural network using ordinary arithmetic or supported integer dot products. It cannot assume access to KHR cooperative matrix operations.

The corresponding SPIR-V specification also requires the Vulkan memory model and collective execution with the relevant invocations active together. [SPV_KHR_cooperative_matrix specification](https://github.khronos.org/SPIRV-Registry/extensions/KHR/SPV_KHR_cooperative_matrix.html).

Avoid early returns inside a partially occupied cooperative batch. Pad invalid queries and mask the output instead.

---

## 5.3 Slang support

Current Slang documentation includes a linear-algebra cooperative matrix type:

```text
linalg::CoopMat<T, MemoryScope S, int M, int N, ...>
```

It exposes loading, storing and multiply-add operations. Its Vulkan backend targets `SPV_KHR_cooperative_matrix` for the standard functionality.

[Slang cooperative matrix reference](https://docs.shader-slang.org/en/latest/external/core-module-reference/types/coopmat-04/index.html).

Advanced operations and workgroup-scope matrices can introduce NVIDIA-specific SPIR-V extensions. O2 should constrain the portable implementation to the supported subgroup operations.

Build separate shader variants using `slangc` at build time.

A conceptual variant set could be:

```text
mlp_fp32.spv
mlp_fp16.spv
mlp_int8_dot.spv
mlp_coopmat_fp16_16x16.spv
mlp_coopmat_int8_16x16.spv
```

This is a proposed organization. No shader variant was compiled during this research.

Slang supports direct SPIR-V generation using the `-target spirv` option. [Khronos Slang integration guide](https://docs.vulkan.org/guide/latest/slang.html).

Pin the compiler version and inspect the generated SPIR-V capabilities during the build. A shader that accidentally introduces an unsupported extension should fail verification before reaching the renderer.

---

## 5.4 Fully fused small neural networks

The idea behind [tiny-cuda-nn](https://github.com/NVlabs/tiny-cuda-nn) is particularly useful even though its CUDA implementation is excluded from O2.

A conventional neural inference framework may evaluate each layer in a separate GPU kernel:

```text
Input → Layer 1 → Global memory → Layer 2 → Global memory → Output
```

For a small network called millions of times per frame, this intermediate traffic can become the dominant cost.

A fully fused implementation keeps intermediate activations within one shader dispatch:

```text
Input
  ↓
Feature encoding
  ↓
Matrix multiply + activation
  ↓
Matrix multiply + activation
  ↓
Output projection
  ↓
Final result
```

Weights are shared across a batch. Activations remain in registers or workgroup-local memory wherever practical.

### Two implementation routes

#### Route A — ordinary portable shader arithmetic

One invocation evaluates one network.

Use this for:

- Very small networks.
- Fragment-shader inference.
- Sparse or irregular branches.
- Material functions.
- Occasional particle decisions.
- Hardware without matrix acceleration.

Represent weights as densely packed arrays. Compile fixed-width loops with predictable lengths. Avoid general-purpose tensor dispatch machinery.

#### Route B — subgroup cooperative matrix inference

A subgroup evaluates a batch of queries.

For a 16×16 matrix configuration:

- Each row of the input represents one query.
- Columns represent input features.
- The weight matrix represents connections to output neurons.
- The result contains activations for several queries simultaneously.

A width-32 layer can be decomposed into 16-wide tiles.

Use this for high-volume workloads:

- Radiance-cache inference.
- Compacted particle candidates.
- Learned texture-page decoding.
- Neural volumetric lighting.
- Batched material evaluation.

### Example model size

Consider a network:

\[
16\rightarrow32\rightarrow32\rightarrow4
\]

Its parameter count is:

\[
16(32)+32(32)+32(4)+32+32+4=1,732
\]

| Representation | Approximate parameter storage |
|---|---:|
| FP32 | 6.77 KiB |
| FP16 | 3.38 KiB |
| INT8 | 1.69 KiB plus quantization metadata |

It performs approximately 1,664 multiply-accumulates per query.

| Query count | Multiply-accumulates |
|---|---:|
| 100,000 | 166.4 million |
| 1 million | 1.664 billion |
| 1440p fullscreen | 6.13 billion |
| 4K fullscreen | 13.80 billion |

These are derived arithmetic counts. They exclude feature encoding, activations, padding, memory operations and synchronization.

A model of this size can be inexpensive when batched efficiently. Applying it independently to every shaded fragment, including overdraw and repeated material evaluations, could still be expensive.

### Key optimization rules

- Compact useful queries before inference.
- Specialize common network shapes at build time.
- Align widths to hardware matrix tiles when useful.
- Bake normalization into weights where possible.
- Fuse feature encoding with network evaluation.
- Keep frequently used weights resident.
- Avoid writing hidden activations to global memory.
- Measure register pressure and shader occupancy.
- Compare matrix execution against ordinary arithmetic at several batch sizes.

The Evolve benchmark's 0.379 ms result provides a concrete reason to invest in this work.

---

## 5.5 Cooperative vectors

Cooperative vectors are conceptually an excellent fit for inline neural material evaluation because they allow each invocation to own its own vector and evaluate matrix-vector operations.

The NVIDIA-specific route is `VK_NV_cooperative_vector`.

A newer portable extension now exists: [`VK_EXT_cooperative_vector`](https://docs.vulkan.org/refpages/latest/refpages/source/VK_EXT_cooperative_vector.html).

Its specification explicitly addresses small-network evaluation and training. It permits execution without requiring a fully occupied subgroup or identical control flow between invocations.

This is important for future neural fragment shaders.

However:

- It is newer than the Vulkan headers used by `ash` 0.38.
- I could not verify support on the RX 9070 XT's current AMD driver.
- I could not confirm a complete working Slang-to-EXT-cooperative-vector path for this target.
- The Slang project's 2026 neural shading examples still describe their cooperative-vector path as NVIDIA-only. [SIGGRAPH 2026 Slang neural shading course](https://github.com/shader-slang/neural-shading-s26).

**Recommendation:** Monitor the EXT route. Build the initial implementation around KHR cooperative matrices and ordinary shader arithmetic.

---

## 5.6 Slang automatic differentiation and ML facilities

Slang supports automatic differentiation through:

- `[Differentiable]`.
- `fwd_diff`.
- `bwd_diff`.
- `DifferentialPair<T>`.
- Custom derivative implementations.

[Slang automatic differentiation guide](https://docs.shader-slang.org/en/latest/external/slang/docs/user-guide/07-autodiff.html).

This allows the compiler to transform supported shader functions into forward- or reverse-mode derivative implementations.

For example, O2 could define a differentiable material approximation and use generated gradients to fit its parameters against reference shading samples.

### Available supporting projects

| Project | Usefulness for O2 |
|---|---|
| [SlangPy](https://github.com/shader-slang/slangpy) | GPU experimentation and Python-driven training research |
| [Slang SIGGRAPH 2026 neural shading course](https://github.com/shader-slang/neural-shading-s26) | Concrete MLP, training, activation and latent texture examples |
| [Slang neural graphics tutorials](https://shader-slang.org/blog/2025/04/04/neural-gfx-in-an-afternoon/) | Learning how to organize differentiable graphics code |
| [SlangTorch](https://github.com/shader-slang/slang-torch) | Excluded because its documented implementation requires CUDA |
| [ncnn](https://github.com/Tencent/ncnn) | Optional BSD-licensed Vulkan inference reference for larger conventional networks |

I did not find a complete, officially supported, vendor-neutral Slang training framework equivalent to a mature general-purpose machine-learning framework that could be adopted unchanged in O2.

Slang supplies important building blocks. O2 would still need to manage model layout, training examples, optimizer state, gradient reductions and synchronization.

For small fixed networks, a manual backward pass may outperform compiler-generated differentiation. Benchmark both.

---

## 5.7 Is online training practical?

**Yes, for small networks with tightly bounded workloads.**

There is evidence from the original NRC paper, the Radeon RX 7900 XT Neural Visibility Cache implementation, and the newer RX 9070 XT Evolve benchmark.

The Evolve benchmark is especially instructive.

On its RX 9070 XT:

| Backward-pass implementation | Median time |
|---|---:|
| Ordinary vector arithmetic | **0.151 ms** |
| DirectX LinAlg thread scope | **40.106 ms** |

[Benchmark implementation and limitations](https://www.evolvebenchmark.com/blog-posts/neural-radiance-caching-linear-algebra/).

The accelerated inference and training paths behave very differently. The successful wave-scope inference implementation uses ordinary arithmetic for its backward pass.

This demonstrates why O2 should select inference and training implementations independently.

### Suggested training architecture

- Store FP32 master weights.
- Maintain FP32 optimizer moments.
- Generate an FP16 inference copy when appropriate.
- Collect a bounded training buffer.
- Accumulate gradients within workgroups.
- Perform a separate reduction and optimizer update.
- Keep the inference weights stable during a query batch.
- Swap or update them only at well-defined synchronization points.

For Adam, a 10,000-parameter network needs approximately:

| Data | Size |
|---|---:|
| FP32 master weights | 40 KB |
| FP32 gradients | 40 KB |
| Two FP32 optimizer moments | 80 KB |
| FP16 inference weights | 20 KB |
| Total | ~180 KB |

Training activations, sample buffers and feature grids can be substantially larger.

### Where online training belongs

| Use case | Suitability |
|---|---|
| Dynamic radiance caching | Very good |
| Dynamic light visibility | Good |
| Adaptation to a changing environment | Potentially useful |
| Static texture compression | Train offline |
| Cloth and smoke refinement | Initially train offline |
| General-purpose physical simulation | Avoid initially |

Online learning should have a strict frame-time allocation. If a scene becomes overloaded, skip training updates or reduce their frequency before sacrificing essential rendering work.

---

## 5.8 Precision on RDNA 4

### FP16

**Recommended starting precision.**

FP16 provides a useful balance of storage, range, hardware acceleration and available shader support.

Use FP16 inputs and weights with FP32 accumulation when the enumerated matrix configuration supports it.

For ordinary shader arithmetic, query `shaderFloat16`. For native 16-bit buffer members, check the relevant storage feature separately.

[Khronos Vulkan 1.2 features](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceVulkan12Features.html) · [16-bit storage features](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDevice16BitStorageFeatures.html).

### INT8

Useful for carefully calibrated offline models.

On supported hardware, packed integer dot products provide an alternative to cooperative matrices.

Vulkan 1.3 exposes the integer dot-product feature. The physical-device properties identify whether specific packed forms are accelerated.

[Khronos integer dot product properties](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceShaderIntegerDotProductProperties.html) · [Vulkan 1.3 features](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceVulkan13Features.html).

Good candidates include:

- Clothing coefficients.
- Spray classification.
- Bounded material approximation.
- Texture decoding.
- Small visibility classifiers.

Use per-channel or per-layer scales, validate quantization error and retain sensitive outputs in floating point.

### FP8

The hardware has native FP8 matrix instructions. FSR 4 demonstrates that AMD is using them commercially.

A standardized Vulkan route exists through [`VK_EXT_shader_float8`](https://docs.vulkan.org/refpages/latest/refpages/source/VK_EXT_shader_float8.html).

The extension distinguishes general FP8 shader support from cooperative matrix FP8 support. [FP8 feature definitions](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceShaderFloat8FeaturesEXT.html).

AMD's Windows driver extension history lists this extension in Adrenalin 25.10.2. [AMD Vulkan driver support history](https://www.amd.com/en/resources/support-articles/release-notes/rn-rad-win-vulkan.html).

However, this extension postdates O2's current `ash` headers. A generated supplemental binding or future binding update would be needed. The exact FP8 matrix configurations exposed on the owner's driver remain unconfirmed.

> **O2 rule.** The root `AGENTS.md` holds O2 to the pinned `ash` 0.38 and its Vulkan 1.3 headers, and a pin
> changes only on the dev's word. A hand-written binding or a newer `ash`, for this extension or for
> `VK_EXT_cooperative_vector` in section 5.5, is such a change.

For neural radiance caching, bright HDR values and training gradients also demand careful range management.

**Recommendation:** FP16 first, INT8 selectively, FP8 after the performance and accuracy benefits are demonstrated.

---

# 6. Costs, risks and performance budgeting

## 6.1 Frame budgets

| Render rate | Time per genuinely rendered frame |
|---:|---:|
| 60 Hz | 16.67 ms |
| 90 Hz | 11.11 ms |
| 120 Hz | 8.33 ms |
| 144 Hz | 6.94 ms |
| 165 Hz | 6.06 ms |
| 240 Hz | 4.17 ms |

A millisecond is approximately 12% of a 120 Hz frame.

For O2, each neural pass should justify itself against the work it eliminates or the visual improvement it delivers.

### Published measurements closest to the target

| Technique | Hardware | 1440p | 4K | Evidence |
|---|---|---:|---:|---|
| FSR 4 Performance | RX 9070 XT | ~0.60 ms estimated | **1.316 ms** | [AMD](https://gpuopen.com/manuals/fsr_sdk/techniques/super-resolution-ml/) |
| FSR ML frame generation | RX 9070 XT | Unconfirmed | **2.2 ms** | [AMD](https://gpuopen.com/manuals/fsr_sdk/techniques/frame-interpolation-ml/) |
| FSR full ray regeneration | RX 9070 XT | **7.15 ms** | Unconfirmed | [AMD, DX12](https://gpuopen.com/manuals/fsr_sdk/techniques/denoising/) |
| FSR visibility denoising | RX 9070 XT | **0.57 ms** | Unconfirmed | [AMD, DX12](https://gpuopen.com/manuals/fsr_sdk/techniques/denoising/) |
| Fused NRC inference | RX 9070 XT | **0.379 ms** | Unconfirmed | [Evolve, DX12](https://www.evolvebenchmark.com/blog-posts/neural-radiance-caching-linear-algebra/) |
| NRD REBLUR | RTX 4080 | 2.55 ms | Unconfirmed | [NVIDIA](https://github.com/NVIDIA-RTX/NRD) |
| Neural texture sampling | RTX 4090 | Unconfirmed | 1.15–1.92 ms | [Research paper](https://research.nvidia.com/labs/rtr/neural_texture_compression/assets/ntc_medium_size.pdf#page=10) |

These are different workloads with different input resolutions and signal counts. They cannot be directly added to predict a finished renderer's cost.

In particular, the NRC benchmark uses two half-resolution query passes and a small training-related query pass. FSR Ray Regeneration is measured at its input render resolution.

---

## 6.2 Memory traffic

The model weights are often the least significant part of neural graphics memory usage.

Consider a single fullscreen FP16 feature tensor.

| Resolution | 16 channels | 32 channels | 64 channels |
|---|---:|---:|---:|
| 1440p | 112.5 MiB | 225 MiB | 450 MiB |
| 4K | 253.1 MiB | 506.3 MiB | 1,012.5 MiB |

These are calculated values for uncompressed tensors.

Writing and rereading a 32-channel FP16 tensor at 4K moves roughly one GiB of data for one intermediate result.

This is why fully fused MLPs, low-resolution feature maps, sparse evaluation, tile-local processing and transient memory aliasing matter so much.

### Practical implications

- A half-resolution network in each dimension processes one quarter as many pixels.
- A volumetric neural network must be evaluated sparsely or over sufficiently small active regions.
- Material inference should avoid processing hidden and discarded fragments.
- Previous-frame features should justify their persistent VRAM cost.
- A render graph should distinguish persistent model state from aliasable scratch resources.

The RX 9070 XT has substantial memory, but a few poorly designed neural passes could occupy several gigabytes before accounting for textures, geometry, acceleration structures and simulation.

---

## 6.3 Temporal stability and ghosting

Nearly every promising neural graphics technique has a temporal failure mode.

| Technique | Failure | Mitigation |
|---|---|---|
| Temporal upscaling | Trails behind moving debris | Correct previous transforms and history rejection |
| Frame generation | Doubled fragments and distorted UI | Separate UI, disocclusion handling, stable base FPS |
| Neural denoising | Delayed reflections and smeared shadows | Signal-specific confidence and reset logic |
| Radiance caching | Old lighting remains after destruction | Local invalidation and fresh training samples |
| Smoke refinement | Flickering detail | Advected feature coordinates and temporal loss |
| Cloth refinement | Wrinkle popping | Temporal regularization and bounded displacement |
| Neural texture sampling | Stochastic shimmer | Stable sampling and controlled temporal integration |
| Gaussian splatting | Order-dependent popping | Better sorting, culling and blending |

The relevant mechanisms are discussed in [AMD's upscaling integration guide](https://gpuopen.com/manuals/fsr_sdk/techniques/super-resolution-ml/), [Intel's XeSS guide](https://github.com/intel/xess/blob/main/doc/xess_sr_developer_guide_english.md), [tempoGAN](https://ge.in.tum.de/publications/tempogan/), [EA Swish](https://media.contentapi.ea.com/content/dam/ea/seed/presentations/seed-swish-cloth-simulation-madden-nfl.pdf) and the [original Gaussian splatting paper](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/3d_gaussian_splatting_low.pdf).

### O2-specific temporal infrastructure

I would add a shared concept of **temporal validity** to the rendering architecture.

Each object or affected region can communicate events such as:

- Object creation.
- Topology changes.
- Teleportation.
- Material replacement.
- Local lighting changes.
- Large deformation.
- Simulation rewind.

Upscaling, denoising, irradiance caching and simulation refinement could all consume this information.

The same engineering work would benefit conventional temporal techniques even if O2 eventually disabled every optional neural feature.

---

## 6.4 Training and maintenance costs

Published examples reveal a wide range of training requirements.

| Application | Published training evidence |
|---|---|
| EA jersey deformation | 6–48 hours generating reference data, approximately 5 minutes training |
| Neural irradiance volume | Approximately 5–30 minutes for selected scenes on RTX 4090 |
| Deep Fluids | 74–134 hours for the cited examples on the authors' setup |
| Neural six-way smoke lighting | Approximately 60 GPU-hours |
| Hybrid Neural-MPM | 19.71 GPU-hours for a reported 3D water model on RTX 4090 |
| NRC | Continuous online training |

Sources: [Swish](https://media.contentapi.ea.com/content/dam/ea/seed/presentations/seed-swish-cloth-simulation-madden-nfl.pdf) · [Neural Irradiance Volume](https://arxiv.org/html/2602.12949v1) · [Deep Fluids](https://cgl.ethz.ch/Downloads/Publications/Papers/2019/Kim19a/Kim19a.pdf) · [Smoke lightmaps](https://arxiv.org/pdf/2604.03748) · [Hybrid Neural-MPM](https://arxiv.org/html/2505.18926v1).

A model trained for O2 becomes a maintained engine asset. Changes to the solver, material definitions, units, lighting range or input normalization may require retraining.

Each model should carry:

- Architecture version.
- Feature definitions.
- Expected value ranges.
- Weight format.
- Quantization metadata.
- Training-data revision.
- Quality-test results.
- Licence and provenance.
- Compatible shader variants.

---

## 6.5 What fails without a vendor library

| Technology | What remains available independently |
|---|---|
| FSR 4 | Analytical reconstruction or a custom trained model |
| XeSS | Analytical reconstruction or another optional backend |
| FSR Ray Regeneration | Custom denoising, FidelityFX Denoiser, NRD |
| NVIDIA NRC | Independently implemented NRC, SHaRC or DDGI |
| NVIDIA neural texture compression | Custom encoder/decoder, Intel TSNC research, conventional BCn |
| tiny-cuda-nn | Custom fused Slang implementation |
| NVIDIA cooperative vectors | Ordinary shader arithmetic, KHR cooperative matrix compute |
| CUDA-based fluid research | Reimplemented networks, retraining and independent Vulkan inference |
| Original Gaussian splatting trainer | Brush or another independently licensed implementation |

O2 should preserve a complete classical rendering path with optional neural replacements selected by capability, performance and content.

A useful acceptance test is whether the engine still renders and simulates an entire scene when every optional vendor DLL is absent.

---

# 7. Technique comparison

**Interpretation:** Costs below are published examples unless explicitly marked as targets. “Port” means the underlying technique can plausibly be implemented in Vulkan, while the cited implementation does not directly satisfy O2's requirements. Unknown licence means no reusable implementation or model licence was confirmed.

| Technique | Replaces | Principal quality or performance gain | Published frame cost | AMD Vulkan | Licence | Maturity |
|---|---|---|---|---|---|---|
| [FSR 4](https://gpuopen.com/amd-fsr-sdk/) | Native rendering and TAA | Higher apparent resolution from fewer shaded pixels | 1.316 ms, 4K, 9070 XT | Yes, optional DLL | AMD binary terms | Shipped |
| [XeSS-SR](https://github.com/intel/xess) | Native rendering and TAA | Alternative temporal reconstruction | Target timing unknown | Yes, conditional | Intel binary terms | Shipped |
| [FSR ML FG](https://gpuopen.com/manuals/fsr_sdk/techniques/frame-interpolation-ml/) | Additional rendered frames | Smoother presentation | 2.2 ms, 4K, 9070 XT | Yes, optional DLL | AMD binary terms | Shipped |
| [FSR Ray Regeneration](https://gpuopen.com/manuals/fsr_sdk/techniques/denoising/) | Multiple analytical denoisers | Joint reconstruction of noisy lighting | 7.15 ms, 1440p, 9070 XT | No, DX12 | AMD binary terms | Released SDK |
| [Kernel prediction](https://github.com/Rendering-at-ZJU/weight-sharing-kernel-prediction-denoising) | Hand-tuned filters | Learned spatial filtering | 6.58 ms, 720p, 2080 Ti | Port | MIT code | Paper |
| [Neural bilateral grid](https://github.com/xmeng525/RealTimeDenoisingNeuralBilateralGrid) | Analytical denoising | Learned edge-aware reconstruction | 9.407 ms, 720p, RTX 2080 | Port | MIT code, weights unclear | Paper |
| [Intel OIDN](https://github.com/RenderKit/oidn) | High-sample offline rendering | High-quality still-image denoising | Target timing unknown | No native Vulkan backend | Apache-2.0 code and weights | Production offline |
| [NRC](https://tom94.net/data/publications/mueller21realtime/mueller21realtime.pdf) | Long indirect light paths | Lower variance and shorter paths | 1.59 ms query + 1.11 ms training, 1080p, 3090 | Port | SDK-specific | Paper/demo |
| [Fused NRC inference](https://www.evolvebenchmark.com/blog-posts/neural-radiance-caching-linear-algebra/) | Ordinary MLP execution | Faster lighting queries | 0.379 ms, 1440p workload, 9070 XT | Port from DX12 | Reuse unconfirmed | Benchmark |
| [Neural visibility cache](https://jcgt.org/published/0014/02/01/paper-lowres.pdf) | Heuristic light proposals | Better sampling in selected scenes | ~1.8 ms sampling plus training, 1080p, 7900 XT | Port | Unconfirmed | Paper |
| [Neural Light Grid](https://advances.realtimerendering.com/s2024/content/Iwanicki/Advances_SIGGRAPH_2024_Neural_LightGrid.pdf) | Larger baked probe grids | ~33% memory saving | Amortized texture resampling | Port | Proprietary implementation | Shipped |
| [Neural Irradiance Volume](https://arxiv.org/html/2602.12949v1) | Static GI storage | Compact diffuse lighting | 0.67 ms, 1080p, 4090 | Port | Unconfirmed | Paper |
| [Neural path guiding](https://arxiv.org/html/2506.00839v1) | Conventional ray proposals | Lower Monte Carlo variance | Seconds-scale experiments | Research port | Unconfirmed | Paper |
| [RTXNTC](https://github.com/NVIDIA-RTX/RTXNTC) | BCn texture storage | Smaller asset and potentially resident size | 1.15–1.92 ms, 4K research test, 4090 | Decode only, restricted encoder | NVIDIA SDK | Demo/SDK |
| [Intel TSNC](https://github.com/intel/tsnc) | BCn texture storage | Correlated texture-set compression | Unconfirmed | Port required | MIT | SDK |
| [Neural materials](https://research.nvidia.com/labs/rtr/neural_appearance_models/assets/nvidia_neural_materials_author_paper.pdf) | Complex material graphs | Faster layered appearance evaluation | 3.51–8.89 ms full frame, 1080p, 4090 | Port | Unconfirmed | Paper |
| [Neural prefiltered LOD](https://weiphil.s3.eu-central-1.amazonaws.com/neural_lod.pdf) | Distant complex geometry | Better aggregate appearance | Production cost unconfirmed | Port | Dependencies require review | Paper |
| [NGLOD](https://github.com/nv-tlabs/nglod) | Dense implicit geometry | Compact continuous geometric LOD | Target timing unconfirmed | Port | MIT code | Demo |
| [Gaussian splatting](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/3d_gaussian_splatting_low.pdf) | Explicit scanned-scene reconstruction | Photorealistic static surroundings | ≥30 FPS, 1080p, A6000 | Yes, custom rasterizer | [Brush](https://github.com/ArthurBrussee/brush) Apache-2.0 | Demo/tooling |
| [tempoGAN](https://ge.in.tum.de/publications/tempogan/) | High-resolution smoke simulation | Detailed coherent density | Real-time target unconfirmed | Port | Apache-2.0 code | Paper |
| [Neural smoke lighting](https://arxiv.org/pdf/2604.03748) | Expensive volumetric scattering | Directional smoke illumination | 1.2 ms inference reported, unnamed GPU | Port | Unconfirmed | Paper |
| [Deep Fluids](https://cgl.ethz.ch/Downloads/Publications/Papers/2019/Kim19a/Kim19a.pdf) | Parameterized fluid solves | Cheap repeatable effects | ~1–1.37 ms batched throughput, GTX 1080 | Port | Unconfirmed | Paper |
| [MLFLIP](https://ge.in.tum.de/download/2018-mlflip-um/2018-mlflip-um.pdf) | High-resolution splash simulation | More detailed droplets | Offline evidence | Port | Unconfirmed | Paper |
| [EA Swish](https://media.contentapi.ea.com/content/dam/ea/seed/presentations/seed-swish-cloth-simulation-madden-nfl.pdf) | High-resolution jersey simulation | Detailed folds and wrinkles | 0.020 ms CPU + 0.120 ms GPU, console | Reimplement | Proprietary | Shipped |
| [Dynamic garment refinement](https://arxiv.org/html/2412.06285v1) | Fine cloth simulation | Dynamic wrinkle detail | 14–32 ms refinement, 3090 | Port | AGPL-3.0 code | Paper |
| [DeepFracture](https://onlinelibrary.wiley.com/doi/full/10.1111/cgf.70002) | Computational fracture | Learned fracture patterns | 270 ms prediction, 6.19 s reconstruction | Offline candidate | MIT code and weights | Paper/demo |

---

# 8. Proposed O2 architecture

The following is an engineering recommendation derived from the evidence above.

## 8.1 Keep neural inference small and specialized

O2 does not initially need a general machine-learning runtime embedded in its renderer.

It needs a small collection of GPU operations that can be composed into predictable rendering passes:

- Dense matrix multiplication.
- Dot products.
- Feature-grid sampling.
- Simple activation functions.
- Small convolutions.
- Reductions.
- Gradient calculation.
- A small number of optimizers.
- FP16 and quantized weight conversion.

A general Vulkan framework such as [ncnn](https://github.com/Tencent/ncnn) can serve as a reference for larger networks. It should be benchmarked against the specialized implementation where relevant.

## 8.2 Capability tiers

| Tier | Requirements | Function |
|---|---|---|
| 0 | Basic Vulkan compute | FP32 inference and reference correctness |
| 1 | FP16 shader support | Packed, reduced-precision arithmetic |
| 2 | Accelerated integer dot products | Quantized inference |
| 3 | KHR cooperative matrices | Batched, hardware-accelerated MLPs |
| 4 | Optional newer extensions | FP8 and portable cooperative vectors |
| Optional effects | Vendor SDK capability | FSR 4, XeSS and similar integrations |

Each tier should have a functional lower-tier implementation or a conventional graphics fallback.

## 8.3 Suggested frame organization

```text
Physics simulation
    |
    +-- Coarse fluid, cloth and destruction state
    |
    +-- Optional learned visual refinement
    |
Geometry and visibility
    |
    +-- Depth, motion vectors, normals, material information
    |
Lighting
    |
    +-- Direct lighting and ray queries
    +-- Optional neural visibility sampling
    +-- Optional neural radiance queries
    +-- Denoising
    |
Volumetrics
    |
    +-- Optional learned smoke lighting
    |
Temporal reconstruction
    |
    +-- Analytical / FSR 4 / XeSS
    |
Post-processing
    |
Optional frame generation and UI composition
    |
Presentation
```

Online training can run in separately scheduled compute passes with explicit dependencies on the relevant rendering and training resources.

## 8.4 Benchmarking protocol

Every neural experiment should report:

- GPU timestamp duration.
- Median, 95th and 99th percentile frame times.
- Dispatch count.
- Number of queries.
- Effective memory traffic where measurable.
- Peak transient and persistent memory.
- Shader occupancy and register pressure.
- Training overhead.
- Visual error against a high-quality reference.
- Behaviour after a large scene change.
- End-to-end performance with the replaced technique disabled.

For temporal effects, include video comparisons and frame differences after reprojection. PSNR, SSIM and perceptual metrics such as FLIP can supplement visual inspection, but moving-image stability deserves separate evaluation.

AMD's [Radeon GPU Profiler](https://gpuopen.com/rgp/) and [Radeon GPU Analyzer](https://gpuopen.com/rga/) are useful optional development tools for inspecting the target architecture. The runtime should retain ordinary Vulkan timestamp instrumentation independently.

---

# 9. Open questions for the engine owner

These decisions depend on O2's intended product and cannot be settled by research alone.

1. **What is the primary performance target?** Native 1440p at 144 Hz, reconstructed 4K at 120 Hz and genuinely rendered 4K at 60 Hz imply different research priorities.

2. **Is Windows the initial shipping platform?** The official FSR 4 Vulkan binaries and XeSS Windows runtime make this consequential. Native Linux support would increase the value of independent reconstruction.

3. **Can optional closed-source redistributables ship with O2?** This determines whether FSR 4 and XeSS are acceptable even when a complete open fallback exists.

4. **Are vendor-specific dependencies forbidden during offline asset generation as well as runtime?** This report assumes they are forbidden throughout the required pipeline.

5. **How much of the world can be destroyed or edited?** Static regions greatly improve the value of baked neural lighting, learned geometry and scanned Gaussian environments.

6. **Must simulation and replay be deterministic?** Online training, floating-point reductions and learned stochastic visual effects complicate exact reproduction.

7. **Can visual effects diverge between multiplayer clients?** Cosmetic spray, smoke detail and debris become substantially easier if they are permitted to remain outside authoritative simulation state.

> **O2 rule.** Questions 6 and 7 meet the root `AGENTS.md`, which already holds that a run is repeatable:
> nothing in the simulation depends on hash order, thread timing or the wall clock. So a learned effect stays
> out of simulation state. Whether what is drawn, and a replay of it, must repeat exactly too is not settled
> there, and the two questions stay open for the dev.

8. **How much offline training infrastructure is acceptable?** Several otherwise attractive techniques require substantial generation of paired reference data and periodic retraining.

9. **Which physical phenomena are central to the sandbox?** A destruction-focused game should invest differently from one emphasizing liquids, machinery or soft-body interaction.

10. **How much image latency is acceptable?** Frame generation may suit cinematic exploration while being undesirable during precise manipulation and engineering tasks.

---

# Final assessment

The most immediately valuable neural technology for O2 is **FSR 4 upscaling through the newly available official Vulkan SDK**.

> **O2 rule.** FSR 4's ML model is AMD's alone: by the root `AGENTS.md` it is allowed only beside a portable
> fallback, never as a dependency.

The most valuable internal engineering investment is **a small, reusable, fully fused Slang inference implementation using KHR cooperative matrices with ordinary arithmetic fallbacks**.

The most distinctive long-term opportunity is **learning the visual detail missing from inexpensive physics simulations**.

I would concentrate the first original research on three applications:

1. Neural smoke illumination.
2. Learned secondary particle generation for liquids and destruction.
3. Neural approximation of indirect lighting in dynamically changing scenes.

All three have plausible paths to visibly improving the sandbox while retaining inexpensive underlying representations.

The central design principle is to preserve the information that O2 needs for interaction, collision and user control, then spend neural computation where it can convincingly reconstruct the appearance of a much more expensive world.