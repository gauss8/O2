//! The O2 renderer: what the viewport draws, through the GPU owner's safe API.
//!
//! A frame clears the acquired image to the background, then clears each [`Quad`] its caller lays out for that
//! image's size, in order, each in an sRGB colour made linear where the image's format is sRGB. It holds no unsafe
//! code, no window and no Vulkan object, and prints nothing. Design: `docs/design/editor.md`.
//!
//! Draw one frame with a `Gpu` that presents to a window:
//!
//! ```no_run
//! use std::time::{Duration, Instant};
//!
//! use o2_gpu::{Begun, Clock, Gpu, PresentWindow};
//! use o2_renderer::{PixelRect, Quad, Renderer, Srgb};
//!
//! struct Wall(Instant);
//!
//! impl Clock for Wall {
//!     fn now(&self) -> Duration {
//!         self.0.elapsed()
//!     }
//! }
//!
//! fn frame<W: PresentWindow>(gpu: &mut Gpu<W>, clock: &Wall) -> Result<(), Box<dyn std::error::Error>> {
//!     let Begun::Acquired(acquired) = gpu.begin(clock)? else {
//!         return Ok(());
//!     };
//!     let square = |extent: o2_renderer::Extent| Quad {
//!         rect: PixelRect { x: 0, y: 0, width: extent.width / 2, height: extent.height / 2 },
//!         color: Srgb([1.0, 0.5, 0.0]),
//!     };
//!     let drew = Renderer::new().draw(gpu, acquired, |extent| [square(extent)], clock)?;
//!     println!("{} x {}", drew.sample.extent.width, drew.sample.extent.height);
//!     Ok(())
//! }
//! ```

use std::fmt;
use std::time::Duration;

use o2_gpu::{Acquired, Clock, Gpu, GpuError, PresentWindow, Rect};

/// The viewport's background.
const BACKGROUND: Srgb = Srgb([0.15, 0.15, 0.16]);

/// A surface's size in physical pixels.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Extent {
    /// The width.
    pub width: u32,
    /// The height.
    pub height: u32,
}

/// A rectangle in physical pixels, from the top-left corner of the surface it is given for, +y down.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PixelRect {
    /// The left edge.
    pub x: i32,
    /// The top edge.
    pub y: i32,
    /// The width.
    pub width: u32,
    /// The height.
    pub height: u32,
}

/// A colour as sRGB-encoded red, green and blue, each in 0..=1.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Srgb(pub [f32; 3]);

impl Srgb {
    /// The same colour with the sRGB transfer function undone, as a `_SRGB` attachment expects its clear
    /// value.
    #[must_use]
    pub fn to_linear(self) -> [f32; 3] {
        self.0.map(|c| {
            if c <= 0.04045 {
                c / 12.92
            } else {
                ((c + 0.055) / 1.055).powf(2.4)
            }
        })
    }
}

/// One rectangle a frame clears, in its colour. The GPU owner clips it to the image, and skips one with no pixel
/// there.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Quad {
    /// Where, on the surface of the extent the quads were laid out for.
    pub rect: PixelRect,
    /// Its colour.
    pub color: Srgb,
}

/// What one drawn frame gave the statistics.
#[derive(Clone, Copy, Debug)]
pub struct Sample {
    /// Acquire to present returning.
    pub cpu: Duration,
    /// A GPU time read since the last sample: an earlier frame's.
    pub gpu: Option<Duration>,
    /// How many times the swapchain was made anew since the last sample.
    pub recreates: u32,
    /// The acquired image's size, which the quads were laid out for.
    pub extent: Extent,
    /// The present mode in use.
    pub present: &'static str,
}

/// What [`Renderer::draw`] did with a frame.
#[derive(Clone, Copy, Debug)]
pub struct Drew {
    /// What was measured since the last sample.
    pub sample: Sample,
    /// Whether the present was accepted: `false` where it was rejected as out of date, so the frame was never
    /// shown.
    pub shown: bool,
}

/// Why a frame was not drawn.
#[derive(Debug)]
pub enum RenderError {
    /// The GPU failed.
    Gpu(GpuError),
}

impl fmt::Display for RenderError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Gpu(error) => write!(f, "{error}"),
        }
    }
}

impl std::error::Error for RenderError {}

/// The clear value for `color` on an image whose format is sRGB where `srgb` holds: made linear there, since the
/// format encodes it again on write, and passed as it is for any other; opaque.
fn clear_value(color: Srgb, srgb: bool) -> [f32; 4] {
    let [r, g, b] = if srgb { color.to_linear() } else { color.0 };
    [r, g, b, 1.0]
}

/// Draws the viewport's frames through a [`Gpu`] it borrows for each one.
#[derive(Debug, Default)]
pub struct Renderer {
    _private: (),
}

impl Renderer {
    /// A renderer.
    #[must_use]
    pub fn new() -> Self {
        Self::default()
    }

    /// Draws the frame `gpu` acquired: the background, then each quad `quads` lays out for the acquired image's
    /// extent, in order; presents it; and gives what was measured, the CPU time from the acquire to the present
    /// returning by `clock`, the clock `begin` was given.
    ///
    /// # Errors
    ///
    /// When the GPU fails to record, submit or present the frame.
    pub fn draw<W: PresentWindow, I: IntoIterator<Item = Quad>>(
        &mut self,
        gpu: &mut Gpu<W>,
        acquired: Acquired,
        quads: impl FnOnce(Extent) -> I,
        clock: &impl Clock,
    ) -> Result<Drew, RenderError> {
        let (width, height) = acquired.extent();
        let extent = Extent { width, height };
        let start = acquired.start();
        let srgb = gpu.is_srgb();
        let presented = gpu
            .present(acquired, clear_value(BACKGROUND, srgb), |pass| {
                for quad in quads(extent) {
                    let PixelRect {
                        x,
                        y,
                        width,
                        height,
                    } = quad.rect;
                    let rect = Rect {
                        x,
                        y,
                        width,
                        height,
                    };
                    pass.rect(rect, clear_value(quad.color, srgb));
                }
            })
            .map_err(RenderError::Gpu)?;
        let sample = Sample {
            cpu: clock.now().saturating_sub(start),
            gpu: presented.gpu,
            recreates: presented.recreates,
            extent,
            present: presented.present.name(),
        };
        Ok(Drew {
            sample,
            shown: presented.shown,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::{Srgb, clear_value};

    fn close(a: f32, b: f32) -> bool {
        (a - b).abs() < 1e-4
    }

    #[test]
    fn linear_undoes_the_srgb_curve() {
        let [black, mid, white] = Srgb([0.0, 0.5, 1.0]).to_linear();
        assert!(close(black, 0.0));
        assert!(close(mid, 0.214_041));
        assert!(close(white, 1.0));
    }

    #[test]
    fn a_colour_is_made_linear_only_for_an_srgb_image_and_is_opaque() {
        let color = Srgb([0.5, 0.25, 1.0]);
        let [r, g, b] = color.to_linear();
        assert_eq!(clear_value(color, true), [r, g, b, 1.0]);
        assert_eq!(clear_value(color, false), [0.5, 0.25, 1.0, 1.0]);
    }
}
