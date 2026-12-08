# Engine language, GPU API and shader language

**Superseded.** The stack is settled: "The engine" in the root `AGENTS.md` states it.

Researched 2026-12-06. Question: which host language, GPU API and shader language should a real-time game
physics engine use when its simulation runs in GPU compute on an AMD Radeon RX 9070 XT, on Windows 11, with
the code written mostly by coding agents.

**How far to trust this.** Two research agents each made one pass over web sources; nothing here went
through an adversarial check. Each line is marked:

- **(primary)** — a vendor's or project's own page.
- **(secondary)** — reporting or a third-party summary.
- **(community)** — forum posts, blogs, anecdotes.
- **(measured here)** — read from this machine on 2026-12-06.

The recommendation at the end is a judgement drawn from the evidence, not something a source states. The
choice is Tyler's and is not made yet.

## This machine (measured here)

- GPU: AMD Radeon RX 9070 XT, Adrenalin driver 26.11.2.
- Vulkan: device API 1.4.359, conformance version 1.4.3.3, instance 1.4.357.
- Installed: Visual Studio Build Tools 2026 (18.4) and Visual Studio Community 2022 (17.14), Git, Python
  3.14, Node; `claude`, `codex` and `agy` are all on PATH.
- Not on PATH: `cmake`, `ninja`, `vcpkg`, `rustc`, `cargo`, `zig`, `slangc`, `dxc`. No `VULKAN_SDK` is set.
- Not read yet: the card's device limits and feature bits (64-bit atomics, subgroup sizes, storage buffer
  range, float16/float64). `vulkaninfo` without `--summary` prints them.

## The card

- RDNA 4, 16 GB GDDR6, 64 compute units, launched 2025-03-06. (primary)
- Wave size 32 or 64. AMD advises workgroup sizes in multiples of 64. (primary; the guidance predates RDNA 4)
- Direct3D 12: Work Graphs support since Adrenalin 25.10.2; Shader Model 6.9 went retail 2026-02-26.
  (primary)
- ROCm/HIP: the HIP SDK for Windows 7.2 lists the card as supported, Windows 11 only. It is aimed at AI and
  compute; no graphics interop was found, and only a subset of ROCm ships on Windows. (primary)

## GPU API

| API | What was found | Fit |
|---|---|---|
| Vulkan 1.4 | Conformant on this card (measured here). AMD's profiler supports RX 9000 pure-compute apps. (primary) | Cross-vendor, best-documented AMD tooling |
| Direct3D 12 | Shader Model 6.9, Work Graphs on this card. (primary) | Mature, Windows only |
| WebGPU via wgpu or Dawn | wgpu v31, a breaking major roughly each quarter. 64-bit atomics, subgroups and indirect-dispatch limits not confirmed. (primary) | Portable, exposes less than Vulkan |
| HIP | Supported on Windows. (primary) | Compute only; no graphics interop found |
| OpenCL, SYCL | Nothing confirmed for this card on Windows. | Unknown |

- Tooling: Radeon GPU Profiler 2.7.1 (2026-06); RenderDoc interop with it is still labelled beta. Tracy has
  Vulkan and D3D12 GPU zones. (primary)
- Shader debugging is the top pain point in Khronos's 2026 shader survey, picked by 53% of respondents.
  (primary)
- No source measured GPU physics on AMD hardware. Dimforge's numbers are all NVIDIA.

## Shader language

| Language | What was found |
|---|---|
| Slang | Khronos-governed since 2024-11, ships in the Vulkan SDK, modules and generics, emits SPIR-V and DXIL. v2026.23.1 on 2026-12-03; releases every week or two, with breaking changes in most. 34% usage in Khronos's 2026 survey. (primary) |
| HLSL via DXC | DXC v1.10.2611, Shader Model 6.10, SPIR-V backend actively developed. (primary) |
| GLSL | Most used, 60% in the same survey. (primary) |
| WGSL | Dimforge found the language itself limiting. (primary, their account) |
| rust-gpu | Community-owned, v0.10.0-alpha.1 in 2026-04; README says "not yet production-ready". (primary) |

Dimforge is the one team found that wrote up a cross-vendor GPU physics build (primary, their own account):

- They tried WGSL, WESL and Slang and found "none of these reached the quality of developer experience we
  were hoping for". Their Slang complaints were interfacing its C++ stack from Rust, and missing IDE tooling
  and package manager.
- They moved to rust-gpu and report roughly 2x over their WGSL version, and being able to run GPU code on
  the CPU to debug it.
- Their GPU engine did 505K rigid bodies in about 14 ms a frame on an RTX 5080, with CUDA about 10% ahead of
  WebGPU on that card.
- They say they will "likely end up only supporting NVidia's cuda-oxide", which this card cannot run.

Not verified: Slang's language-server and error-message quality, and its automatic differentiation on
SPIR-V.

## Host language

| | C++ | Rust | Zig |
|---|---|---|---|
| Status | C++23 production-ready in MSVC 14.52 (primary) | 1.100.0, 2026-11-12, six-week train (primary) | 0.16.0, 2026-04; not 1.0 (primary) |
| Churn | ISO standard, decades of source compatibility | Language stable; wgpu, Bevy and Avian break often | 0.16 removed `@Type`, `@cImport`, `Thread.Pool` and the reader/writer family; next release breaks again (primary) |
| Vulkan | Vulkan-Hpp, VMA 3.3, volk (primary) | ash, vulkano, wgpu (primary) | vulkan-zig, no tagged releases (primary) |
| Slang, DXC | Native C/C++ APIs | One 0.1.0 crate from 2025, else the C API or `slangc` (secondary) | A work-in-progress wrapper (community) |
| Portable SIMD | `std::simd` not in MSVC; intrinsics or a library (secondary) | `std::simd` nightly only; `std::arch` stable (primary) | `@Vector` built in, some conveniences removed in 0.16 (primary) |
| Build | CMake, Ninja, vcpkg or Conan | Cargo does build, test and dependencies | Built in; changes between releases |
| Shipped use | The default for engines and physics | Rapier, Avian; Bevy churn drove one studio to Unity (community) | No shipped commercial game found; Bun moved from Zig to Rust in 2026 (primary) |

### Performance

- No rigorous 2025–2026 comparison of the three on physics-style or SIMD work was found. The Benchmarks Game
  n-body has C++ at 2.15 s and Rust at 2.19 s; Zig is not in it. (secondary)
- With the simulation on the GPU, host-language speed matters for scene preparation, submission and any CPU
  fallback. That is a reading of the design, not a cited result.

### Code to learn from

- The official AVBD demos (2D and 3D) are C++, MIT, CPU-only, and described by their authors as unoptimised.
  (primary)
- `three-avbd` is the only credible GPU AVBD implementation found: TypeScript with WebGPU compute, MIT. No
  native Vulkan or D3D12 port, and no Rust or Zig port, was found. (primary)
- Jolt Physics is C++; 5.6 added a GPU compute-shader interface over DX12, Vulkan and Metal. (primary)
- Box3D is C17, MIT, alpha. (primary)
- Rapier and Avian are Rust and CPU-only. (primary)

### Coding agents by language

The evidence is thin, and none of it includes Zig.

- SWE-bench Multilingual, one old model (Claude 3.7 Sonnet), about 42 tasks a language: Rust 58.1%, C/C++
  28.6%. (primary)
- LoLBench, 2026 preprint, 28 agents: C/C++ and Rust similar, both well below Python. (secondary, summary
  only)
- A 2026 study had Claude Code and Codex write chess engines in 17 languages: every language produced a
  working engine, strong ones came only in mainstream compiled languages, and cost rose sharply for exotic
  ones. (primary; per-language tables not read)
- Compiler feedback cut compile errors in C, C++ and Rust, with Rust gaining most. (secondary) No study was
  found that isolates the borrow checker or compares agents on Rust against C++ head to head.
- Zig users report that models write out-of-date Zig; one fixed it with an instruction file telling the
  agent to look APIs up. (community)
- Bun's port of about 535K lines of Zig to Rust was done by agents against a test suite of over a million
  assertions, and still introduced 19 semantic regressions. (primary, the vendor's own account)

## Recommendation

**C++23 host, Vulkan 1.4, Slang shaders pinned to one version.**

- **Vulkan** is conformant on this card, is the only cross-vendor option with full compute features and AMD
  profiler support, and keeps the engine off any one vendor's stack. HIP has no route to the renderer, and
  wgpu's limits for physics-relevant features could not be confirmed.
- **C++** has the most direct path to that stack: Vulkan-Hpp, VMA, Tracy and the Slang and DXC APIs are all
  native. Every reference worth reading for this engine is C or C++, and Jolt already shows a compute
  abstraction over Vulkan and D3D12. It is also the language that changes least after a model's training
  cutoff.
- **Slang** gives modules and generics, which large shader codebases need and HLSL and GLSL lack, and
  Dimforge's main Slang complaint was reaching its C++ stack from Rust. Its frequent breaking releases mean
  pinning one version. HLSL through DXC is the conservative fallback.
- **Rust is the real alternative.** It gives agents a compiler that rejects memory errors, and Cargo is one
  tool where C++ needs three. It costs thin Slang bindings and a choice between raw `ash` and a wgpu layer
  that breaks quarterly. Pick it if a compile-time safety net matters more than the direct path.
- **Zig is not recommended.** It is pre-1.0, its last release removed APIs models still write, and its
  Vulkan and Slang ecosystem is the thinnest of the three.

What C++ costs the harness: the compiler does not catch memory errors, so the checks have to. That means
warnings as errors, a sanitizer build, static analysis, Vulkan validation layers treated as a failing check,
and a CPU reference for each GPU kernel to compare results against.

### Revised the same day: weighting for a model-maintained codebase

Tyler's concern, raised after the recommendation above, is whether models can keep a C++ codebase to good
practice that a harness enforces. Weighted for that, the recommendation changes to **Rust host, Vulkan 1.4
through `ash`, Slang compiled by `slangc`**. This is a judgement, and the published evidence on agents by
language is thin (above).

- In C++, good practice is opt-in. Lints, analysis and sanitizers can hold a dialect, but none proves the
  absence of a lifetime or aliasing bug, and a sanitizer sees only what a test runs. Each is a separate tool
  to install, configure and keep quiet.
- In Rust, the compiler is that check: ownership, aliasing and data races are compile errors outside
  `unsafe`, and `unsafe` is a marked boundary a check can confine to one crate. Formatting, linting, build,
  test and dependencies are one toolchain with machine-readable output.
- So the harness's effort goes to what neither compiler sees — shader code, GPU memory and synchronisation,
  host-to-shader struct layout, performance budgets — instead of to language hygiene.
- What Rust costs: raw Vulkan through `ash` is `unsafe` and has to sit behind a small in-house wrapper;
  Slang is reached through its command-line compiler, not a mature binding; the references (AVBD demos,
  Jolt, Box3D) are C and C++ and have to be read and re-expressed; and Rust has its own bad habits a model
  falls into (`Rc<RefCell<…>>`, cloning to quiet the borrow checker) that need lint rules.
- What would turn it back to C++: the game itself living in a C++ engine that must share types with the
  physics, or a decision to build directly on Jolt's GPU compute code.

Not verified for the Rust stack: whether the current `ash` release exposes the Vulkan 1.4 features the
engine will need, and the form of `slangc`'s reflection output.

## Sources

- <https://www.amd.com/content/dam/amd/en/documents/corporate/events/radeon-9000-series-qrg-competitive.pdf>
- <https://gpuopen.com/learn/rdna-performance-guide/>
- <https://rocm.docs.amd.com/projects/install-on-windows/en/latest/reference/system-requirements.html>
- <https://gpuopen.com/learn/radeon_gpu_profiler_2-4_support_rx9000_series_pure-compute_applications/>
- <https://devblogs.microsoft.com/directx/shader-model-6-9-retail-and-more/>
- <https://github.com/microsoft/DirectXShaderCompiler/releases>
- <https://github.com/gfx-rs/wgpu/releases>
- <https://docs.vulkan.org/guide/latest/slang.html>
- <https://github.com/shader-slang/slang/releases>
- <https://www.khronos.org/blog/shader-ecosystem-survey-results-2026>
- <https://dimforge.com/blog/2026/04/05/dimforge-Q1-technical-report>
- <https://dimforge.com/blog/2026/07/01/dimforge-Q2-technical-report>
- <https://dimforge.com/blog/2026/10/25/dimforge-Q3-technical-report>
- <https://github.com/Rust-GPU/rust-gpu>
- <https://blog.rust-lang.org/2026/11/12/Rust-1.100.0/>
- <https://ziglang.org/download/0.16.0/release-notes.html>
- <https://devblogs.microsoft.com/cppblog/msvc-build-tools-version-14-52-release-candidate-now-available/>
- <https://github.com/KhronosGroup/Vulkan-Hpp>
- <https://github.com/jrouwe/JoltPhysics/releases>
- <https://github.com/erincatto/box3d>
- <https://github.com/savant117/avbd-demo3d>
- <https://github.com/sbobyn/three-avbd>
- <https://swebench.com/multilingual>
- <https://arxiv.org/abs/2606.13763>
- <https://bun.com/blog/bun-in-rust>
