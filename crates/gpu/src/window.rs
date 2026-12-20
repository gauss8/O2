//! The window a [`Gpu`](crate::Gpu) presents to: the unsafe contract its native handle comes with, and the type a
//! caller with no window names. Design: `docs/design/editor.md`.
#![expect(
    unsafe_code,
    reason = "PresentWindow is an unsafe trait: its implementor vouches for the handle Vulkan makes a surface from"
)]

/// A window's Win32 handles, as `vkCreateWin32SurfaceKHR` takes them: ash's `vk::HINSTANCE` and `vk::HWND`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Win32Window {
    /// The `HINSTANCE` of the module that made the window.
    pub hinstance: isize,
    /// The window's `HWND`.
    pub hwnd: isize,
}

/// A window a [`Gpu`](crate::Gpu) can make a surface for and present to.
///
/// # Safety
///
/// Where [`win32`](Self::win32) gives handles, at the time of the call the HWND names a live window and the
/// HINSTANCE a module loaded in the process, as `VkWin32SurfaceCreateInfoKHR` asks; the call is made on the thread
/// that made the window. The `Gpu` reads `win32` once, in [`Gpu::new`](crate::Gpu::new), to make the window's
/// surface: valid usage asks for a valid HWND when the surface is made
/// (VUID-VkWin32SurfaceCreateInfoKHR-hwnd-01308), and a window destroyed later makes the surface lost
/// (`VK_ERROR_SURFACE_LOST_KHR`), a value. The `Gpu` drops the value last, in the order `docs/design/editor.md`
/// gives: the swapchains, the frames, the surface, the device, the debug messenger, the instance, the loader, then
/// the window.
pub unsafe trait PresentWindow {
    /// The window's Win32 handles; `None` where the window is gone.
    fn win32(&self) -> Option<Win32Window>;
    /// The window's inner size, in physical pixels: width, then height.
    fn size(&self) -> (u32, u32);
}

/// The window type of a [`Gpu`](crate::Gpu) opened with none: it has no value, so no such `Gpu` holds a window.
#[derive(Debug)]
pub enum Headless {}

// SAFETY: `Headless` has no value, so neither method can be called.
unsafe impl PresentWindow for Headless {
    fn win32(&self) -> Option<Win32Window> {
        match *self {}
    }

    fn size(&self) -> (u32, u32) {
        match *self {}
    }
}
