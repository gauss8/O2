//! The present modes a caller may ask for, and their names.

use ash::vk;

/// A present mode: the one asked for, used where the surface offers it; FIFO where it does not.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PresentMode {
    /// `VK_PRESENT_MODE_FIFO_KHR`: one image a refresh, which every surface offers.
    Fifo,
    /// `VK_PRESENT_MODE_MAILBOX_KHR`.
    Mailbox,
    /// `VK_PRESENT_MODE_IMMEDIATE_KHR`.
    Immediate,
}

impl PresentMode {
    /// Its name, as the frame statistics print it: `fifo`, `mailbox` or `immediate`.
    #[must_use]
    pub fn name(self) -> &'static str {
        match self {
            Self::Fifo => "fifo",
            Self::Mailbox => "mailbox",
            Self::Immediate => "immediate",
        }
    }

    pub(crate) fn vk(self) -> vk::PresentModeKHR {
        match self {
            Self::Fifo => vk::PresentModeKHR::FIFO,
            Self::Mailbox => vk::PresentModeKHR::MAILBOX,
            Self::Immediate => vk::PresentModeKHR::IMMEDIATE,
        }
    }
}

#[cfg(test)]
mod tests {
    use ash::vk;

    use super::PresentMode;

    #[test]
    fn each_mode_names_its_vulkan_mode() {
        for (mode, vk_mode, name) in [
            (PresentMode::Fifo, vk::PresentModeKHR::FIFO, "fifo"),
            (PresentMode::Mailbox, vk::PresentModeKHR::MAILBOX, "mailbox"),
            (
                PresentMode::Immediate,
                vk::PresentModeKHR::IMMEDIATE,
                "immediate",
            ),
        ] {
            assert_eq!(mode.vk(), vk_mode);
            assert_eq!(mode.name(), name);
        }
    }
}
