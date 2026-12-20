//! The O2 platform owner: the viewport's native window and every Win32 call, behind a safe API.
//!
//! A [`ViewportWindow`] owns a winit window, made as a child of the editor's main window or as a top-level one,
//! and makes the Win32 calls winit does not: giving it the keyboard, asking whether it has it, asking whether it
//! holds the mouse, letting go of the mouse, and placing it. It stays on the thread that made it, and it is the
//! window the GPU owner presents to. Design: `docs/design/editor.md`.

mod window;

pub use window::{Parent, PlatformError, ViewportWindow};
