//! The O2 GPU owner: every Vulkan call, behind a safe API.
//!
//! A [`Gpu`] owns the Vulkan loader, the instance, the debug messenger, the device and its queue, and at most one
//! window it presents to, with that window's surface, swapchains and frames in flight. It opens with a window or
//! without one: without, it makes no surface and calls no surface function, so GPU work runs with no window and no
//! window crate. A frame clears the image and then each rectangle its caller records, in order, with no pipeline
//! and no shader. Two frames are in flight. Design: `docs/design/editor.md`.
//!
//! Open the GPU with no window, as compute does:
//!
//! ```no_run
//! use o2_gpu::{Gpu, GpuOptions, Headless, PresentMode};
//!
//! let options = GpuOptions {
//!     validate: false,
//!     present: PresentMode::Fifo,
//! };
//! let gpu = Gpu::<Headless>::new(options, None)?;
//! assert!(gpu.started().present.is_none());
//! # Ok::<(), o2_gpu::GpuError>(())
//! ```

mod clip;
mod device;
mod error;
mod frame;
mod gpu;
mod instance;
mod present;
mod window;

pub use clip::Rect;
pub use error::GpuError;
pub use frame::{Acquired, Begun, ClearPass, Presented};
pub use gpu::{Gpu, GpuOptions, PresentStarted, Started, Validation};
pub use instance::validation_errors;
pub use present::PresentMode;
pub use window::{Headless, PresentWindow, Win32Window};

/// The clock a frame's CPU time is read from: the caller's, so this crate reads no clock of its own.
pub trait Clock {
    /// The time since the clock's origin.
    fn now(&self) -> std::time::Duration;
}
