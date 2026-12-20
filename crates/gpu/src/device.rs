//! The device the GPU picks, and the logical device and its queue. Design: `docs/design/editor.md`.
#![expect(
    unsafe_code,
    reason = "Vulkan through ash; each call is one unsafe block behind the Gpu's safe API"
)]

use ash::{ext, khr, vk};

use crate::GpuError;
use crate::error::call;
use crate::instance::{Instance, named};

/// What a device must present to: a surface and the loader of its functions.
pub(crate) struct PresentTo<'a> {
    pub(crate) surface_fn: &'a khr::surface::Instance,
    pub(crate) surface: vk::SurfaceKHR,
}

/// The device the GPU picked, before it is opened.
pub(crate) struct Choice {
    physical: vk::PhysicalDevice,
    family: u32,
    pub(crate) properties: vk::PhysicalDeviceProperties,
    timestamp_bits: u32,
    present_fences: bool,
    swapchain: bool,
}

/// The first device that meets the GPU's needs, a discrete one before any other. With `present`, a device must
/// also offer `VK_KHR_swapchain` and a queue family that presents to its surface; with none, no surface function
/// is called.
pub(crate) fn choose(
    instance: &Instance,
    present: Option<&PresentTo<'_>>,
) -> Result<Choice, GpuError> {
    // SAFETY: the instance is live.
    let devices = unsafe { instance.instance.enumerate_physical_devices() }
        .map_err(call("vkEnumeratePhysicalDevices"))?;
    let mut best: Option<Choice> = None;
    for physical in devices {
        let Some(choice) = suitable(instance, physical, present)? else {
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
    best.ok_or(GpuError::NoDevice {
        present: present.is_some(),
    })
}

fn suitable(
    instance: &Instance,
    physical: vk::PhysicalDevice,
    present: Option<&PresentTo<'_>>,
) -> Result<Option<Choice>, GpuError> {
    let vk_instance = &instance.instance;
    // SAFETY: `physical` was enumerated from this live instance.
    let properties = unsafe { vk_instance.get_physical_device_properties(physical) };
    if properties.api_version < vk::API_VERSION_1_3 {
        return Ok(None);
    }
    // SAFETY: as above.
    let extensions = unsafe { vk_instance.enumerate_device_extension_properties(physical) }
        .map_err(call("vkEnumerateDeviceExtensionProperties"))?;
    if present.is_some() && !named(&extensions, khr::swapchain::NAME) {
        return Ok(None);
    }
    let maintenance_offered = present.is_some()
        && instance.surface_maintenance
        && named(&extensions, ext::swapchain_maintenance1::NAME);

    let mut vulkan13 = vk::PhysicalDeviceVulkan13Features::default();
    let mut maintenance = vk::PhysicalDeviceSwapchainMaintenance1FeaturesEXT::default();
    let mut features = vk::PhysicalDeviceFeatures2::default().push_next(&mut vulkan13);
    if maintenance_offered {
        features = features.push_next(&mut maintenance);
    }
    // SAFETY: as above; each struct chained to `features` extends it and outlives the call.
    unsafe { vk_instance.get_physical_device_features2(physical, &mut features) };
    if vulkan13.dynamic_rendering == vk::FALSE || vulkan13.synchronization2 == vk::FALSE {
        return Ok(None);
    }
    let present_fences = maintenance_offered && maintenance.swapchain_maintenance1 == vk::TRUE;

    // SAFETY: as above.
    let families = unsafe { vk_instance.get_physical_device_queue_family_properties(physical) };
    for (index, family) in families.iter().enumerate() {
        let Ok(index) = u32::try_from(index) else {
            break;
        };
        if !family.queue_flags.contains(vk::QueueFlags::GRAPHICS)
            || family.timestamp_valid_bits == 0
        {
            continue;
        }
        let presents = if let Some(to) = present {
            // SAFETY: `index` is one of this device's queue families, and the surface is live.
            unsafe {
                to.surface_fn
                    .get_physical_device_surface_support(physical, index, to.surface)
            }
            .map_err(call("vkGetPhysicalDeviceSurfaceSupportKHR"))?
        } else {
            true
        };
        if presents {
            return Ok(Some(Choice {
                physical,
                family: index,
                properties,
                timestamp_bits: family.timestamp_valid_bits,
                present_fences,
                swapchain: present.is_some(),
            }));
        }
    }
    Ok(None)
}

/// Owns the logical device, and destroys it once everything made from it is gone.
pub(crate) struct Device {
    pub(crate) device: ash::Device,
    pub(crate) physical: vk::PhysicalDevice,
    pub(crate) family: u32,
    pub(crate) queue: vk::Queue,
    /// Whether each present carries a fence (`VK_EXT_swapchain_maintenance1`), so a retired swapchain is
    /// destroyed once its presents are done rather than after the device goes idle.
    pub(crate) present_fences: bool,
    pub(crate) timestamp_mask: u64,
    /// Nanoseconds per timestamp tick.
    pub(crate) timestamp_period: f32,
    /// Set when an object made from the device is left alive, so the device is left to process exit with it.
    pub(crate) abandoned: bool,
}

impl Device {
    pub(crate) fn new(instance: &Instance, choice: &Choice) -> Result<Self, GpuError> {
        let priorities = [1.0];
        let queues = [vk::DeviceQueueCreateInfo::default()
            .queue_family_index(choice.family)
            .queue_priorities(&priorities)];
        let mut extensions = Vec::new();
        if choice.swapchain {
            extensions.push(khr::swapchain::NAME.as_ptr());
        }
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
        let device = unsafe {
            instance
                .instance
                .create_device(choice.physical, &info, None)
        }
        .map_err(call("vkCreateDevice"))?;
        // SAFETY: queue 0 of `choice.family` was asked for when the device was made.
        let queue = unsafe { device.get_device_queue(choice.family, 0) };
        let timestamp_mask = if choice.timestamp_bits >= 64 {
            u64::MAX
        } else {
            (1 << choice.timestamp_bits) - 1
        };
        Ok(Self {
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

impl Drop for Device {
    fn drop(&mut self) {
        if self.abandoned {
            return;
        }
        // SAFETY: every object made from the device has been destroyed by its owner, each dropped before this
        // after the device went idle.
        unsafe { self.device.destroy_device(None) };
    }
}
