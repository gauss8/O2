//! A window target's swapchains and frames in flight, and the frame API: acquire, record the clears, submit,
//! present, and read the GPU times. Design: `docs/design/editor.md`.
#![expect(
    unsafe_code,
    reason = "Vulkan through ash; each call is one unsafe block behind the Gpu's safe API"
)]

use std::mem;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

use ash::{khr, vk};

use crate::clip::{Rect, clip};
use crate::device::Device;
use crate::error::{call, complain};
use crate::gpu::{Gpu, Surface};
use crate::instance::Instance;
use crate::{Clock, GpuError, PresentMode, PresentWindow};

/// Frames in flight.
pub(crate) const FRAMES: usize = 2;
/// The longest the GPU waits on a fence or an acquire, in nanoseconds, before it reports a failure.
pub(crate) const WAIT_NS: u64 = 5_000_000_000;

/// The token of the next image acquired, by any `Gpu` in the process, so an [`Acquired`] is taken only by the
/// `Gpu` that made it, and only once.
static NEXT_ACQUIRE: AtomicU64 = AtomicU64::new(0);

const COLOR_RANGE: vk::ImageSubresourceRange = vk::ImageSubresourceRange {
    aspect_mask: vk::ImageAspectFlags::COLOR,
    base_mip_level: 0,
    level_count: 1,
    base_array_layer: 0,
    layer_count: 1,
};

/// What [`Gpu::begin`] found.
#[must_use]
pub enum Begun {
    /// An image is acquired; [`Gpu::present`] must follow, with this, before the next `begin`.
    Acquired(Acquired),
    /// The swapchain was out of date; it is made anew on the next `begin`.
    Retry,
    /// The surface has no size: nothing can be drawn until the window is resized.
    NoSurface,
}

/// An image [`Gpu::begin`] acquired, which only [`Gpu::present`] of the same `Gpu` takes.
#[must_use]
#[derive(Debug)]
pub struct Acquired {
    image: u32,
    token: u64,
    /// When the acquire was called, by the frame's clock.
    start: Duration,
    width: u32,
    height: u32,
}

impl Acquired {
    /// The acquired image's size, in physical pixels: width, then height.
    #[must_use]
    pub fn extent(&self) -> (u32, u32) {
        (self.width, self.height)
    }

    /// When the acquire was called, by the clock `begin` was given.
    #[must_use]
    pub fn start(&self) -> Duration {
        self.start
    }
}

/// What [`Gpu::present`] did with a frame.
#[derive(Clone, Copy, Debug)]
pub struct Presented {
    /// Whether the present was accepted: `false` where it was rejected as out of date, so the frame was never
    /// shown.
    pub shown: bool,
    /// A GPU time read since the last frame presented: an earlier frame's.
    pub gpu: Option<Duration>,
    /// How many times the swapchain was made anew since the last frame presented.
    pub recreates: u32,
    /// The present mode in use.
    pub present: PresentMode,
}

/// The clears of one frame, recorded inside its rendering, after the background's.
pub struct ClearPass<'a> {
    device: &'a ash::Device,
    commands: vk::CommandBuffer,
    width: u32,
    height: u32,
}

impl ClearPass<'_> {
    /// Clears the pixels of `rect` that lie within the image to `linear`, red, green, blue and alpha as the
    /// image's format takes a clear value. A rectangle with no pixel within the image is skipped.
    pub fn rect(&mut self, rect: Rect, linear: [f32; 4]) {
        let Some(rect) = clip(rect, self.width, self.height) else {
            return;
        };
        let clear = [vk::ClearAttachment {
            aspect_mask: vk::ImageAspectFlags::COLOR,
            color_attachment: 0,
            clear_value: vk::ClearValue {
                color: vk::ClearColorValue { float32: linear },
            },
        }];
        let rects = [vk::ClearRect {
            rect: vk::Rect2D {
                offset: vk::Offset2D {
                    x: rect.x,
                    y: rect.y,
                },
                extent: vk::Extent2D {
                    width: rect.width,
                    height: rect.height,
                },
            },
            base_array_layer: 0,
            layer_count: 1,
        }];
        // SAFETY: only `Target::record` makes a ClearPass, inside the rendering it began on `commands` over the
        // whole image; `clip` keeps the rectangle within that render area and leaves out one with no pixels.
        unsafe {
            self.device
                .cmd_clear_attachments(self.commands, &clear, &rects)
        };
    }
}

/// One frame in flight's objects.
#[derive(Clone, Copy)]
pub(crate) struct Slot {
    commands: vk::CommandBuffer,
    /// Signalled by acquire, waited on by the submit.
    image_available: vk::Semaphore,
    /// Signalled when the slot's submit is done.
    in_flight: vk::Fence,
    /// Signalled when the presentation engine is done with the slot's last present; null without
    /// `VK_EXT_swapchain_maintenance1`.
    pub(crate) presented: vk::Fence,
    pub(crate) present_pending: bool,
    /// Set on submit, cleared when the slot's two timestamps are read, so none is read twice.
    timestamps_pending: bool,
}

/// Owns the command pool, the timestamp queries and each slot's sync objects, and destroys them, unless `left`.
pub(crate) struct Frames {
    device: ash::Device,
    pool: vk::CommandPool,
    queries: vk::QueryPool,
    pub(crate) slots: Vec<Slot>,
    /// Set when a submission or an acquire may still use them, so they are left to process exit.
    pub(crate) left: bool,
}

impl Frames {
    fn new(gpu: &Device) -> Result<Self, GpuError> {
        let device = &gpu.device;
        let mut frames = Self {
            device: device.clone(),
            pool: vk::CommandPool::null(),
            queries: vk::QueryPool::null(),
            slots: Vec::with_capacity(FRAMES),
            left: false,
        };
        let info = vk::CommandPoolCreateInfo::default()
            .flags(vk::CommandPoolCreateFlags::RESET_COMMAND_BUFFER)
            .queue_family_index(gpu.family);
        // SAFETY: the device is live and `info` names one of its queue families.
        frames.pool = unsafe { device.create_command_pool(&info, None) }
            .map_err(call("vkCreateCommandPool"))?;
        let info = vk::QueryPoolCreateInfo::default()
            .query_type(vk::QueryType::TIMESTAMP)
            .query_count(2 * FRAMES as u32);
        // SAFETY: the device is live.
        frames.queries =
            unsafe { device.create_query_pool(&info, None) }.map_err(call("vkCreateQueryPool"))?;
        let info = vk::CommandBufferAllocateInfo::default()
            .command_pool(frames.pool)
            .level(vk::CommandBufferLevel::PRIMARY)
            .command_buffer_count(FRAMES as u32);
        // SAFETY: the pool was made from this device just above.
        let buffers = unsafe { device.allocate_command_buffers(&info) }
            .map_err(call("vkAllocateCommandBuffers"))?;

        let signalled = vk::FenceCreateInfo::default().flags(vk::FenceCreateFlags::SIGNALED);
        for commands in buffers {
            frames.slots.push(Slot {
                commands,
                image_available: vk::Semaphore::null(),
                in_flight: vk::Fence::null(),
                presented: vk::Fence::null(),
                present_pending: false,
                timestamps_pending: false,
            });
            let Some(slot) = frames.slots.last_mut() else {
                continue;
            };
            // SAFETY: the device is live.
            slot.image_available =
                unsafe { device.create_semaphore(&vk::SemaphoreCreateInfo::default(), None) }
                    .map_err(call("vkCreateSemaphore"))?;
            // SAFETY: the device is live.
            slot.in_flight =
                unsafe { device.create_fence(&signalled, None) }.map_err(call("vkCreateFence"))?;
            if gpu.present_fences {
                // SAFETY: the device is live.
                slot.presented = unsafe { device.create_fence(&signalled, None) }
                    .map_err(call("vkCreateFence"))?;
            }
        }
        Ok(frames)
    }
}

impl Drop for Frames {
    fn drop(&mut self) {
        if self.left {
            return;
        }
        for slot in &self.slots {
            // SAFETY: the device is idle and no acquire's signal is pending (the Gpu's shutdown waited for both,
            // or nothing was ever submitted or acquired), so no queue, acquire or present still uses these; a null
            // handle is allowed.
            unsafe { self.device.destroy_semaphore(slot.image_available, None) };
            // SAFETY: as above.
            unsafe { self.device.destroy_fence(slot.in_flight, None) };
            // SAFETY: as above; the Gpu's shutdown waited for every pending present fence, and nulled the handle
            // of any that did not signal.
            unsafe { self.device.destroy_fence(slot.presented, None) };
        }
        // SAFETY: as above.
        unsafe { self.device.destroy_query_pool(self.queries, None) };
        // SAFETY: as above; destroying the pool frees its command buffers.
        unsafe { self.device.destroy_command_pool(self.pool, None) };
    }
}

/// A swapchain, its images' views, and a render-finished semaphore for each image, so a semaphore is never
/// signalled again before the present that waits on it has waited. A null swapchain is a surface of no size.
pub(crate) struct Chain {
    swapchain: vk::SwapchainKHR,
    extent: vk::Extent2D,
    images: Vec<vk::Image>,
    views: Vec<vk::ImageView>,
    render_finished: Vec<vk::Semaphore>,
}

impl Chain {
    fn empty(extent: vk::Extent2D) -> Self {
        Self {
            swapchain: vk::SwapchainKHR::null(),
            extent,
            images: Vec::new(),
            views: Vec::new(),
            render_finished: Vec::new(),
        }
    }

    /// Makes each image's view and semaphore.
    fn fill(
        &mut self,
        device: &ash::Device,
        swapchain_fn: &khr::swapchain::Device,
        format: vk::Format,
    ) -> Result<(), GpuError> {
        // SAFETY: the swapchain was made from this device.
        self.images = unsafe { swapchain_fn.get_swapchain_images(self.swapchain) }
            .map_err(call("vkGetSwapchainImagesKHR"))?;
        for &image in &self.images {
            let info = vk::ImageViewCreateInfo::default()
                .image(image)
                .view_type(vk::ImageViewType::TYPE_2D)
                .format(format)
                .subresource_range(COLOR_RANGE);
            // SAFETY: `image` belongs to this device's swapchain and `format` is the one it was made with.
            let view = unsafe { device.create_image_view(&info, None) }
                .map_err(call("vkCreateImageView"))?;
            self.views.push(view);
            // SAFETY: the device is live.
            let semaphore =
                unsafe { device.create_semaphore(&vk::SemaphoreCreateInfo::default(), None) }
                    .map_err(call("vkCreateSemaphore"))?;
            self.render_finished.push(semaphore);
        }
        Ok(())
    }

    /// Destroys the views, the semaphores and the swapchain. The caller has made sure no queue or present
    /// still uses them.
    pub(crate) fn destroy(&mut self, device: &ash::Device, swapchain_fn: &khr::swapchain::Device) {
        for semaphore in self.render_finished.drain(..) {
            // SAFETY: the caller has made sure no submit or present still uses it.
            unsafe { device.destroy_semaphore(semaphore, None) };
        }
        for view in self.views.drain(..) {
            // SAFETY: as above.
            unsafe { device.destroy_image_view(view, None) };
        }
        self.images.clear();
        // SAFETY: as above; a null swapchain is allowed.
        unsafe { swapchain_fn.destroy_swapchain(self.swapchain, None) };
        self.swapchain = vk::SwapchainKHR::null();
    }
}

/// A swapchain replaced while some of its presents may still be pending: it is destroyed once the present
/// fence of each slot marked here has signalled.
pub(crate) struct Retired {
    pub(crate) chain: Chain,
    waiting: [bool; FRAMES],
}

/// What one attempt to make a swapchain came to.
#[derive(Debug, PartialEq, Eq)]
enum Attempt<C, E> {
    /// The surface has no size, so no swapchain was asked for.
    NoSize,
    /// It failed before `vkCreateSwapchainKHR` was called.
    NotCalled(E),
    /// `vkCreateSwapchainKHR` made it, with its views and semaphores.
    Made(C),
    /// `vkCreateSwapchainKHR` was called, and it or what followed it failed.
    Failed(E),
}

/// What an attempt left: the current swapchain, whether it can be drawn to, the one it replaced, which is to be
/// retired or destroyed, and the attempt's error.
#[derive(Debug, PartialEq, Eq)]
struct Settled<C, E> {
    current: C,
    sized: bool,
    old: Option<C>,
    error: Option<E>,
}

/// Where the swapchains go after `attempt`, from the `current` one. Calling `vkCreateSwapchainKHR` retires the
/// swapchain passed as `oldSwapchain`, made or not, and only one not retired may be passed again
/// (`VkSwapchainCreateInfoKHR`). So the current one stays where no call was made, the next call passing it again,
/// and wherever a call was made it is replaced, by the new one or by `empty`, a null swapchain.
fn settle<C, E>(current: C, sized: bool, attempt: Attempt<C, E>, empty: C) -> Settled<C, E> {
    match attempt {
        Attempt::NoSize => Settled {
            current,
            sized: false,
            old: None,
            error: None,
        },
        Attempt::NotCalled(error) => Settled {
            current,
            sized,
            old: None,
            error: Some(error),
        },
        Attempt::Made(made) => Settled {
            current: made,
            sized: true,
            old: Some(current),
            error: None,
        },
        Attempt::Failed(error) => Settled {
            current: empty,
            sized: false,
            old: Some(current),
            error: Some(error),
        },
    }
}

/// Why `Target::submit` failed.
enum SubmitFailed {
    /// A step before `vkQueueSubmit2`: nothing was queued.
    Before(GpuError),
    /// `vkQueueSubmit2` itself, with its result.
    Queue(vk::Result),
}

/// Whether a `vkQueueSubmit2` that failed with `result` left its submission unexecuted, so what it named may be
/// reset and waited on again: only for the two out-of-memory results, which leave the state of what it names
/// unaffected. After any other, `VK_ERROR_DEVICE_LOST` among them, the submission may have run in part.
fn unexecuted(result: vk::Result) -> bool {
    matches!(
        result,
        vk::Result::ERROR_OUT_OF_HOST_MEMORY | vk::Result::ERROR_OUT_OF_DEVICE_MEMORY
    )
}

/// Whether a swapchain put away while the device is idle waits in `retired` for the present fences of the slots
/// `waiting` marks: only where presents carry fences and one is pending. Else idle is all there is to wait for,
/// and it is destroyed at once.
fn retires(present_fences: bool, waiting: [bool; FRAMES]) -> bool {
    present_fences && waiting.contains(&true)
}

/// What a window target owns beside its surface: the current swapchain, the retired ones, and the frames in
/// flight. A swapchain is destroyed by `recreate` where it puts one away (replaced, or passed to a creation that
/// failed) with the device idle and none of its presents pending, else it joins `retired`; by `collect_retired`
/// once its presents are done; by `make_chain` where its views or semaphores could not all be made; and by `Gpu`'s
/// shutdown, with every retired one, once the device is idle, the acquire settled and every pending present fence
/// has signalled. The frames destroy themselves when dropped, unless the shutdown left them to process exit.
pub(crate) struct Target {
    pub(crate) swapchain_fn: khr::swapchain::Device,
    /// The current swapchain: one Vulkan has not retired, or null. The next creation passes it as `oldSwapchain`.
    pub(crate) chain: Chain,
    /// Whether `chain` can be drawn to. Cleared before the first swapchain, by `Attempt::NoSize` and by
    /// `Attempt::Failed`; set by `Attempt::Made`; `Attempt::NotCalled` leaves it as it was.
    sized: bool,
    pub(crate) retired: Vec<Retired>,
    pub(crate) frames: Frames,
    pub(crate) format: vk::SurfaceFormatKHR,
    pub(crate) present_mode: PresentMode,
    /// The next slot to draw with.
    slot: usize,
    /// Whether the swapchain must be made anew before the next frame.
    stale: bool,
    /// How many times the swapchain was made anew since the last frame presented.
    recreates: u32,
    /// Whether `format` is an sRGB format, whose clear values are given linear.
    pub(crate) srgb: bool,
    /// A GPU time read since the last frame presented.
    unread_gpu: Option<Duration>,
    /// The token of the image acquired and not yet presented.
    pending: Option<u64>,
}

impl Target {
    /// The frames, the format and the present mode for `surface`, with no swapchain yet: `Gpu::new` makes the
    /// first through `recreate`.
    pub(crate) fn new(
        instance: &Instance,
        device: &Device,
        surface: &Surface,
        asked: PresentMode,
    ) -> Result<Self, GpuError> {
        let frames = Frames::new(device)?;
        // SAFETY: the device and surface are live.
        let formats = unsafe {
            surface
                .surface_fn
                .get_physical_device_surface_formats(device.physical, surface.surface)
        }
        .map_err(call("vkGetPhysicalDeviceSurfaceFormatsKHR"))?;
        let format = formats
            .iter()
            .find(|f| {
                f.format == vk::Format::B8G8R8A8_SRGB
                    && f.color_space == vk::ColorSpaceKHR::SRGB_NONLINEAR
            })
            .or(formats.first())
            .copied()
            .ok_or(GpuError::NoFormat)?;
        // SAFETY: as above.
        let modes = unsafe {
            surface
                .surface_fn
                .get_physical_device_surface_present_modes(device.physical, surface.surface)
        }
        .map_err(call("vkGetPhysicalDeviceSurfacePresentModesKHR"))?;
        let present_mode = if modes.contains(&asked.vk()) {
            asked
        } else {
            PresentMode::Fifo
        };
        Ok(Self {
            swapchain_fn: khr::swapchain::Device::new(&instance.instance, &device.device),
            chain: Chain::empty(vk::Extent2D::default()),
            sized: false,
            retired: Vec::with_capacity(4 * FRAMES),
            frames,
            srgb: is_srgb(format.format),
            format,
            present_mode,
            slot: 0,
            stale: true,
            recreates: 0,
            unread_gpu: None,
            pending: None,
        })
    }

    /// Notes that the window's size changed, so the next frame makes the swapchain anew.
    pub(crate) fn resize(&mut self) {
        self.stale = true;
    }

    /// The size of the swapchain's images, in physical pixels; `(0, 0)` where there is none to draw to.
    pub(crate) fn extent(&self) -> (u32, u32) {
        if self.sized {
            (self.chain.extent.width, self.chain.extent.height)
        } else {
            (0, 0)
        }
    }

    /// Waits for the device and tries to make a new swapchain from the current one; puts away the one it
    /// replaces, as `settle` says, retiring it where a present of it is pending and destroying it otherwise.
    pub(crate) fn recreate(
        &mut self,
        device: &Device,
        surface: &Surface,
        window: &impl PresentWindow,
    ) -> Result<(), GpuError> {
        // SAFETY: the device is live.
        unsafe { device.device.device_wait_idle() }.map_err(call("vkDeviceWaitIdle"))?;
        let attempt = self.make_chain(device, surface, window);
        let current = mem::replace(&mut self.chain, Chain::empty(vk::Extent2D::default()));
        let settled = settle(
            current,
            self.sized,
            attempt,
            Chain::empty(vk::Extent2D::default()),
        );
        self.chain = settled.current;
        self.sized = settled.sized;
        if let Some(mut old) = settled.old {
            let waiting: [bool; FRAMES] = std::array::from_fn(|i| {
                self.frames.slots.get(i).is_some_and(|s| s.present_pending)
            });
            if retires(device.present_fences, waiting) {
                self.retired.push(Retired {
                    chain: old,
                    waiting,
                });
            } else {
                old.destroy(&device.device, &self.swapchain_fn);
            }
        }
        if let Some(error) = settled.error {
            return Err(error);
        }
        self.stale = false;
        Ok(())
    }

    fn make_chain(
        &self,
        device: &Device,
        surface: &Surface,
        window: &impl PresentWindow,
    ) -> Attempt<Chain, GpuError> {
        // SAFETY: the device and surface are live.
        let caps = match unsafe {
            surface
                .surface_fn
                .get_physical_device_surface_capabilities(device.physical, surface.surface)
        } {
            Ok(caps) => caps,
            Err(result) => {
                return Attempt::NotCalled(call("vkGetPhysicalDeviceSurfaceCapabilitiesKHR")(
                    result,
                ));
            }
        };
        let extent = if caps.current_extent.width == u32::MAX {
            let (width, height) = window.size();
            vk::Extent2D {
                width: width.clamp(caps.min_image_extent.width, caps.max_image_extent.width),
                height: height.clamp(caps.min_image_extent.height, caps.max_image_extent.height),
            }
        } else {
            caps.current_extent
        };
        if extent.width == 0 || extent.height == 0 {
            return Attempt::NoSize;
        }
        let mut count = caps.min_image_count + 1;
        if caps.max_image_count > 0 {
            count = count.min(caps.max_image_count);
        }
        let alpha = [
            vk::CompositeAlphaFlagsKHR::OPAQUE,
            vk::CompositeAlphaFlagsKHR::PRE_MULTIPLIED,
            vk::CompositeAlphaFlagsKHR::POST_MULTIPLIED,
            vk::CompositeAlphaFlagsKHR::INHERIT,
        ]
        .into_iter()
        .find(|&a| caps.supported_composite_alpha.contains(a))
        .unwrap_or(vk::CompositeAlphaFlagsKHR::OPAQUE);
        let info = vk::SwapchainCreateInfoKHR::default()
            .surface(surface.surface)
            .min_image_count(count)
            .image_format(self.format.format)
            .image_color_space(self.format.color_space)
            .image_extent(extent)
            .image_array_layers(1)
            .image_usage(vk::ImageUsageFlags::COLOR_ATTACHMENT)
            .image_sharing_mode(vk::SharingMode::EXCLUSIVE)
            .pre_transform(caps.current_transform)
            .composite_alpha(alpha)
            .present_mode(self.present_mode.vk())
            .clipped(true)
            .old_swapchain(self.chain.swapchain);
        // SAFETY: every value in `info` was offered by the surface; the old swapchain, if any, is this one's
        // current one, which Vulkan has not retired.
        let swapchain = match unsafe { self.swapchain_fn.create_swapchain(&info, None) } {
            Ok(swapchain) => swapchain,
            Err(result) => return Attempt::Failed(call("vkCreateSwapchainKHR")(result)),
        };
        let mut chain = Chain {
            swapchain,
            ..Chain::empty(extent)
        };
        if let Err(error) = chain.fill(&device.device, &self.swapchain_fn, self.format.format) {
            chain.destroy(&device.device, &self.swapchain_fn);
            return Attempt::Failed(error);
        }
        Attempt::Made(chain)
    }

    /// Destroys each retired swapchain whose presents are all done.
    fn collect_retired(&mut self, device: &ash::Device) -> Result<(), GpuError> {
        let slots = &self.frames.slots;
        for retired in &mut self.retired {
            for (index, waiting) in retired.waiting.iter_mut().enumerate() {
                let Some(slot) = slots.get(index).filter(|_| *waiting) else {
                    continue;
                };
                // SAFETY: the fence was made from this device, and has not been reset since the present that
                // marked it here: the slot clears this mark before it reuses the fence.
                let done = unsafe { device.get_fence_status(slot.presented) }
                    .map_err(call("vkGetFenceStatus"))?;
                *waiting = !done;
            }
        }
        let swapchain_fn = &self.swapchain_fn;
        self.retired.retain_mut(|retired| {
            let done = !retired.waiting.contains(&true);
            if done {
                retired.chain.destroy(device, swapchain_fn);
            }
            !done
        });
        Ok(())
    }

    /// Reads the slot's two timestamps from its last submit, which has finished.
    fn read_timestamps(&self, device: &Device, index: usize) -> Result<Option<Duration>, GpuError> {
        let mut stamps = [0_u64; 2];
        // SAFETY: the slot's fence has signalled, so the submit that wrote both queries is done; `stamps` holds
        // two 64-bit results, as TYPE_64 asks.
        let read = unsafe {
            device.device.get_query_pool_results(
                self.frames.queries,
                2 * index as u32,
                &mut stamps,
                vk::QueryResultFlags::TYPE_64,
            )
        };
        match read {
            Ok(()) => {
                let ticks = stamps[1].wrapping_sub(stamps[0]) & device.timestamp_mask;
                let nanos = ticks as f64 * f64::from(device.timestamp_period);
                Ok(Some(Duration::from_nanos(nanos as u64)))
            }
            Err(vk::Result::NOT_READY) => Ok(None),
            Err(result) => Err(GpuError::Call {
                call: "vkGetQueryPoolResults",
                result,
            }),
        }
    }

    /// Readies the next frame: waits for its slot, frees retired swapchains whose presents are done, reads the
    /// slot's last timestamps, makes the swapchain anew if it is stale, and acquires an image.
    pub(crate) fn begin(
        &mut self,
        device: &Device,
        surface: &Surface,
        window: &impl PresentWindow,
        clock: &impl Clock,
    ) -> Result<Begun, GpuError> {
        if self.pending.is_some() {
            return Err(GpuError::NotPresented);
        }
        let index = self.slot;
        let Some(&slot) = self.frames.slots.get(index) else {
            return Err(GpuError::Call {
                call: "frame slot",
                result: vk::Result::ERROR_UNKNOWN,
            });
        };
        // SAFETY: the fence was made from this device.
        unsafe {
            device
                .device
                .wait_for_fences(&[slot.in_flight], true, WAIT_NS)
        }
        .map_err(call("vkWaitForFences"))?;
        if slot.present_pending {
            // SAFETY: as above.
            unsafe {
                device
                    .device
                    .wait_for_fences(&[slot.presented], true, WAIT_NS)
            }
            .map_err(call("vkWaitForFences"))?;
            self.frames.slots[index].present_pending = false;
            for retired in &mut self.retired {
                retired.waiting[index] = false;
            }
        }
        self.collect_retired(&device.device)?;
        if slot.timestamps_pending {
            self.frames.slots[index].timestamps_pending = false;
            if let Some(gpu) = self.read_timestamps(device, index)? {
                self.unread_gpu = Some(gpu);
            }
        }
        if self.stale {
            self.recreate(device, surface, window)?;
            self.recreates += 1;
        }
        if !self.sized {
            return Ok(Begun::NoSurface);
        }

        let start = clock.now();
        // SAFETY: the swapchain and semaphore were made from this device; the semaphore is unsignalled, since
        // the slot's last submit, which waited on it, has finished, and no acquire is pending.
        let acquired = unsafe {
            self.swapchain_fn.acquire_next_image(
                self.chain.swapchain,
                WAIT_NS,
                slot.image_available,
                vk::Fence::null(),
            )
        };
        match acquired {
            Ok((image, suboptimal)) => {
                self.stale |= suboptimal;
                let token = NEXT_ACQUIRE.fetch_add(1, Ordering::Relaxed);
                self.pending = Some(token);
                Ok(Begun::Acquired(Acquired {
                    image,
                    token,
                    start,
                    width: self.chain.extent.width,
                    height: self.chain.extent.height,
                }))
            }
            Err(vk::Result::ERROR_OUT_OF_DATE_KHR) => {
                self.stale = true;
                Ok(Begun::Retry)
            }
            Err(result) => Err(GpuError::Call {
                call: "vkAcquireNextImageKHR",
                result,
            }),
        }
    }

    /// Records the frame `begin` acquired an image for, submits it and presents it. Where it fails before the
    /// submit, it settles the acquire first.
    pub(crate) fn present(
        &mut self,
        device: &Device,
        acquired: Acquired,
        background: [f32; 4],
        record: impl FnOnce(&mut ClearPass<'_>),
    ) -> Result<Presented, GpuError> {
        if self.pending != Some(acquired.token) {
            return Err(GpuError::NotAcquired);
        }
        let index = self.slot;
        let slot = self.frames.slots[index];
        let image = acquired.image;
        match self.submit(device, index, image, background, record) {
            Ok(()) => {}
            // No submit waits on the acquire's semaphore. Where settling fails too, it says so on stderr and
            // the acquire stays pending.
            Err(SubmitFailed::Before(error)) => {
                self.settle_acquire(device);
                return Err(error);
            }
            Err(SubmitFailed::Queue(result)) => {
                if unexecuted(result) {
                    self.settle_acquire(device);
                } else {
                    // The submission may have run in part: leave the frames, and the acquire pending.
                    self.frames.left = true;
                }
                return Err(GpuError::Call {
                    call: "vkQueueSubmit2",
                    result,
                });
            }
        }
        self.pending = None;
        self.frames.slots[index].timestamps_pending = true;

        let wait = [self.chain.render_finished[image as usize]];
        let swapchains = [self.chain.swapchain];
        let images = [image];
        let fences = [slot.presented];
        let mut fence_info = vk::SwapchainPresentFenceInfoEXT::default().fences(&fences);
        let mut present = vk::PresentInfoKHR::default()
            .wait_semaphores(&wait)
            .swapchains(&swapchains)
            .image_indices(&images);
        if device.present_fences {
            present = present.push_next(&mut fence_info);
        }
        // SAFETY: `image` was acquired from this swapchain and is presented once, after the submit that signals
        // `render_finished`.
        let presented = unsafe { self.swapchain_fn.queue_present(device.queue, &present) };
        // The fence is pending wherever the present's queue operations were enqueued: on success, and, by the
        // Vulkan spec's vkQueuePresentKHR, on a request the presentation engine rejects with one of these three.
        let queued = matches!(
            presented,
            Ok(_)
                | Err(vk::Result::ERROR_OUT_OF_DATE_KHR
                    | vk::Result::ERROR_FULL_SCREEN_EXCLUSIVE_MODE_LOST_EXT
                    | vk::Result::ERROR_SURFACE_LOST_KHR)
        );
        self.frames.slots[index].present_pending = device.present_fences && queued;
        let shown = match presented {
            Ok(suboptimal) => {
                self.stale |= suboptimal;
                true
            }
            Err(vk::Result::ERROR_OUT_OF_DATE_KHR) => {
                self.stale = true;
                false
            }
            Err(result) => {
                return Err(GpuError::Call {
                    call: "vkQueuePresentKHR",
                    result,
                });
            }
        };
        self.slot = (index + 1) % FRAMES;
        Ok(Presented {
            shown,
            gpu: self.unread_gpu.take(),
            recreates: mem::take(&mut self.recreates),
            present: self.present_mode,
        })
    }

    /// Resets the slot's fences, records its command buffer and submits it, waiting on the acquire's semaphore.
    /// Until the submit is made, the acquire's signal is one no submit waits on.
    fn submit(
        &self,
        device: &Device,
        index: usize,
        image: u32,
        background: [f32; 4],
        record: impl FnOnce(&mut ClearPass<'_>),
    ) -> Result<(), SubmitFailed> {
        let vk_device = &device.device;
        let slot = self.frames.slots[index];
        let image_index = image as usize;
        // SAFETY: the fence was made from this device and has signalled (`begin` waited for it); no submit
        // uses it.
        unsafe { vk_device.reset_fences(&[slot.in_flight]) }
            .map_err(|result| SubmitFailed::Before(call("vkResetFences")(result)))?;
        if device.present_fences {
            // SAFETY: the fence was made from this device, and no present uses it: `begin` waited for the slot's
            // last present, where one was pending.
            unsafe { vk_device.reset_fences(&[slot.presented]) }
                .map_err(|result| SubmitFailed::Before(call("vkResetFences")(result)))?;
        }
        self.record(vk_device, index, image_index, background, record)
            .map_err(SubmitFailed::Before)?;

        // The wait covers every stage, so the frame's first timestamp is written only once the image is
        // available, and the GPU time leaves out the wait for it.
        let waits = [vk::SemaphoreSubmitInfo::default()
            .semaphore(slot.image_available)
            .stage_mask(vk::PipelineStageFlags2::ALL_COMMANDS)];
        let signals = [vk::SemaphoreSubmitInfo::default()
            .semaphore(self.chain.render_finished[image_index])
            .stage_mask(vk::PipelineStageFlags2::ALL_COMMANDS)];
        let commands = [vk::CommandBufferSubmitInfo::default().command_buffer(slot.commands)];
        let submits = [vk::SubmitInfo2::default()
            .wait_semaphore_infos(&waits)
            .command_buffer_infos(&commands)
            .signal_semaphore_infos(&signals)];
        // SAFETY: the command buffer is recorded and not in use, its slot's fence is unsignalled, and every
        // handle came from this device.
        unsafe { vk_device.queue_submit2(device.queue, &submits, slot.in_flight) }
            .map_err(SubmitFailed::Queue)
    }

    /// Settles an image `begin` acquired that no submit has waited on: an empty submit waits on the acquire's
    /// semaphore and signals the slot's in-flight fence, which this waits for, so the semaphore holds no pending
    /// signal and may be used or destroyed. The swapchain is then marked stale, so the acquired image goes with
    /// it. `true` where nothing was pending or it settled; `false`, after a line on stderr, where it could not.
    /// Where the frames are already left, or the settling submit fails, the acquire stays pending, so `begin`
    /// refuses and a shutdown leaves the frames to process exit; a submit that failed other than for want of
    /// memory leaves the frames too. Once the settling submit is made the acquire is no longer pending, even where
    /// the wait for its fence then fails: that fence is the one `begin` waits on next.
    pub(crate) fn settle_acquire(&mut self, device: &Device) -> bool {
        if self.pending.is_none() {
            return true;
        }
        if self.frames.left {
            complain(format_args!(
                "not waiting on an acquired image's semaphore: a failed submit may still use the frames"
            ));
            return false;
        }
        let Some(&slot) = self.frames.slots.get(self.slot) else {
            complain(format_args!(
                "waiting on an acquired image's semaphore: frame slot {} does not exist",
                self.slot
            ));
            return false;
        };
        let vk_device = &device.device;
        // SAFETY: the fence was made from this device, and no submit uses it: the slot's last submit has
        // finished (`begin` waited for it), and the acquire's own submit never ran.
        if let Err(result) = unsafe { vk_device.reset_fences(&[slot.in_flight]) } {
            complain(format_args!(
                "waiting on an acquired image's semaphore: vkResetFences failed: {result}"
            ));
            return false;
        }
        let waits = [vk::SemaphoreSubmitInfo::default()
            .semaphore(slot.image_available)
            .stage_mask(vk::PipelineStageFlags2::ALL_COMMANDS)];
        let submits = [vk::SubmitInfo2::default().wait_semaphore_infos(&waits)];
        // SAFETY: the semaphore has the acquire's signal pending, which no other submit waits on, and the fence
        // is unsignalled and unused.
        let queued = unsafe { vk_device.queue_submit2(device.queue, &submits, slot.in_flight) };
        if let Err(result) = queued {
            complain(format_args!(
                "waiting on an acquired image's semaphore: vkQueueSubmit2 failed: {result}"
            ));
            if !unexecuted(result) {
                self.frames.left = true;
            }
            return false;
        }
        // The semaphore's wait is queued: no second settling may wait on it again.
        self.pending = None;
        self.stale = true;
        // SAFETY: the fence was made from this device.
        let waited = unsafe { vk_device.wait_for_fences(&[slot.in_flight], true, WAIT_NS) };
        if let Err(result) = waited {
            complain(format_args!(
                "waiting on an acquired image's semaphore: vkWaitForFences failed: {result}"
            ));
            return false;
        }
        true
    }

    /// Hands `take` each GPU time not yet given, waiting for each slot's last submit to finish.
    pub(crate) fn read_unread(
        &mut self,
        device: &Device,
        mut take: impl FnMut(Duration),
    ) -> Result<(), GpuError> {
        if let Some(gpu) = self.unread_gpu.take() {
            take(gpu);
        }
        for index in 0..self.frames.slots.len() {
            let slot = self.frames.slots[index];
            if !slot.timestamps_pending {
                continue;
            }
            // SAFETY: the fence was made from this device.
            unsafe {
                device
                    .device
                    .wait_for_fences(&[slot.in_flight], true, WAIT_NS)
            }
            .map_err(call("vkWaitForFences"))?;
            self.frames.slots[index].timestamps_pending = false;
            if let Some(gpu) = self.read_timestamps(device, index)? {
                take(gpu);
            }
        }
        Ok(())
    }

    /// Records the slot's command buffer: the background's clear, the caller's clears, and a timestamp either
    /// side.
    fn record(
        &self,
        device: &ash::Device,
        index: usize,
        image: usize,
        background: [f32; 4],
        clears: impl FnOnce(&mut ClearPass<'_>),
    ) -> Result<(), GpuError> {
        let commands = self.frames.slots[index].commands;
        let queries = self.frames.queries;
        let first = 2 * index as u32;
        let extent = self.chain.extent;
        let target = self.chain.images[image];

        // SAFETY: the slot's last submit has finished (its fence signalled), and the pool allows a reset.
        unsafe { device.reset_command_buffer(commands, vk::CommandBufferResetFlags::empty()) }
            .map_err(call("vkResetCommandBuffer"))?;
        let begin = vk::CommandBufferBeginInfo::default()
            .flags(vk::CommandBufferUsageFlags::ONE_TIME_SUBMIT);
        // SAFETY: the command buffer was just reset.
        unsafe { device.begin_command_buffer(commands, &begin) }
            .map_err(call("vkBeginCommandBuffer"))?;
        // SAFETY: recording; both queries are the slot's own, outside any rendering.
        unsafe { device.cmd_reset_query_pool(commands, queries, first, 2) };
        // SAFETY: recording; the query was reset just above.
        unsafe {
            device.cmd_write_timestamp2(
                commands,
                vk::PipelineStageFlags2::TOP_OF_PIPE,
                queries,
                first,
            )
        };

        let to_attachment = [vk::ImageMemoryBarrier2::default()
            .src_stage_mask(vk::PipelineStageFlags2::COLOR_ATTACHMENT_OUTPUT)
            .src_access_mask(vk::AccessFlags2::NONE)
            .dst_stage_mask(vk::PipelineStageFlags2::COLOR_ATTACHMENT_OUTPUT)
            .dst_access_mask(vk::AccessFlags2::COLOR_ATTACHMENT_WRITE)
            .old_layout(vk::ImageLayout::UNDEFINED)
            .new_layout(vk::ImageLayout::COLOR_ATTACHMENT_OPTIMAL)
            .image(target)
            .subresource_range(COLOR_RANGE)];
        // SAFETY: recording; the barrier names an image of this device's swapchain.
        unsafe {
            device.cmd_pipeline_barrier2(
                commands,
                &vk::DependencyInfo::default().image_memory_barriers(&to_attachment),
            )
        };

        let attachments = [vk::RenderingAttachmentInfo::default()
            .image_view(self.chain.views[image])
            .image_layout(vk::ImageLayout::COLOR_ATTACHMENT_OPTIMAL)
            .load_op(vk::AttachmentLoadOp::CLEAR)
            .store_op(vk::AttachmentStoreOp::STORE)
            .clear_value(vk::ClearValue {
                color: vk::ClearColorValue {
                    float32: background,
                },
            })];
        let area = vk::Rect2D {
            offset: vk::Offset2D::default(),
            extent,
        };
        let rendering = vk::RenderingInfo::default()
            .render_area(area)
            .layer_count(1)
            .color_attachments(&attachments);
        // SAFETY: recording; the view is the target image's, now in COLOR_ATTACHMENT_OPTIMAL.
        unsafe { device.cmd_begin_rendering(commands, &rendering) };
        let mut pass = ClearPass {
            device,
            commands,
            width: extent.width,
            height: extent.height,
        };
        clears(&mut pass);
        // SAFETY: rendering began above.
        unsafe { device.cmd_end_rendering(commands) };

        let to_present = [vk::ImageMemoryBarrier2::default()
            .src_stage_mask(vk::PipelineStageFlags2::COLOR_ATTACHMENT_OUTPUT)
            .src_access_mask(vk::AccessFlags2::COLOR_ATTACHMENT_WRITE)
            .dst_stage_mask(vk::PipelineStageFlags2::NONE)
            .dst_access_mask(vk::AccessFlags2::NONE)
            .old_layout(vk::ImageLayout::COLOR_ATTACHMENT_OPTIMAL)
            .new_layout(vk::ImageLayout::PRESENT_SRC_KHR)
            .image(target)
            .subresource_range(COLOR_RANGE)];
        // SAFETY: recording; as for the first barrier.
        unsafe {
            device.cmd_pipeline_barrier2(
                commands,
                &vk::DependencyInfo::default().image_memory_barriers(&to_present),
            )
        };
        // SAFETY: recording; the query was reset above.
        unsafe {
            device.cmd_write_timestamp2(
                commands,
                vk::PipelineStageFlags2::BOTTOM_OF_PIPE,
                queries,
                first + 1,
            )
        };
        // SAFETY: recording began above.
        unsafe { device.end_command_buffer(commands) }.map_err(call("vkEndCommandBuffer"))?;
        Ok(())
    }
}

/// Whether `format` is one of Vulkan 1.3's uncompressed `_SRGB` formats: every `_SRGB` format a swapchain
/// image used as a colour attachment can have, since a compressed one cannot be a colour attachment.
fn is_srgb(format: vk::Format) -> bool {
    matches!(
        format,
        vk::Format::R8_SRGB
            | vk::Format::R8G8_SRGB
            | vk::Format::R8G8B8_SRGB
            | vk::Format::B8G8R8_SRGB
            | vk::Format::R8G8B8A8_SRGB
            | vk::Format::B8G8R8A8_SRGB
            | vk::Format::A8B8G8R8_SRGB_PACK32
    )
}

impl<W: PresentWindow> Gpu<W> {
    /// Readies the next frame: waits for its slot, frees retired swapchains whose presents are done, reads the
    /// slot's last timestamps, makes the swapchain anew if it is stale or the window was resized, and acquires
    /// an image, reading `clock` just before the acquire.
    ///
    /// # Errors
    ///
    /// [`GpuError::NoWindow`] where the GPU holds no window; [`GpuError::NotPresented`] where the last image
    /// acquired was never presented; and a Vulkan call's failure, other than an out-of-date swapchain, which
    /// gives [`Begun::Retry`].
    pub fn begin(&mut self, clock: &impl Clock) -> Result<Begun, GpuError> {
        let (Some(target), Some(surface), Some(window)) = (
            self.target.as_mut(),
            self.surface.as_ref(),
            self.window.as_ref(),
        ) else {
            return Err(GpuError::NoWindow);
        };
        target.begin(&self.device, surface, window, clock)
    }

    /// Records the frame `begin` acquired an image for: the image cleared to `background`, then each clear
    /// `record` makes, in its order; a timestamp either side; then submits it and presents it. Each colour is
    /// red, green, blue and alpha as the image's format takes a clear value: linear for an sRGB format
    /// ([`is_srgb`](Self::is_srgb)).
    ///
    /// # Errors
    ///
    /// [`GpuError::NoWindow`] where the GPU holds no window; [`GpuError::NotAcquired`] where `acquired` is not
    /// the image this GPU's last `begin` acquired; and a Vulkan call's failure, other than an out-of-date
    /// swapchain, which is made anew on the next `begin`. Where a call fails before the frame is submitted, the
    /// acquire is waited on through an empty submit and the swapchain made anew on the next `begin`; where that
    /// wait fails too, it says so on stderr and `begin` gives [`GpuError::NotPresented`] from then on.
    pub fn present(
        &mut self,
        acquired: Acquired,
        background: [f32; 4],
        record: impl FnOnce(&mut ClearPass<'_>),
    ) -> Result<Presented, GpuError> {
        let Some(target) = self.target.as_mut() else {
            return Err(GpuError::NoWindow);
        };
        target.present(&self.device, acquired, background, record)
    }

    /// Hands `take` each GPU time not yet given in a [`Presented`], waiting for each slot's last submit to
    /// finish: for a run's last frames, at shutdown.
    ///
    /// # Errors
    ///
    /// [`GpuError::NoWindow`] where the GPU holds no window; and a failure to wait for a slot's fence or read
    /// its timestamps.
    pub fn read_unread(&mut self, take: impl FnMut(Duration)) -> Result<(), GpuError> {
        let Some(target) = self.target.as_mut() else {
            return Err(GpuError::NoWindow);
        };
        target.read_unread(&self.device, take)
    }

    /// Notes that the window's size changed, so the next `begin` makes the swapchain anew. Does nothing where
    /// the GPU holds no window.
    pub fn resize(&mut self) {
        if let Some(target) = self.target.as_mut() {
            target.resize();
        }
    }

    /// The size of the swapchain's images, in physical pixels, width then height: what the last frame was
    /// drawn at, unless the swapchain has been made anew since; `(0, 0)` where the GPU holds no window or there
    /// is no swapchain to draw to.
    #[must_use]
    pub fn extent(&self) -> (u32, u32) {
        self.target.as_ref().map_or((0, 0), Target::extent)
    }

    /// Whether the window's images have an sRGB format, which encodes a clear value on write, so a colour is
    /// given to [`present`](Self::present) linear; `false` where the GPU holds no window.
    #[must_use]
    pub fn is_srgb(&self) -> bool {
        self.target.as_ref().is_some_and(|target| target.srgb)
    }
}

#[cfg(test)]
mod tests {
    use ash::vk;

    use super::{Attempt, FRAMES, Settled, retires, settle, unexecuted};

    #[test]
    fn only_a_submit_that_failed_for_want_of_memory_may_be_settled_again() {
        assert!(unexecuted(vk::Result::ERROR_OUT_OF_HOST_MEMORY));
        assert!(unexecuted(vk::Result::ERROR_OUT_OF_DEVICE_MEMORY));
        assert!(!unexecuted(vk::Result::ERROR_DEVICE_LOST));
        assert!(!unexecuted(vk::Result::ERROR_UNKNOWN));
    }

    /// A swapchain by its handle, 0 for null, as `settle` moves it.
    const NULL: u64 = 0;

    fn settled(
        current: u64,
        sized: bool,
        attempt: Attempt<u64, &'static str>,
    ) -> Settled<u64, &'static str> {
        settle(current, sized, attempt, NULL)
    }

    #[test]
    fn a_swapchain_made_becomes_current_and_the_one_it_replaced_is_put_away() {
        assert_eq!(
            settled(1, true, Attempt::Made(2)),
            Settled {
                current: 2,
                sized: true,
                old: Some(1),
                error: None
            }
        );
        // The first, from no swapchain: the null one put away is nothing to destroy.
        assert_eq!(settled(NULL, false, Attempt::Made(1)).old, Some(NULL));
    }

    #[test]
    fn with_no_size_the_current_swapchain_stays_and_the_next_creation_passes_it_as_old() {
        let minimised = settled(1, true, Attempt::NoSize);
        assert_eq!(
            minimised,
            Settled {
                current: 1,
                sized: false,
                old: None,
                error: None
            }
        );
        let restored = settled(minimised.current, minimised.sized, Attempt::Made(2));
        assert_eq!(restored.old, Some(1));
        assert!(restored.sized);
    }

    #[test]
    fn a_creation_that_failed_after_the_call_puts_the_current_one_away_so_a_retry_passes_null() {
        let before = (1, true);
        let failed = settled(
            before.0,
            before.1,
            Attempt::Failed("vkCreateSwapchainKHR failed"),
        );
        assert_eq!(
            failed,
            Settled {
                current: NULL,
                sized: false,
                old: Some(1),
                error: Some("vkCreateSwapchainKHR failed")
            }
        );
        let retried = settled(failed.current, failed.sized, Attempt::Made(2));
        assert_eq!(retried.old, Some(NULL));
    }

    #[test]
    fn a_failure_before_the_call_leaves_the_swapchains_as_they_were() {
        let before = (1, true);
        let failed = settled(before.0, before.1, Attempt::NotCalled("caps failed"));
        assert_eq!((failed.current, failed.sized), before);
        assert_eq!(failed.old, None);
        assert_eq!(failed.error, Some("caps failed"));
    }

    #[test]
    fn a_swapchain_put_away_waits_only_for_present_fences_that_are_pending() {
        let none = [false; FRAMES];
        let mut one = none;
        one[1] = true;
        assert!(retires(true, one));
        assert!(!retires(true, none));
        assert!(!retires(false, one));
    }
}
