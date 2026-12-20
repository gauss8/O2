//! The Vulkan loader, the instance and the debug messenger, and the count of what the validation layer reports.
//! Design: `docs/design/editor.md`.
#![expect(
    unsafe_code,
    reason = "Vulkan through ash; each call is one unsafe block behind the Gpu's safe API"
)]

use std::ffi::{CStr, c_void};
use std::mem::ManuallyDrop;
use std::sync::atomic::{AtomicU64, Ordering};

use ash::{ext, khr, vk};

use crate::GpuError;
use crate::error::{call, complain};
use crate::gpu::Validation;

const VALIDATION_LAYER: &CStr = c"VK_LAYER_KHRONOS_validation";

/// Errors the validation layer has reported in this process.
static VALIDATION_ERRORS: AtomicU64 = AtomicU64::new(0);

/// How many errors the validation layer has reported in this process.
#[must_use]
pub fn validation_errors() -> u64 {
    VALIDATION_ERRORS.load(Ordering::Relaxed)
}

/// Whether `names` holds the extension `name`.
pub(crate) fn named(names: &[vk::ExtensionProperties], name: &CStr) -> bool {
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
    complain(format_args!("vulkan {severity:?}: {text}"));
    vk::FALSE
}

/// Owns the loader, the instance and the debug messenger, and destroys them in reverse order: dropped only after
/// everything made from the instance, the surface and the device among them.
pub(crate) struct Instance {
    /// The loader, unloaded only once the instance is destroyed.
    entry: ManuallyDrop<ash::Entry>,
    pub(crate) instance: ash::Instance,
    debug: Option<(ext::debug_utils::Instance, vk::DebugUtilsMessengerEXT)>,
    /// Whether `VK_EXT_surface_maintenance1` is on, which `VK_EXT_swapchain_maintenance1` needs.
    pub(crate) surface_maintenance: bool,
    /// What `--validate` found, where it was asked for.
    pub(crate) validation: Option<Validation>,
    /// Set when an object made from the instance is left alive: then the debug messenger, the instance and the
    /// loader are left to process exit with it.
    pub(crate) abandoned: bool,
}

impl Instance {
    /// An instance of Vulkan 1.3 at least, with the surface extensions where `surface` holds, and with the
    /// validation layer and the debug messenger where `validate` holds and they are offered.
    pub(crate) fn new(validate: bool, surface: bool) -> Result<Self, GpuError> {
        // SAFETY: loads the system's Vulkan loader, which is trusted to be a conforming implementation; the
        // `Entry` keeps it loaded for as long as anything made from it lives, in `Instance`.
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

        let mut extensions = Vec::new();
        let mut surface_maintenance = false;
        if surface {
            // Asked for whether offered or not: where one is missing, vkCreateInstance fails and says so.
            extensions.push(khr::surface::NAME.as_ptr());
            extensions.push(khr::win32_surface::NAME.as_ptr());
            surface_maintenance = named(&available, khr::get_surface_capabilities2::NAME)
                && named(&available, ext::surface_maintenance1::NAME);
            if surface_maintenance {
                extensions.push(khr::get_surface_capabilities2::NAME.as_ptr());
                extensions.push(ext::surface_maintenance1::NAME.as_ptr());
            }
        }
        let mut layers = Vec::new();
        let mut validation = None;
        if validate {
            // SAFETY: `entry` is loaded, and the call takes nothing else.
            let offered = unsafe { entry.enumerate_instance_layer_properties() }
                .map_err(call("vkEnumerateInstanceLayerProperties"))?;
            let layer = offered
                .iter()
                .any(|p| p.layer_name_as_c_str().is_ok_and(|n| n == VALIDATION_LAYER));
            if layer {
                layers.push(VALIDATION_LAYER.as_ptr());
            } else {
                complain(format_args!(
                    "--validate: VK_LAYER_KHRONOS_validation is not installed"
                ));
            }
            let debug_utils = named(&available, ext::debug_utils::NAME);
            if debug_utils {
                extensions.push(ext::debug_utils::NAME.as_ptr());
            } else {
                complain(format_args!(
                    "--validate: VK_EXT_debug_utils is not offered; nothing is counted"
                ));
            }
            validation = Some(Validation { layer, debug_utils });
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
        let mut owner = Self {
            entry: ManuallyDrop::new(entry),
            instance,
            debug: None,
            surface_maintenance,
            validation,
            abandoned: false,
        };

        if validation.is_some_and(|v| v.debug_utils) {
            let loader = ext::debug_utils::Instance::new(&owner.entry, &owner.instance);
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
            owner.debug = Some((loader, messenger));
        }
        Ok(owner)
    }

    /// The loader the instance was made through, for the extension loaders that need it.
    pub(crate) fn entry(&self) -> &ash::Entry {
        &self.entry
    }
}

impl Drop for Instance {
    fn drop(&mut self) {
        if self.abandoned {
            return;
        }
        if let Some((loader, messenger)) = self.debug.take() {
            // SAFETY: the messenger was made from this instance and is destroyed once.
            unsafe { loader.destroy_debug_utils_messenger(messenger, None) };
        }
        // SAFETY: every object made from the instance, the surface and the device among them, has been destroyed
        // by its owner, which the `Gpu` drops before this.
        unsafe { self.instance.destroy_instance(None) };
        // SAFETY: the instance, the last thing made through the loader, is destroyed just above, and `entry` is
        // not used again.
        unsafe { ManuallyDrop::drop(&mut self.entry) };
    }
}
