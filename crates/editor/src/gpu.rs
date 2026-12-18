//! The viewport's Vulkan renderer: one window's surface, swapchain and frames, behind a safe API.
//!
//! The `Renderer` holds the winit window it draws to inside `Base`, which destroys the surface before it
//! drops the window. On drop the renderer waits for the device and for each pending present; then each
//! object goes after everything made from it or using it: the swapchains (each one's semaphores and views
//! before it), the frames' sync objects and pools, the device, the surface, the debug messenger, the
//! instance, the loader, and last the window. Where a present fence does not signal, the renderer destroys
//! none of what that fence may guard nor anything those objects depend on, as `Drop for Renderer` says.
//!
//! A frame clears the image and then each rectangle the scene draws, in its order, with no pipeline and no
//! shader. Two frames are in flight. Design: `docs/design/editor.md`.
#![expect(
    unsafe_code,
    reason = "Vulkan through ash; each call is one unsafe block behind the Renderer's safe API"
)]

use std::ffi::{CStr, c_void};
use std::fmt;
use std::mem::{self, ManuallyDrop};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

use ash::{ext, khr, vk};
use winit::window::Window;

use crate::scene::{Extent, Scene, Srgb};
use crate::stats::{self, Clock, Sample};
use crate::win32::{self, Win32Error};

/// Frames in flight.
const FRAMES: usize = 2;
/// The longest the renderer waits on a fence or an acquire, in nanoseconds, before it reports a failure.
const WAIT_NS: u64 = 5_000_000_000;
/// The viewport's background.
const BACKGROUND: Srgb = Srgb([0.15, 0.15, 0.16]);
const VALIDATION_LAYER: &CStr = c"VK_LAYER_KHRONOS_validation";

/// Errors the validation layer has reported in this process.
static VALIDATION_ERRORS: AtomicU64 = AtomicU64::new(0);

/// How many errors the validation layer has reported in this process.
pub(crate) fn validation_errors() -> u64 {
    VALIDATION_ERRORS.load(Ordering::Relaxed)
}

/// The present mode asked for on the command line.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum PresentMode {
    Fifo,
    Mailbox,
    Immediate,
}

impl PresentMode {
    /// The mode a command-line word names.
    pub(crate) fn parse(word: &str) -> Option<Self> {
        match word {
            "fifo" => Some(Self::Fifo),
            "mailbox" => Some(Self::Mailbox),
            "immediate" => Some(Self::Immediate),
            _ => None,
        }
    }

    fn vk(self) -> vk::PresentModeKHR {
        match self {
            Self::Fifo => vk::PresentModeKHR::FIFO,
            Self::Mailbox => vk::PresentModeKHR::MAILBOX,
            Self::Immediate => vk::PresentModeKHR::IMMEDIATE,
        }
    }
}

fn mode_name(mode: vk::PresentModeKHR) -> &'static str {
    match mode {
        vk::PresentModeKHR::FIFO => "fifo",
        vk::PresentModeKHR::MAILBOX => "mailbox",
        vk::PresentModeKHR::IMMEDIATE => "immediate",
        vk::PresentModeKHR::FIFO_RELAXED => "fifo-relaxed",
        _ => "other",
    }
}

/// How the renderer is set up.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct Options {
    /// The present mode to use where the surface offers it; FIFO where it does not.
    pub(crate) present: PresentMode,
    /// Whether to turn on the validation layer and count what it reports.
    pub(crate) validate: bool,
}

/// What `Renderer::begin` found.
#[must_use]
pub(crate) enum Begun {
    /// An image is acquired; `Renderer::draw` must follow, with this.
    Acquired(Acquired),
    /// The swapchain was out of date; it is made anew on the next `begin`.
    Retry,
    /// The surface has no size: nothing can be drawn until the window is resized.
    NoSurface,
}

/// An image `Renderer::begin` acquired, which only `Renderer::draw` takes.
#[must_use]
pub(crate) struct Acquired {
    image: u32,
    /// When the acquire was called, by the frame's clock.
    start: Duration,
}

/// What one frame draws.
pub(crate) struct Frame<'a> {
    pub(crate) scene: &'a Scene,
    /// The clock the frame's CPU time is read from.
    pub(crate) clock: &'a Clock,
}

/// What `Renderer::draw` did with a frame.
pub(crate) struct Drew {
    /// What was measured since the last sample.
    pub(crate) sample: Sample,
    /// Whether the present was accepted: `false` where it was rejected as out of date, so the frame was
    /// never shown.
    pub(crate) shown: bool,
}

/// Why the renderer failed.
#[derive(Debug)]
pub(crate) enum GpuError {
    /// The Vulkan loader could not be loaded.
    Load(ash::LoadingError),
    /// A Vulkan call returned an error.
    Call {
        call: &'static str,
        result: vk::Result,
    },
    /// The instance's Vulkan version is below 1.3.
    Version(u32),
    /// The window gave no handle a surface can be made from.
    Window(Win32Error),
    /// The window's handle carries no HINSTANCE.
    NoHinstance,
    /// No device meets the renderer's needs.
    NoDevice,
    /// The surface offers no format.
    NoFormat,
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
            Self::Window(error) => write!(f, "no surface for the window: {error}"),
            Self::NoHinstance => f.write_str("the window's handle carries no HINSTANCE"),
            Self::NoDevice => f.write_str(
                "no device offers Vulkan 1.3 with dynamicRendering and synchronization2, VK_KHR_swapchain, \
                 and a graphics queue with timestamps that presents to this window",
            ),
            Self::NoFormat => f.write_str("the surface offers no format"),
        }
    }
}

impl std::error::Error for GpuError {}

/// Maps a failed Vulkan call's result to an error that names the call.
fn call(name: &'static str) -> impl Fn(vk::Result) -> GpuError {
    move |result| GpuError::Call { call: name, result }
}

fn named(names: &[vk::ExtensionProperties], name: &CStr) -> bool {
    names
        .iter()
        .any(|p| p.extension_name_as_c_str().is_ok_and(|n| n == name))
}

/// Prints what the validation layer reports, and counts the errors.
///
/// # Safety
///
/// Vulkan calls it with `data` null or pointing to message data valid for the call.
unsafe extern "system" fn on_message(
    severity: vk::DebugUtilsMessageSeverityFlagsEXT,
    _types: vk::DebugUtilsMessageTypeFlagsEXT,
    data: *const vk::DebugUtilsMessengerCallbackDataEXT<'_>,
    _user: *mut c_void,
) -> vk::Bool32 {
    if severity.contains(vk::DebugUtilsMessageSeverityFlagsEXT::ERROR) {
        VALIDATION_ERRORS.fetch_add(1, Ordering::Relaxed);
    }
    // SAFETY: Vulkan passes null or a pointer to message data valid for this call.
    let data = unsafe { data.as_ref() };
    // SAFETY: a message, where Vulkan gives one, is a NUL-terminated string valid for this call.
    let message = data.and_then(|d| unsafe { d.message_as_c_str() });
    let text = message.map(CStr::to_string_lossy).unwrap_or_default();
    stats::complain(format_args!("vulkan {severity:?}: {text}"));
    vk::FALSE
}

/// Owns the loader, the instance, the debug messenger, the surface and the window the surface was made
/// for, and destroys them in reverse order.
struct Base {
    /// The loader, unloaded only once the instance is destroyed.
    entry: ManuallyDrop<ash::Entry>,
    instance: ash::Instance,
    debug: Option<(ext::debug_utils::Instance, vk::DebugUtilsMessengerEXT)>,
    surface_fn: khr::surface::Instance,
    surface: vk::SurfaceKHR,
    /// Whether `VK_EXT_surface_maintenance1` is on, which `VK_EXT_swapchain_maintenance1` needs.
    surface_maintenance: bool,
    /// The window the surface was made for, dropped only once the surface is destroyed.
    window: ManuallyDrop<Window>,
    /// Set when a swapchain made from the surface is left alive: then the surface, the debug messenger, the
    /// instance, the loader and the window are left to process exit with it.
    abandoned: bool,
}

impl Base {
    fn new(window: Window, validate: bool) -> Result<Self, GpuError> {
        // SAFETY: loads the system's Vulkan loader, which is trusted to be a conforming implementation; the
        // `Entry` keeps it loaded for as long as anything made from it lives, in `Base`.
        let entry = unsafe { ash::Entry::load() }.map_err(GpuError::Load)?;
        // SAFETY: `entry` is loaded, and the call takes nothing else.
        let version = unsafe { entry.try_enumerate_instance_version() }
            .map_err(call("vkEnumerateInstanceVersion"))?
            .unwrap_or(vk::API_VERSION_1_0);
        if version < vk::API_VERSION_1_3 {
            return Err(GpuError::Version(version));
        }
        // SAFETY: `entry` is loaded, and no layer is named.
        let available = unsafe { entry.enumerate_instance_extension_properties(None) }
            .map_err(call("vkEnumerateInstanceExtensionProperties"))?;

        let mut extensions = vec![
            khr::surface::NAME.as_ptr(),
            khr::win32_surface::NAME.as_ptr(),
        ];
        let surface_maintenance = named(&available, khr::get_surface_capabilities2::NAME)
            && named(&available, ext::surface_maintenance1::NAME);
        if surface_maintenance {
            extensions.push(khr::get_surface_capabilities2::NAME.as_ptr());
            extensions.push(ext::surface_maintenance1::NAME.as_ptr());
        }
        let mut layers = Vec::new();
        let mut debug_utils = false;
        if validate {
            // SAFETY: `entry` is loaded, and the call takes nothing else.
            let offered = unsafe { entry.enumerate_instance_layer_properties() }
                .map_err(call("vkEnumerateInstanceLayerProperties"))?;
            if offered
                .iter()
                .any(|p| p.layer_name_as_c_str().is_ok_and(|n| n == VALIDATION_LAYER))
            {
                layers.push(VALIDATION_LAYER.as_ptr());
            } else {
                stats::complain(format_args!(
                    "--validate: VK_LAYER_KHRONOS_validation is not installed"
                ));
            }
            debug_utils = named(&available, ext::debug_utils::NAME);
            if debug_utils {
                extensions.push(ext::debug_utils::NAME.as_ptr());
            } else {
                stats::complain(format_args!(
                    "--validate: VK_EXT_debug_utils is not offered; nothing is counted"
                ));
            }
        }

        let app = vk::ApplicationInfo::default()
            .application_name(c"O2 editor")
            .api_version(vk::API_VERSION_1_3);
        let info = vk::InstanceCreateInfo::default()
            .application_info(&app)
            .enabled_extension_names(&extensions)
            .enabled_layer_names(&layers);
        // SAFETY: `info` and every name it points to outlive the call.
        let instance =
            unsafe { entry.create_instance(&info, None) }.map_err(call("vkCreateInstance"))?;
        let surface_fn = khr::surface::Instance::new(&entry, &instance);
        let mut base = Self {
            entry: ManuallyDrop::new(entry),
            instance,
            debug: None,
            surface_fn,
            surface: vk::SurfaceKHR::null(),
            surface_maintenance,
            window: ManuallyDrop::new(window),
            abandoned: false,
        };

        if debug_utils {
            let loader = ext::debug_utils::Instance::new(&base.entry, &base.instance);
            let info = vk::DebugUtilsMessengerCreateInfoEXT::default()
                .message_severity(
                    vk::DebugUtilsMessageSeverityFlagsEXT::WARNING
                        | vk::DebugUtilsMessageSeverityFlagsEXT::ERROR,
                )
                .message_type(
                    vk::DebugUtilsMessageTypeFlagsEXT::GENERAL
                        | vk::DebugUtilsMessageTypeFlagsEXT::VALIDATION
                        | vk::DebugUtilsMessageTypeFlagsEXT::PERFORMANCE,
                )
                .pfn_user_callback(Some(on_message));
            // SAFETY: the instance has VK_EXT_debug_utils on, and `on_message` reads only what Vulkan passes it.
            let messenger = unsafe { loader.create_debug_utils_messenger(&info, None) }
                .map_err(call("vkCreateDebugUtilsMessengerEXT"))?;
            base.debug = Some((loader, messenger));
        }

        let handle = win32::handle_of(&*base.window).map_err(GpuError::Window)?;
        let hinstance = handle.hinstance.ok_or(GpuError::NoHinstance)?.get();
        let info = vk::Win32SurfaceCreateInfoKHR::default()
            .hinstance(hinstance)
            .hwnd(handle.hwnd.get());
        let loader = khr::win32_surface::Instance::new(&base.entry, &base.instance);
        // SAFETY: the HWND and HINSTANCE are those of `base.window`, which `Base` drops only after it has
        // destroyed the surface, and not at all where it leaves the surface to process exit.
        base.surface = unsafe { loader.create_win32_surface(&info, None) }
            .map_err(call("vkCreateWin32SurfaceKHR"))?;
        Ok(base)
    }
}

impl Drop for Base {
    fn drop(&mut self) {
        if self.abandoned {
            return;
        }
        // SAFETY: the device and the swapchains made from the surface are gone by now: `Base` is dropped after
        // the Renderer's own drop and after `Gpu`. A null surface is allowed.
        unsafe { self.surface_fn.destroy_surface(self.surface, None) };
        if let Some((loader, messenger)) = self.debug.take() {
            // SAFETY: the messenger was made from this instance and is destroyed once.
            unsafe { loader.destroy_debug_utils_messenger(messenger, None) };
        }
        // SAFETY: every object made from the instance has been destroyed above or by an owner dropped earlier.
        unsafe { self.instance.destroy_instance(None) };
        // SAFETY: the instance, the last thing made through the loader, is destroyed just above, and `entry` is
        // not used again.
        unsafe { ManuallyDrop::drop(&mut self.entry) };
        // SAFETY: the surface made for the window is destroyed above, and `window` is not used again.
        unsafe { ManuallyDrop::drop(&mut self.window) };
    }
}

/// The device the renderer picked, before it is opened.
struct Choice {
    physical: vk::PhysicalDevice,
    family: u32,
    properties: vk::PhysicalDeviceProperties,
    timestamp_bits: u32,
    present_fences: bool,
}

impl Base {
    /// The first device that meets the renderer's needs, a discrete one before any other.
    fn choose(&self) -> Result<Choice, GpuError> {
        // SAFETY: the instance is live.
        let devices = unsafe { self.instance.enumerate_physical_devices() }
            .map_err(call("vkEnumeratePhysicalDevices"))?;
        let mut best: Option<Choice> = None;
        for physical in devices {
            let Some(choice) = self.suitable(physical)? else {
                continue;
            };
            let discrete =
                |c: &Choice| c.properties.device_type == vk::PhysicalDeviceType::DISCRETE_GPU;
            if best
                .as_ref()
                .is_none_or(|b| !discrete(b) && discrete(&choice))
            {
                best = Some(choice);
            }
        }
        best.ok_or(GpuError::NoDevice)
    }

    fn suitable(&self, physical: vk::PhysicalDevice) -> Result<Option<Choice>, GpuError> {
        // SAFETY: `physical` was enumerated from this live instance.
        let properties = unsafe { self.instance.get_physical_device_properties(physical) };
        if properties.api_version < vk::API_VERSION_1_3 {
            return Ok(None);
        }
        // SAFETY: as above.
        let extensions = unsafe {
            self.instance
                .enumerate_device_extension_properties(physical)
        }
        .map_err(call("vkEnumerateDeviceExtensionProperties"))?;
        if !named(&extensions, khr::swapchain::NAME) {
            return Ok(None);
        }
        let maintenance_offered =
            self.surface_maintenance && named(&extensions, ext::swapchain_maintenance1::NAME);

        let mut vulkan13 = vk::PhysicalDeviceVulkan13Features::default();
        let mut maintenance = vk::PhysicalDeviceSwapchainMaintenance1FeaturesEXT::default();
        let mut features = vk::PhysicalDeviceFeatures2::default().push_next(&mut vulkan13);
        if maintenance_offered {
            features = features.push_next(&mut maintenance);
        }
        // SAFETY: as above; each struct chained to `features` extends it and outlives the call.
        unsafe {
            self.instance
                .get_physical_device_features2(physical, &mut features)
        };
        if vulkan13.dynamic_rendering == vk::FALSE || vulkan13.synchronization2 == vk::FALSE {
            return Ok(None);
        }
        let present_fences = maintenance_offered && maintenance.swapchain_maintenance1 == vk::TRUE;

        // SAFETY: as above.
        let families = unsafe {
            self.instance
                .get_physical_device_queue_family_properties(physical)
        };
        for (index, family) in families.iter().enumerate() {
            let Ok(index) = u32::try_from(index) else {
                break;
            };
            if !family.queue_flags.contains(vk::QueueFlags::GRAPHICS)
                || family.timestamp_valid_bits == 0
            {
                continue;
            }
            // SAFETY: `index` is one of this device's queue families, and the surface is live.
            let presents = unsafe {
                self.surface_fn
                    .get_physical_device_surface_support(physical, index, self.surface)
            }
            .map_err(call("vkGetPhysicalDeviceSurfaceSupportKHR"))?;
            if presents {
                let timestamp_bits = family.timestamp_valid_bits;
                return Ok(Some(Choice {
                    physical,
                    family: index,
                    properties,
                    timestamp_bits,
                    present_fences,
                }));
            }
        }
        Ok(None)
    }
}

/// Owns the logical device, and destroys it.
struct Gpu {
    device: ash::Device,
    swapchain_fn: khr::swapchain::Device,
    physical: vk::PhysicalDevice,
    family: u32,
    queue: vk::Queue,
    /// Whether each present carries a fence (`VK_EXT_swapchain_maintenance1`), so a retired swapchain is
    /// destroyed once its presents are done rather than after the device goes idle.
    present_fences: bool,
    timestamp_mask: u64,
    /// Nanoseconds per timestamp tick.
    timestamp_period: f32,
    /// Set when a swapchain made from the device is left alive, so the device is left to process exit with
    /// it.
    abandoned: bool,
}

impl Gpu {
    fn new(base: &Base, choice: &Choice) -> Result<Self, GpuError> {
        let priorities = [1.0];
        let queues = [vk::DeviceQueueCreateInfo::default()
            .queue_family_index(choice.family)
            .queue_priorities(&priorities)];
        let mut extensions = vec![khr::swapchain::NAME.as_ptr()];
        if choice.present_fences {
            extensions.push(ext::swapchain_maintenance1::NAME.as_ptr());
        }
        let mut vulkan13 = vk::PhysicalDeviceVulkan13Features::default()
            .dynamic_rendering(true)
            .synchronization2(true);
        let mut maintenance = vk::PhysicalDeviceSwapchainMaintenance1FeaturesEXT::default()
            .swapchain_maintenance1(true);
        let mut info = vk::DeviceCreateInfo::default()
            .queue_create_infos(&queues)
            .enabled_extension_names(&extensions)
            .push_next(&mut vulkan13);
        if choice.present_fences {
            info = info.push_next(&mut maintenance);
        }
        // SAFETY: `choice.physical` came from this instance, every feature and extension asked for was offered
        // by it, and `info` with all it points to outlives the call.
        let device = unsafe { base.instance.create_device(choice.physical, &info, None) }
            .map_err(call("vkCreateDevice"))?;
        // SAFETY: queue 0 of `choice.family` was asked for when the device was made.
        let queue = unsafe { device.get_device_queue(choice.family, 0) };
        let timestamp_mask = if choice.timestamp_bits >= 64 {
            u64::MAX
        } else {
            (1 << choice.timestamp_bits) - 1
        };
        Ok(Self {
            swapchain_fn: khr::swapchain::Device::new(&base.instance, &device),
            device,
            physical: choice.physical,
            family: choice.family,
            queue,
            present_fences: choice.present_fences,
            timestamp_mask,
            timestamp_period: choice.properties.limits.timestamp_period,
            abandoned: false,
        })
    }
}

impl Drop for Gpu {
    fn drop(&mut self) {
        if self.abandoned {
            return;
        }
        // SAFETY: every object made from the device has been destroyed by the Renderer's drop and by `Frames`,
        // both of which run before this, after the device went idle.
        unsafe { self.device.destroy_device(None) };
    }
}

/// One frame in flight's objects.
#[derive(Clone, Copy)]
struct Slot {
    commands: vk::CommandBuffer,
    /// Signalled by acquire, waited on by the submit.
    image_available: vk::Semaphore,
    /// Signalled when the slot's submit is done.
    in_flight: vk::Fence,
    /// Signalled when the presentation engine is done with the slot's last present; null without
    /// `VK_EXT_swapchain_maintenance1`.
    presented: vk::Fence,
    present_pending: bool,
    /// Set on submit, cleared when the slot's two timestamps are read, so none is read twice.
    timestamps_pending: bool,
}

/// Owns the command pool, the timestamp queries and each slot's sync objects, and destroys them.
struct Frames {
    device: ash::Device,
    pool: vk::CommandPool,
    queries: vk::QueryPool,
    slots: Vec<Slot>,
}

impl Frames {
    fn new(gpu: &Gpu) -> Result<Self, GpuError> {
        let device = &gpu.device;
        let mut frames = Self {
            device: device.clone(),
            pool: vk::CommandPool::null(),
            queries: vk::QueryPool::null(),
            slots: Vec::with_capacity(FRAMES),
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
        for slot in &self.slots {
            // SAFETY: the device is idle (the Renderer's drop waited for it, or nothing was ever submitted), so
            // no queue or present still uses these; a null handle is allowed.
            unsafe { self.device.destroy_semaphore(slot.image_available, None) };
            // SAFETY: as above.
            unsafe { self.device.destroy_fence(slot.in_flight, None) };
            // SAFETY: as above; the Renderer's drop waited for every pending present fence, and nulled the
            // handle of any that did not signal.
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
struct Chain {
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
    fn fill(&mut self, gpu: &Gpu, format: vk::Format) -> Result<(), GpuError> {
        // SAFETY: the swapchain was made from this device.
        self.images = unsafe { gpu.swapchain_fn.get_swapchain_images(self.swapchain) }
            .map_err(call("vkGetSwapchainImagesKHR"))?;
        for &image in &self.images {
            let info = vk::ImageViewCreateInfo::default()
                .image(image)
                .view_type(vk::ImageViewType::TYPE_2D)
                .format(format)
                .subresource_range(COLOR_RANGE);
            // SAFETY: `image` belongs to this device's swapchain and `format` is the one it was made with.
            let view = unsafe { gpu.device.create_image_view(&info, None) }
                .map_err(call("vkCreateImageView"))?;
            self.views.push(view);
            // SAFETY: the device is live.
            let semaphore = unsafe {
                gpu.device
                    .create_semaphore(&vk::SemaphoreCreateInfo::default(), None)
            }
            .map_err(call("vkCreateSemaphore"))?;
            self.render_finished.push(semaphore);
        }
        Ok(())
    }

    /// Destroys the views, the semaphores and the swapchain. The caller has made sure no queue or present
    /// still uses them.
    fn destroy(&mut self, gpu: &Gpu) {
        for semaphore in self.render_finished.drain(..) {
            // SAFETY: the caller has made sure no submit or present still uses it.
            unsafe { gpu.device.destroy_semaphore(semaphore, None) };
        }
        for view in self.views.drain(..) {
            // SAFETY: as above.
            unsafe { gpu.device.destroy_image_view(view, None) };
        }
        self.images.clear();
        // SAFETY: as above; a null swapchain is allowed.
        unsafe { gpu.swapchain_fn.destroy_swapchain(self.swapchain, None) };
        self.swapchain = vk::SwapchainKHR::null();
    }
}

/// A swapchain replaced while some of its presents may still be pending: it is destroyed once the present
/// fence of each slot marked here has signalled.
struct Retired {
    chain: Chain,
    waiting: [bool; FRAMES],
}

const COLOR_RANGE: vk::ImageSubresourceRange = vk::ImageSubresourceRange {
    aspect_mask: vk::ImageAspectFlags::COLOR,
    base_mip_level: 0,
    level_count: 1,
    base_array_layer: 0,
    layer_count: 1,
};

/// Draws a scene into one window.
pub(crate) struct Renderer {
    // Destroyed by `drop` once the device is idle and every pending present fence has signalled; left to
    // process exit where one did not.
    chain: Chain,
    retired: Vec<Retired>,
    // Each of these destroys what it owns when dropped, in this order: fields drop in declaration order,
    // after `drop` has run. `drop` may leave some of it to process exit; it says what on stderr.
    frames: Frames,
    gpu: Gpu,
    base: Base,
    format: vk::SurfaceFormatKHR,
    present_mode: vk::PresentModeKHR,
    /// The next slot to draw with.
    slot: usize,
    /// Whether the swapchain must be made anew before the next frame.
    stale: bool,
    /// How many times the swapchain was made anew since the last sample.
    recreates: u32,
    /// Whether `format` is an sRGB format, whose clear values are given linear.
    srgb: bool,
    /// A GPU time read since the last sample.
    unread_gpu: Option<Duration>,
}

impl Renderer {
    /// A renderer for `window`, which it takes and keeps until it is dropped.
    ///
    /// # Errors
    ///
    /// When the Vulkan loader cannot be loaded, the instance is below Vulkan 1.3, the window gives no Win32
    /// handle or no HINSTANCE, no device meets the renderer's needs, the surface offers no format, or a
    /// Vulkan call fails.
    pub(crate) fn new(window: Window, options: Options) -> Result<Self, GpuError> {
        let base = Base::new(window, options.validate)?;
        let choice = base.choose()?;
        let gpu = Gpu::new(&base, &choice)?;
        let frames = Frames::new(&gpu)?;

        // SAFETY: the device and surface are live.
        let formats = unsafe {
            base.surface_fn
                .get_physical_device_surface_formats(gpu.physical, base.surface)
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
            base.surface_fn
                .get_physical_device_surface_present_modes(gpu.physical, base.surface)
        }
        .map_err(call("vkGetPhysicalDeviceSurfacePresentModesKHR"))?;
        let wanted = options.present.vk();
        let present_mode = if modes.contains(&wanted) {
            wanted
        } else {
            vk::PresentModeKHR::FIFO
        };

        let name = choice
            .properties
            .device_name_as_c_str()
            .map(CStr::to_string_lossy)
            .unwrap_or_default();
        stats::say(format_args!(
            "device: {name} ({:?})",
            choice.properties.device_type
        ));
        stats::say(format_args!(
            "present: {} asked, {} in use; format {:?}",
            mode_name(wanted),
            mode_name(present_mode),
            format.format
        ));
        stats::say(format_args!(
            "retired swapchains: {}",
            if gpu.present_fences {
                "destroyed when their present fences signal (VK_EXT_swapchain_maintenance1)"
            } else {
                "destroyed after vkDeviceWaitIdle (no VK_EXT_swapchain_maintenance1)"
            }
        ));

        let mut renderer = Self {
            chain: Chain::empty(vk::Extent2D::default()),
            retired: Vec::with_capacity(4 * FRAMES),
            frames,
            gpu,
            base,
            srgb: is_srgb(format.format),
            format,
            present_mode,
            slot: 0,
            stale: true,
            recreates: 0,
            unread_gpu: None,
        };
        renderer.recreate()?;
        Ok(renderer)
    }

    /// The window the renderer draws to.
    pub(crate) fn window(&self) -> &Window {
        &self.base.window
    }

    /// The size of the swapchain's images, in physical pixels: what the last frame was drawn at, unless the
    /// swapchain has been made anew since.
    pub(crate) fn extent(&self) -> Extent {
        Extent {
            width: self.chain.extent.width,
            height: self.chain.extent.height,
        }
    }

    /// Notes that the window's size changed, so the next frame makes the swapchain anew.
    pub(crate) fn resize(&mut self) {
        self.stale = true;
    }

    /// Waits for the device, makes a new swapchain from the old one, and retires the old one.
    fn recreate(&mut self) -> Result<(), GpuError> {
        // SAFETY: the device is live.
        unsafe { self.gpu.device.device_wait_idle() }.map_err(call("vkDeviceWaitIdle"))?;
        let next = self.make_chain()?;
        let old = mem::replace(&mut self.chain, next);
        let waiting: [bool; FRAMES] =
            std::array::from_fn(|i| self.frames.slots.get(i).is_some_and(|s| s.present_pending));
        if self.gpu.present_fences && waiting.contains(&true) {
            self.retired.push(Retired {
                chain: old,
                waiting,
            });
        } else {
            // The device is idle, and either no present is pending or, with no present fences, idle is all
            // that can be waited for.
            let mut old = old;
            old.destroy(&self.gpu);
        }
        self.stale = false;
        Ok(())
    }

    fn make_chain(&self) -> Result<Chain, GpuError> {
        let (gpu, base) = (&self.gpu, &self.base);
        // SAFETY: the device and surface are live.
        let caps = unsafe {
            base.surface_fn
                .get_physical_device_surface_capabilities(gpu.physical, base.surface)
        }
        .map_err(call("vkGetPhysicalDeviceSurfaceCapabilitiesKHR"))?;
        let extent = if caps.current_extent.width == u32::MAX {
            let size = self.base.window.inner_size();
            vk::Extent2D {
                width: size
                    .width
                    .clamp(caps.min_image_extent.width, caps.max_image_extent.width),
                height: size
                    .height
                    .clamp(caps.min_image_extent.height, caps.max_image_extent.height),
            }
        } else {
            caps.current_extent
        };
        if extent.width == 0 || extent.height == 0 {
            return Ok(Chain::empty(extent));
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
            .surface(base.surface)
            .min_image_count(count)
            .image_format(self.format.format)
            .image_color_space(self.format.color_space)
            .image_extent(extent)
            .image_array_layers(1)
            .image_usage(vk::ImageUsageFlags::COLOR_ATTACHMENT)
            .image_sharing_mode(vk::SharingMode::EXCLUSIVE)
            .pre_transform(caps.current_transform)
            .composite_alpha(alpha)
            .present_mode(self.present_mode)
            .clipped(true)
            .old_swapchain(self.chain.swapchain);
        // SAFETY: every value in `info` was offered by the surface; the old swapchain, if any, is this one's.
        let swapchain = unsafe { gpu.swapchain_fn.create_swapchain(&info, None) }
            .map_err(call("vkCreateSwapchainKHR"))?;
        let mut chain = Chain {
            swapchain,
            ..Chain::empty(extent)
        };
        if let Err(error) = chain.fill(gpu, self.format.format) {
            chain.destroy(gpu);
            return Err(error);
        }
        Ok(chain)
    }

    /// Destroys each retired swapchain whose presents are all done.
    fn collect_retired(&mut self) -> Result<(), GpuError> {
        let (gpu, slots) = (&self.gpu, &self.frames.slots);
        for retired in &mut self.retired {
            for (index, waiting) in retired.waiting.iter_mut().enumerate() {
                let Some(slot) = slots.get(index).filter(|_| *waiting) else {
                    continue;
                };
                // SAFETY: the fence was made from this device, and has not been reset since the present that
                // marked it here: the slot clears this mark before it reuses the fence.
                let done = unsafe { gpu.device.get_fence_status(slot.presented) }
                    .map_err(call("vkGetFenceStatus"))?;
                *waiting = !done;
            }
        }
        self.retired.retain_mut(|retired| {
            let done = !retired.waiting.contains(&true);
            if done {
                retired.chain.destroy(gpu);
            }
            !done
        });
        Ok(())
    }

    /// Reads the slot's two timestamps from its last submit, which has finished.
    fn read_timestamps(&self, index: usize) -> Result<Option<Duration>, GpuError> {
        let mut stamps = [0_u64; 2];
        // SAFETY: the slot's fence has signalled, so the submit that wrote both queries is done; `stamps` holds
        // two 64-bit results, as TYPE_64 asks.
        let read = unsafe {
            self.gpu.device.get_query_pool_results(
                self.frames.queries,
                2 * index as u32,
                &mut stamps,
                vk::QueryResultFlags::TYPE_64,
            )
        };
        match read {
            Ok(()) => {
                let ticks = stamps[1].wrapping_sub(stamps[0]) & self.gpu.timestamp_mask;
                let nanos = ticks as f64 * f64::from(self.gpu.timestamp_period);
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
    ///
    /// # Errors
    ///
    /// When a Vulkan call fails, other than an out-of-date swapchain, which gives `Begun::Retry`.
    pub(crate) fn begin(&mut self, clock: &Clock) -> Result<Begun, GpuError> {
        let index = self.slot;
        let Some(&slot) = self.frames.slots.get(index) else {
            return Err(GpuError::Call {
                call: "frame slot",
                result: vk::Result::ERROR_UNKNOWN,
            });
        };
        let device = &self.gpu.device;
        // SAFETY: the fence was made from this device.
        unsafe { device.wait_for_fences(&[slot.in_flight], true, WAIT_NS) }
            .map_err(call("vkWaitForFences"))?;
        if slot.present_pending {
            // SAFETY: as above.
            unsafe { device.wait_for_fences(&[slot.presented], true, WAIT_NS) }
                .map_err(call("vkWaitForFences"))?;
            self.frames.slots[index].present_pending = false;
            for retired in &mut self.retired {
                retired.waiting[index] = false;
            }
        }
        self.collect_retired()?;
        if slot.timestamps_pending {
            self.frames.slots[index].timestamps_pending = false;
            if let Some(gpu) = self.read_timestamps(index)? {
                self.unread_gpu = Some(gpu);
            }
        }
        if self.stale {
            self.recreate()?;
            self.recreates += 1;
        }
        if self.chain.swapchain == vk::SwapchainKHR::null() {
            return Ok(Begun::NoSurface);
        }

        let start = clock.now();
        // SAFETY: the swapchain and semaphore were made from this device; the semaphore is unsignalled, since
        // the slot's last submit, which waited on it, has finished.
        let acquired = unsafe {
            self.gpu.swapchain_fn.acquire_next_image(
                self.chain.swapchain,
                WAIT_NS,
                slot.image_available,
                vk::Fence::null(),
            )
        };
        match acquired {
            Ok((image, suboptimal)) => {
                self.stale |= suboptimal;
                Ok(Begun::Acquired(Acquired { image, start }))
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

    /// Draws the frame `begin` acquired an image for, presents it, and gives what was measured since the
    /// last sample and whether the present was accepted.
    ///
    /// # Errors
    ///
    /// When a Vulkan call fails, other than an out-of-date swapchain, which is made anew on the next frame.
    pub(crate) fn draw(&mut self, acquired: Acquired, frame: &Frame<'_>) -> Result<Drew, GpuError> {
        let index = self.slot;
        let slot = self.frames.slots[index];
        let Acquired { image, start } = acquired;
        let image_index = image as usize;
        // SAFETY: the fence was made from this device and has signalled (`begin` waited for it); no submit
        // uses it.
        unsafe { self.gpu.device.reset_fences(&[slot.in_flight]) }
            .map_err(call("vkResetFences"))?;
        self.record(index, image_index, frame.scene)?;

        let device = &self.gpu.device;
        let render_finished = self.chain.render_finished[image_index];
        // The wait covers every stage, so the frame's first timestamp is written only once the image is
        // available, and the GPU time leaves out the wait for it.
        let waits = [vk::SemaphoreSubmitInfo::default()
            .semaphore(slot.image_available)
            .stage_mask(vk::PipelineStageFlags2::ALL_COMMANDS)];
        let signals = [vk::SemaphoreSubmitInfo::default()
            .semaphore(render_finished)
            .stage_mask(vk::PipelineStageFlags2::ALL_COMMANDS)];
        let commands = [vk::CommandBufferSubmitInfo::default().command_buffer(slot.commands)];
        let submits = [vk::SubmitInfo2::default()
            .wait_semaphore_infos(&waits)
            .command_buffer_infos(&commands)
            .signal_semaphore_infos(&signals)];
        // SAFETY: the command buffer is recorded and not in use, its slot's fence is unsignalled, and every
        // handle came from this device.
        unsafe { device.queue_submit2(self.gpu.queue, &submits, slot.in_flight) }
            .map_err(call("vkQueueSubmit2"))?;
        self.frames.slots[index].timestamps_pending = true;

        let wait = [render_finished];
        let swapchains = [self.chain.swapchain];
        let images = [image];
        let fences = [slot.presented];
        let mut fence_info = vk::SwapchainPresentFenceInfoEXT::default().fences(&fences);
        let mut present = vk::PresentInfoKHR::default()
            .wait_semaphores(&wait)
            .swapchains(&swapchains)
            .image_indices(&images);
        if self.gpu.present_fences {
            // SAFETY: the fence has signalled (`begin` waited for it, or it was never used) and no present
            // uses it.
            unsafe { device.reset_fences(&fences) }.map_err(call("vkResetFences"))?;
            present = present.push_next(&mut fence_info);
        }
        // SAFETY: `image` was acquired from this swapchain and is presented once, after the submit that signals
        // `render_finished`.
        let presented = unsafe {
            self.gpu
                .swapchain_fn
                .queue_present(self.gpu.queue, &present)
        };
        // The fence is pending wherever the present's queue operations were enqueued: on success, and, by the
        // Vulkan spec's vkQueuePresentKHR, on a request the presentation engine rejects with one of these three.
        let queued = matches!(
            presented,
            Ok(_)
                | Err(vk::Result::ERROR_OUT_OF_DATE_KHR
                    | vk::Result::ERROR_FULL_SCREEN_EXCLUSIVE_MODE_LOST_EXT
                    | vk::Result::ERROR_SURFACE_LOST_KHR)
        );
        self.frames.slots[index].present_pending = self.gpu.present_fences && queued;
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
        let sample = Sample {
            cpu: frame.clock.now().saturating_sub(start),
            gpu: self.unread_gpu.take(),
            recreates: mem::take(&mut self.recreates),
            extent: self.extent(),
            present: mode_name(self.present_mode),
        };
        Ok(Drew { sample, shown })
    }

    /// Hands `take` each GPU time not yet given in a sample, waiting for each slot's last submit to finish:
    /// for a run's last frames, at shutdown.
    ///
    /// # Errors
    ///
    /// When waiting for a slot's fence or reading its timestamps fails.
    pub(crate) fn read_unread(&mut self, mut take: impl FnMut(Duration)) -> Result<(), GpuError> {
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
                self.gpu
                    .device
                    .wait_for_fences(&[slot.in_flight], true, WAIT_NS)
            }
            .map_err(call("vkWaitForFences"))?;
            self.frames.slots[index].timestamps_pending = false;
            if let Some(gpu) = self.read_timestamps(index)? {
                take(gpu);
            }
        }
        Ok(())
    }

    /// The clear value for `color`, which is sRGB-encoded: made linear where `is_srgb` holds for the format,
    /// which then encodes it again on write, and passed as it is for any other.
    fn clear_color(&self, color: Srgb) -> vk::ClearValue {
        let [r, g, b] = if self.srgb {
            color.to_linear()
        } else {
            color.0
        };
        vk::ClearValue {
            color: vk::ClearColorValue {
                float32: [r, g, b, 1.0],
            },
        }
    }

    /// Records the slot's command buffer: the clear, the scene's rectangles, and a timestamp either side.
    fn record(&self, index: usize, image: usize, scene: &Scene) -> Result<(), GpuError> {
        let device = &self.gpu.device;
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

        let background = self.clear_color(BACKGROUND);
        let attachments = [vk::RenderingAttachmentInfo::default()
            .image_view(self.chain.views[image])
            .image_layout(vk::ImageLayout::COLOR_ATTACHMENT_OPTIMAL)
            .load_op(vk::AttachmentLoadOp::CLEAR)
            .store_op(vk::AttachmentStoreOp::STORE)
            .clear_value(background)];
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
        for drawn in scene.drawn(self.extent()) {
            let rect = drawn.rect();
            let clear = [vk::ClearAttachment {
                aspect_mask: vk::ImageAspectFlags::COLOR,
                color_attachment: 0,
                clear_value: self.clear_color(drawn.color()),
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
            // SAFETY: inside rendering; `drawn` clips each rectangle to the render area, which is the whole
            // image, and leaves out one with no pixels.
            unsafe { device.cmd_clear_attachments(commands, &clear, &rects) };
        }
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

impl Drop for Renderer {
    fn drop(&mut self) {
        // SAFETY: the device is live.
        if let Err(result) = unsafe { self.gpu.device.device_wait_idle() } {
            stats::complain(format_args!(
                "vkDeviceWaitIdle failed at shutdown: {result}"
            ));
        }
        let mut abandoned = false;
        for slot in self.frames.slots.iter_mut().filter(|s| s.present_pending) {
            // SAFETY: the fence was made from this device.
            if let Err(result) = unsafe {
                self.gpu
                    .device
                    .wait_for_fences(&[slot.presented], true, WAIT_NS)
            } {
                stats::complain(format_args!("a present fence failed at shutdown: {result}"));
                // The presentation engine may still signal it: its handle is dropped, not destroyed.
                slot.presented = vk::Fence::null();
                abandoned = true;
            }
        }
        if abandoned {
            // A present that may not be done can still be using any swapchain and its semaphores, so none is
            // destroyed, nor anything they depend on: `Gpu` and `Base` then leave theirs too.
            stats::complain(format_args!(
                "leaving the swapchains, their semaphores and views, the unsignalled present fences, the \
                 device, the surface, the debug messenger, the instance, the Vulkan loader and the window to \
                 process exit"
            ));
            self.gpu.abandoned = true;
            self.base.abandoned = true;
            return;
        }
        self.chain.destroy(&self.gpu);
        for mut retired in self.retired.drain(..) {
            retired.chain.destroy(&self.gpu);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{PresentMode, mode_name};

    #[test]
    fn present_modes_parse_from_their_command_line_words() {
        for (word, mode) in [
            ("fifo", PresentMode::Fifo),
            ("mailbox", PresentMode::Mailbox),
            ("immediate", PresentMode::Immediate),
        ] {
            assert_eq!(PresentMode::parse(word), Some(mode));
            assert_eq!(mode_name(mode.vk()), word);
        }
        assert_eq!(PresentMode::parse("vsync"), None);
    }
}
