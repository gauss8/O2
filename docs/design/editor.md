# The editor

How the editor is, and what is ruled, planned or not yet checked about it. Each section says which of four
kinds it holds: **Built** (how the editor is), **Ruled** (Tyler's, with the date), **Not checked** (built and never
run on the target card) or **Proposed** (the lead's proposals; nothing decided). The reasons for each ruling are in
`docs/decisions/`.

## 1. What it is (Built)

`crates/editor`, package `o2-editor`, a binary: the workspace of #207, built on the spike of #170. One Tauri window
holds a toolbar, an outliner and an inspector, all React and TypeScript, with a native Vulkan viewport between the
outliner and the inspector. The content is the engine's authored state of section 5, which the editor edits: Tower fall (29 objects, 28 bricks in
a tower and a ball) when it starts, or no object with `--empty`. The viewport draws the front view: the outline of each object's body seen along -z. A brick's is the outline of its
turned box, filled row by row of pixels: a row is filled between the outline's two sides at the row's middle, so an
unturned brick is one rectangle and a turned one is drawn tilted. A ball's is the square around it, whatever its
rotation. What a front view cannot show: a move in z, a ball's rotation, an unturned brick's depth; #198's 3D drawing
is to show them (a plan). The selection's highlight is four upright bands just outside the rectangle that bounds the
outline. Known limit: a turned brick takes at most one clear (`vkCmdClearAttachments`) for each row of the surface,
where an unturned one takes one; the frame time with many turned bricks is not measured. Nothing is allocated in a
frame. An object's hue is not authored: it follows from its id (137.507764 degrees times the id, modulo 360), so a copy
and its original differ. At start the camera is at (-2.625, 2.0) at 80 pixels a metre, so each of Tower fall's objects is
whole on an 800 by 600 surface; with `--empty` it is at the origin at 100 pixels a metre. A new brick is 0.8 x 0.5 x
0.4 m and 10 kg and a new ball 0.25 m in radius and 200 kg, matching Tower fall's whole brick and its ball, named `brick` and `ball`, at rest where
the camera looks. The scene keeps no copy of an object, and it keeps #170's optional scripted circular motion, which
moves every object together. Beside the authored state it keeps the three angles last typed for each object whose
rotation was edited, used only while they name exactly the rotation the authored state holds. So at a rotation X of 90
or -90, where turns about Y and Z are one, the inspector still shows the Y and Z that were typed. Known limit: the file
holds the rotation (a quaternion) alone, so a scene saved with X at 90 or -90 loads with the same rotation to the bit,
and its Y and Z may then be written as another pair that names the same rotation. The editor opens no file until #208.
Rust owns the scene,
its selection and the viewport's input, and the viewport is drawn by Vulkan into its own window, through the GPU owner (`o2-gpu`) and the renderer (`o2-renderer`), with the Win32 calls in the platform owner (`o2-platform`), as section 2 says: no frame passes
through the webview. The same binary runs with `--standalone`: the same viewport code in a top-level winit window, with
no Tauri, for the timing comparison. Its version is the editor crate's package version: `tauri.conf.json` holds no
`version` key (`docs/design/release.md`, section 1).

## 2. Who owns what (Built; the GPU owner and the platform owner from #324, the rest from #170)

- Tauri (Tao) owns the top-level window and the webview. The window opens at 1280 by 800 and has a minimum of 800 by
  500 (logical), so every control stays reachable; the toolbar wraps rather than clipping a control.
- React owns the layout: the toolbar, the outliner panel, the inspector panel, the two dividers, the collapsed strips
  and an empty element where the viewport goes. Each panel starts 240 CSS px wide and is kept between 180 CSS px and 35%
  of the window's width; the viewport keeps at least 200 CSS px where the window allows, and where it does not the
  panels shrink first. Each divider (6 CSS px) is dragged with the pointer, and is a focusable `role="separator"` that
  ArrowLeft and ArrowRight move by 16 CSS px. Each panel's header has a collapse button; a collapsed panel is a 28 CSS px
  strip holding only a restore button, its divider is hidden, and restoring brings back its width. React reports the
  viewport element's rectangle in physical pixels (CSS pixels times `devicePixelRatio`) to Rust on a resize, a
  display-scale change and after each layout change (a divider step, a collapse, a restore).
- The outliner (`Outliner.tsx`) is a `role="listbox"` of the objects, in authored order; a click selects a row, and
  ArrowUp and ArrowDown step the selection in that order, each press one step. A row of controls at its top holds Add
  brick, Add ball, Duplicate, Delete, Move up and Move down: the last four are disabled with nothing selected, and all
  six until the first `scene` event. F2 or a double click renames a row in place: Enter sends the rename unless the text
  is empty or unchanged; Escape or leaving the field cancels, and while the field is open its keys stop at the field.
  Delete on the focused list deletes the selection. Duplicate, Delete, Move up, Move down, the Delete and F2 keys and a rename's Enter do nothing until the outline on screen answers every number the panels have sent: the press is dropped, not held, and the buttons are not dimmed meanwhile; the rename's field stays open with its text. A number whose command was rejected (a value `set_field` refuses, say) is not waited for, since it never reached the scene. A double click opens its row's field at once: it names the row, not the selection. An empty scene shows the line "The scene holds no object. Add a
  brick or a ball."
- The inspector (`Inspector.tsx`) shows and edits the selected object's fields in four groups, each headed with its unit
  and axes: "Position (m, world axes)": X, Y, Z; "Rotation (degrees, world axes: Z, then X, then Y)": X, Y, Z; "Size
  (m, the object's own axes)": Width, Height, Depth (a brick's half extents doubled; for a ball any of the three sets
  its one diameter); "Launch velocity (m/s, world axes, set at step 0)": X, Y, Z, shown only for an object that has a
  launch. It adds no launch to an object without one. It has no Hue. Every text is sent as it is typed, and Rust alone
  judges it: text that is not a number, one that is not finite, or one out of range is refused, and the scene, its file
  and the viewport stay as they were. The reason and the field's range show in red directly under that field, tied to
  it for a screen reader, until the field is edited again. The ranges: position within 1,000,000 m of zero; size from
  0.01 to 1,000,000 m; rotation X from -90 to 90 degrees, Y and Z from -180 to 180; launch within 1000 m/s of zero along
  each axis. An angle is held to 0.1 degree, and -180 is written 180. While a field has the keyboard, text that names
  Rust's value is left as typed; when it loses the keyboard it shows Rust's value. The fields are disabled while nothing
  is selected.
- The toolbar holds Play, Pause, Step and Reset, present and disabled, each titled "<name>: playback is not built yet",
  and #170's Animate toggle. Disabled controls are dimmed and take no focus. While the outline holds a refusal, the status shows "The scene was not changed: REASON"; a later change to the authored state that is made clears it.
- The platform owner (`o2-platform`, `crates/platform`, #324) owns the viewport's winit window: a child window
  (`WS_CHILD`) of Tauri's window, with no caption or border, made on the render thread by `ViewportWindow::child`, which
  refuses a parent that is gone. Its `SetWindowPos` places it over the React element, above the webview.
- The render thread owns the child window, every Vulkan object, the scene and its selection, and the viewport's input.
  The selection is one object's id or none, owned by the scene on that thread; the outline the panels show is the scene's,
  and React only mirrors it.
- Commands from React reach the render thread as Tauri commands that queue a message for it and never wait on it.
  Eight carry a number from one counter: `select`, `move_selection`, `set_field`, `add_object`, `duplicate_object`,
  `delete_object`, `rename_object` and `move_object`. `toggle_animate`, `set_viewport_rect` and `request_scene` carry
  none. A numbered change is a selection, a step of the selection, an add, a duplicate, a delete, a rename, a move or an
  edit of one field. The scene makes it once, only when its number is above the last one it noted; it notes the number
  whether the authored state takes or refuses the change, and answers every numbered change, one whose number is not
  new included, with one `scene` event. React keeps one counter and one send queue for them, from the outliner and the
  inspector, seeded from the outline's `applied`, which is the last number the scene noted, so Rust receives them in
  number order. The render thread drains its queue each frame. `set_field` takes the field's text, not a number, and names one of
  twelve fields: `x`, `y`, `z`, `rotation_x`, `rotation_y`, `rotation_z`, `width`, `height`, `depth`, `launch_x`,
  `launch_y` and `launch_z`.
- Events from the render thread reach React as two Tauri events: `scene` (the outline, the selection and Animate's
  state; sent on `request_scene`, once for each numbered change (made, refused, or its number not new), after a click in the viewport that changes the selection, and after Animate is toggled) and
  `viewport-focus` (whether the viewport has the keyboard; sent when it changes, and on `request_scene`). The outline
  holds each object's id, name, kind (`brick` or `ball`), its twelve fields (the three launch fields null for an object
  with no launch) and hue, in authored order, with
  `applied` and `refused`: the reason the last change to the authored state was refused, or null once one is made. A selection request, a number that is not new, a viewport click and Animate leave `refused` as it was. Nothing is sent per frame. Until the first
  `scene` event arrives, the panels send `request_scene` again once a second, since a queued request reports no failure
  to deliver its answer.
- Known limit: a click in the viewport carries no number, so until its outline arrives the panels show the old selection; a selection request still waiting in the panels' queue reaches Rust after a viewport click made meanwhile, and then decides the selection.
- Permissions: `crates/editor/capabilities/default.json` grants the window `main` only `core:event:default`, which
  Tauri 2.13 needs before the webview may listen to an event. The app's own commands need no permission while the app
  defines no ACL manifest.
- The GPU owner (`o2-gpu`, `crates/gpu`, #324) is the one owner of the Vulkan loader, the instance, the debug messenger,
  the device and queue, and at most one window with its surface, swapchains and frames. `Gpu<W = Headless>` is made by
  `Gpu::new(GpuOptions { validate, present }, Option<W>)`. With no window it opens a device with no surface, no
  `VK_KHR_swapchain` and no present check, and its frame calls return `GpuError::NoWindow`. With a window it makes the
  surface before it chooses the device, which must present to that surface. Made in parts, a failure destroys the surface
  before the instance and drops the window after its surface.
- The `Gpu` keeps the device for as long as it lives. `close_window()` drops the window and its surface and keeps the
  device, for #46's compute. The shared draw path of #198 is to draw through the same owner (a plan).
- The boundaries (Built). The editor gives `o2-platform` the main window as a `Parent`: its Win32 handle, read on the main
  thread, Copy and Send. `o2-platform` gives `o2-gpu` a `ViewportWindow` as its `PresentWindow` (the HWND, the HINSTANCE
  and the inner size). The `Gpu` holds it, so the `Gpu` is not Send and stays on the render thread, or on the main thread
  under `--standalone`. The editor gives `o2-gpu` its `GpuOptions` and a `Clock`. `o2-gpu` gives the editor `Started` (the
  device, whether present was asked and is in use, the format, how a retired swapchain is freed, and the validation state),
  and `Begun` and `Acquired` (the image's extent and the acquire time).
- The renderer (`o2-renderer`, `crates/renderer`, `forbid`, #324) owns `Extent`, `PixelRect`, `Srgb`, `Quad`, `Sample` and
  `Renderer::draw`. `draw` takes `&mut Gpu`, the `Acquired` and a closure that lays out `Quad`s for the acquired image's
  extent, and gives `Drew { sample, shown }`. `o2-gpu` records the barriers, the background clear, the caller's rectangles
  (each clipped to the render area in `o2-gpu`) and the timestamps, then submits and presents. `present` takes only the
  image the last `begin` acquired, and `begin` refuses while one is pending. The renderer prints nothing.
- Drop order (Built). The GPU owner waits until the device is idle, settles an acquire that was never submitted (an empty
  submit that waits on its semaphore), and waits on every pending present fence. Then it destroys each swapchain (its
  semaphores and image views first), the frames' sync objects and command pool, the surface, the device, the debug
  messenger, the instance and the loader, and drops the window last. The surface goes before the device.
- Swapchains (Built). The current swapchain is always one that Vulkan has not retired, or null, and it is the next
  creation's `oldSwapchain`. While the surface has no size it stays current and unused. A creation call that fails after
  `vkCreateSwapchainKHR` puts that swapchain away, retired where a present of it is pending and destroyed otherwise, and
  leaves null.
- The window contract (Built). `PresentWindow::win32` gives handles only for a live window, which the platform owner
  checks with `IsWindow`, and only while the window's thread and process are still the ones that made it
  (`GetWindowThreadProcessId`, read when it was made), so a recycled handle of another thread's or process's window is
  refused; one of the render thread's own later windows could still recycle it, and the render thread makes one. The GPU owner reads them once, to make the surface, since Vulkan asks for a valid HWND at
  creation only. A window destroyed later leaves its surface lost (`VK_ERROR_SURFACE_LOST_KHR`), a value and not a panic.
  The editor's close hold in `main.rs` keeps the window alive for the run.
- Present fences (Built): where the device offers `VK_EXT_swapchain_maintenance1`, each present carries a fence. It is
  taken as pending after a present that succeeded or returned `ERROR_OUT_OF_DATE_KHR`,
  `ERROR_FULL_SCREEN_EXCLUSIVE_MODE_LOST_EXT` or `ERROR_SURFACE_LOST_KHR`, since the Vulkan specification's
  `vkQueuePresentKHR` says a request rejected with one of those still has its queue operations enqueued, and
  `VkSwapchainPresentFenceInfoKHR` says its fence signals once those queue operations have completed.
- Failure path (Built). Where `vkDeviceWaitIdle` fails at shutdown, or an unsubmitted acquire cannot be settled, nothing
  is destroyed: the swapchains, the frames' command buffers, pools, semaphores and fences, the surface, the device, the
  debug messenger, the instance, the loader and the window are left to process exit. Where only a present fence does not
  signal within its wait (5 s), the frames are destroyed and the rest of that list is left, the unsignalled present fences
  included. A `vkQueueSubmit2` that fails other than for want of memory leaves the frames, and the acquire pending, to
  process exit too. Either way one line on stderr names what is left. `close_window()` does the same, up to the window,
  and once it has left things, the drop waits on nothing.
- Not checked: whether Windows destroys the child window when the render thread that made it ends, before process exit,
  while the surface is still alive.
- Lifetime across threads: the main window's close is held off until the render thread has dropped the child window and
  ended; the main thread joins it at exit. The main thread never waits on the render thread while the child exists,
  since making and destroying a child window sends messages the parent's thread must pump.
- What winit does not do for a child window, and the viewport does through Win32 (`crates/platform/src/window.rs`, in `o2-platform`): give it
  the keyboard (`SetFocus`, on a click in the viewport or a hand-over back), tell it it lost the keyboard (winit sends a
  child no `Focused` event, so the render thread asks `GetFocus` each frame), let go of the mouse capture, and place it
  (`SetWindowPos`).
- Input (`crates/editor/src/input.rs`, `viewport.rs`): a left or right click in the viewport gives it the keyboard. A left
  click also selects the topmost object whose front view covers the cursor's pixel (its turned outline, not the rectangle around it) and whose object the scene still holds, using the projection and surface
  extent of the last frame presented, so a hit stays aligned through a resize, a divider drag and a scale change; a
  click on empty space clears the selection only when the viewport already had the keyboard before that click, so
  returning to the viewport never empties the inspector. A left press while the right button pans picks nothing. Then W,
  A, S and D move the camera, and the wheel zooms about the viewport's centre. Keys typed while the webview has the
  keyboard never reach the viewport, nor its keys the webview.
- Keyboard focus (Built): while the viewport has the keyboard, React draws a 2 CSS px highlight frame around its element.
  Tab, pressed while the viewport has the keyboard, gives the keyboard back to the webview (Tauri's `Webview::set_focus`);
  that request is only queued for the main thread, so if Win32 still names the viewport 500 ms after it
  (`HAND_OVER_GRACE`), the hand-over is taken as failed and the viewport takes the keyboard back. Losing the keyboard, by
  any path (Tab, a click in the webview, Alt-Tab), lets every held W, A, S and D key go and ends a right-button pan, so
  movement stops; regaining it holds nothing until a key goes down again. A key press winit synthesizes when the viewport
  gains the keyboard, and an auto-repeat press, are ignored, so a key held in the panels neither moves the camera nor
  hands the keyboard back when the viewport is clicked; releases count.
- Mouse capture (Built): winit 0.30.13 takes Win32's mouse capture for a window at a button's press and lets it go when
  the last button comes up. When the viewport gives up or loses the keyboard (except a loss first noticed at a mouse
  press, whose capture is that press's own), or a pan ends by Escape or a failed recentre, the viewport also lets go of
  Win32's capture, so a press over the panels reaches them even with a button still down. A right-button pan ends at the
  button's release, and once the viewport no longer holds Win32's capture (checked each frame and at each raw mouse
  motion), so another window taking the mouse stops the panning. The cursor hides during a pan and comes back where the
  button went down.
- `unsafe` (Ruled, 2026-12-19, #324; replaces the 2026-12-16 ruling that `crates/editor` alone holds it): the editor and
  the renderer are `forbid`. `o2-gpu` (`window.rs`, `instance.rs`, `device.rs`, `frame.rs`, `gpu.rs`) and `o2-platform`
  (`window.rs`) set `unsafe_code = "deny"` and lift it module by module with `#![expect]`, never at a crate root, behind
  safe APIs. `lint-rows` holds that (section 8).

## 3. Running it, and the repeatable check (Built; Not checked until Tyler runs it)

The commands, from the repository root:

```text
npm --prefix crates/editor/ui ci
npm --prefix crates/editor/ui run build
cargo run --release -p o2-editor --locked --features custom-protocol -- --present immediate
cargo run --release -p o2-editor --locked --features custom-protocol -- --standalone --size WxH --present immediate
cargo run -p o2-editor --locked -- --version
```

The first two install the UI's packages from its lock and build it into `crates/editor/ui/dist`, which the
`custom-protocol` feature embeds. The third opens the editor; the fourth opens the standalone window, given the size
the editor printed as `viewport WxH`. `--validate` turns on the Khronos validation layer and prints the count of its
errors at exit. The two warnings that the layer is not installed and that `VK_EXT_debug_utils` is not offered come from
`o2-gpu` on stderr, as soon as the instance finds the lack, whether or not the GPU then opens. `--present` takes `fifo` (the default), `mailbox` or `immediate`. `--version`, alone, prints `o2-editor <build version>`
and opens no window; with another argument it is refused with exit 2 (`docs/design/release.md`, section 2). `--empty`, with either window, starts the scene with no object instead of Tower fall. For UI work there is also
`npm --prefix crates/editor/ui run dev`, then `cargo run -p o2-editor` with no feature, which loads the UI from Vite's
dev server on port 5173.

What it prints. At start, first: `version: <build version>` (`docs/design/release.md`, section 2); then `device: <name> (DISCRETE_GPU)`; `present: immediate asked, <mode> in use; format
B8G8R8A8_SRGB`; and which way a retired swapchain is freed: `retired swapchains: destroyed when their present fences
signal (VK_EXT_swapchain_maintenance1)` or `... destroyed after vkDeviceWaitIdle (no VK_EXT_swapchain_maintenance1)`.
Each second: `frames N in 1.00s | interval p50 a p99 b max c ms | cpu p50 .. ms | gpu p50 .. ms | stalls k |
recreates r | viewport WxH | present <mode>`. The interval is from one frame's start to the next; cpu is from acquiring
the image to the present call returning; gpu is the two timestamps around a frame's commands, read two frames later; a
stall is an interval over twice the second's p50 and over 4 ms; `frames` counts drawn frames, and `recreates` counts every
swapchain rebuild since the last line (several between two drawn frames each count), each behind a wait for the device.
Only drawn frames count: with a zero-width viewport the loop wakes every 50 ms, prints no frames, and the next drawn
frame starts no interval. At exit: `run: frames N | interval ... | cpu ... | gpu ... | stalls k | recreates r`, its
p50 and p99 to 10 microseconds, with the last frames' GPU times read at shutdown; with `--validate`,
`validation errors: N`. Failures go to stderr.

The repeatable check (Built, #207; running it is the dev's, in person, tracked in issue #228). Each step, and what to
look for:

1. **Resize.** Resize the window, larger and down to its minimum: the viewport follows its element with no strip of
   webview and no overlap; every control stays reachable; the toolbar wraps.
2. **Dividers.** Drag each divider across and back, and move each with the keyboard (focus it, ArrowLeft and
   ArrowRight): the viewport's edges follow; `viewport WxH` follows.
3. **Collapse.** Collapse each panel and restore it: the panel becomes a strip with a restore button, the viewport grows
   to fill the space, and restoring brings back its width.
4. **Display scale.** Move the window to a monitor of another scale, or change the scale in Windows' settings. The
   viewport still covers exactly its element and `viewport WxH` changes to the new physical size.
5. **Selection.** After each of steps 1 to 4, click each object in the viewport, an overlap included: the object under
   the cursor is selected (the topmost where they overlap), the outliner and inspector show it, and a click on empty
   space clears the selection when the viewport already had the keyboard before that click.
6. **Focus and typing.** Click an inspector field and type "wasd" with the mouse over the viewport: the letters go into
   the field and the camera stays still. Click the viewport and hold W, A, S or D: the view pans, and the highlight frame
   shows. Press Tab: the keyboard returns to the panels, the frame goes, and movement stops. Hold the right button to
   pan, then press Tab, click a field or Alt-Tab: the cursor reappears where the button went down and panning stops; with
   the right button still held after Tab, a left click on an inspector field reaches the field.
7. **Disabled controls.** Play, Pause, Step and Reset are dimmed, show their title on hover, and Tab skips them; the
   inspector's fields are disabled with nothing selected.
8. **Outliner, from an empty scene.** Run with `--empty` added: add a brick and a ball, duplicate the brick, rename the
   copy with F2 and delete the original; after each action the outliner's rows match what the viewport shows.
9. **One object in three places.** Without `--empty`: click a row and the same object is outlined in the viewport and
   shown in the inspector; click an object in the viewport and its row is selected; Move up and Move down move the row
   one place and keep it selected. Then press ArrowDown and Delete at once: the object that was selected before the step is never deleted; the next one goes, or none does.
10. **The inspector's fields.** Without `--empty`: select the ball. Type a new Position X, Rotation Z, Width and Launch
   velocity X: the ball moves and grows at once; its rotation shows in the field alone. Select a brick and type 30 in
   Rotation Z: it is drawn tilted, a click inside the tilted outline selects it, and one in the empty corner beside it
   does not. Type abc, then 2000000, in Position X: each is refused in red under that field, and the brick stays. Type
   12.04 in Rotation Y one key at a time: the text stays while typing and reads 12 when the field is left. Select the
   ball again: it shows the values typed.

Steps 8 to 10 are the dev's, tracked in issue #228.

The timings: run the editor, note `viewport WxH`, then run the standalone window at that size, both with the same
`--present`, and compare their interval, cpu and gpu lines. In the editor, watch `stalls`, `recreates` and the max
while typing in a field, toggling Animate and dragging a divider. Under `--present immediate` the scripted motion
advances one step a frame, 240 frames a turn, so it may look like a blur; under `fifo` it turns once every 240
refreshes.

## 4. Results (Not checked)

Tyler's in-person results go here: the repeatable check's outcome for each step, and the timings on the target card
(AMD Radeon RX 9070 XT), editor against standalone, at the same viewport size, with stalls during panel updates. None
are recorded yet: the workspace (#207) was built and passed `verify`, and no agent opened a window. The screenshot the
issue asks for, and every in-person check, are the dev's, listed in issue #228.

Not checked (#324; the GPU owner, the platform owner and the renderer; Tyler's in person). Both modes, the editor and
`--standalone`, run with `--validate` through a resize and a shutdown, with the validation count recorded: not yet run.
The failure paths (a present fence that does not signal, a `vkDeviceWaitIdle` failure, a swapchain creation that fails,
a resize from no size) are not run on a device and a window.

Rebuild timings (#324, `tools/buildcost.py`, three runs each, medians, on the dev's PC, 2026-12-20, back to back on a
quiet machine, no clock step in the System log). Before the split (a886e48), a line added to `crates/editor/src/gpu.rs`
rebuilt `o2-editor` alone in 4.4 s (4.2-4.7), most of it the editor binary's build and link (3.6 s). After (c15b0aa),
the same line in `crates/renderer/src/lib.rs` takes 4.6 s (4.5-5.0) for the workspace, compiling `o2-renderer` (0.2 s)
and then `o2-editor` (3.5 s), and 0.5 s (0.5-0.5) for `cargo build -p o2-renderer` alone, which compiles and links
nothing else. A line in `crates/gpu/src/lib.rs` takes 5.4 s (5.0-5.7) for the workspace and compiles four crates:
`o2-gpu`, `o2-platform`, `o2-renderer` and `o2-editor`. A line in the shell, `crates/editor/src/main.rs`, takes 4.7 s
before and 4.6 s after. So the split leaves an editor rebuild about where it was, since the editor binary still relinks,
and lets a renderer change be checked on its own in half a second.

## 5. Tower Fall: the editor and a headless runner (Built in part; the rest Proposed)

Built, in the engine crate: the authored state, the live state, the file, Reset from the authored state, and the unit
types (#199); the playback controls and the headless runner, on the engine side (#201). Proposed: what crosses into
React and the editor's own controls, below from "Play", which wait on #213.

Tower Fall (scene 1 of `physics-goal.md`): a brick tower, hit at the base by a heavy ball. Tyler should be able to move
the ball, run the scene, step through the impact and reset to the edited starting position, and a headless run should
reproduce the same experiment.

- **Built (#199): the authored state.** `AuthoredState` (`crates/engine/src/authored.rs`) holds the scene's objects, each
  an `ObjectId` and a body (name, shape, mass, position, rotation, velocity), and a script of inputs, each a step, a target
  object and an action (so far `SetVelocity`). Every change is checked against every rule the state keeps, and a refused
  change is an `Invalid` value that leaves the state as it was. `AuthoredState::tower_fall()` builds Tower fall as objects
  of their own, not as a recipe: 8 rows, row r centred at y = 0.25 + 0.5 r, the bottom row on the ground, which is the
  plane y = 0, every row spanning x from -1.2 to 1.2 m with both ends flush. Rows 0, 2, 4 and 6 hold 3 whole bricks,
  each 0.8 x 0.5 x 0.4 m and 10 kg, at x = -0.8, 0 and 0.8. Rows 1, 3, 5 and 7 hold a half brick, 0.4 x 0.5 x 0.4 m
  and 5 kg, at x = -1.0 and again at x = 1.0, with whole bricks at x = -0.4 and 0.4 between them, so each such row's
  end bricks sit over the bricks below. The bricks are ids 1 to 28, row by row, named `brick r{row} c{column}`, the
  column counted from 0 along +x in its own row. A 0.25 m, 200 kg ball (id 0, named `ball`) rests on the ground, its
  centre 5 m from the tower's nearest face at x = -1.2; one input sets its velocity at step 0 to 12 m/s along +x.
  Tower fall holds 29 objects and runs at 8 substeps. The authored state holds one run setting, `substeps` (below),
  and no time step or step count.
- **Built (#209): remove, place, duplicate.** `AuthoredState::remove(id)` takes an object out with every scripted input
  that targets it, and returns `Removed`: the body, the place it had and the inputs taken, in script order; the next id
  stays, so an id is never reused. `place(id, index)` moves an object to `index` in the order, the others keeping their
  relative order; an index past the last is the last. `duplicate(id)` copies the body, name included, under a new id
  right after the original; no scripted input is copied. A rename is `set_body` with the name changed. A refusal
  (`UnknownObject`, or `NoIdLeft` for `duplicate`) returns an `Invalid` and leaves the state as it was. `ObjectId` is
  written and read by serde as its bare number.
- **Built (#345): joints and the substep count.** `AuthoredState::add_joint` adds a ball joint, and `joints()` lists
  them in order. A joint is refused, as an `Invalid` value that names its place in the list, when an end names an
  object the state does not hold (`JointMissingEnd`), when both ends are one object (`JointOneObject`), or when an
  anchor is not finite (`JointNotFinite`). `set_substeps` refuses a count outside 1 to 256 (`SubstepsOutOfRange`).
  `remove(id)` also takes out every joint with an end on the object, and `Removed` holds them, in list order.
  `duplicate` copies no joint. Load refuses format 1 as it refuses any other format.
- **Built (#210): launch.** `AuthoredState::launch(id)` gives the velocity that the object's last `SetVelocity` input at
  step 0 sets, or none. `set_launch(id, velocity)` changes that one input in place and adds none; it refuses
  `UnknownObject`, `NoLaunch` (the object has no such input) and `InputNotFinite`, each leaving the state as it was. The
  file's format stays 2.
- **Built (#199): the live state.** `LiveState` (`crates/engine/src/live.rs`) holds one body for each object of the
  authored state, under the same id and in the same order. `AuthoredState::start()` makes a run. The live state is never
  edited, only made from the authored state, and it owns its bodies: a change to one run reaches neither another run nor
  the authored state. A run also owns its joints, substep count, kept impulses and thread count, and each body has an
  angular velocity; its contacts are found each step (`rigid-solver.md`, built by #345).
- **Built (#199): the file.** The authored state is saved as JSON with a `format` number, now 2, which adds
  `substeps` and `joints` (#345; `crates/engine/src/authored/file.rs`). Load refuses another format (`LoadError::Format`); a file of the wrong shape,
  which is not JSON, has an unknown field or gives fields by position, with its line and column (`LoadError::Shape`); and
  a file that breaks a rule (`LoadError::Invalid`). Saved text loads back bit for bit.
- **Built (#199): Reset's start.** `LiveState::reset(&authored)` makes the live state again from the authored state it is
  given, so a reset after an edit starts from the latest edit.
- **Built (#199): units and coordinate frames.** `crates/engine/src/units.rs` names the unit and the coordinate frame of
  each value: `Kilograms`, `Metres`, `BodyMetres` (along a body's own axes, before its rotation), `WorldMetres` and
  `WorldMetresPerSecond` (in the world's coordinate frame, where +y is up), and `BodyToWorld` (a body's rotation). Each is
  a zero-cost wrapper with a public `.0`; the saved file holds the plain numbers. Also `WorldDegrees`, a rotation as three angles in degrees: a turn about the
  world's z axis, then the world's x, then the world's y, each by the right-hand rule. `BodyToWorld::from_degrees` and
  `to_degrees` turn between the two, `to_degrees` to 0.1 degree. Angles on that grid whose x is not 90 or -90 come back
  as they were; at 90 or -90 z comes back 0 and y holds the whole turn left.
- **Built (#201): playback.** `Playback` (`crates/engine/src/playback.rs`) plays one run. **Play** makes the run from the
  authored state if none has started, then unpauses. **Pause** holds the run across frames. **Step** makes the run the
  same way if none has started, pauses it, and advances it exactly one step. **Reset** throws the run away; the next
  Play or Step makes it again from the authored state as it then is, so moving the ball and pressing Reset returns the
  scene to the edited start. While a run exists, an edit reaches it only after Reset. A new `Playback` has no run started
  and is paused, which is how the editor's edit mode reads it. The toolbar's buttons are still disabled placeholders:
  wiring them to `Playback` is #213.
- **Built (#201): steps and frames.** A step is one fixed advance of a run, `TIME_STEP` long: 1/60 s, 16 666 667 ns. It
  is the one way a run moves. `Playback::frame(elapsed)` takes one step for each whole `TIME_STEP` of time carried, at
  most `MAX_STEPS_PER_FRAME` (8); a frame owed more drops the whole steps past the cap and keeps the part-step remainder.
  Paused or with no run started, a frame takes none and drops its elapsed time, so Play does not catch up on time spent
  paused. The caller measures `elapsed`; the engine never reads the clock. The state after k steps is the same however
  many frames were drawn on the way.
- **Built (#201): what a step does.** The state at step k is the state after k steps, before step k's inputs apply;
  step 0 is the start. A step applies its pending inputs in the order they were added to the script, so of two on one
  target the later stands; then it advances every body by one step of the rigid solver (`rigid-solver.md`, built by
  #345): gravity, contact, joints and rotation; then it counts the step. A run's equality compares its bodies, step
  count, pending inputs, joints, substep count and kept impulses, and nothing about frames or time. No run setting
  holds `TIME_STEP`; the authored state holds `substeps` and no time step or step count.
- **Built (#201): the headless runner.** `o2-run`, a binary package of its own (`crates/run`, Built #278; Ruled,
  2026-12-19), takes the engine by path and writes Tower fall's authored state
  as `tower-fall`, and writes the scenes `tower [--courses N] [--per-course N]`, `chain [--count N]` and `stack [--count N]`
  (#345). It runs a saved authored state, from a file or from stdin (`-`), for N steps, writing one JSON line
  for each step K in a report list: `{"step":K,"bodies":[{"id","name","position","rotation","velocity","angular_velocity"},...]}`, bodies in
  the file's order. `run` takes `--threads T`, from 1 to 256, 1 where it is not given, and its lines are the same for
  every T. `time FILE --steps N [--threads T]` runs N steps, 1 or more, and writes one JSON line:
  `{"bodies","substeps","threads","steps","median_ms","p99_ms","max_ms","max_contacts"}`, the median, 99th percentile
  and largest time of one step in milliseconds, and the most contact points a step had. `o2-run` reads the clock for
  `time`; the engine reads none. The report of a run gives each body's full state, not a resting position or a checksum.
  A bad argument, a file it
  cannot read or load, or a report step past N writes a line to stderr and nothing to stdout, and exits 2; a failure to
  write its output exits 1. From the repository root: `cargo run -p o2-run -- tower-fall > local/scene.json`,
  then `cargo run -p o2-run -- run local/scene.json --steps 120 --report 0,60,120`. `o2-run --version`,
  alone, prints `o2-run <build version>` and exits 0; with another argument it is a usage failure with exit 2
  (`docs/design/release.md`, section 2). `crates/run/tests/headless.rs` holds that an edited Tower fall run by `o2-run`
  matches it stepped in process, bit for bit, and that what `o2-run` cannot run it refuses, with nothing on stdout.
  It also holds the three scenes, the same lines for 1, 4 and 256 threads, `time`'s line and each refusal's exit code (#345).
- What the editor and the headless runner share: the authored-state file, the code that makes live state from it, and
  the stepping code, with a fixed time step and a step count in place of the clock. The headless runner is that code
  with no window. The editor is the same code with a viewport and an inspector over it. A run is repeatable when
  nothing in the stepping reads the clock, hash order or thread timing, as `AGENTS.md`'s design principles already ask; the spike's scripted motion already advances by frame count, not by the
  clock.
- What crosses into React: the authored fields of what is selected (for Tower Fall, the ball's fields and each brick's
  fields), the play state and step number, and a few summary numbers per second. Never a frame, never the live state of
  every body. At the scale of `physics-goal.md` a reservoir is edited as its authored fields (its bounds, fill level and
  material), never as its particles, so editing it costs the same whatever its count. A reservoir is not built: it is a plan, issue #282.
  The workspace already holds to this: what it sends today is each object's id, name, kind, its twelve fields and hue, the
  selection, Animate's state and the viewport's rectangle.

## 6. The build order (Proposed)

- The issue's question: develop scene editing and repeatable experiments alongside the solver research, not after it.
  The lead's proposal: yes, because most of it does not depend on the solver choice.
- What can proceed independently of the solvers: the authored-state format and its file, built under #199
  (section 5); Play, Pause, Step and Reset over a stepping interface any solver can sit behind, built under #201 on the
  engine side; the headless runner, built under #201, and its repeatability check; the editor shell (Tauri, the viewport,
  the inspector) and its frame statistics; the camera and input.
- What waits on the solvers' builds: bulk material waits on issue #202 first, for the live state's layout of
  particles and grains. The rigid solver's contacts and forces are built (#345; `rigid-solver.md`).
- What the spike means for #46 (the GPU floor), to be weighed when #46 is designed: the GPU owner (`o2-gpu`, built under #324, section 2) owns the window it
  draws to; one thread owns the window, the device and the scene's state; a resize recreates the swapchain behind a
  wait for the device, a stall the timings will show; and whether the card offers `VK_EXT_swapchain_maintenance1`
  decides how a retired swapchain is freed (the run prints which).
- Proposed order: after #46, a scene-and-runner issue (the rest of the authored state, the four controls, the headless runner) before
  the solver lands, so the physics experiments (#77 to #80) can run on it headless. #201 built the engine side of the four
  controls and the headless runner; the editor's wiring to them is #213.

## 7. What `verify` sees (Built)

`verify` builds the crate without the UI (no `custom-protocol` feature) and runs its CPU tests: the scene's tests over an
authored state (the numbered changes made once, the selection by id, the pick for several extents, the start), the
viewport's tests of one outline per request, and the viewport's input rules
(the keyboard flag, the held keys, the right-button capture, the Tab hand-over and its grace, the focus poll), the
statistics and the argument parsing. No test opens a window, and no verify step builds the UI. The Win32 paths are not
reachable by a test. The scene's tests also cover the text each field takes and refuses, and the turned outline and its
pick. The panels still have no test runner.

The crates the editor takes carry tests of their own: `o2-gpu`'s unit tests of the clip (`clip.rs`), of swapchain settling
(`settle`, `retires`) and of the shutdown list (`listed`); `ViewportWindow`'s `!Send` and `!Sync`, as `compile_fail,E0277`
doc tests; and `o2-renderer`'s tests, which build without Tauri, winit or the editor. Verify's `test` step runs them
all with the workspace's, and its doc-test step the two doc tests. The headless device test in
`crates/gpu/src/gpu.rs` is `#[ignore]`d: it opens a device with no window, and it was run by hand on 2026-12-20 on the
target card, where a run with validation on and no window counted 0 validation errors.

`crates/editor/src/scene/props.rs` holds property tests of what `Scene::drawn` yields (issue #246), written with
proptest 1.12.0, a dev-dependency of `crates/editor` alone (its row is in the approved list). They build their scenes from an authored state of four bricks, placed through numbered changes. They run in verify's
`test` step and have no step of their own. They also hold properties over turned bricks: the pixels drawn are those
inside the outline, worked out apart from the drawing, and a pick names the brick whose colour a pixel shows. `crates/engine/tests/remove_place_duplicate.rs` tests the engine's remove,
place and duplicate (section 5).

- **Repeatable**: every property runs under one config: a fixed seed (0x5eed, 24301), 512 cases, proptest's ChaCha
  generator named, and failure persistence off, so a run writes no `proptest-regressions` file. The config refuses
  an environment that would set the case count to 0 or change the generator, so a property run alone refuses it
  too.
- **Replay**: `PROPTEST_RNG_SEED` and `PROPTEST_CASES` replace the seed and the count for one run. The default is
  `PROPTEST_RNG_SEED=24301 PROPTEST_CASES=512 cargo test -p o2-editor --locked props`; in PowerShell, set the two
  `$env:` variables first. Another seed or count is another run of the same properties.
- **Keeping a failure**: a failing run prints its shrunk input as `minimal failing input`. That input is kept as a
  plain `#[test]` beside the properties, its input written as literals and its expected result written out
  independently, so it runs on every seed. Each kept case was seen to fail with its planted fault and to pass
  without it.
- **Bounds**: generated edges stay within 2^14 pixels of the surface's corner and surfaces within 4096 pixels a
  side. Past that, the pixel-to-f32 round trip is no longer exact, and a generator would report false failures.

The version tests (Built, #273 and #278): `crates/editor/src/main.rs` holds `version_is_asked_for_alone`,
`the_start_line_reports_the_shared_build_version`, `tauri_takes_the_app_version_from_the_package` and
`the_release_number_is_written_in_no_file_of_the_editor`. The second holds the start line, `version: ` and the build
version, to `o2_build_info::build_version()` (Ruled, 2026-12-20); the last reads `tauri.conf.json`, `ui/package.json`
and `ui/package-lock.json` through `serde_json`, a dev-dependency of the crate. `crates/editor/tests/version.rs` runs
the built `o2-editor` with `--version` alone, checks that its one line is `o2-editor` and `o2_build_info::build_version()`,
and checks that a stdout which refuses the line gives exit code 1 and no panic. The build script runs Tauri's build
alone. The editor takes `o2-build-info` by path for the build version, which is worked out in `docs/design/release.md`,
section 2, and the engine crate for the authored state (#209).

## 8. Rulings in force (Ruled)

- The `unsafe` rows are held by the `lint-rows` check, `tools/check/lintrows.py`, whose list holds `o2-gpu` and
  `o2-platform` alone, and which refuses an unauthorized lift and one at a crate root (Tyler, 2026-12-19, #324; it
  replaces the 2026-12-16 list that held `crates/editor` alone). Its rule is printed by `python tools/check --list`.
- The workspace's dependency rows (Tyler, 2026-12-20, #324): `tools/check/edges.toml` gives `o2-gpu` no workspace crate,
  `o2-platform` and `o2-renderer` `o2-gpu` alone, and the editor the engine, the GPU owner, the platform owner and the
  renderer; its `[direct]` table limits ash and gpu-allocator to `o2-gpu` and windows-sys to `o2-platform`; its `[reach]`
  row keeps winit to `o2-platform` and `o2-editor`. Held by `crate-edges`.
- Node 24.14.1 and npm 11.14.1 are pinned in `tools/pins.toml` and checked by verify's `pins` step; the UI's packages
  are exact and locked, and `crates/editor/ui/.npmrc` refuses a package published less than seven days ago (Tyler,
  2026-12-16). No verify step builds the UI.
- The outside crates the workspace names are approved in `tools/check/crates.toml`, each with its reason: `tauri` and
  `tauri-build` for the editor, and `windows-sys`, whose reason names the platform owner (Tyler, 2026-12-16; the reason
  as of #324).
- The workspace crates the editor takes by path (`crates/editor/Cargo.toml`) are `o2-engine`, for the authored state
  (#209), `o2-build-info`, for the build version (#278), and `o2-gpu`, `o2-platform` and `o2-renderer` (#324). None
  needs a row in the approved list.
