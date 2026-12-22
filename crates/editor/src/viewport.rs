//! The viewport's event loop: its window, the scene, the viewport's input, and one frame each time round.
//!
//! In the editor it runs on a render thread of its own, in a child window of Tauri's main window, takes the
//! panels' requests as messages, and tells the panels what changed through the `Panels` it is given; with
//! `--standalone` it runs on the main thread in a top-level window, with panels that drop every notice.
//! The thread that runs it owns the window, the Vulkan objects, the scene and the input. Design:
//! `docs/design/editor.md`.

use std::fmt;
use std::sync::mpsc::{Receiver, TryRecvError};
use std::time::Duration;

use o2_gpu::{Begun, Gpu, GpuError, GpuOptions, Started};
use o2_platform::{Parent, PlatformError, ViewportWindow};
use o2_renderer::{Extent, PixelRect, RenderError, Renderer};
use winit::application::ApplicationHandler;
use winit::dpi::{PhysicalPosition, PhysicalSize};
use winit::error::EventLoopError;
use winit::event::{
    DeviceEvent, DeviceId, ElementState, KeyEvent, MouseButton, MouseScrollDelta, WindowEvent,
};
use winit::event_loop::{ActiveEventLoop, ControlFlow, DeviceEvents, EventLoop};
use winit::keyboard::PhysicalKey;
use winit::platform::windows::EventLoopBuilderExtWindows;
use winit::window::WindowId;

use crate::input::{FocusPoll, Held, Input, KeyAction, Stroke};
use crate::scene::{Change, EditNumber, Outline, Pixel, Refused, Scene, Start};
use crate::stats::{self, Clock, Stats};

/// Physical pixels the view moves each frame while a W, A, S or D key is held.
const KEY_STEP: f32 = 8.0;
/// Physical pixels of a pixel-delta wheel event that count as one line.
const PIXELS_PER_LINE: f32 = 100.0;
/// While the surface has no size, how often the loop wakes by itself, to take the panels' messages; a
/// resize wakes it with its own event.
const IDLE_POLL: Duration = Duration::from_millis(50);

/// What the panels send the render thread.
#[derive(Debug)]
pub(crate) enum Message {
    /// A request for the scene.
    Scene(Request),
    /// Place the viewport over this rectangle of the main window's client area.
    Place(PixelRect),
    /// Send the scene's outline once, and whether the viewport has the keyboard.
    RequestScene,
    /// Drop the window and the Vulkan objects, and end the event loop.
    Quit,
}

/// What the panels ask of the scene.
#[derive(Debug)]
pub(crate) enum Request {
    /// Make this change to the authored state or the selection, once; the change's number.
    Change(Change, EditNumber),
    /// Turn the scripted motion on where it is off, and off where it is on.
    ToggleAnimate,
}

/// The panels beside the viewport, as the render thread sees them: where its notices go, and how it hands
/// them the keyboard. A notice says whether it reached the panels; one that did not is sent again, as its
/// kind's current state, each frame until one gets through (`Behind`), and nothing else is sent per frame.
/// A failed hand-over of the keyboard is the implementation's to report; the viewport acts on whether the
/// panels took it.
pub(crate) trait Panels {
    /// The scene's outline and selection: on request, once after every numbered change, one of the selection
    /// included, made or refused, after a click that changes the selection, and after the scripted motion is
    /// toggled.
    ///
    /// # Errors
    ///
    /// When the notice did not reach the panels.
    fn scene(&mut self, outline: &Outline) -> Result<(), Undelivered>;
    /// Whether the viewport has the keyboard: once for each change, and on request.
    ///
    /// # Errors
    ///
    /// When the notice did not reach the panels.
    fn viewport_focus(&mut self, has_keyboard: bool) -> Result<(), Undelivered>;
    /// Whether there are panels to hand the keyboard to; Tab in the viewport lets it go only where there are.
    fn takes_keyboard(&self) -> bool;
    /// Asks the panels to take the keyboard, which the viewport has let go already; `false` where the asking
    /// failed, so the viewport takes it back.
    fn take_keyboard(&mut self) -> bool;
}

/// Why a notice did not reach the panels.
#[derive(Debug)]
pub(crate) struct Undelivered(pub(crate) String);

impl fmt::Display for Undelivered {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for Undelivered {}

/// Whether the panels are behind on one kind of notice: the last one sent did not reach them, so the
/// viewport sends the kind's current state again each frame until one does.
#[derive(Debug, Default)]
pub(crate) struct Behind {
    behind: bool,
}

impl Behind {
    /// Whether the last notice of this kind did not reach the panels.
    pub(crate) fn is_behind(&self) -> bool {
        self.behind
    }

    /// Notes how a notice of this kind, `what`, went. stderr gets one line when the panels fall behind and
    /// one when they catch up, not one for each notice sent again.
    pub(crate) fn sent(&mut self, what: &str, result: Result<(), Undelivered>) {
        match (&result, self.behind) {
            (Err(error), false) => stats::complain(format_args!(
                "the panels missed the {what}; sending it each frame until they take it: {error}"
            )),
            (Ok(()), true) => stats::complain(format_args!("the panels have the {what} again")),
            _ => {}
        }
        self.behind = result.is_err();
    }
}

/// The standalone run's panels: there are none, so every notice is dropped, and counts as delivered.
pub(crate) struct NoPanels;

impl Panels for NoPanels {
    fn scene(&mut self, _outline: &Outline) -> Result<(), Undelivered> {
        Ok(())
    }

    fn viewport_focus(&mut self, _has_keyboard: bool) -> Result<(), Undelivered> {
        Ok(())
    }

    fn takes_keyboard(&self) -> bool {
        false
    }

    fn take_keyboard(&mut self) -> bool {
        false
    }
}

/// Where the viewport's window lives.
pub(crate) enum Host {
    /// A child of the editor's main window, taking the panels' messages.
    Editor {
        parent: Parent,
        inbox: Receiver<Message>,
    },
    /// A top-level window of this size, in physical pixels.
    Standalone { size: Extent },
}

/// Why the viewport stopped early.
#[derive(Debug)]
pub(crate) enum ViewportError {
    EventLoop(EventLoopError),
    Window(PlatformError),
    Gpu(GpuError),
    Render(RenderError),
}

impl fmt::Display for ViewportError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::EventLoop(error) => write!(f, "the event loop failed: {error}"),
            Self::Window(error) => write!(f, "the viewport's window: {error}"),
            Self::Gpu(error) => write!(f, "{error}"),
            Self::Render(error) => write!(f, "{error}"),
        }
    }
}

impl std::error::Error for ViewportError {}

/// Where a change of the keyboard was seen, which decides whether a loss lets go of Win32's capture of the
/// mouse.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Seen {
    /// At a mouse press, whose own capture winit has taken before the press reached the viewport: it stays.
    AtPress,
    /// Anywhere else: a capture Win32 still gives the viewport is let go.
    Elsewhere,
}

/// The viewport's state on the thread that runs it.
struct Viewport {
    host: Host,
    options: GpuOptions,
    /// The GPU owner, with the viewport's window, from the first `resumed` until the viewport stops.
    gpu: Option<Gpu<ViewportWindow>>,
    renderer: Renderer,
    scene: Scene,
    panels: Box<dyn Panels>,
    /// Whether the panels missed the last outline sent them.
    scene_behind: Behind,
    clock: Clock,
    stats: Stats,
    /// Whether the window has the keyboard, the W, A, S and D keys held, and the right button's capture.
    input: Input,
    /// What the editor's Win32 focus check last saw.
    focus_poll: FocusPoll,
    cursor: PhysicalPosition<f64>,
    failure: Option<ViewportError>,
}

/// Hands the scene one request of the panels, and sends them the one outline that answers it: for a numbered
/// change, of the authored state or the selection, whether it was made, was refused or its number was not
/// new, so the panels learn the last number noted; and for a toggle of the scripted motion, whose `animate`
/// is all the panels' toggle shows. A change that is not made also gets a line on stderr.
fn answer(request: Request, scene: &mut Scene, panels: &mut dyn Panels, behind: &mut Behind) {
    match request {
        Request::Change(change, number) => {
            let selects_only = change.selects_only();
            if let Err(refused) = scene.change(change, number) {
                let what = match refused {
                    Refused::NotNew { .. } => "dropping a change",
                    Refused::Invalid(_) if selects_only => "dropping a selection",
                    Refused::Invalid(_) => "a change was refused",
                };
                stats::complain(format_args!("{what}: {refused}"));
            }
        }
        Request::ToggleAnimate => scene.toggle_animate(),
    }
    send_scene(scene, panels, behind);
}

/// Sends the panels the scene's outline, and notes in `behind` whether it reached them.
fn send_scene(scene: &Scene, panels: &mut dyn Panels, behind: &mut Behind) {
    let sent = panels.scene(&scene.outline());
    behind.sent("scene's outline", sent);
}

/// Runs the viewport until it is told to quit, its window is closed, or it fails; then prints the run's
/// statistics. The scene starts as `start` names, and `panels` takes the viewport's notices.
///
/// # Errors
///
/// When the event loop, the window, the GPU or the renderer fails.
pub(crate) fn run(
    host: Host,
    options: GpuOptions,
    start: Start,
    panels: Box<dyn Panels>,
) -> Result<(), ViewportError> {
    let mut builder = EventLoop::builder();
    if matches!(host, Host::Editor { .. }) {
        // Tao has already set the process's DPI awareness, and the loop runs off the main thread.
        builder.with_any_thread(true).with_dpi_aware(false);
    }
    let event_loop = builder.build().map_err(ViewportError::EventLoop)?;
    // Raw mouse motion reaches a child window's thread only with the input sink on; it is acted on only
    // while the right button holds the mouse.
    event_loop.listen_device_events(DeviceEvents::Always);
    event_loop.set_control_flow(ControlFlow::Poll);

    let clock = Clock::start();
    let mut viewport = Viewport {
        host,
        options,
        gpu: None,
        renderer: Renderer::new(),
        scene: Scene::start(start),
        panels,
        scene_behind: Behind::default(),
        stats: Stats::new(clock.now()),
        clock,
        input: Input::default(),
        focus_poll: FocusPoll::default(),
        cursor: PhysicalPosition::new(0.0, 0.0),
        failure: None,
    };
    let ran = event_loop.run_app(&mut viewport);
    viewport.close_gpu();
    viewport.stats.summarize();
    if options.validate {
        stats::say(format_args!(
            "validation errors: {}",
            o2_gpu::validation_errors()
        ));
    }
    ran.map_err(ViewportError::EventLoop)?;
    viewport.failure.map_or(Ok(()), Err)
}

/// Prints what the GPU found as it opened: the device and how it presents. What `--validate` lacks the GPU owner
/// has said already, on stderr, as it found it.
fn report(started: &Started) {
    stats::say(format_args!(
        "device: {} ({})",
        started.device, started.kind
    ));
    if let Some(present) = &started.present {
        stats::say(format_args!(
            "present: {} asked, {} in use; format {}",
            present.asked.name(),
            present.in_use.name(),
            present.format
        ));
        stats::say(format_args!(
            "retired swapchains: {}",
            if present.present_fences {
                "destroyed when their present fences signal (VK_EXT_swapchain_maintenance1)"
            } else {
                "destroyed after vkDeviceWaitIdle (no VK_EXT_swapchain_maintenance1)"
            }
        ));
    }
}

impl Viewport {
    /// Drops the window and the Vulkan objects, and ends the event loop.
    fn stop(&mut self, event_loop: &ActiveEventLoop) {
        self.close_gpu();
        event_loop.exit();
    }

    /// Takes the GPU times the GPU has not yet given, then drops it with its window.
    fn close_gpu(&mut self) {
        if let Some(mut gpu) = self.gpu.take() {
            let stats = &mut self.stats;
            if let Err(error) = gpu.read_unread(|time| stats.add_gpu(time)) {
                stats::complain(format_args!("reading the last GPU times: {error}"));
            }
        }
    }

    fn fail(&mut self, event_loop: &ActiveEventLoop, error: ViewportError) {
        self.failure.get_or_insert(error);
        self.stop(event_loop);
    }

    fn window(&self) -> Option<&ViewportWindow> {
        self.gpu.as_ref().and_then(Gpu::window)
    }

    /// Takes every message waiting; `false` once told to quit or once the panels' side has gone.
    fn drain(&mut self) -> bool {
        loop {
            let Host::Editor { inbox, .. } = &self.host else {
                return true;
            };
            let message = match inbox.try_recv() {
                Ok(message) => message,
                Err(TryRecvError::Empty) => return true,
                Err(TryRecvError::Disconnected) => return false,
            };
            match message {
                Message::Scene(request) => answer(
                    request,
                    &mut self.scene,
                    self.panels.as_mut(),
                    &mut self.scene_behind,
                ),
                // A listener that has just attached, after a webview reload say, learns both the scene and
                // whether the viewport has the keyboard, which is otherwise sent only when it changes.
                Message::RequestScene => {
                    self.send_scene();
                    self.input.send_focus(self.panels.as_mut());
                }
                Message::Place(rect) => {
                    let PixelRect {
                        x,
                        y,
                        width,
                        height,
                    } = rect;
                    let placed = self.window().map(|window| {
                        window.place(
                            PhysicalPosition::new(x, y),
                            PhysicalSize::new(width, height),
                        )
                    });
                    if let Some(Err(error)) = placed {
                        stats::complain(format_args!("placing the viewport: {error}"));
                    }
                }
                Message::Quit => return false,
            }
        }
    }

    fn send_scene(&mut self) {
        send_scene(&self.scene, self.panels.as_mut(), &mut self.scene_behind);
    }

    /// Sends again each kind of notice the panels missed, as its current state.
    fn catch_up(&mut self) {
        if self.scene_behind.is_behind() {
            self.send_scene();
        }
        self.input.catch_up(self.panels.as_mut());
    }

    /// Holds the mouse for panning: hides the cursor and keeps it at the viewport's centre.
    fn begin_capture(&mut self) {
        if self.window().is_none() || !self.input.begin_capture(self.cursor) {
            return;
        }
        if let Some(window) = self.window() {
            window.window().set_cursor_visible(false);
        }
        self.recentre();
    }

    /// Lets the mouse go as the right button comes up: shows the cursor again where the button went down.
    /// winit 0.30.13 has already let go of Win32's capture of the mouse, unless another button is still down.
    fn end_capture(&mut self) {
        if let Some(restore) = self.input.end_capture() {
            self.show_cursor(restore);
        }
    }

    /// The viewport gave up or lost the keyboard, or a capture ended with the right button still down: lets
    /// go of Win32's capture of the mouse where the viewport holds it, which winit keeps until the last
    /// button comes up, so a press over the panels reaches them; then shows the cursor again at `restore`,
    /// where a capture ended.
    fn let_go(&mut self, restore: Option<PhysicalPosition<f64>>) {
        if let Some(window) = self.window()
            && let Err(error) = window.release_mouse()
        {
            stats::complain(format_args!("letting go of the mouse: {error}"));
        }
        if let Some(restore) = restore {
            self.show_cursor(restore);
        }
    }

    /// Ends a capture whose hold on the mouse another window has taken, as the right button's release
    /// would, so motion no longer pans; asked during a capture before a raw motion pans, and each frame.
    /// winit 0.30.13 takes the hold in its `WM_RBUTTONDOWN` arm before it sends the press that begins the
    /// capture here, so a capture holds the mouse from its start.
    fn check_mouse(&mut self) {
        if !self.input.capturing() {
            return;
        }
        let Some(window) = self.window() else {
            return;
        };
        let holds = window.holds_mouse();
        if let Some(restore) = self.input.mouse_held(holds) {
            self.show_cursor(restore);
        }
    }

    /// Shows the cursor again at `restore`, where a capture began.
    fn show_cursor(&mut self, restore: PhysicalPosition<f64>) {
        let Some(window) = self.window().map(ViewportWindow::window) else {
            return;
        };
        window.set_cursor_visible(true);
        match window.set_cursor_position(restore) {
            // A press before the next `CursorMoved` picks where the cursor now is.
            Ok(()) => self.cursor = restore,
            Err(error) => stats::complain(format_args!("putting the cursor back: {error}")),
        }
    }

    fn recentre(&mut self) {
        let Some(window) = self.window().map(ViewportWindow::window) else {
            return;
        };
        let size = window.inner_size();
        let centre = PhysicalPosition::new(size.width / 2, size.height / 2);
        match window.set_cursor_position(centre) {
            Ok(()) => self.cursor = centre.cast(),
            Err(error) => {
                stats::complain(format_args!("holding the cursor: {error}"));
                let restore = self.input.end_capture();
                self.let_go(restore);
            }
        }
    }

    /// Notes whether the window has the keyboard, through `Input::set_keyboard`, the one writer of that flag,
    /// `seen` where the change was seen. Where the window lost it, lets go of the mouse; at a press, only
    /// shows the cursor again where that ended a capture, since Win32's capture then is the press's own.
    fn set_focus(&mut self, focused: bool, seen: Seen) {
        let restore = self.input.set_keyboard(focused, self.panels.as_mut());
        match (focused, seen) {
            (true, _) => {}
            (false, Seen::AtPress) => {
                if let Some(restore) = restore {
                    self.show_cursor(restore);
                }
            }
            (false, Seen::Elsewhere) => self.let_go(restore),
        }
    }

    /// Gives the window the keyboard; `false` where it could not. In the editor that is a `SetFocus` call,
    /// which winit 0.30.13 never makes, and fails where there is no window. The standalone window is a
    /// top-level one, which gets the keyboard from Windows' own activation on the click, so it is noted as
    /// having it.
    fn take_keyboard(&mut self) -> bool {
        if let Host::Standalone { .. } = self.host {
            self.set_focus(true, Seen::AtPress);
            return true;
        }
        let Some(window) = self.window() else {
            return false;
        };
        match window.focus() {
            Ok(()) => {
                self.focus_poll.took();
                self.set_focus(true, Seen::AtPress);
                true
            }
            Err(error) => {
                stats::complain(format_args!("giving the viewport the keyboard: {error}"));
                false
            }
        }
    }

    fn mouse(&mut self, event_loop: &ActiveEventLoop, button: MouseButton, state: ElementState) {
        if state == ElementState::Pressed {
            // The panels' requests that reached this thread before this press apply first, so selections
            // apply in the order they reach it; and a loss of the keyboard since the last frame is seen
            // before the press asks whether the viewport had it.
            if !self.drain() {
                self.stop(event_loop);
                return;
            }
            self.poll_focus(Seen::AtPress);
        }
        match (button, state) {
            (MouseButton::Left, ElementState::Pressed) => {
                let had_keyboard = self.input.has_keyboard();
                self.take_keyboard();
                // While the right button holds the mouse the cursor is hidden and held at the centre, so no
                // pixel the user can see is under it.
                if !self.input.capturing() {
                    self.pick(had_keyboard);
                }
            }
            // The capture needs the keyboard, so Escape and the loss of focus can end it.
            (MouseButton::Right, ElementState::Pressed) => {
                if self.take_keyboard() {
                    self.begin_capture();
                }
            }
            (MouseButton::Right, ElementState::Released) => self.end_capture(),
            _ => {}
        }
    }

    /// Selects what the last shown frame, the last whose present was not rejected, drew under the cursor;
    /// where it drew nothing there, clears the selection only where `had_keyboard`, whether the viewport had
    /// the keyboard before this click.
    fn pick(&mut self, had_keyboard: bool) {
        // The cursor's position is in physical pixels from the window's top-left corner; flooring it names
        // the pixel it is over.
        let pixel = Pixel {
            x: self.cursor.x.floor() as i32,
            y: self.cursor.y.floor() as i32,
        };
        if self.scene.click(pixel, had_keyboard) {
            self.send_scene();
        }
    }

    fn key(&mut self, event: &KeyEvent, is_synthetic: bool) {
        // A gain or a loss of the keyboard since the last frame is noted before the key asks whether the
        // viewport has it.
        self.poll_focus(Seen::Elsewhere);
        let PhysicalKey::Code(key) = event.physical_key else {
            return;
        };
        let stroke = Stroke {
            key,
            pressed: event.state == ElementState::Pressed,
            repeat: event.repeat,
            synthetic: is_synthetic,
        };
        match self.input.key(stroke, self.panels.as_mut()) {
            KeyAction::Nothing => {}
            KeyAction::Release(restore) => self.let_go(Some(restore)),
            KeyAction::HandedOver(restore) => {
                self.focus_poll.handed_over(self.clock.now());
                self.let_go(restore);
            }
        }
    }

    /// A child window gets no `Focused` event, so the editor asks Win32 whether the viewport has the keyboard,
    /// and notes the change `FocusPoll::saw` gives: each frame, at each key, at each mouse press, and at each
    /// raw mouse motion during a capture; `seen` says whether the change was seen at a press.
    fn poll_focus(&mut self, seen: Seen) {
        if let (Host::Editor { .. }, Some(window)) = (&self.host, self.window()) {
            let has_keyboard = window.has_focus();
            if let Some(focused) = self.focus_poll.saw(has_keyboard, self.clock.now()) {
                self.set_focus(focused, seen);
            }
        }
    }

    /// One time round the loop: messages, focus, a capture's hold on the mouse and the notices the panels
    /// missed; then, where an image is acquired, held keys, the scene's step, the draw and the statistics.
    /// A frame that acquires nothing steps nothing and counts nothing; with no surface, the loop sleeps
    /// until an event or `IDLE_POLL`.
    fn frame(&mut self, event_loop: &ActiveEventLoop) {
        if !self.drain() {
            self.stop(event_loop);
            return;
        }
        self.poll_focus(Seen::Elsewhere);
        self.check_mouse();
        self.catch_up();

        let start = self.clock.now();
        let Some(gpu) = self.gpu.as_mut() else {
            return;
        };
        let acquired = match gpu.begin(&self.clock) {
            Ok(Begun::Acquired(acquired)) => acquired,
            Ok(Begun::Retry) => return,
            Ok(Begun::NoSurface) => {
                self.stats.pause();
                event_loop.set_control_flow(ControlFlow::wait_duration(IDLE_POLL));
                return;
            }
            Err(error) => return self.fail(event_loop, ViewportError::Gpu(error)),
        };
        event_loop.set_control_flow(ControlFlow::Poll);
        self.stats.frame_started(start);

        let Held {
            up,
            left,
            down,
            right,
        } = self.input.held();
        let axis = |minus: bool, plus: bool| {
            KEY_STEP * (f32::from(u8::from(plus)) - f32::from(u8::from(minus)))
        };
        self.scene
            .camera_mut()
            .move_view(axis(left, right), axis(up, down));
        self.scene.step();

        let Some(gpu) = self.gpu.as_mut() else {
            return;
        };
        let scene = &self.scene;
        let drawn = self
            .renderer
            .draw(gpu, acquired, |extent| scene.drawn(extent), &self.clock);
        match drawn {
            Ok(drew) => {
                // A click picks among what was shown, so a frame whose present was rejected is not noted; the
                // quads were laid out for the sample's extent, the acquired image's.
                if drew.shown {
                    self.scene.showed(drew.sample.extent);
                }
                self.stats.record(drew.sample);
            }
            Err(error) => return self.fail(event_loop, ViewportError::Render(error)),
        }
        self.stats.report_if_due(self.clock.now());
    }
}

impl ApplicationHandler for Viewport {
    fn resumed(&mut self, event_loop: &ActiveEventLoop) {
        if self.gpu.is_some() || self.failure.is_some() {
            return;
        }
        let window = match &self.host {
            Host::Editor { parent, .. } => ViewportWindow::child(event_loop, *parent),
            Host::Standalone { size } => {
                ViewportWindow::top_level(event_loop, PhysicalSize::new(size.width, size.height))
            }
        };
        let window = match window {
            Ok(window) => window,
            Err(error) => return self.fail(event_loop, ViewportError::Window(error)),
        };
        match Gpu::new(self.options, Some(window)) {
            Ok(gpu) => {
                report(gpu.started());
                self.gpu = Some(gpu);
            }
            Err(error) => self.fail(event_loop, ViewportError::Gpu(error)),
        }
    }

    fn window_event(
        &mut self,
        event_loop: &ActiveEventLoop,
        _window: WindowId,
        event: WindowEvent,
    ) {
        match event {
            WindowEvent::CloseRequested => self.stop(event_loop),
            WindowEvent::Resized(_) => {
                if let Some(gpu) = self.gpu.as_mut() {
                    gpu.resize();
                }
            }
            WindowEvent::Focused(focused) => self.set_focus(focused, Seen::Elsewhere),
            WindowEvent::CursorMoved { position, .. } => self.cursor = position,
            WindowEvent::MouseInput { state, button, .. } => self.mouse(event_loop, button, state),
            WindowEvent::MouseWheel { delta, .. } => {
                let lines = match delta {
                    MouseScrollDelta::LineDelta(_, y) => y,
                    MouseScrollDelta::PixelDelta(position) => position.y as f32 / PIXELS_PER_LINE,
                };
                self.scene.camera_mut().zoom(lines);
            }
            WindowEvent::KeyboardInput {
                event,
                is_synthetic,
                ..
            } => self.key(&event, is_synthetic),
            _ => {}
        }
    }

    fn device_event(
        &mut self,
        _event_loop: &ActiveEventLoop,
        _device: DeviceId,
        event: DeviceEvent,
    ) {
        let DeviceEvent::MouseMotion { delta: (dx, dy) } = event else {
            return;
        };
        if !self.input.capturing() {
            return;
        }
        // Raw motion reaches this thread whoever has the keyboard or the mouse, so a loss of either since the
        // last frame ends the capture before the motion can pan or move the cursor.
        self.poll_focus(Seen::Elsewhere);
        self.check_mouse();
        if self.input.capturing() {
            // The content follows the mouse, so the view moves the other way.
            self.scene.camera_mut().move_view(-dx as f32, -dy as f32);
            self.recentre();
        }
    }

    fn about_to_wait(&mut self, event_loop: &ActiveEventLoop) {
        if self.gpu.is_some() {
            self.frame(event_loop);
        }
    }
}

#[cfg(test)]
mod tests {
    use o2_engine::ObjectId;
    use serde_json::{Value, json};

    use super::{Behind, Panels, Request, Undelivered, answer, send_scene};
    use crate::scene::{Change, Edit, EditNumber, Field, Kind, Outline, Scene, Start, Toward};

    fn missed() -> Result<(), Undelivered> {
        Err(Undelivered("missed".to_owned()))
    }

    /// Panels that keep each outline that reaches them, as the `scene` event would carry it; the next
    /// `misses` outlines do not reach them.
    #[derive(Default)]
    struct Kept {
        outlines: Vec<Value>,
        misses: usize,
    }

    impl Panels for Kept {
        fn scene(&mut self, outline: &Outline) -> Result<(), Undelivered> {
            if self.misses > 0 {
                self.misses -= 1;
                return missed();
            }
            self.outlines.push(serde_json::to_value(outline).unwrap());
            Ok(())
        }

        fn viewport_focus(&mut self, _has_keyboard: bool) -> Result<(), Undelivered> {
            Ok(())
        }

        fn takes_keyboard(&self) -> bool {
            true
        }

        fn take_keyboard(&mut self) -> bool {
            true
        }
    }

    /// A scene, the panels that mirror it, and whether they are behind.
    struct Told {
        scene: Scene,
        panels: Kept,
        behind: Behind,
    }

    impl Told {
        fn new(start: Start) -> Self {
            Self {
                scene: Scene::start(start),
                panels: Kept::default(),
                behind: Behind::default(),
            }
        }

        /// Hands the scene `request`, and returns the outlines the panels were sent for it.
        fn ask(&mut self, request: Request) -> Vec<Value> {
            let before = self.panels.outlines.len();
            answer(request, &mut self.scene, &mut self.panels, &mut self.behind);
            self.panels.outlines[before..].to_vec()
        }

        /// Asks for `change` under `number`, and returns the one outline the panels were sent for it.
        fn change(&mut self, change: Change, number: u64) -> Value {
            let sent = self.ask(Request::Change(change, edit_number(number)));
            let [outline] = sent.as_slice() else {
                panic!("{} outlines were sent, not one", sent.len())
            };
            outline.clone()
        }
    }

    /// The number as a command's argument gives it.
    fn edit_number(number: u64) -> EditNumber {
        serde_json::from_value(json!(number)).unwrap()
    }

    /// The outline's list: each object's id and name, in order.
    fn listed(outline: &Value) -> Vec<(u64, String)> {
        let objects = outline["objects"].as_array().unwrap();
        objects
            .iter()
            .map(|object| {
                let id = object["id"].as_u64().unwrap();
                (id, object["name"].as_str().unwrap().to_owned())
            })
            .collect()
    }

    fn list(objects: &[(u64, &str)]) -> Vec<(u64, String)> {
        objects
            .iter()
            .map(|(id, name)| (*id, (*name).to_owned()))
            .collect()
    }

    #[test]
    fn each_action_from_an_empty_scene_is_answered_with_one_outline_that_lists_the_scene() {
        let mut told = Told::new(Start::Empty);

        let outline = told.change(Change::Add(Kind::Brick), 1);
        assert_eq!(listed(&outline), list(&[(0, "brick")]));
        assert_eq!(outline["selected"], json!(0));
        assert_eq!(outline["objects"][0]["kind"], json!("brick"));

        let outline = told.change(Change::Add(Kind::Ball), 2);
        assert_eq!(listed(&outline), list(&[(0, "brick"), (1, "ball")]));
        assert_eq!(outline["selected"], json!(1));
        assert_eq!(outline["objects"][1]["kind"], json!("ball"));

        let outline = told.change(Change::Duplicate(ObjectId(0)), 3);
        assert_eq!(
            listed(&outline),
            list(&[(0, "brick"), (2, "brick"), (1, "ball")])
        );
        assert_eq!(outline["selected"], json!(2));

        let outline = told.change(Change::Rename(ObjectId(2), "keystone".to_owned()), 4);
        assert_eq!(
            listed(&outline),
            list(&[(0, "brick"), (2, "keystone"), (1, "ball")])
        );
        assert_eq!(outline["selected"], json!(2));

        let outline = told.change(Change::Delete(ObjectId(0)), 5);
        assert_eq!(listed(&outline), list(&[(2, "keystone"), (1, "ball")]));
        assert_eq!(outline["selected"], json!(2));
        assert_eq!(outline["applied"], json!(5));

        // Each outline sent is the scene's own, so the list and the Rust scene agree.
        assert_eq!(told.panels.outlines.len(), 5);
        assert_eq!(outline, serde_json::to_value(told.scene.outline()).unwrap());
    }

    #[test]
    fn a_change_made_refused_or_delivered_again_is_answered_with_one_outline() {
        let mut told = Told::new(Start::Empty);
        let made = told.change(Change::Add(Kind::Brick), 1);
        assert_eq!(listed(&made), list(&[(0, "brick")]));
        assert_eq!(made["applied"], json!(1));

        // The same message again: one outline, of a scene the second delivery did not change.
        let again = told.change(Change::Add(Kind::Brick), 1);
        assert_eq!(again, made);

        // A change that names an object the scene does not hold: one outline, which carries its number.
        let refused = told.change(Change::Delete(ObjectId(7)), 2);
        assert_eq!(listed(&refused), listed(&made));
        assert_eq!(refused["selected"], made["selected"]);
        assert_eq!(refused["applied"], json!(2));

        // The next number is made.
        let x = Edit::parse(Field::X, "1.5").unwrap();
        let edited = told.change(Change::Edit(ObjectId(0), x), 3);
        assert_eq!(edited["objects"][0]["x"], json!(1.5));
        assert_eq!(edited["applied"], json!(3));

        let moved = told.change(Change::Move(ObjectId(0), Toward::Next), 4);
        assert_eq!(listed(&moved), listed(&made));
        assert_eq!(told.panels.outlines.len(), 5);
    }

    /// `outline` as it is once the scene has noted `number` and nothing else in it has changed.
    fn noting(outline: &Value, number: u64) -> Value {
        let mut noted = outline.clone();
        noted["applied"] = json!(number);
        noted
    }

    #[test]
    fn a_selection_request_is_answered_with_one_outline_that_carries_its_number() {
        // Tower fall holds ids 0 to 28.
        let (first, last) = (ObjectId(0), ObjectId(28));
        let mut told = Told::new(Start::TowerFall);
        let mut expected = told.change(Change::Select(Some(first)), 1);
        assert_eq!(expected["selected"], json!(0));
        assert_eq!(expected["applied"], json!(1));

        // The object already selected, and a step past the first.
        let again = told.change(Change::Select(Some(first)), 2);
        assert_eq!(again, noting(&expected, 2));
        let at_first = told.change(Change::Step(Toward::Previous), 3);
        assert_eq!(at_first, noting(&expected, 3));

        let stepped = told.change(Change::Step(Toward::Next), 4);
        expected["selected"] = json!(1);
        assert_eq!(stepped, noting(&expected, 4));

        // A step past the last.
        let to_last = told.change(Change::Select(Some(last)), 5);
        expected["selected"] = json!(28);
        assert_eq!(to_last, noting(&expected, 5));
        let at_last = told.change(Change::Step(Toward::Next), 6);
        assert_eq!(at_last, noting(&expected, 6));

        let cleared = told.change(Change::Select(None), 7);
        expected["selected"] = Value::Null;
        assert_eq!(cleared, noting(&expected, 7));
    }

    #[test]
    fn a_selection_the_scene_refuses_is_answered_with_one_outline_that_carries_its_number() {
        let mut told = Told::new(Start::TowerFall);
        told.change(Change::Select(Some(ObjectId(3))), 1);
        told.change(Change::Delete(ObjectId(40)), 2);
        let before = told.ask(Request::ToggleAnimate).remove(0);
        assert_eq!(before["selected"], json!(3));
        assert_eq!(before["animate"], json!(true));
        assert_eq!(before["refused"], json!("no object has id 40"));

        // Tower fall holds ids 0 to 28.
        let refused = told.change(Change::Select(Some(ObjectId(29))), 3);
        assert_eq!(refused, noting(&before, 3));
    }

    #[test]
    fn a_toggle_of_the_motion_is_answered_with_one_outline() {
        let mut told = Told::new(Start::TowerFall);
        let toggled = told.ask(Request::ToggleAnimate);
        assert_eq!(toggled.len(), 1);
        assert_eq!(toggled[0]["animate"], json!(true));
    }

    #[test]
    fn a_step_of_the_selection_in_an_empty_scene_is_answered_with_one_outline_of_no_selection() {
        let mut told = Told::new(Start::Empty);
        for (toward, number) in [(Toward::Next, 1), (Toward::Previous, 2)] {
            let sent = told.change(Change::Step(toward), number);
            assert_eq!(sent["selected"], Value::Null);
            assert_eq!(sent["objects"], json!([]));
            assert_eq!(sent["applied"], json!(number));
        }
    }

    #[test]
    fn a_selection_request_whose_number_is_not_new_is_answered_with_one_outline_as_before() {
        let mut told = Told::new(Start::TowerFall);
        told.change(Change::Select(Some(ObjectId(3))), 4);
        let before = told.change(Change::Step(Toward::Next), 5);
        assert_eq!(before["selected"], json!(4));

        // The same step again, and a selection sent before it.
        assert_eq!(told.change(Change::Step(Toward::Next), 5), before);
        let late = told.change(Change::Select(Some(ObjectId(0))), 3);
        assert_eq!(late, before);

        let next = told.change(Change::Step(Toward::Next), 6);
        assert_eq!(next["selected"], json!(5));
        assert_eq!(next["applied"], json!(6));
    }

    #[test]
    fn selections_and_changes_take_effect_in_the_order_of_their_numbers() {
        let a = ObjectId(3);
        // Tower fall holds ids 0 to 28, so an added object is 29.
        let mut told = Told::new(Start::TowerFall);
        told.change(Change::Select(Some(a)), 1);
        let added = told.change(Change::Add(Kind::Brick), 2);
        assert_eq!(added["selected"], json!(29));

        let mut told = Told::new(Start::TowerFall);
        told.change(Change::Add(Kind::Brick), 1);
        let selected = told.change(Change::Select(Some(a)), 2);
        assert_eq!(selected["selected"], json!(3));
    }

    #[test]
    fn a_delete_of_the_object_a_steps_outline_shows_leaves_the_one_selected_before_it() {
        let mut told = Told::new(Start::TowerFall);
        let before = told.change(Change::Select(Some(ObjectId(3))), 1);
        let stepped = told.change(Change::Step(Toward::Next), 2);
        let shown: ObjectId = serde_json::from_value(stepped["selected"].clone()).unwrap();
        assert_eq!(shown, ObjectId(4));

        let deleted = told.change(Change::Delete(shown), 3);
        let mut kept = listed(&before);
        kept.retain(|(id, _)| *id != 4);
        assert_eq!(listed(&deleted), kept);
        assert!(kept.iter().any(|(id, _)| *id == 3));
        assert_eq!(deleted["selected"], Value::Null);
    }

    #[test]
    fn a_refused_change_leaves_its_reason_in_the_outlines_until_a_change_is_made() {
        let gone = ObjectId(40);
        for refused in [Change::Delete(gone), Change::Duplicate(gone)] {
            let mut told = Told::new(Start::TowerFall);
            let mut expected = told.change(Change::Select(Some(ObjectId(3))), 1);
            assert_eq!(expected["refused"], Value::Null);

            let sent = told.change(refused, 2);
            expected["refused"] = json!("no object has id 40");
            assert_eq!(sent, noting(&expected, 2));
            // An outline sent again, as after a missed one, still holds it.
            send_scene(&told.scene, &mut told.panels, &mut told.behind);
            assert_eq!(told.panels.outlines.last(), Some(&sent));

            let made = told.change(Change::Rename(ObjectId(3), "keystone".to_owned()), 3);
            assert_eq!(made["refused"], Value::Null);
        }
    }

    #[test]
    fn an_outline_the_panels_miss_leaves_them_behind_until_one_reaches_them() {
        let mut told = Told::new(Start::Empty);
        told.panels.misses = 1;
        let sent = told.ask(Request::Change(Change::Add(Kind::Ball), edit_number(1)));
        assert!(sent.is_empty());
        assert!(told.behind.is_behind());
        // The change was made once all the same; the outline sent again carries it.
        send_scene(&told.scene, &mut told.panels, &mut told.behind);
        assert!(!told.behind.is_behind());
        assert_eq!(listed(&told.panels.outlines[0]), list(&[(0, "ball")]));
        assert_eq!(told.panels.outlines[0]["applied"], json!(1));
    }

    #[test]
    fn the_panels_are_behind_from_a_missed_notice_until_one_reaches_them() {
        let mut behind = Behind::default();
        assert!(!behind.is_behind());
        behind.sent("outline", Ok(()));
        assert!(!behind.is_behind());
        behind.sent("outline", missed());
        assert!(behind.is_behind());
        behind.sent("outline", missed());
        assert!(behind.is_behind());
        behind.sent("outline", Ok(()));
        assert!(!behind.is_behind());
    }
}
