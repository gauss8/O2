# Rust, Vulkan and Slang stack: current facts

> **Provenance.** One research agent's pass over official docs, release pages and crates.io on
> 2026-12-06. Tags: [P] official or primary, [S] secondary, [C] community. Nothing was installed or
> run, and nothing here went through an adversarial check. The "Not confirmed" list at the end is
> part of the result: check those on the machine before relying on them.

RESEARCH REPORT (today 2026-12-06). Tags: [P] official/primary, [S] secondary (aggregator/mirror), [C] community. Crate versions and dates come from the crates.io API (https://crates.io/api/v1/crates/<name>) unless noted. Nothing was written or installed.

## 1. Rust toolchain on Windows
- Current stable is Rust 1.100.1. The channel manifest is dated 2026-11-27, rustc commit 20ddd0171 of 2026-11-25. [P] https://static.rust-lang.org/dist/channel-rust-stable.toml
  - RELEASES.md lists 1.100.1 (2026-11-27), 1.100.0 (2026-11-12) and 1.99.1 (2026-10-15). [P] https://raw.githubusercontent.com/rust-lang/rust/master/RELEASES.md
- Installer downloads are rustup-init.exe from https://win.rustup.rs/x86_64, /aarch64 and /i686. [P] https://rustup.rs/
  - The MSVC ABI is the default host. Rust needs Visual Studio's linker and libraries. [P] https://rust-lang.github.io/rustup/installation/windows.html
- Silent flags:
  - The rustup docs show `-y`, `--default-toolchain <name|none>`, `--profile minimal`, `--no-modify-path` and `--default-host` as rustup-init arguments. [P] https://rust-lang.github.io/rustup/installation/other.html
  - Those examples are Unix `sh -s --` ones. The docs do not state that Windows rustup-init.exe takes the same flags. `rustup-init.exe -y --default-toolchain stable --profile default` is therefore plausible but unconfirmed. Run `rustup-init.exe --help` to check.
- winget:
  - The id `Rustlang.Rustup` is listed with versions 1.29.0 and 1.29.1 on mirrors. [S] https://winget.ragerworks.com/package/Rustlang.Rustup and https://www.wingetly.io/apps/rustlang/rustup
  - `Rustlang.Rust.MSVC` and `Rustlang.Rust.GNU` also exist as toolchain packages. [S]
  - rustup.rs does not mention winget. rustup says it does not maintain package-manager packages.
- `rust-toolchain.toml`: [P] https://rust-lang.github.io/rustup/overrides.html
  - It needs a `[toolchain]` table with `channel` (stable, a version such as "1.100.1", or nightly-YYYY-MM-DD), `components`, `targets` and `profile` (minimal, default or complete). It needs rustup 1.23 or later.
  - Precedence is `+toolchain`, then `RUSTUP_TOOLCHAIN`, then `rustup override`, then the file, then the default.
  - If a legacy `rust-toolchain` file sits in the same directory, it wins.
- Components:
  - clippy and rustfmt are in the default profile.
  - miri needs nightly: `rustup +nightly component add miri`. [P] https://raw.githubusercontent.com/rust-lang/miri/master/README.md
  - I did not fetch a page for `llvm-tools-preview` (used by cargo-llvm-cov). Treat it as unconfirmed.
- Linking on MSVC:
  - lld by default on x86_64-pc-windows-msvc is NOT done. Tracking issue #71520 is still open. Its latest comment is 2026-11-06, a measurement of ripgrep incremental builds at 1,714 ms vs 1,503 ms with rust-lld on rustc 1.96, and rust-lld was 13 ms slower on a tiny hello.rs. [P] https://github.com/rust-lang/rust/issues/71520
  - rust-lld became the default only on x86_64-unknown-linux-gnu, in 1.90.0 (2025-09). [P] https://blog.rust-lang.org/2025/09/01/rust-lld-on-1.90.0-stable
  - Opting in on MSVC is `-C linker=rust-lld` or lld-link in `.cargo/config.toml`. [C/S, from search summary]
- `-Zthreads` (parallel front end) is still the unstable `-Z threads=n`. The 2026 project goal is a test suite, then a stabilization report. [P] https://rust-lang.github.io/rust-project-goals/2026/parallel-front-end.html
- Cranelift: could not confirm that the rustup component works on x86_64-pc-windows-msvc. A mirror of the README says nightly Windows x86_64 is distributed, as `rustc-codegen-cranelift-preview`. [S]

## 2. Vulkan bindings
- **ash**
  - The latest release on crates.io is 0.38.0+1.3.281, dated 2024-04-01. The one before it is 0.37.3, dated 2023-05-29. There has been no release in about 20 months.
  - Git master is far ahead. Its Cargo.toml says `0.38.0+1.4.352`, so Vulkan-Headers are at 1.4.352. [P] https://raw.githubusercontent.com/ash-rs/ash/master/ash/Cargo.toml
  - The master README says "Vulkan 1.1, 1.2, 1.3, 1.4". The Changelog "Unreleased" section lists Headers updated to 1.4.352, new extensions including `VK_EXT_descriptor_heap` and `VK_NV_cooperative_vector`, and breaking API changes. [P] https://raw.githubusercontent.com/ash-rs/ash/master/Changelog.md
    - `push_next` is renamed `extend` and made `unsafe`.
    - The `Extends{Root}` traits are replaced by `Extends<Root>`.
    - Extension `::new()` constructors are renamed `::load()`.
    - `ash::prelude` is removed.
  - The latest master commits are 2026-11-21 ("add VulkanLoader/lib to link path"), 2026-10-28 and 2026-10-23. So it is actively maintained but not releasing. [P] https://api.github.com/repos/ash-rs/ash/commits
  - Consequence: the released 0.38 only has Vulkan 1.3.281 bindings. Vulkan 1.4 core types and recent extensions need a git dependency on master. Crates that pin `ash ^0.38` (below) will not unify with a git master version.
  - I could not confirm whether released 0.38 exposes any 1.4 items. Per the crate version string it is Headers 1.3.281 only.
- **vulkano**
  - The latest release is 0.35.2, dated 2025-08-16. 0.34.2 and 0.33.1 were re-published the same day. 0.35.0 and 0.35.1 were yanked, and 0.35.2 is current. [P]
  - The 0.35.0 changelog entry is dated 2025-02-06. It uses ash 0.38 and Vulkan 1.3.281, MSRV 1.75, winit 0.30 and raw-window-handle 0.6. [P] https://raw.githubusercontent.com/vulkano-rs/vulkano/master/CHANGELOG.md
  - Unreleased master has MSRV 1.88 and removes `shaderc`, which now needs `glslc` on PATH. It also adds "HLSL and Slang support in vulkano-shaders", `TlsfAllocator` and `BufferAllocator`. It makes draw and dispatch commands `unsafe`. Its changelog does not mention Vulkan 1.4.
  - It adds safe-ish validation, automatic memory and sync tracking, and its own allocators. It is less flexible than raw ash for custom sync and GPU-driven designs. This trade-off is my general knowledge, [C], unverified here.
- **wgpu**: latest is 31.0.1, dated 2026-12-05. 31.0.0 was 2026-12-04 and 30.0.2 was 2026-11-12. [P crates.io]
- **vulkanalia**: latest is 0.35.0, dated 2026-02-15 (0.34.0 on 2025-12-30, 0.33.0 on 2025-11-08). MSRV is 1.88.0. [P] https://github.com/KyleMayes/vulkanalia
  - It is generated from the Khronos vk.xml. I could not confirm which Vulkan header version it tracks.
  - It has a `provisional` feature, a `window` feature and a `vulkanalia-vma` crate.
- **erupt**: latest is 0.23.0+213, dated 2022-11-14. It is effectively unmaintained.
- Which Rust engines doing heavy compute use which binding: I could not confirm it for large engines.
  - A "How to Vulkan 2026 in Rust" tutorial (codeberg.org/knopcode) uses ash, vk-mem, sdl3, shader-slang and nalgebra-glm. It states that it requires a Vulkan 1.4 SDK for Slang. Its last commit was 2026-05-30. [C] https://codeberg.org/knopcode/How_to_Vulkan_2026_in_Rust
  - Many hobby engines use ash. Bevy uses wgpu, which I did not verify here.

## 3. GPU allocators
- **gpu-allocator** (Traverse Research): latest is 0.28.0, dated 2025-09-26. Earlier ones are 0.27.0 (2024-07-15) and 0.26.0 (2024-04-30). [P]
  - It depends on `ash ^0.38` (optional feature `vulkan`, default features off) and on `windows >=0.53,<=0.62` for D3D12.
  - Its master branch is active: commits on 2026-11-23 and 2026-09-14 (d3d12 work). [P] https://api.github.com/repos/Traverse-Research/gpu-allocator/commits
  - It is pure Rust.
- **vk-mem** (gwihlidal): latest is 0.5.0, dated 2025-08-12. Earlier ones are 0.4.0 (2024-05-03) and 0.3.0. [P]
  - It depends on `ash ^0.38`, plus `cc` and an optional `bindgen ^0.69`.
  - Master commits on 2026-07-08 ("Update VMA to v3.4.0") and 2026-06-28. [P] https://api.github.com/repos/gwihlidal/vk-mem-rs/commits
  - It wraps C++ VMA, so it needs a C++ compile (MSVC is fine).
- Incompatibility: both released allocators require ash ^0.38. Using ash git master (1.4 headers) means patching them with `[patch.crates-io]`, forking them, or accepting two ash versions in the tree. Their handle types differ, so mixing is not workable.

## 4. Slang from Rust
- **Compiler releases**: the latest is v2026.23.1, published 2026-12-03. v2026.23 was 2026-11-26. [P] https://api.github.com/repos/shader-slang/slang/releases
  - Windows assets are `slang-2026.23.1-windows-x86_64.zip` and `.tar.gz`, plus `windows-aarch64` and `-debug-info` variants. The release body is empty.
- **slangc flags**: [P] https://docs.shader-slang.org/en/latest/external/slang/docs/command-line-slangc-reference.html
  - Core flags: `-target spirv`, `-profile <e.g. spirv_1_5 / glsl_450 / sm_6_6>[+capability]`, `-entry <name>`, `-stage <compute|vertex|...>`, `-o <path>`, `-I<path>`, `-D<n>[=v]`, `-capability <c>`, `-O0..3`, `-g[level]`, `-matrix-layout-row-major|column-major`.
  - `-emit-spirv-directly` is the default for SPIR-V. `-emit-spirv-via-glsl` is the alternative. [P] a2-01 SPIR-V target page.
  - Vulkan flags: `-fvk-use-entrypoint-name` (keeps the entry name instead of `main`), `-fvk-{b,s,t,u}-shift N space`, `-fvk-bind-globals N set`, `-fvk-use-scalar-layout`, `-fvk-use-gl-layout`, `-fvk-use-dx-layout`, `-fvk-use-c-layout`, `-fvk-invert-y`.
  - Example: `slangc hello.slang -target spirv -o hello.spv`. A `.spv` extension infers the target.
  - Multiple entry points: `slangc t.slang -entry vsMain -entry psMain -target spirv -o t.spv`. `-stage` applies to the preceding `-entry`. Without `-entry`, `[shader("...")]` attributes are used.
  - The doc suggests `-Xspirv-opt --strip-debug` for extra passes. [P] https://raw.githubusercontent.com/shader-slang/slang/master/docs/user-guide/08-compiling.md
  - Push constants default to std430. `-capability vk_mem_model` opts into the Vulkan memory model.
- **Reflection JSON**: `-reflection-json <path>` exists. [P] command-line reference.
  - The emitter source `source/slang/slang-reflection-json.cpp` produces: `version` ("1.1"), `parameters`, `globalScope`, `entryPoints` (name, stage, scope, parameters, optional `threadGroupSize`, `result`, `bindings`), `typeParams`, `hashedStrings` and `bindlessSpaceIndex`.
  - Nested objects carry `kind`, `offset`, `size`, `elementStride`, `type`, `fields`, `elementCount` and `stage`. So binding and layout offsets are present. [P] https://raw.githubusercontent.com/shader-slang/slang/master/source/slang/slang-reflection-json.cpp
  - The user-guide page 08-compiling.md says slangc does not output reflection. That text is stale or contradicted by the flag.
  - I did NOT confirm the exact JSON field values or stability guarantees by running it.
- **Precompiled modules**: yes. `slangc lib.slang -o lib.slang-module`. Then `import lib;`, or link with `slangc lib.slang-module entry.slang-module -target spirv -o program.spv`. `-ir-compression none|lite` is available. [P] 08-compiling.md
- **Obtaining Slang on Windows**:
  - Standalone zips from GitHub releases (above).
  - The LunarG Vulkan SDK bundles Slang. The SDK 1.4.363 release notes reference tag `vulkan-sdk-1.4.363.0` in shader-slang/slang, commit c7954ebd1f1984ad2bfde15f76248db41dc34aa3. [P] https://vulkan.lunarg.com/doc/view/latest/windows/release_notes.html
  - I could not map that tag to a Slang release number (v2026.x). I did not confirm that a winget package for Slang exists.
- **Rust bindings**:
  - Crate `shader-slang` is at 0.1.0, dated 2025-07-23 (the only release). Repo https://github.com/FloatyMonkey/slang-rs. [P]
  - Dual MIT/Apache-2.0. It covers the compilation and reflection APIs.
  - It finds Slang through `VULKAN_SDK`, or `SLANG_DIR`, or `SLANG_INCLUDE_DIR` and `SLANG_LIB_DIR`. Runtime needs `slang.dll`.
  - The latest commits are 2026-05-20 (fixes for #36, wrong reflection return types), 2026-03-19 and 2025-11-13. It is lightly maintained: 37 commits, 6 open issues. The crates.io release is behind git.
  - The crate `slang` is an abandoned 2019 crate (0.0.2).
- **Language server and formatter**:
  - `slangd` ships in Slang releases. It is the LSP used by the Slang VS Code extension (v2.0.10). [P] https://raw.githubusercontent.com/shader-slang/slang-vscode-extension/main/package.json
  - Formatting works by invoking an external `clang-format`. The settings are `slang.format.clangFormatLocation`, `clangFormatStyle` (default `file`) and `clangFormatFallbackStyle`.
  - I found no standalone `slangfmt`. A CLI formatter is therefore just `clang-format` with a `.clang-format` file. I did not confirm a `slangd` CLI formatting mode.

## 5. Vulkan SDK on Windows
- The latest is 1.4.363.1, released 2026-11-02. The base 1.4.363.0 was 2026-09-29. [P] https://vulkan.lunarg.com/sdk/latest/windows.json and the release notes.
  - 1.4.363.1 includes a Validation Layers synchronization fix.
  - 1.4.363.0 adds six header extensions and the `vkprofiles` tool.
  - SDKs older than two years are removed from the download site.
  - The user's driver reports 1.4.359, which is below the SDK's 1.4.363 headers. That is fine.
- winget: the id is `KhronosGroup.VulkanSDK`. The winget-pkgs manifests top out at 1.4.363.0 (then 1.4.357.0, 1.4.350.0). So 1.4.363.1 is not in winget-pkgs, at least at fetch time. [P] https://github.com/microsoft/winget-pkgs/tree/master/manifests/k/KhronosGroup/VulkanSDK
  - `LunarG.VulkanSDK` does not exist.
- Silent install: `vulkansdk-windows-X64-<ver>.exe --accept-licenses --default-answer --confirm-command install`. [P] https://vulkan.lunarg.com/doc/view/latest/windows/getting_started.html
  - Options: `--root <path>`, `copy_only=1` (no registry, shortcut or PATH changes), and optional component names such as `com.lunarg.vulkan.vma`, `.volk`, `.glm`, `.sdl2` and `.debug`. Unattended installs need an admin prompt.
  - It sets `VULKAN_SDK` and `VK_SDK_PATH`, and prepends `%VULKAN_SDK%\Bin` to PATH.
- Contents: the page names Slang, DXC, SPIRV-Reflect, SPIRV-Cross, vulkaninfo (as `vulkaninfoSDK`) and the validation layers. It does NOT name `slangc`, `spirv-val` or `spirv-opt` explicitly. I could not confirm those from the fetched pages. In practice SPIRV-Tools ship in the SDK, but that is unverified.
- Validation layers:
  - Loader env vars: `VK_LOADER_LAYERS_ENABLE` takes comma-delimited globs and force-enables matching layers. `VK_LOADER_LAYERS_DISABLE` and `VK_LOADER_LAYERS_ALLOW` also exist. `VK_INSTANCE_LAYERS` is treated as a special case of ENABLE. `VK_LAYER_PATH` replaces the layer search paths. [P] https://raw.githubusercontent.com/KhronosGroup/Vulkan-Loader/main/docs/LoaderLayerInterface.md
  - Layer name: `VK_LAYER_KHRONOS_validation`.
  - Configuration methods: Vulkan Configurator, `VK_EXT_layer_settings` via `VkLayerSettingsCreateInfoEXT` in the instance pNext, a `vk_layer_settings.txt` file located through `VK_LAYER_SETTINGS_PATH`, or env vars. The env var key is the setting name with a `VK_LAYER_` prefix in upper case, for example `message_id_filter` becomes `VK_LAYER_MESSAGE_ID_FILTER`. [P] https://raw.githubusercontent.com/KhronosGroup/Vulkan-ValidationLayers/main/docs/khronos_validation_layer.md
  - Setting keys from `VkLayer_khronos_validation.json.in`: `validate_core`, `validate_sync` (bool, default false), `validate_best_practices`, `gpuav_enable` (GPU-AV, default false), `printf_enable`, `debug_action`, `report_flags`, `enable_message_limit`, `thread_safety`, `object_lifetime`, `stateless_param`, `unique_handles`. [P] https://raw.githubusercontent.com/KhronosGroup/Vulkan-ValidationLayers/main/layers/VkLayer_khronos_validation.json.in
  - The visible `debug_action` values are `VK_DBG_LAYER_ACTION_LOG_MSG` and `VK_DBG_LAYER_ACTION_DEBUG_OUTPUT`. A `VK_DBG_LAYER_ACTION_BREAK` value was not visible in the fetched part.
  - The layer has no "exit non-zero on error" setting. The reliable way to fail a test run is a `VK_EXT_debug_utils` messenger callback that counts or flags ERROR-severity messages, then asserts at teardown. This is my design inference, not from a doc. The loader and layer docs do not describe it.
  - Not confirmed: the exact env var names for each setting (only the `VK_LAYER_<UPPERCASE>` rule), and the 1.4.363 default settings.

## 6. Windowing, math, profiling
- **winit**: the latest stable is 0.30.13 (2026-03-02). 0.30.12 was 2025-07-27. [P]
  - The 0.31.0 beta line is at beta.4 (2026-10-24), beta.3 (2026-09-04), beta.2 and beta.1 (both 2025-11-16). It is still beta.
  - 0.31.0-beta.4 depends on `raw-window-handle ^0.6` and splits platform code into crates such as `winit-win32`.
- **raw-window-handle**: the latest is 0.6.2, dated 2024-05-17. [P] Vulkan surface creation takes a raw handle from it.
- **Alternatives**: SDL3 via the `sdl3` crate is used by the codeberg tutorial. I did not research other windowing crates.
- **glam**: the latest is 0.34.3 (2026-11-08). 0.34.0 was 2026-10-04. [P]
- **tracy-client**: the latest is 0.19.1 (2026-11-27). It sits on `tracy-client-sys` 0.31.0 (2026-11-27). [P]
  - It has `GpuContext` and `GpuSpan`, and `GpuContextType` has a `Vulkan` variant (value 2). [P] https://docs.rs/tracy-client/latest/tracy_client/enum.GpuContextType.html
  - So Vulkan GPU zones are supported by the API: you supply GPU timestamps from your own query pool and calibration. I did not confirm the bundled Tracy C++ version, nor that the crate generates the timestamp query code for you. It does not.
  - Features include `enable`, `ondemand`, `flush-on-exit`, `manual-lifetime`, `sampling`, `system-tracing` and `context-switch-tracing`.

## 7. Check toolchain
Versions: cargo-deny 0.22.3 (2026-12-03), cargo-nextest 0.9.152 (2026-11-13), cargo-llvm-cov 0.9.4 (2026-12-06), cargo-mutants 27.1.0 (2026-06-02), cargo-semver-checks 0.52.0 (2026-12-02), cargo-machete 0.10.1 (2026-11-16), cargo-udeps 0.1.61 (2026-04-29), cargo-careful 0.4.10 (2026-04-01), cargo-dylint 6.4.0 (2026-11-10). [P crates.io]
- **Clippy config**: [P] https://doc.rust-lang.org/clippy/configuration.html
  - `[lints.clippy]` in Cargo.toml works. For a workspace use `[workspace.lints.clippy]` in the root, and in each member `[lints] workspace = true`. Groups take `priority = -1` so individual lints override them.
  - `clippy.toml` supports `msrv`, `disallowed-names` and the `".."` extend syntax. The page does NOT document `disallowed-methods`, `disallowed-types`, `disallowed-macros` (each takes a path or `{ path, reason }`) or `allow-unwrap-in-tests`. I know these from the lint config docs but did not verify them in this session.
  - Failing the build: `cargo clippy -- -D warnings` or `deny` levels in `[lints]`.
  - Confirmed to exist as restriction/allow-by-default: `allow_attributes_without_reason`. I could NOT verify in this session the group and default level of `undocumented_unsafe_blocks`, `multiple_unsafe_ops_per_block`, `unwrap_used`, `expect_used`, `indexing_slicing` and `disallowed_*`. The lint index is truncated at 100k chars. Run `cargo clippy --version`.
- **rustc lints**: [P] https://doc.rust-lang.org/rustc/lints/listing/allowed-by-default.html
  - Allow-by-default and confirmed: `missing_docs`, `unsafe_code`, `unreachable_pub`, `trivial_casts`, `let_underscore_drop`, `elided_lifetimes_in_paths`, `single_use_lifetimes`.
  - `unsafe_op_in_unsafe_fn` is listed as allow-by-default, though the page was cut off before its details (edition-2024 warn is unverified).
  - `unsafe_code`: use `#![forbid(unsafe_code)]` per crate, or `unsafe_code = "forbid"` in `[lints.rust]`.
- **Machine-readable output**: [P] https://doc.rust-lang.org/cargo/reference/external-tools.html
  - `--message-format=json` emits one object per line with `reason` of `compiler-message`, `compiler-artifact`, `build-script-executed` or `build-finished` (`success: true|false`). Only parse lines starting with `{`.
  - `cargo metadata --format-version 1` is the stable project-info interface.
  - nextest JUnit: `[profile.ci.junit] path = "junit.xml"` in `.config/nextest.toml`. With `--profile ci` it writes `target/nextest/ci/junit.xml`. [P] https://nexte.st/docs/machine-readable/junit/
  - nextest JSON: `NEXTEST_EXPERIMENTAL_LIBTEST_JSON=1 cargo nextest run --message-format libtest-json` (or `libtest-json-plus`). It is experimental and the spec is a TODO (tracking issue #1152). [P] https://nexte.st/docs/machine-readable/libtest-json/
- **Miri**: [P] https://raw.githubusercontent.com/rust-lang/miri/master/README.md
  - Nightly only (`cargo +nightly miri test`). It detects out-of-bounds and use-after-free, uninitialized reads, misalignment, invalid values, data races, aliasing violations (Stacked or Tree Borrows) and leaks.
  - Limits: it checks only the executions run. Most platform APIs and FFI are unavailable. `-Zmiri-native-lib` is Unix-only, experimental and unsound. Windows support is weaker than Linux, and the README recommends `--target x86_64-unknown-linux-gnu` when running on Windows.
  - Consequence: Miri cannot run Vulkan or ash code. It is useful only for pure-Rust unsafe code, such as math and allocator logic, behind a mockable boundary.
- **Sanitizers**: [P] https://doc.rust-lang.org/beta/unstable-book/compiler-flags/sanitizer.html
  - All sanitizers need nightly `-Zsanitizer` (and usually `-Zbuild-std`). `x86_64-pc-windows-msvc` is NOT listed for AddressSanitizer or any other sanitizer. So ASan on stable: no. ASan on MSVC nightly: not confirmed by official docs. A third-party rule page claims "supported (nightly)". [S] https://scovetta.github.io/Aldur/rules/AD2041.RustEnableSanitizersPE/
  - MSVC's own ASan runtime exists (clang_rt.asan*). [P] https://learn.microsoft.com/en-us/cpp/sanitizers/asan
- **cargo-careful**: I did not fetch its docs. I know from general knowledge that it needs nightly and builds std with debug assertions. That is unverified here.
- **Custom lint rules**:
  - Dylint: runs user lint libraries via `cargo dylint`. Libraries are configured under `workspace.metadata.dylint.libraries` or in `dylint.toml`. [P] https://github.com/trailofbits/dylint. It needs nightly, but I did not confirm this on the page. Windows support was not confirmed there.
  - ast-grep supports Rust (aliases `rs`, `rust`). [P] https://ast-grep.github.io/reference/languages.html. I did not confirm its JSON output.
  - Clippy `disallowed_*` config: see above.
- cargo-deny, cargo-machete, cargo-mutants, cargo-semver-checks and cargo-llvm-cov: I fetched only versions and dates, not their config docs.

## 8. GPU tests without a display
- Headless compute on the real AMD driver: not checked directly. The Vulkan loader needs no window for instance and device creation with compute queues. This is my general knowledge, unverified here.
- `VK_DRIVER_FILES` and the related variables: [P] https://raw.githubusercontent.com/KhronosGroup/Vulkan-Loader/main/docs/LoaderDriverInterface.md
  - `VK_DRIVER_FILES`: semicolon-separated manifests or folders on Windows. It replaces default discovery.
  - `VK_ADD_DRIVER_FILES`: adds drivers, loaded before the standard ones. It is ignored if `VK_DRIVER_FILES` or `VK_ICD_FILENAMES` is set.
  - `VK_ICD_FILENAMES`: deprecated alias. It is ignored if `VK_DRIVER_FILES` is set.
  - `VK_LOADER_DRIVERS_SELECT` and `VK_LOADER_DRIVERS_DISABLE`: comma-separated globs on manifest filenames, loader headers >= 1.3.234.
  - All of these are ignored when running with elevated privileges. On Windows the loader also discovers drivers through the registry (`HKLM\SOFTWARE\Khronos\Vulkan\Drivers`).
- **lavapipe (Mesa)**: prebuilt Windows builds exist.
  - pal1000/mesa-dist-win latest is 26.2.8 (2026-11-29) with msvc and mingw 7z packages. Its 26.3.1 is dated 2026-11-23. [P] https://api.github.com/repos/pal1000/mesa-dist-win/releases
  - mmozeiko/build-mesa 26.3.1 (2026-11-19) has `mesa-lavapipe-x64-26.3.1.7z`. [P] https://api.github.com/repos/mmozeiko/build-mesa/releases
  - I could not confirm the ICD manifest filename inside the packages (build trees use `lvp_devenv_icd.x86_64.json`). [C] gist.
  - Point the loader at it with `set VK_DRIVER_FILES=<path to lvp icd json>`.
  - Not confirmed: which Vulkan version, subgroup, 64-bit atomic and other features lavapipe reports. A GPU physics engine that needs specific features may not run on it.
- **SwiftShader**: it implements Vulkan 1.3 (Khronos conformance submission linked). It builds on Windows with CMake. The ICD manifest `vk_swiftshader_icd.json` is generated in the build directory, and `VK_ICD_FILENAMES` is documented for it. [P] https://swiftshader.googlesource.com/SwiftShader. Last master commit was recent. I found no official prebuilt Windows binary.

## Incompatibilities and cautions
- ash 0.38.0 is Headers 1.3.281 only, and has been since 2024-04. 1.4 needs git master (1.4.352). `gpu-allocator 0.28`, `vk-mem 0.5` and `vulkano 0.35.2` all pin ash 0.38.
- ash master has breaking API changes (`push_next` is now `extend` and `unsafe`, `::new` is now `::load`). Agents trained on 0.38 examples will write code that does not compile on master.
- vulkano master needs MSRV 1.88, and so does vulkanalia.
- The release sources I fetched did not state Vulkan 1.4 support for vulkano or vulkanalia.
- The Rust version in the issue comment (1.96) differs from the current stable (1.100.1). The comment is from the user's own report.
- The SDK ships its own Slang (tag vulkan-sdk-1.4.363.0), so a standalone Slang zip of a different date may differ in behavior from the SDK's `slangc`. `shader-slang` finds Slang through `VULKAN_SDK` first.
- winget has KhronosGroup.VulkanSDK up to 1.4.363.0, not 1.4.363.1.

## Not confirmed
- Windows rustup-init.exe silent flags beyond the Unix examples.
- Cranelift availability on MSVC.
- `llvm-tools` component name.
- Which Slang release the SDK 1.4.363.x bundles.
- Whether `slangc`, `spirv-val` and `spirv-opt` are named in the SDK.
- The exact reflection JSON output values.
- `VK_DBG_LAYER_ACTION_BREAK` and the per-setting env var names.
- Lint level details for `undocumented_unsafe_blocks`, `multiple_unsafe_ops_per_block`, `unwrap_used`, `indexing_slicing` and `disallowed_*`, and the `clippy.toml` option names.
- Config docs for cargo-deny, machete, mutants, semver-checks and careful.
- ASan on MSVC nightly.
- Windows prebuilt SwiftShader.
- lavapipe's Windows feature set.
- Which production Rust engines use ash vs wgpu vs vulkano for heavy compute.
- Any `-Zthreads` stable date.
