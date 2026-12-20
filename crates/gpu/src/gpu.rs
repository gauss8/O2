//! The GPU owner: what it holds, how it is opened step by step, and the order it destroys things in. Design:
//! `docs/design/editor.md`.
#![expect(
    unsafe_code,
    reason = "Vulkan through ash; each call is one unsafe block behind the Gpu's safe API"
)]

use std::ffi::CStr;
use std::mem::ManuallyDrop;

use ash::{khr, vk};

use crate::device::{Device, PresentTo, choose};
use crate::error::{call, complain};
use crate::frame::{Target, WAIT_NS};
use crate::instance::Instance;
use crate::{GpuError, Headless, PresentMode, PresentWindow, Win32Window};

/// How a [`Gpu`] is opened.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct GpuOptions {
    /// Whether to turn on the validation layer and count what it reports ([`validation_errors`](crate::validation_errors)).
    pub validate: bool,
    /// The present mode to use where the surface offers it; FIFO where it does not. Unused with no window.
    pub present: PresentMode,
}

/// What `--validate` found when the GPU was opened.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Validation {
    /// Whether `VK_LAYER_KHRONOS_validation` is installed, and so turned on.
    pub layer: bool,
    /// Whether `VK_EXT_debug_utils` is offered, without which nothing the layer reports is counted.
    pub debug_utils: bool,
}

/// How a [`Gpu`] with a window presents.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PresentStarted {
    /// The present mode asked for.
    pub asked: PresentMode,
    /// The present mode in use: the one asked for where the surface offers it, else FIFO.
    pub in_use: PresentMode,
    /// The swapchain's format, by its Vulkan name, as `B8G8R8A8_SRGB`.
    pub format: String,
    /// Whether each present carries a fence (`VK_EXT_swapchain_maintenance1`), so a retired swapchain is
    /// destroyed once its presents are done; else it is destroyed after `vkDeviceWaitIdle`.
    pub present_fences: bool,
}

/// What a [`Gpu`] found as it opened, for its caller to print.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Started {
    /// The device's name.
    pub device: String,
    /// The device's type, by its Vulkan name, as `DISCRETE_GPU`.
    pub kind: String,
    /// How it presents; `None` with no window.
    pub present: Option<PresentStarted>,
    /// What `--validate` found; `None` where it was not asked for.
    pub validation: Option<Validation>,
}

/// Owns a window's surface, and destroys it, after every swapchain made from it and before the instance.
pub(crate) struct Surface {
    pub(crate) surface_fn: khr::surface::Instance,
    pub(crate) surface: vk::SurfaceKHR,
    /// Set when a swapchain made from the surface is left alive, so the surface is left to process exit with it.
    abandoned: bool,
}

impl Surface {
    /// A surface for the window `window` names.
    ///
    /// # Safety
    ///
    /// `window` names a live window at the time of the call: valid usage asks for a valid HWND when the surface
    /// is made (VUID-VkWin32SurfaceCreateInfoKHR-hwnd-01308). A window destroyed later makes the surface lost
    /// (`VK_ERROR_SURFACE_LOST_KHR`), a value.
    unsafe fn new(instance: &Instance, window: Win32Window) -> Result<Self, GpuError> {
        let info = vk::Win32SurfaceCreateInfoKHR::default()
            .hinstance(window.hinstance)
            .hwnd(window.hwnd);
        let loader = khr::win32_surface::Instance::new(instance.entry(), &instance.instance);
        // SAFETY: the instance has VK_KHR_win32_surface on (it was made for a window), and the caller vouches that
        // the handles name a live window now.
        let surface = unsafe { loader.create_win32_surface(&info, None) }
            .map_err(call("vkCreateWin32SurfaceKHR"))?;
        Ok(Self {
            surface_fn: khr::surface::Instance::new(instance.entry(), &instance.instance),
            surface,
            abandoned: false,
        })
    }

    fn present_to(&self) -> PresentTo<'_> {
        PresentTo {
            surface_fn: &self.surface_fn,
            surface: self.surface,
        }
    }
}

impl Drop for Surface {
    fn drop(&mut self) {
        if self.abandoned {
            return;
        }
        // SAFETY: every swapchain made from the surface is destroyed by now: the Gpu's shutdown destroys them
        // before it drops the surface.
        unsafe { self.surface_fn.destroy_surface(self.surface, None) };
    }
}

/// What `Gpu::new` has made before the device: dropped on a failure, it destroys the surface, then the instance,
/// then drops the window, in its fields' order.
struct Partial<W> {
    surface: Option<Surface>,
    instance: Instance,
    window: Option<W>,
}

/// The GPU owner: the loader, the instance, the debug messenger, the device and its queue, and at most one window
/// with its surface, swapchains and frames in flight.
///
/// The device lives as long as the `Gpu`, not the window: [`close_window`](Self::close_window) gives up the window
/// and keeps the device. On drop it waits for the device, settles an image acquired and never submitted, and
/// waits for each pending present fence; then destroys the swapchains (each one's semaphores and views first), the
/// frames' sync objects and pools, the surface, the device, the debug messenger, the instance and the loader, and
/// drops the window last. Where one of those waits fails, it leaves things to process exit instead, as `shut_down`
/// lists, and says what in one line on stderr.
///
/// With a window `W` that is not `Send`, the `Gpu` is not `Send` either, so it stays on the thread that made the
/// window.
pub struct Gpu<W = Headless> {
    // Fields drop in this order, after `Drop for Gpu` has destroyed the swapchains: so the surface goes before the
    // device, the instance after both, and the window last.
    pub(crate) target: Option<Target>,
    pub(crate) surface: Option<Surface>,
    pub(crate) device: Device,
    pub(crate) instance: Instance,
    pub(crate) window: Option<W>,
    started: Started,
}

impl<W: PresentWindow> Gpu<W> {
    /// Opens the GPU, presenting to `window` where one is given; with none, `W` is any window type, as
    /// [`Headless`].
    ///
    /// With a window, the instance needs `VK_KHR_surface` and `VK_KHR_win32_surface`, and the device
    /// `VK_KHR_swapchain` and a queue family that presents to the window's surface, which is made before the device
    /// is chosen. Every device needs Vulkan 1.3, dynamicRendering, synchronization2 and a graphics queue family
    /// with timestamps; a discrete one is taken before any other.
    ///
    /// # Errors
    ///
    /// When the Vulkan loader cannot be loaded, the instance is below Vulkan 1.3, no device meets the needs above,
    /// the surface offers no format, or a Vulkan call fails, `vkCreateInstance` among them where a surface
    /// extension is missing; and [`GpuError::WindowGone`] where `window` gives no handles. Whatever was made by
    /// then is destroyed, the surface before the instance, and the window is dropped after its surface.
    pub fn new(options: GpuOptions, window: Option<W>) -> Result<Self, GpuError> {
        let instance = Instance::new(options.validate, window.is_some())?;
        let mut partial = Partial {
            surface: None,
            instance,
            window,
        };
        if let Some(window) = &partial.window {
            let handles = window.win32().ok_or(GpuError::WindowGone)?;
            // SAFETY: `PresentWindow`'s contract makes the handles `win32` just gave name a live window now.
            partial.surface = Some(unsafe { Surface::new(&partial.instance, handles) }?);
        }
        let present = partial.surface.as_ref().map(Surface::present_to);
        let choice = choose(&partial.instance, present.as_ref())?;
        let device = Device::new(&partial.instance, &choice)?;
        let target = match &partial.surface {
            Some(surface) => Some(Target::new(
                &partial.instance,
                &device,
                surface,
                options.present,
            )?),
            None => None,
        };

        let started = Started {
            device: choice
                .properties
                .device_name_as_c_str()
                .map(CStr::to_string_lossy)
                .unwrap_or_default()
                .into_owned(),
            kind: format!("{:?}", choice.properties.device_type),
            present: target.as_ref().map(|target| PresentStarted {
                asked: options.present,
                in_use: target.present_mode,
                format: format!("{:?}", target.format.format),
                present_fences: device.present_fences,
            }),
            validation: partial.instance.validation,
        };
        let Partial {
            surface,
            instance,
            window,
        } = partial;
        let mut gpu = Self {
            target,
            surface,
            device,
            instance,
            window,
            started,
        };
        if let (Some(target), Some(surface), Some(window)) = (
            gpu.target.as_mut(),
            gpu.surface.as_ref(),
            gpu.window.as_ref(),
        ) {
            target.recreate(&gpu.device, surface, window)?;
        }
        Ok(gpu)
    }
}

impl<W> Gpu<W> {
    /// What the GPU found as it opened.
    #[must_use]
    pub fn started(&self) -> &Started {
        &self.started
    }

    /// The window the GPU presents to; `None` where it was opened with none, or after
    /// [`close_window`](Self::close_window).
    #[must_use]
    pub fn window(&self) -> Option<&W> {
        self.window.as_ref()
    }

    /// Gives up the window: shuts the window's target down as a drop does, then destroys the surface and drops
    /// the window. The device stays, for work with no window. Where the shutdown cannot finish, it leaves what
    /// `shut_down` lists to process exit, as a drop does, the device among them, which is then never destroyed.
    pub fn close_window(&mut self) {
        if self.shut_down() {
            self.surface = None;
            self.window = None;
        }
    }

    /// Waits for the device, settles an image acquired and never submitted, and waits for each pending present
    /// fence; then destroys the swapchains, the retired ones among them, and drops the frames, which destroy their
    /// semaphores, fences, query pool and command pool. `false` where one of those waits failed, after one line on
    /// stderr naming what it leaves to process exit. Where the device's wait or the settling failed, a submission
    /// or an acquire may still use anything: it destroys nothing, and leaves the swapchains, the frames, the
    /// surface, the device, the debug messenger, the instance, the loader and the window, which it keeps from
    /// dropping. Where only a present fence did not signal, it leaves the same but the frames, which it still
    /// destroys, as the device is idle and no acquire is pending, all but that unsignalled fence, whose handle it
    /// drops. Once the device is marked abandoned, as after such a `close_window`, it does nothing and gives
    /// `false`: a submission may still be unfinished, so even waiting for the device could hang.
    fn shut_down(&mut self) -> bool {
        if self.device.abandoned {
            return false;
        }
        // SAFETY: the device is live.
        let idle = unsafe { self.device.device.device_wait_idle() };
        if let Err(result) = idle {
            complain(format_args!(
                "vkDeviceWaitIdle failed at shutdown: {result}"
            ));
        }
        let mut target = self.target.take();
        let mut busy = idle.is_err();
        if !busy && let Some(target) = target.as_mut() {
            busy = !target.settle_acquire(&self.device);
        }
        let mut fence_failed = false;
        if !busy && let Some(target) = target.as_mut() {
            let device = &self.device.device;
            for slot in target.frames.slots.iter_mut().filter(|s| s.present_pending) {
                // SAFETY: the fence was made from this device.
                let waited = unsafe { device.wait_for_fences(&[slot.presented], true, WAIT_NS) };
                if let Err(result) = waited {
                    complain(format_args!("a present fence failed at shutdown: {result}"));
                    // The presentation engine may still signal it: its handle is dropped, not destroyed.
                    slot.presented = vk::Fence::null();
                    fence_failed = true;
                }
            }
        }
        if busy || fence_failed {
            if let Some(target) = target.as_mut() {
                target.frames.left = busy;
            }
            self.abandon(target.is_some(), busy);
            return false;
        }
        if let Some(mut target) = target {
            let device = &self.device.device;
            target.chain.destroy(device, &target.swapchain_fn);
            for mut retired in target.retired.drain(..) {
                retired.chain.destroy(device, &target.swapchain_fn);
            }
        }
        true
    }

    /// Marks the surface, the device and the instance to destroy nothing, keeps the window from dropping, and says
    /// on stderr what is left to process exit: with a `target`, its swapchains, and its frames where `frames`
    /// holds, else its unsignalled present fences. The caller marks the frames left, where they are.
    fn abandon(&mut self, target: bool, frames: bool) {
        let mut left = Vec::new();
        if target {
            left.push("the swapchains, their semaphores and views");
            left.push(if frames {
                "the frames' command buffers, pools, semaphores and fences"
            } else {
                "the unsignalled present fences"
            });
        }
        if let Some(surface) = self.surface.as_mut() {
            surface.abandoned = true;
            left.push("the surface");
        }
        self.device.abandoned = true;
        self.instance.abandoned = true;
        left.extend([
            "the device",
            "the debug messenger",
            "the instance",
            "the Vulkan loader",
        ]);
        if let Some(window) = self.window.take() {
            let _kept = ManuallyDrop::new(window);
            left.push("the window");
        }
        complain(format_args!("leaving {} to process exit", listed(&left)));
    }
}

/// `items` as a list in prose, as "a, b and c": the items but the last joined by commas, then "and" and the last.
fn listed(items: &[&str]) -> String {
    match items.split_last() {
        None => String::new(),
        Some((last, [])) => (*last).to_owned(),
        Some((last, rest)) => format!("{} and {last}", rest.join(", ")),
    }
}

impl<W> Drop for Gpu<W> {
    fn drop(&mut self) {
        // The surface, the device, the instance and the window then drop in the fields' order.
        self.shut_down();
    }
}

#[cfg(test)]
mod tests {
    use super::{Gpu, listed};
    use crate::{Clock, GpuError, GpuOptions, Headless, PresentMode};

    #[test]
    fn what_is_left_reads_as_a_list() {
        assert_eq!(
            listed(&[
                "the swapchains, their semaphores and views",
                "the unsignalled present fences",
                "the surface",
                "the device",
                "the debug messenger",
                "the instance",
                "the Vulkan loader",
                "the window",
            ]),
            "the swapchains, their semaphores and views, the unsignalled present fences, the surface, the device, \
             the debug messenger, the instance, the Vulkan loader and the window"
        );
        assert_eq!(listed(&["the device"]), "the device");
        assert_eq!(listed(&[]), "");
    }

    struct Zero;

    impl Clock for Zero {
        fn now(&self) -> std::time::Duration {
            std::time::Duration::ZERO
        }
    }

    #[test]
    #[ignore = "opens a Vulkan device on this machine's GPU, which the check's machine may not have; run by hand with `cargo test -p o2-gpu --locked -- --ignored`"]
    fn a_gpu_with_no_window_opens_a_device_and_draws_no_frame() {
        let options = GpuOptions {
            validate: false,
            present: PresentMode::Fifo,
        };
        let mut gpu = Gpu::<Headless>::new(options, None).unwrap();
        println!(
            "headless device: {} ({})",
            gpu.started().device,
            gpu.started().kind
        );
        assert!(gpu.window().is_none());
        assert_eq!(gpu.started().present, None);
        assert_eq!(gpu.started().validation, None);
        assert_eq!(gpu.extent(), (0, 0));
        assert!(!gpu.is_srgb());
        assert!(matches!(gpu.begin(&Zero), Err(GpuError::NoWindow)));
        assert!(matches!(gpu.read_unread(|_| {}), Err(GpuError::NoWindow)));
        gpu.close_window();
    }
}
