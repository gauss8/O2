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

use winit::application::ApplicationHandler;
use winit::dpi::{PhysicalPosition, PhysicalSize};
use winit::error::{EventLoopError, OsError};
use winit::event::{
    DeviceEvent, DeviceId, ElementState, KeyEvent, MouseButton, MouseScrollDelta, WindowEvent,
};
use winit::event_loop::{ActiveEventLoop, ControlFlow, DeviceEvents, EventLoop};
use winit::keyboard::PhysicalKey;
use winit::platform::windows::EventLoopBuilderExtWindows;
use winit::raw_window_handle::Win32WindowHandle;
use winit::window::{Window, WindowId};

use crate::gpu::{self, Begun, Frame, GpuError, Options, Renderer};
use crate::input::{FocusPoll, Held, Input, KeyAction, Stroke};
use crate::scene::{
    Edit, EditNumber, Extent, ObjectId, Outline, Pixel, PixelRect, Scene, SelectionStep,
};
use crate::stats::{self, Clock, Stats};
use crate::win32;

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
    /// Select this object, or nothing.
    Select(Option<ObjectId>),
    /// Move the selection one object along scene order.
    MoveSelection(SelectionStep),
    /// Change one authored field of this object; the edit's number.
    Edit(ObjectId, Edit, EditNumber),
    /// Turn the scripted motion on where it is off, and off where it is on.
    ToggleAnimate,
    /// Place the viewport over this rectangle of the main window's client area.
    Place(PixelRect),
    /// Send the scene's outline once, and whether the viewport has the keyboard.
    RequestScene,
    /// Drop the window and the Vulkan objects, and end the event loop.
    Quit,
}

/// The panels beside the viewport, as the render thread sees them: where its notices go, and how it hands
/// them the keyboard. A notice says whether it reached the panels; one that did not is sent again, as its
/// kind's current state, each frame until one gets through (`Behind`), and nothing else is sent per frame.
/// A failed hand-over of the keyboard is the implementation's to report; the viewport acts on whether the
/// panels took it.
pub(crate) trait Panels {
    /// The scene's outline and selection: on request, after every selection request the scene accepts
    /// (changed or not), after an edit, after a click that changes the selection, and after the scripted
    /// motion is toggled.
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
        parent: Win32WindowHandle,
        inbox: Receiver<Message>,
    },
    /// A top-level window of this size, in physical pixels.
    Standalone { size: Extent },
}

/// Why the viewport stopped early.
#[derive(Debug)]
pub(crate) enum ViewportError {
    EventLoop(EventLoopError),
    Window(OsError),
    Gpu(GpuError),
}

impl fmt::Display for ViewportError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::EventLoop(error) => write!(f, "the event loop failed: {error}"),
            Self::Window(error) => write!(f, "the viewport's window could not be made: {error}"),
            Self::Gpu(error) => write!(f, "{error}"),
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
    options: Options,
    renderer: Option<Renderer>,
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

/// Runs the viewport until it is told to quit, its window is closed, or it fails; then prints the run's
/// statistics. `panels` takes its notices.
///
/// # Errors
///
/// When the event loop, the window or the renderer fails.
pub(crate) fn run(
    host: Host,
    options: Options,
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
        renderer: None,
        scene: Scene::default(),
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
    viewport.close_renderer();
    viewport.stats.summarize();
    if options.validate {
        stats::say(format_args!(
            "validation errors: {}",
            gpu::validation_errors()
        ));
    }
    ran.map_err(ViewportError::EventLoop)?;
    viewport.failure.map_or(Ok(()), Err)
}

impl Viewport {
    /// Drops the window and the Vulkan objects, and ends the event loop.
    fn stop(&mut self, event_loop: &ActiveEventLoop) {
        self.close_renderer();
        event_loop.exit();
    }

    /// Takes the GPU times the renderer has not yet given, then drops it with its window.
    fn close_renderer(&mut self) {
        if let Some(mut renderer) = self.renderer.take() {
            let stats = &mut self.stats;
            if let Err(error) = renderer.read_unread(|gpu| stats.add_gpu(gpu)) {
                stats::complain(format_args!("reading the last GPU times: {error}"));
            }
        }
    }

    fn fail(&mut self, event_loop: &ActiveEventLoop, error: ViewportError) {
        self.failure.get_or_insert(error);
        self.stop(event_loop);
    }

    fn window(&self) -> Option<&Window> {
        self.renderer.as_ref().map(Renderer::window)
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
                // Answered changed or not, so the panels can recover a `scene` event they missed by asking
                // again.
                Message::Select(id) => match self.scene.select(id) {
                    Ok(_) => self.send_scene(),
                    Err(error) => stats::complain(format_args!("dropping a selection: {error}")),
                },
                Message::MoveSelection(step) => {
                    self.scene.move_selection(step);
                    self.send_scene();
                }
                Message::Edit(id, edit, number) => match self.scene.edit(id, edit, number) {
                    Ok(()) => self.send_scene(),
                    Err(error) => stats::complain(format_args!("dropping an edit: {error}")),
                },
                // A listener that has just attached, after a webview reload say, learns both the scene and
                // whether the viewport has the keyboard, which is otherwise sent only when it changes.
                Message::RequestScene => {
                    self.send_scene();
                    self.input.send_focus(self.panels.as_mut());
                }
                // Answered with the outline, whose `animate` is all the panels' toggle shows.
                Message::ToggleAnimate => {
                    self.scene.toggle_animate();
                    self.send_scene();
                }
                Message::Place(rect) => {
                    if let Some(window) = self.window()
                        && let Err(error) = win32::place(window, rect)
                    {
                        stats::complain(format_args!("placing the viewport: {error}"));
                    }
                }
                Message::Quit => return false,
            }
        }
    }

    fn send_scene(&mut self) {
        let sent = self.panels.scene(&self.scene.outline());
        self.scene_behind.sent("scene's outline", sent);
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
            window.set_cursor_visible(false);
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
            && let Err(error) = win32::release_mouse(window)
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
        let holds = win32::holds_mouse(window);
        if let Some(restore) = self.input.mouse_held(holds) {
            self.show_cursor(restore);
        }
    }

    /// Shows the cursor again at `restore`, where a capture began.
    fn show_cursor(&mut self, restore: PhysicalPosition<f64>) {
        let Some(window) = self.window() else {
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
        let Some(window) = self.window() else {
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
        match win32::focus(window) {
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
            // The panels' requests made before this press apply first, so selections apply in the order they
            // were made; and a loss of the keyboard since the last frame is seen before the press asks
            // whether the viewport had it.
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
            let has_keyboard = win32::has_focus(window);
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
        let Some(renderer) = self.renderer.as_mut() else {
            return;
        };
        let acquired = match renderer.begin(&self.clock) {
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

        let Some(renderer) = self.renderer.as_mut() else {
            return;
        };
        let frame = Frame {
            scene: &self.scene,
            clock: &self.clock,
        };
        match renderer.draw(acquired, &frame) {
            Ok(drew) => {
                // A click picks among what was shown, so a frame whose present was rejected is not noted.
                if drew.shown {
                    self.scene.showed(renderer.extent());
                }
                self.stats.record(drew.sample);
            }
            Err(error) => return self.fail(event_loop, ViewportError::Gpu(error)),
        }
        self.stats.report_if_due(self.clock.now());
    }
}

impl ApplicationHandler for Viewport {
    fn resumed(&mut self, event_loop: &ActiveEventLoop) {
        if self.renderer.is_some() || self.failure.is_some() {
            return;
        }
        let attributes = match &self.host {
            Host::Editor { parent, .. } => win32::child_attributes(*parent),
            Host::Standalone { size } => Window::default_attributes()
                .with_title("O2 viewport (standalone)")
                .with_inner_size(PhysicalSize::new(size.width, size.height)),
        };
        let window = match event_loop.create_window(attributes) {
            Ok(window) => window,
            Err(error) => return self.fail(event_loop, ViewportError::Window(error)),
        };
        match Renderer::new(window, self.options) {
            Ok(renderer) => self.renderer = Some(renderer),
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
                if let Some(renderer) = self.renderer.as_mut() {
                    renderer.resize();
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
        if self.renderer.is_some() {
            self.frame(event_loop);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{Behind, Undelivered};

    fn missed() -> Result<(), Undelivered> {
        Err(Undelivered("missed".to_owned()))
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
