//! The viewport's window: a winit window, made as a child of the editor's main window (winit parents it through
//! its unsafe `with_parent_window`) or as a top-level one, and the Win32 calls winit does not make: giving it the
//! keyboard, asking whether it has it, asking whether it holds the mouse, letting go of the mouse before a button
//! comes up, and placing it over the viewport element the React layout holds between its panels.
//!
//! winit never calls `SetFocus`, so a child window gets no keyboard by itself, and it sends no `Focused` event for
//! one. Design: `docs/design/editor.md`.
#![expect(
    unsafe_code,
    reason = "with_parent_window, the Win32 calls below and the GPU owner's PresentWindow; each is one unsafe block or impl behind a safe API"
)]

use std::marker::PhantomData;
use std::{fmt, io};

use o2_gpu::{PresentWindow, Win32Window};
use windows_sys::Win32::Foundation::HWND;
use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
    GetCapture, GetFocus, ReleaseCapture, SetFocus,
};
use windows_sys::Win32::UI::WindowsAndMessaging::{
    GetWindowThreadProcessId, HWND_TOP, IsWindow, SWP_NOACTIVATE, SWP_SHOWWINDOW, SetWindowPos,
};
use winit::dpi::{PhysicalPosition, PhysicalSize};
use winit::error::OsError;
use winit::event_loop::ActiveEventLoop;
use winit::raw_window_handle::{HandleError, HasWindowHandle, RawWindowHandle, Win32WindowHandle};
use winit::window::{Window, WindowAttributes};

/// Why a window or a Win32 step failed.
#[derive(Debug)]
pub enum PlatformError {
    /// winit could not make the window.
    Os(OsError),
    /// The parent window was gone when the child was to be made.
    ParentGone,
    /// The window gave no handle.
    Handle(HandleError),
    /// The window's handle is not a Win32 one.
    NotWin32,
    /// The window's handle carries no HINSTANCE.
    NoHinstance,
    /// A Win32 call failed, with the error it left.
    Call {
        /// The call, by its Win32 name.
        call: &'static str,
        /// The error it left.
        error: io::Error,
    },
}

impl fmt::Display for PlatformError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Os(error) => write!(f, "the window could not be made: {error}"),
            Self::ParentGone => {
                f.write_str("the parent window was gone before the child could be made")
            }
            Self::Handle(error) => write!(f, "the window gave no handle: {error}"),
            Self::NotWin32 => f.write_str("the window's handle is not a Win32 one"),
            Self::NoHinstance => f.write_str("the window's handle carries no HINSTANCE"),
            Self::Call { call, error } => write!(f, "{call} failed: {error}"),
        }
    }
}

impl std::error::Error for PlatformError {}

/// Whether `hwnd` names a window now.
fn is_window(hwnd: HWND) -> bool {
    // SAFETY: IsWindow takes any value and only reads whether it names a window.
    unsafe { IsWindow(hwnd) != 0 }
}

/// The thread and the process that made the window `hwnd` names; `None` where it names none.
fn maker_of(hwnd: HWND) -> Option<(u32, u32)> {
    let mut process = 0;
    // SAFETY: `process` is a u32 the call writes, alive for the call; any HWND may be passed, and one that names
    // no window gives a thread of 0.
    let thread = unsafe { GetWindowThreadProcessId(hwnd, &mut process) };
    (thread != 0).then_some((thread, process))
}

/// The Win32 handle of `window`. A winit window gives it only on the thread that runs its event loop.
fn handle_of(window: &impl HasWindowHandle) -> Result<Win32WindowHandle, PlatformError> {
    match window
        .window_handle()
        .map_err(PlatformError::Handle)?
        .as_raw()
    {
        RawWindowHandle::Win32(handle) => Ok(handle),
        _ => Err(PlatformError::NotWin32),
    }
}

/// The editor's main window, as the parent of the viewport's: its Win32 handle, read on the main thread, which
/// may be sent to the render thread that makes the child.
#[derive(Clone, Copy, Debug)]
pub struct Parent(Win32WindowHandle);

impl Parent {
    /// The parent `window` names. Called on the thread that runs `window`'s event loop.
    ///
    /// # Errors
    ///
    /// When the window gives no handle, or one that is not Win32's.
    pub fn of(window: &impl HasWindowHandle) -> Result<Self, PlatformError> {
        handle_of(window).map(Self)
    }
}

/// The viewport's window: a winit window and its Win32 handles, read once as it is made.
///
/// It stays on the thread that made it, which runs its event loop: it is neither `Send` nor `Sync`, so it cannot
/// be moved to another thread,
///
/// ```compile_fail,E0277
/// fn send(window: o2_platform::ViewportWindow) {
///     std::thread::spawn(move || drop(window));
/// }
/// ```
///
/// nor shared with one.
///
/// ```compile_fail,E0277
/// fn share(window: &'static o2_platform::ViewportWindow) {
///     std::thread::spawn(move || window.has_focus());
/// }
/// ```
#[derive(Debug)]
pub struct ViewportWindow {
    window: Window,
    hwnd: HWND,
    hinstance: isize,
    /// The thread and the process that made the window, read when it was made, so a recycled HWND of another's
    /// window is told from it.
    maker: (u32, u32),
    /// Neither `Send` nor `Sync`: the Win32 calls below read the calling thread's input state, and the GPU owner's
    /// `PresentWindow` contract wants the value kept on the thread that made it.
    _thread: PhantomData<*const ()>,
}

impl ViewportWindow {
    /// A hidden child of `parent` with no caption or border, shown when it is first placed.
    ///
    /// `parent` is the editor's main window, whose close the editor holds off until the thread that owns the
    /// child has dropped it and ended: that hold, not this type, keeps the parent alive for the run.
    ///
    /// # Errors
    ///
    /// When the parent is gone, winit cannot make the window, or it gives no Win32 handle or no HINSTANCE.
    pub fn child(event_loop: &ActiveEventLoop, parent: Parent) -> Result<Self, PlatformError> {
        let attributes = Window::default_attributes()
            .with_title("O2 viewport")
            .with_decorations(false)
            .with_resizable(false)
            .with_visible(false)
            .with_position(PhysicalPosition::new(0, 0))
            .with_inner_size(PhysicalSize::new(1, 1));
        if !is_window(parent.0.hwnd.get()) {
            return Err(PlatformError::ParentGone);
        }
        // SAFETY: on Windows, the one platform this crate builds for, a parent HWND is a handle Windows checks on
        // use, not a pointer. The parent was a window just above; one destroyed since makes CreateWindowEx fail
        // with a value, and a reused one parents the child to another window, a logic error.
        let attributes =
            unsafe { attributes.with_parent_window(Some(RawWindowHandle::Win32(parent.0))) };
        Self::made(event_loop, attributes)
    }

    /// A top-level window of `size`, in physical pixels.
    ///
    /// # Errors
    ///
    /// When winit cannot make the window, or it gives no Win32 handle or no HINSTANCE.
    pub fn top_level(
        event_loop: &ActiveEventLoop,
        size: PhysicalSize<u32>,
    ) -> Result<Self, PlatformError> {
        let attributes = Window::default_attributes()
            .with_title("O2 viewport (standalone)")
            .with_inner_size(size);
        Self::made(event_loop, attributes)
    }

    fn made(
        event_loop: &ActiveEventLoop,
        attributes: WindowAttributes,
    ) -> Result<Self, PlatformError> {
        let window = event_loop
            .create_window(attributes)
            .map_err(PlatformError::Os)?;
        let handle = handle_of(&window)?;
        let hinstance = handle.hinstance.ok_or(PlatformError::NoHinstance)?.get();
        let hwnd = handle.hwnd.get();
        let maker = maker_of(hwnd).ok_or_else(|| PlatformError::Call {
            call: "GetWindowThreadProcessId",
            error: io::Error::last_os_error(),
        })?;
        Ok(Self {
            hwnd,
            hinstance,
            maker,
            window,
            _thread: PhantomData,
        })
    }

    /// The winit window, for its safe calls: its size, the cursor's visibility and position.
    #[must_use]
    pub fn window(&self) -> &Window {
        &self.window
    }

    /// Gives the window the keyboard.
    ///
    /// # Errors
    ///
    /// When the window still lacks the keyboard after `SetFocus`.
    pub fn focus(&self) -> Result<(), PlatformError> {
        // SAFETY: `hwnd` is the window `self.window` owns, alive while it is borrowed; SetFocus takes any HWND.
        unsafe { SetFocus(self.hwnd) };
        if self.has_focus() {
            Ok(())
        } else {
            Err(PlatformError::Call {
                call: "SetFocus",
                error: io::Error::last_os_error(),
            })
        }
    }

    /// Whether the window has the keyboard.
    #[must_use]
    pub fn has_focus(&self) -> bool {
        // SAFETY: GetFocus takes nothing and reads the focus of the calling thread's input queue.
        let focused = unsafe { GetFocus() };
        focused == self.hwnd
    }

    /// Whether the window holds Win32's capture of the mouse.
    #[must_use]
    pub fn holds_mouse(&self) -> bool {
        // SAFETY: GetCapture takes nothing and reads the capture of the calling thread's input queue.
        let captured = unsafe { GetCapture() };
        captured == self.hwnd
    }

    /// Lets go of Win32's capture of the mouse where the window holds it, and does nothing where another window
    /// does or none does.
    ///
    /// winit 0.30.13 captures the mouse for its window when a button goes down and lets it go when the last
    /// one comes up, counting the buttons held. Letting go here sends the window `WM_CAPTURECHANGED`, on which
    /// winit sets that count to zero, so the button's later release leaves the count at zero and calls
    /// `ReleaseCapture` when the window no longer holds the capture.
    ///
    /// # Errors
    ///
    /// When `ReleaseCapture` fails.
    pub fn release_mouse(&self) -> Result<(), PlatformError> {
        if !self.holds_mouse() {
            return Ok(());
        }
        // SAFETY: ReleaseCapture takes nothing, and the capture it lets go is this window's, checked above.
        let released = unsafe { ReleaseCapture() };
        if released == 0 {
            return Err(PlatformError::Call {
                call: "ReleaseCapture",
                error: io::Error::last_os_error(),
            });
        }
        Ok(())
    }

    /// Moves the window to `position` and sizes it to `size`, in its parent's client area for a child, above its
    /// siblings, and shows it.
    ///
    /// # Errors
    ///
    /// When `SetWindowPos` fails.
    pub fn place(
        &self,
        position: PhysicalPosition<i32>,
        size: PhysicalSize<u32>,
    ) -> Result<(), PlatformError> {
        let width = i32::try_from(size.width).unwrap_or(i32::MAX);
        let height = i32::try_from(size.height).unwrap_or(i32::MAX);
        let flags = SWP_NOACTIVATE | SWP_SHOWWINDOW;
        // SAFETY: `hwnd` is the window `self.window` owns, alive while it is borrowed; HWND_TOP is one of the
        // insert-after values SetWindowPos documents.
        let placed = unsafe {
            SetWindowPos(
                self.hwnd, HWND_TOP, position.x, position.y, width, height, flags,
            )
        };
        if placed == 0 {
            return Err(PlatformError::Call {
                call: "SetWindowPos",
                error: io::Error::last_os_error(),
            });
        }
        Ok(())
    }
}

// SAFETY: `win32` gives handles only where IsWindow holds and the maker thread and process are unchanged; the HINSTANCE
// is winit's module, loaded for the process's life; the value is neither `Send` nor `Sync`. The recycling and
// lost-surface cases: `docs/design/editor.md` section 2, "The window contract".
unsafe impl PresentWindow for ViewportWindow {
    fn win32(&self) -> Option<Win32Window> {
        let ours = is_window(self.hwnd) && maker_of(self.hwnd) == Some(self.maker);
        ours.then_some(Win32Window {
            hinstance: self.hinstance,
            hwnd: self.hwnd,
        })
    }

    fn size(&self) -> (u32, u32) {
        let size = self.window.inner_size();
        (size.width, size.height)
    }
}
