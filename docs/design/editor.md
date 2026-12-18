# The editor

How the editor is, and what is ruled, planned or not yet checked about it. Each section says which of four
kinds it holds: **Built** (how the spike is), **Ruled** (Tyler's, with the date), **Not checked** (built and never
run on the target card) or **Proposed** (the lead's proposals; nothing decided). The reasons for each ruling are in
`docs/decisions/`.

## 1. What it is (Built)

`crates/editor`, package `o2-editor`, a binary: the spike of #170. One Tauri window holds a React and TypeScript
inspector beside a native Vulkan viewport. The content is one square, with an optional scripted circular motion. Rust
owns the square's state, and the viewport is drawn by Vulkan into its own window: no frame passes through the webview.
The square is drawn with a clear of a rectangle, not a pipeline, so no shader and no Slang build is needed; that is
#46's. The same binary runs with `--standalone`: the same viewport code in a top-level winit window, with no Tauri,
for the timing comparison.

## 2. Who owns what (Built; the spike's answer for the `gpu` crate)

- Tauri (Tao) owns the top-level window and the webview.
- React owns the layout: the inspector panel, the divider and an empty element where the viewport goes. It reports
  that element's rectangle in physical pixels (CSS pixels times `devicePixelRatio`) on a `ResizeObserver`, a window
  resize and a change of `devicePixelRatio`.
- winit owns the viewport: a child window (`WS_CHILD`) of Tauri's window, with no caption or border, made on the
  render thread. That thread owns the child window, every Vulkan object, the square's state and the viewport's input.
  `SetWindowPos` places it over the React element, above the webview.
- Commands from the inspector reach the render thread over `std::sync::mpsc`; the render thread drains them each frame.
- The renderer holds its winit window inside `Base`, the object that also owns the Vulkan loader, the instance, the
  debug messenger and the surface, so the surface and its window share one owner. On drop the renderer waits until the
  device is idle and every pending present fence has signalled, then destroys, in this order: each swapchain (its
  semaphores and image views before it), the frames' sync objects and command pools, the device, the surface, the debug
  messenger, the instance, the Vulkan loader, and the window last.
- Present fences (Built): where the device offers `VK_EXT_swapchain_maintenance1`, each present carries a fence. It is
  taken as pending after a present that succeeded or returned `ERROR_OUT_OF_DATE_KHR`,
  `ERROR_FULL_SCREEN_EXCLUSIVE_MODE_LOST_EXT` or `ERROR_SURFACE_LOST_KHR`, since the Vulkan specification's
  `vkQueuePresentKHR` says a request rejected with one of those still has its queue operations enqueued, and
  `VkSwapchainPresentFenceInfoKHR` says its fence signals once those queue operations have completed.
- Failure path (Built): if a present fence does not signal within its wait (5 s), the renderer destroys none of what
  that fence may guard nor anything those objects depend on: the swapchains with their semaphores and views, the
  unsignalled fences, the device, the surface, the debug messenger, the instance, the loader and the window are left to
  process exit, and a line on stderr names them.
- Not checked: whether Windows destroys the child window when the render thread that made it ends, before process exit,
  while the surface is still alive.
- Lifetime across threads: the main window's close is held off until the render thread has dropped the child window and
  ended; the main thread joins it at exit. The main thread never waits on the render thread while the child exists,
  since making and destroying a child window sends messages the parent's thread must pump.
- What winit does not do for a child window, and the spike does through Win32 (`crates/editor/src/win32.rs`): give it
  the keyboard (`SetFocus`, on a click in the viewport), tell it it lost the keyboard (winit sends a child no `Focused`
  event, so the render thread asks `GetFocus` each frame), and place it (`SetWindowPos`).
- Input: a left click gives the viewport the keyboard; then W, A, S and D move the camera. A right button held over the
  viewport captures the mouse: the cursor hides and raw motion pans the camera; releasing the button, Escape or the
  viewport losing the keyboard lets it go, and the cursor comes back where the button went down. The wheel zooms about
  the viewport's centre. The webview's keys never reach the viewport, nor its keys the webview.
- `unsafe` (Ruled, 2026-12-16): `crates/editor` alone holds it, in `src/gpu.rs` and `src/win32.rs`, each lifting the
  crate's `unsafe_code = "deny"` with `#![expect]`, behind a safe API, with one `// SAFETY:` comment for each block.

## 3. Running it, and the repeatable check (Built; Not checked until Tyler runs it)

The commands, from the repository root:

```text
npm --prefix crates/editor/ui ci
npm --prefix crates/editor/ui run build
cargo run --release -p o2-editor --locked --features custom-protocol -- --present immediate
cargo run --release -p o2-editor --locked --features custom-protocol -- --standalone --size WxH --present immediate
```

The first two install the UI's packages from its lock and build it into `crates/editor/ui/dist`, which the
`custom-protocol` feature embeds. The third opens the editor; the fourth opens the standalone window, given the size
the editor printed as `viewport WxH`. `--validate` turns on the Khronos validation layer and prints the count of its
errors at exit. `--present` takes `fifo` (the default), `mailbox` or `immediate`. For UI work there is also
`npm --prefix crates/editor/ui run dev`, then `cargo run -p o2-editor` with no feature, which loads the UI from Vite's
dev server on port 5173.

What it prints. At start: `device: <name> (DISCRETE_GPU)`; `present: immediate asked, <mode> in use; format
B8G8R8A8_SRGB`; and which way a retired swapchain is freed: `retired swapchains: destroyed when their present fences
signal (VK_EXT_swapchain_maintenance1)` or `... destroyed after vkDeviceWaitIdle (no VK_EXT_swapchain_maintenance1)`.
Each second: `frames N in 1.00s | interval p50 a p99 b max c ms | cpu p50 .. ms | gpu p50 .. ms | stalls k |
recreates r | viewport WxH | present <mode>`. The interval is from one frame's start to the next; cpu is from acquiring
the image to the present call returning; gpu is the two timestamps around a frame's commands, read two frames later; a
stall is an interval over twice the second's p50 and over 4 ms; `frames` counts drawn frames, and `recreates` counts every
swapchain rebuild since the last line (several between two drawn frames each count), each behind a wait for the device. Only drawn frames count: with a zero-width viewport the loop wakes every 50 ms, prints no frames, and
the next drawn frame starts no interval. At exit: `run: frames N | interval ... | cpu ... | gpu ... | stalls k |
recreates r`, its p50 and p99 to 10 microseconds, with the last frames' GPU times read at shutdown; with `--validate`,
`validation errors: N`. Failures go to stderr.

The repeatable check, a step each, and what to look for:

1. **Divider.** Drag the divider across the window and back. The viewport's edge follows the divider with no strip of
   webview showing and no overlap of the panel; the square stays centred and the same size in pixels; `viewport WxH`
   follows; `recreates` rises, and `stalls` and the interval's max show what each resize's wait for the device costs.
   Shrinking the window never hides the divider: the panel takes at most its share of the width.
2. **Display scale.** Move the window to a monitor of another scale, or change the scale in Windows' settings. The
   viewport still covers exactly its element; `viewport WxH` changes to the new size in physical pixels; the zoom is in
   physical pixels, so the square keeps its size in physical pixels and looks smaller at a higher scale.
3. **Mouse capture.** Hold the right button over the viewport: the cursor hides and the square follows the mouse (the
   view moves the other way). Release it: the cursor comes back where the button went down. A right click also gives
   the viewport the keyboard, so Escape releases a capture, and so does a click in the webview or Alt-Tab.
4. **Keyboard.** Left-click the viewport, then hold W, A, S or D: W moves the view up, so the square moves down, and so
   on. Clicking an inspector field stops the motion at once, since held keys are cleared when the viewport loses the
   keyboard.
5. **Typing.** Click a field and type "wasd" with the mouse over the viewport. The letters appear in the field, nothing
   is sent (it is not a number), and the camera does not move. A value the square refuses, such as a size of 0, shows
   its reason in red under the fields; that red line stays until that field is accepted or edited again, and later
   edits of other fields still apply.

The timings: run the editor, note `viewport WxH`, then run the standalone window at that size, both with the same
`--present`, and compare their interval, cpu and gpu lines. In the editor, watch `stalls`, `recreates` and the max
while typing in a field, toggling Animate and dragging the divider. Under `--present immediate` the scripted motion
advances one step a frame, 240 frames a turn, so it may look like a blur; under `fifo` it turns once every 240
refreshes.

## 4. Results (Not checked)

Tyler's in-person results go here: the repeatable check's outcome for each step, and the timings on the target card
(AMD Radeon RX 9070 XT), editor against standalone, at the same viewport size, with stalls during panel updates. None
are recorded yet: the spike was built and passed `verify`, and no agent opened a window.

## 5. Tower Fall: the editor and a headless runner (Built in part; the rest Proposed)

Built, in the engine crate (#199): the authored state, the live state, the file, Reset from the authored state, and the
unit types. Proposed: the controls, the headless runner and the React side, below from "Play".

Tower Fall (scene 1 of `physics-goal.md`): a brick tower, hit at the base by a heavy ball. Tyler should be able to move
the ball, run the scene, step through the impact and reset to the edited starting position, and a headless run should
reproduce the same experiment.

- **Built (#199): the authored state.** `AuthoredState` (`crates/engine/src/authored.rs`) holds the scene's objects, each
  an `ObjectId` and a body (name, shape, mass, position, rotation, velocity), and a script of inputs, each a step, a target
  object and an action (so far `SetVelocity`). Every change is checked against every rule the state keeps, and a refused
  change is an `Invalid` value that leaves the state as it was. `AuthoredState::tower_fall()` builds Tower fall as objects
  of their own, not as a recipe: 8 rows of 3 bricks, each 0.8 x 0.5 x 0.4 m and 10 kg, every other row shifted half a
  brick along +x, the bottom row on the ground, which is the plane y = 0; a 0.25 m, 200 kg ball (id 0, named `ball`)
  resting on the ground 5 m from the tower's nearest face; and one input that sets the ball's velocity at step 0 to
  12 m/s along +x. The authored state holds no run settings (time step, step count) yet.
- **Built (#199): the live state.** `LiveState` (`crates/engine/src/live.rs`) holds one body for each object of the
  authored state, under the same id and in the same order. `AuthoredState::start()` makes a run. The live state is never
  edited, only made from the authored state, and it owns its bodies: a change to one run reaches neither another run nor
  the authored state. Its contacts are not yet built.
- **Built (#199): the file.** The authored state is saved as JSON with a `format` number, now 1
  (`crates/engine/src/authored/file.rs`). Load refuses another format (`LoadError::Format`); a file of the wrong shape,
  which is not JSON, has an unknown field or gives fields by position, with its line and column (`LoadError::Shape`); and
  a file that breaks a rule (`LoadError::Invalid`). Saved text loads back bit for bit.
- **Built (#199): Reset's start.** `LiveState::reset(&authored)` makes the live state again from the authored state it is
  given, so a reset after an edit starts from the latest edit.
- **Built (#199): units and coordinate frames.** `crates/engine/src/units.rs` names the unit and the coordinate frame of
  each value: `Kilograms`, `Metres`, `BodyMetres` (along a body's own axes, before its rotation), `WorldMetres` and
  `WorldMetresPerSecond` (in the world's coordinate frame, where +y is up), and `BodyToWorld` (a body's rotation). Each is
  a zero-cost wrapper with a public `.0`; the saved file holds the plain numbers.
- **Play** makes the live state from the authored state, if none exists, and steps it each frame. **Pause** stops
  stepping. **Step** advances exactly one fixed time step. **Reset** throws the live state away; the next Play makes it
  again from the authored state, so moving the ball and pressing Reset returns the scene to the edited start. Editing
  while live state exists changes the authored state only, and shows once Reset is pressed.
- What the editor and the headless runner share: the authored-state file, the code that makes live state from it, and
  the stepping code, with a fixed time step and a step count in place of the clock. The headless runner is that code
  with no window: given the file and a step count, it steps and writes what it measured (for Tower Fall, each brick's
  resting position, and a checksum of the state at chosen steps). The editor is the same code with a viewport and an
  inspector over it. A run is repeatable when nothing in the stepping reads the clock, hash order or thread timing, as
  `AGENTS.md`'s design principles already ask; the spike's scripted motion already advances by frame count, not by the
  clock.
- What crosses into React: the authored fields of what is selected (for Tower Fall, the ball's fields and each brick's
  fields), the play state and step number, and a few summary numbers per second. Never a frame, never the live state of
  every body. At the scale of `physics-goal.md` a reservoir is edited as its authored fields (its bounds, fill level and
  material), never as its particles, so editing it costs the same whatever its count. The spike already holds to this:
  what crosses is the square's five fields and the viewport's rectangle.

## 6. The build order (Proposed)

- The issue's question: develop scene editing and repeatable experiments alongside the solver research, not after it.
  The lead's proposal: yes, because most of it does not depend on the solver choice.
- What can proceed independently of #1 (the solver family): the authored-state format and its file, built under #199
  (section 5); Play, Pause, Step and Reset over a stepping interface any solver can sit behind; the headless runner and its repeatability check; the
  editor shell (Tauri, the viewport, the inspector) and its frame statistics; the camera and input.
- What waits on #1: the live state's layout (what a body, a particle or a grain is), the contacts, and the stepping
  itself.
- What the spike means for #46 (the GPU floor), to be weighed when #46 is designed: the renderer owns the window it
  draws to; one thread owns the window, the device and the square's state; a resize recreates the swapchain behind a
  wait for the device, a stall the timings will show; and whether the card offers `VK_EXT_swapchain_maintenance1`
  decides how a retired swapchain is freed (the run prints which).
- Proposed order: after #46, a scene-and-runner issue (the rest of the authored state, the four controls, the headless runner) before
  the solver lands, so the physics experiments (#77 to #80) can run on it headless.

## 7. What `verify` sees (Built)

`verify` builds the crate without the UI (no `custom-protocol` feature) and runs its CPU tests: the square's geometry
and clipping, the statistics, the argument parsing. No test opens a window, and no verify step builds the UI.

## 8. Rulings in force (Ruled)

- The lint rows of `crates/editor` are held by the `lint-rows` check, `tools/check/lintrows.py`, whose list
  `OVERRIDES` holds `crates/editor` alone (Tyler, 2026-12-16). Its rule is printed by `python tools/check --list`.
- Node 24.14.1 and npm 11.14.1 are pinned in `tools/pins.toml` and checked by verify's `pins` step; the UI's packages
  are exact and locked, and `crates/editor/ui/.npmrc` refuses a package published less than seven days ago (Tyler,
  2026-12-16). No verify step builds the UI.
- The crates the editor takes are approved in `tools/check/crates.toml`: `tauri`, `tauri-build` and `windows-sys`,
  each with its reason (Tyler, 2026-12-16).
