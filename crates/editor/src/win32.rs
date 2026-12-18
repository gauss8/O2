//! What the viewport's child window needs beyond winit's safe API: the attributes that make it a child of
//! the editor's window (winit parents it, through its unsafe `with_parent_window`), and the Win32 calls
//! winit does not make: giving it the keyboard, asking whether it has it, asking whether it holds the mouse,
//! letting go of the mouse before a button comes up, and placing it over the viewport element the React
//! layout holds between its panels.
//!
//! winit never calls `SetFocus`, so a child window gets no keyboard by itself, and it sends no `Focused`
//! event for one. Design: `docs/design/editor.md`.
#![expect(
    unsafe_code,
    reason = "with_parent_window and the Win32 calls below; each is one unsafe block behind a safe function"
)]

use std::{fmt, io};

use windows_sys::Win32::Foundation::HWND;
use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
    GetCapture, GetFocus, ReleaseCapture, SetFocus,
};
use windows_sys::Win32::UI::WindowsAndMessaging::{
    HWND_TOP, SWP_NOACTIVATE, SWP_SHOWWINDOW, SetWindowPos,
};
use winit::dpi::{PhysicalPosition, PhysicalSize};
use winit::raw_window_handle::{HandleError, HasWindowHandle, RawWindowHandle, Win32WindowHandle};
use winit::window::{Window, WindowAttributes};

use crate::scene::PixelRect;

/// Why a Win32 step failed.
#[derive(Debug)]
pub(crate) enum Win32Error {
    /// The window gave no handle.
    Handle(HandleError),
    /// The window's handle is not a Win32 one.
    NotWin32,
    /// A Win32 call failed, with the error it left.
    Call {
        call: &'static str,
        error: io::Error,
    },
}

impl fmt::Display for Win32Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Handle(error) => write!(f, "the window gave no handle: {error}"),
            Self::NotWin32 => f.write_str("the window's handle is not a Win32 one"),
            Self::Call { call, error } => write!(f, "{call} failed: {error}"),
        }
    }
}

impl std::error::Error for Win32Error {}

/// The Win32 handle of `window`. A winit window gives it only on the thread that runs its event loop.
pub(crate) fn handle_of(window: &impl HasWindowHandle) -> Result<Win32WindowHandle, Win32Error> {
    match window.window_handle().map_err(Win32Error::Handle)?.as_raw() {
        RawWindowHandle::Win32(handle) => Ok(handle),
        _ => Err(Win32Error::NotWin32),
    }
}

fn hwnd_of(window: &Window) -> Result<HWND, Win32Error> {
    Ok(handle_of(window)?.hwnd.get())
}

/// The attributes of the viewport's window: a hidden child of `parent` with no caption or border, shown when
/// it is first placed.
///
/// `parent` is the editor's main window, whose close the editor holds off until the render thread, which
/// owns the child, has ended.
pub(crate) fn child_attributes(parent: Win32WindowHandle) -> WindowAttributes {
    let attributes = Window::default_attributes()
        .with_title("O2 viewport")
        .with_decorations(false)
        .with_resizable(false)
        .with_visible(false)
        .with_position(PhysicalPosition::new(0, 0))
        .with_inner_size(PhysicalSize::new(1, 1));
    // SAFETY: `parent` is the HWND of the editor's main window, which is not destroyed while the render
    // thread runs: main.rs prevents its close until that thread has dropped the child and ended.
    unsafe { attributes.with_parent_window(Some(RawWindowHandle::Win32(parent))) }
}

/// Gives `window` the keyboard.
///
/// # Errors
///
/// When the window gives no Win32 handle, or still lacks the keyboard after `SetFocus`.
pub(crate) fn focus(window: &Window) -> Result<(), Win32Error> {
    let hwnd = hwnd_of(window)?;
    // SAFETY: `hwnd` is the window `window` owns, alive while it is borrowed; SetFocus takes any HWND.
    unsafe { SetFocus(hwnd) };
    if has_focus(window) {
        Ok(())
    } else {
        Err(Win32Error::Call {
            call: "SetFocus",
            error: io::Error::last_os_error(),
        })
    }
}

/// Whether `window` has the keyboard.
pub(crate) fn has_focus(window: &Window) -> bool {
    let Ok(hwnd) = hwnd_of(window) else {
        return false;
    };
    // SAFETY: GetFocus takes nothing and reads the focus of the calling thread's input queue.
    let focused = unsafe { GetFocus() };
    focused == hwnd
}

/// Whether `window` holds Win32's capture of the mouse. Called on the thread that runs `window`'s event
/// loop.
pub(crate) fn holds_mouse(window: &Window) -> bool {
    let Ok(hwnd) = hwnd_of(window) else {
        return false;
    };
    // SAFETY: GetCapture takes nothing and reads the capture of the calling thread's input queue.
    let captured = unsafe { GetCapture() };
    captured == hwnd
}

/// Lets go of Win32's capture of the mouse where `window` holds it, and does nothing where another window
/// does or none does. Called on the thread that runs `window`'s event loop.
///
/// winit 0.30.13 captures the mouse for its window when a button goes down and lets it go when the last
/// one comes up, counting the buttons held. Letting go here sends the window `WM_CAPTURECHANGED`, on which
/// winit sets that count to zero, so the button's later release leaves the count at zero and calls
/// `ReleaseCapture` when the window no longer holds the capture.
///
/// # Errors
///
/// When the window gives no Win32 handle, or `ReleaseCapture` fails.
pub(crate) fn release_mouse(window: &Window) -> Result<(), Win32Error> {
    hwnd_of(window)?;
    if !holds_mouse(window) {
        return Ok(());
    }
    // SAFETY: ReleaseCapture takes nothing, and the capture it lets go is `window`'s, checked above.
    let released = unsafe { ReleaseCapture() };
    if released == 0 {
        return Err(Win32Error::Call {
            call: "ReleaseCapture",
            error: io::Error::last_os_error(),
        });
    }
    Ok(())
}

/// Moves and sizes `window` to `rect`, in its parent's client area, above its siblings, and shows it.
///
/// # Errors
///
/// When the window gives no Win32 handle, or `SetWindowPos` fails.
pub(crate) fn place(window: &Window, rect: PixelRect) -> Result<(), Win32Error> {
    let hwnd = hwnd_of(window)?;
    let width = i32::try_from(rect.width).unwrap_or(i32::MAX);
    let height = i32::try_from(rect.height).unwrap_or(i32::MAX);
    let flags = SWP_NOACTIVATE | SWP_SHOWWINDOW;
    // SAFETY: `hwnd` is the window `window` owns, alive while it is borrowed; HWND_TOP is one of the
    // insert-after values SetWindowPos documents.
    let placed = unsafe { SetWindowPos(hwnd, HWND_TOP, rect.x, rect.y, width, height, flags) };
    if placed == 0 {
        return Err(Win32Error::Call {
            call: "SetWindowPos",
            error: io::Error::last_os_error(),
        });
    }
    Ok(())
}
