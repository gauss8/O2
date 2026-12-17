//! The viewport's event loop: its window, the scene, the viewport's input, and one frame each time round.
//!
//! In the editor it runs on a render thread of its own, in a child window of Tauri's main window, and takes
//! the inspector's edits as messages; with `--standalone` it runs on the main thread in a top-level window.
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
use winit::keyboard::{KeyCode, PhysicalKey};
use winit::platform::windows::EventLoopBuilderExtWindows;
use winit::raw_window_handle::Win32WindowHandle;
use winit::window::{Window, WindowId};

use crate::gpu::{self, Begun, Frame, GpuError, Options, Renderer};
use crate::scene::{Extent, PixelRect, Scene, Square};
use crate::stats::{self, Clock, Stats};
use crate::win32;

/// Physical pixels the view moves each frame while a W, A, S or D key is held.
const KEY_STEP: f32 = 8.0;
/// Physical pixels of a pixel-delta wheel event that count as one line.
const PIXELS_PER_LINE: f32 = 100.0;
/// While the surface has no size, how often the loop wakes by itself, to take the inspector's messages; a
/// resize wakes it with its own event.
const IDLE_POLL: Duration = Duration::from_millis(50);

/// What the inspector sends the render thread.
#[derive(Debug)]
pub(crate) enum Message {
    /// Replace the authored square.
    SetSquare(Square),
    /// Turn the scripted motion on or off.
    SetAnimate(bool),
    /// Place the viewport over this rectangle of the main window's client area.
    Place(PixelRect),
    /// Drop the window and the Vulkan objects, and end the event loop.
    Quit,
}

/// Where the viewport's window lives.
pub(crate) enum Host {
    /// A child of the editor's main window, taking the inspector's messages.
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

/// The W, A, S and D keys held down.
#[derive(Clone, Copy, Debug, Default)]
struct Held {
    up: bool,
    left: bool,
    down: bool,
    right: bool,
}

/// The viewport's state on the thread that runs it.
struct Viewport {
    host: Host,
    options: Options,
    renderer: Option<Renderer>,
    scene: Scene,
    clock: Clock,
    stats: Stats,
    held: Held,
    /// While the right button holds the mouse: where the cursor was when it went down, to put it back there.
    capture: Option<PhysicalPosition<f64>>,
    cursor: PhysicalPosition<f64>,
    /// Whether the window has the keyboard. In the editor it is read from Win32 each frame and set when a
    /// click gives the window the keyboard; a `Focused` event, which winit sends to the standalone window,
    /// also sets it.
    focused: bool,
    failure: Option<ViewportError>,
}

/// Runs the viewport until it is told to quit, its window is closed, or it fails; then prints the run's
/// statistics.
///
/// # Errors
///
/// When the event loop, the window or the renderer fails.
pub(crate) fn run(host: Host, options: Options) -> Result<(), ViewportError> {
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
        stats: Stats::new(clock.now()),
        clock,
        held: Held::default(),
        capture: None,
        cursor: PhysicalPosition::new(0.0, 0.0),
        focused: false,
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

    /// Takes every message waiting; `false` once told to quit or once the inspector's side has gone.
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
                Message::SetSquare(square) => self.scene.set_square(square),
                Message::SetAnimate(animate) => self.scene.set_animate(animate),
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

    /// Holds the mouse for panning: hides the cursor and keeps it at the viewport's centre.
    fn begin_capture(&mut self) {
        if self.capture.is_some() {
            return;
        }
        let Some(window) = self.window() else {
            return;
        };
        window.set_cursor_visible(false);
        self.capture = Some(self.cursor);
        self.recentre();
    }

    /// Lets the mouse go: shows the cursor again where the right button went down.
    fn end_capture(&mut self) {
        let Some(restore) = self.capture.take() else {
            return;
        };
        let Some(window) = self.window() else {
            return;
        };
        window.set_cursor_visible(true);
        if let Err(error) = window.set_cursor_position(restore) {
            stats::complain(format_args!("putting the cursor back: {error}"));
        }
    }

    fn recentre(&mut self) {
        let Some(window) = self.window() else {
            return;
        };
        let size = window.inner_size();
        let centre = PhysicalPosition::new(size.width / 2, size.height / 2);
        if let Err(error) = window.set_cursor_position(centre) {
            stats::complain(format_args!("holding the cursor: {error}"));
            self.end_capture();
        }
    }

    /// Notes whether the window has the keyboard. Without it, nothing stays held: no key, and no capture,
    /// however the capture began.
    fn set_focus(&mut self, focused: bool) {
        self.focused = focused;
        if !focused {
            self.held = Held::default();
            self.end_capture();
        }
    }

    /// Gives the window the keyboard; `false` where it could not. In the editor that is a `SetFocus` call,
    /// which winit 0.30.13 never makes, and fails where there is no window. The standalone window is a
    /// top-level one, which gets the keyboard from Windows' own activation on the click.
    fn take_keyboard(&mut self) -> bool {
        if let Host::Standalone { .. } = self.host {
            return true;
        }
        let Some(window) = self.window() else {
            return false;
        };
        match win32::focus(window) {
            Ok(()) => {
                self.focused = true;
                true
            }
            Err(error) => {
                stats::complain(format_args!("giving the viewport the keyboard: {error}"));
                false
            }
        }
    }

    fn mouse(&mut self, button: MouseButton, state: ElementState) {
        match (button, state) {
            (MouseButton::Left, ElementState::Pressed) => {
                self.take_keyboard();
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

    fn key(&mut self, event: &KeyEvent) {
        let pressed = event.state == ElementState::Pressed;
        match event.physical_key {
            PhysicalKey::Code(KeyCode::KeyW) => self.held.up = pressed,
            PhysicalKey::Code(KeyCode::KeyA) => self.held.left = pressed,
            PhysicalKey::Code(KeyCode::KeyS) => self.held.down = pressed,
            PhysicalKey::Code(KeyCode::KeyD) => self.held.right = pressed,
            PhysicalKey::Code(KeyCode::Escape) if pressed => self.end_capture(),
            _ => {}
        }
    }

    /// One time round the loop: messages and focus; then, where an image is acquired, held keys, the
    /// scene's step, the draw and the statistics. A frame that acquires nothing steps nothing and counts
    /// nothing; with no surface, the loop sleeps until an event or `IDLE_POLL`.
    fn frame(&mut self, event_loop: &ActiveEventLoop) {
        if !self.drain() {
            self.stop(event_loop);
            return;
        }
        // A child window gets no `Focused` event, so the editor asks Win32 each frame.
        if let (Host::Editor { .. }, Some(window)) = (&self.host, self.window()) {
            let focused = win32::has_focus(window);
            self.set_focus(focused);
        }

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
        } = self.held;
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
            Ok(sample) => self.stats.record(sample),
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
            WindowEvent::Focused(focused) => self.set_focus(focused),
            WindowEvent::CursorMoved { position, .. } => self.cursor = position,
            WindowEvent::MouseInput { state, button, .. } => self.mouse(button, state),
            WindowEvent::MouseWheel { delta, .. } => {
                let lines = match delta {
                    MouseScrollDelta::LineDelta(_, y) => y,
                    MouseScrollDelta::PixelDelta(position) => position.y as f32 / PIXELS_PER_LINE,
                };
                self.scene.camera_mut().zoom(lines);
            }
            WindowEvent::KeyboardInput { event, .. } => self.key(&event),
            _ => {}
        }
    }

    fn device_event(
        &mut self,
        _event_loop: &ActiveEventLoop,
        _device: DeviceId,
        event: DeviceEvent,
    ) {
        if let (DeviceEvent::MouseMotion { delta: (dx, dy) }, Some(_)) = (event, self.capture) {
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
