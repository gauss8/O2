//! Why a GPU call failed, and the one place this crate writes to the console outside its tests.

use std::fmt;

use ash::vk;

/// Why the GPU failed.
#[derive(Debug)]
pub enum GpuError {
    /// The Vulkan loader could not be loaded.
    Load(ash::LoadingError),
    /// A Vulkan call returned an error.
    Call {
        /// The call, by its Vulkan name.
        call: &'static str,
        /// What it returned.
        result: vk::Result,
    },
    /// The instance's Vulkan version is below 1.3; the version, as Vulkan packs it.
    Version(u32),
    /// No device meets the GPU's needs; `present` says whether presenting to a window was one of them.
    NoDevice {
        /// Whether the device had to present to the window.
        present: bool,
    },
    /// The surface offers no format.
    NoFormat,
    /// The window was gone when its surface was to be made.
    WindowGone,
    /// A frame was asked of a `Gpu` that holds no window.
    NoWindow,
    /// `begin` was called again before the image it last acquired was presented.
    NotPresented,
    /// `present` was given an image that this `Gpu`'s last `begin` did not acquire, or one already presented.
    NotAcquired,
}

impl fmt::Display for GpuError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Load(error) => write!(f, "the Vulkan loader could not be loaded: {error}"),
            Self::Call { call, result } => write!(f, "{call} failed: {result}"),
            Self::Version(version) => write!(
                f,
                "the Vulkan instance is version {}.{}; 1.3 is needed",
                vk::api_version_major(*version),
                vk::api_version_minor(*version)
            ),
            Self::NoDevice { present: true } => f.write_str(
                "no device offers Vulkan 1.3 with dynamicRendering and synchronization2, VK_KHR_swapchain, \
                 and a graphics queue with timestamps that presents to this window",
            ),
            Self::NoDevice { present: false } => f.write_str(
                "no device offers Vulkan 1.3 with dynamicRendering and synchronization2, and a graphics queue \
                 with timestamps",
            ),
            Self::NoFormat => f.write_str("the surface offers no format"),
            Self::WindowGone => f.write_str("the window was gone before its surface could be made"),
            Self::NoWindow => f.write_str("a frame was asked of a GPU opened with no window"),
            Self::NotPresented => {
                f.write_str("a frame was begun before the image last acquired was presented")
            }
            Self::NotAcquired => f.write_str(
                "the image presented is not the one this GPU last acquired, or was presented already",
            ),
        }
    }
}

impl std::error::Error for GpuError {}

/// Maps a failed Vulkan call's result to an error that names the call.
pub(crate) fn call(name: &'static str) -> impl Fn(vk::Result) -> GpuError {
    move |result| GpuError::Call { call: name, result }
}

/// Writes one line to stderr: what the validation layer reports or lacks, what settling an acquire could not do,
/// and what shutting down could not wait for or destroy, which have no caller to return to or none that can act.
#[expect(
    clippy::print_stderr,
    reason = "the debug messenger's callback and Drop return nothing, so their failures go to the console, through this one function"
)]
pub(crate) fn complain(line: fmt::Arguments<'_>) {
    eprintln!("{line}");
}
