//! The scene the viewport shows: one square, its scripted motion, and the camera that frames it.
//!
//! The render thread owns the one `Scene`; the inspector edits it only through messages. Design:
//! `docs/design/editor.md`.

use std::f32::consts::TAU;

/// The camera's zoom at start, in physical pixels per world unit.
const START_ZOOM: f32 = 100.0;
/// The zoom's bounds, in physical pixels per world unit.
const MIN_ZOOM: f32 = 5.0;
const MAX_ZOOM: f32 = 5_000.0;
/// One wheel line multiplies the zoom by this.
const ZOOM_PER_LINE: f32 = 1.1;
/// The scripted motion: a circle of this radius, in world units, once round in this many frames.
const ORBIT_RADIUS: f32 = 1.0;
const ORBIT_FRAMES: u64 = 240;
/// The smallest side a square may have, in world units.
const MIN_SIZE: f32 = 0.01;

/// A position or offset in world units: +x right, +y up.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct World {
    pub(crate) x: f32,
    pub(crate) y: f32,
}

/// A surface's size in physical pixels.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct Extent {
    pub(crate) width: u32,
    pub(crate) height: u32,
}

/// A rectangle in physical pixels, from the top-left corner of the surface it is given for, +y down.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct PixelRect {
    pub(crate) x: i32,
    pub(crate) y: i32,
    pub(crate) width: u32,
    pub(crate) height: u32,
}

/// A colour as sRGB-encoded red, green and blue, each in 0..=1.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Srgb(pub(crate) [f32; 3]);

impl Srgb {
    /// The same colour with the sRGB transfer function undone, as a `_SRGB` attachment expects its clear
    /// value.
    pub(crate) fn to_linear(self) -> [f32; 3] {
        self.0.map(|c| {
            if c <= 0.04045 {
                c / 12.92
            } else {
                ((c + 0.055) / 1.055).powf(2.4)
            }
        })
    }
}

/// The authored square: what the inspector sets, and where the square returns to when the motion is turned
/// off.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Square {
    center: World,
    size: f32,
    hue: f32,
}

impl Square {
    /// A square centred on `center`, `size` world units on a side, of hue `hue` in degrees.
    ///
    /// `None` if a value is not finite or `size` is under the smallest side, 0.01 world units.
    pub(crate) fn new(center: World, size: f32, hue: f32) -> Option<Self> {
        let finite =
            center.x.is_finite() && center.y.is_finite() && size.is_finite() && hue.is_finite();
        (finite && size >= MIN_SIZE).then_some(Self {
            center,
            size,
            hue: hue.rem_euclid(360.0),
        })
    }

    /// Its colour: the hue at a fixed saturation and value.
    fn color(&self) -> Srgb {
        const SATURATION: f32 = 0.75;
        const VALUE: f32 = 0.95;
        // `hue` is in 0..=360: `rem_euclid` gives 360 itself for a tiny negative hue, so the sector is clamped
        // below 6.
        let sector = (self.hue / 60.0).min(5.999_999);
        let chroma = VALUE * SATURATION;
        let rising = chroma * (1.0 - ((sector % 2.0) - 1.0).abs());
        let floor = VALUE - chroma;
        // `sector` is in 0..6, so the cast picks one of the six sectors of the hue circle.
        let [r, g, b] = match sector as u32 {
            0 => [chroma, rising, 0.0],
            1 => [rising, chroma, 0.0],
            2 => [0.0, chroma, rising],
            3 => [0.0, rising, chroma],
            4 => [rising, 0.0, chroma],
            _ => [chroma, 0.0, rising],
        };
        Srgb([r + floor, g + floor, b + floor])
    }
}

/// The view onto the world: the world point at the viewport's centre, and the zoom.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Camera {
    center: World,
    pixels_per_unit: f32,
}

impl Camera {
    /// Moves the view by an offset in physical pixels, +x right and +y down on the screen.
    pub(crate) fn move_view(&mut self, dx: f32, dy: f32) {
        self.center.x += dx / self.pixels_per_unit;
        self.center.y -= dy / self.pixels_per_unit;
    }

    /// Zooms about the viewport's centre: in for positive `lines` of the wheel, out for negative.
    pub(crate) fn zoom(&mut self, lines: f32) {
        self.pixels_per_unit =
            (self.pixels_per_unit * ZOOM_PER_LINE.powf(lines)).clamp(MIN_ZOOM, MAX_ZOOM);
    }

    /// Where `point` falls on a surface of `extent`, in physical pixels from its top-left corner.
    fn project(&self, point: World, extent: Extent) -> (f32, f32) {
        let x = extent.width as f32 / 2.0 + (point.x - self.center.x) * self.pixels_per_unit;
        let y = extent.height as f32 / 2.0 - (point.y - self.center.y) * self.pixels_per_unit;
        (x, y)
    }
}

/// The square, its scripted motion and the camera.
#[derive(Clone, Debug)]
pub(crate) struct Scene {
    square: Square,
    animate: bool,
    /// The motion's only clock: frames stepped since it was turned on, modulo one turn of the circle.
    frame: u64,
    camera: Camera,
}

impl Default for Scene {
    fn default() -> Self {
        Self {
            square: Square {
                center: World { x: 0.0, y: 0.0 },
                size: 1.0,
                hue: 30.0,
            },
            animate: false,
            frame: 0,
            camera: Camera {
                center: World { x: 0.0, y: 0.0 },
                pixels_per_unit: START_ZOOM,
            },
        }
    }
}

impl Scene {
    /// Replaces the authored square.
    pub(crate) fn set_square(&mut self, square: Square) {
        self.square = square;
    }

    /// Turns the scripted motion on or off. Off puts the square back where it was authored.
    pub(crate) fn set_animate(&mut self, animate: bool) {
        self.animate = animate;
        if !animate {
            self.frame = 0;
        }
    }

    /// The camera, for input to move.
    pub(crate) fn camera_mut(&mut self) -> &mut Camera {
        &mut self.camera
    }

    /// Advances the scripted motion by one frame.
    pub(crate) fn step(&mut self) {
        if self.animate {
            self.frame = (self.frame + 1) % ORBIT_FRAMES;
        }
    }

    /// The square's centre this frame: the authored centre moved along the scripted circle, which starts
    /// at the authored centre.
    fn square_center(&self) -> World {
        let angle = TAU * self.frame as f32 / ORBIT_FRAMES as f32;
        World {
            x: self.square.center.x + ORBIT_RADIUS * (angle.cos() - 1.0),
            y: self.square.center.y + ORBIT_RADIUS * angle.sin(),
        }
    }

    /// The square's pixels on a surface of `extent`, clipped to it; `None` where none of it shows.
    pub(crate) fn square_rect(&self, extent: Extent) -> Option<PixelRect> {
        let (x, y) = self.camera.project(self.square_center(), extent);
        let half = self.square.size / 2.0 * self.camera.pixels_per_unit;
        let (width, height) = (extent.width as f32, extent.height as f32);
        let left = (x - half).round().clamp(0.0, width);
        let right = (x + half).round().clamp(0.0, width);
        let top = (y - half).round().clamp(0.0, height);
        let bottom = (y + half).round().clamp(0.0, height);
        // Each edge is a whole number within 0..=extent, so the casts are exact.
        (right > left && bottom > top).then_some(PixelRect {
            x: left as i32,
            y: top as i32,
            width: (right - left) as u32,
            height: (bottom - top) as u32,
        })
    }

    /// The square's colour.
    pub(crate) fn square_color(&self) -> Srgb {
        self.square.color()
    }
}

#[cfg(test)]
mod tests {
    use super::{Camera, Extent, ORBIT_FRAMES, PixelRect, Scene, Square, Srgb, World};

    const VIEW: Extent = Extent {
        width: 800,
        height: 600,
    };

    fn close(a: f32, b: f32) -> bool {
        (a - b).abs() < 1e-4
    }

    fn scene_with(center: World, size: f32) -> Scene {
        let mut scene = Scene::default();
        scene.set_square(Square::new(center, size, 0.0).unwrap());
        scene
    }

    #[test]
    fn a_square_at_the_origin_sits_at_the_viewport_centre() {
        let scene = scene_with(World { x: 0.0, y: 0.0 }, 1.0);
        let rect = PixelRect {
            x: 350,
            y: 250,
            width: 100,
            height: 100,
        };
        assert_eq!(scene.square_rect(VIEW), Some(rect));
    }

    #[test]
    fn world_up_is_screen_up() {
        let scene = scene_with(World { x: 1.0, y: 1.0 }, 1.0);
        let rect = PixelRect {
            x: 450,
            y: 150,
            width: 100,
            height: 100,
        };
        assert_eq!(scene.square_rect(VIEW), Some(rect));
    }

    #[test]
    fn a_square_over_an_edge_is_clipped_to_the_surface() {
        let scene = scene_with(World { x: -4.0, y: 0.0 }, 1.0);
        let rect = PixelRect {
            x: 0,
            y: 250,
            width: 50,
            height: 100,
        };
        assert_eq!(scene.square_rect(VIEW), Some(rect));
    }

    #[test]
    fn a_square_off_the_surface_has_no_pixels() {
        let scene = scene_with(World { x: 10.0, y: 0.0 }, 1.0);
        assert_eq!(scene.square_rect(VIEW), None);
    }

    #[test]
    fn a_surface_of_no_size_shows_nothing() {
        let scene = Scene::default();
        assert_eq!(
            scene.square_rect(Extent {
                width: 0,
                height: 600
            }),
            None
        );
        assert_eq!(
            scene.square_rect(Extent {
                width: 800,
                height: 0
            }),
            None
        );
    }

    #[test]
    fn moving_the_view_moves_the_square_the_other_way_by_as_many_pixels() {
        let mut scene = Scene::default();
        scene.camera_mut().move_view(30.0, -20.0);
        let rect = PixelRect {
            x: 320,
            y: 270,
            width: 100,
            height: 100,
        };
        assert_eq!(scene.square_rect(VIEW), Some(rect));
    }

    #[test]
    fn zoom_keeps_the_viewport_centre_still() {
        let mut scene = Scene::default();
        scene.camera_mut().zoom(1.0);
        let rect = scene.square_rect(VIEW).unwrap();
        assert_eq!(rect.x * 2 + rect.width as i32, 800);
        assert_eq!(rect.y * 2 + rect.height as i32, 600);
        assert_eq!(rect.width, 110);
    }

    #[test]
    fn zoom_stays_within_its_bounds() {
        let mut camera = Camera {
            center: World { x: 0.0, y: 0.0 },
            pixels_per_unit: 100.0,
        };
        camera.zoom(1_000.0);
        assert!(close(camera.pixels_per_unit, super::MAX_ZOOM));
        camera.zoom(-1_000.0);
        assert!(close(camera.pixels_per_unit, super::MIN_ZOOM));
    }

    #[test]
    fn the_motion_starts_at_the_authored_centre_and_comes_back_to_it() {
        let mut scene = scene_with(World { x: 0.5, y: -0.5 }, 1.0);
        scene.set_animate(true);
        let start = scene.square_center();
        assert!(close(start.x, 0.5) && close(start.y, -0.5));
        scene.step();
        assert!(!close(scene.square_center().y, -0.5));
        for _ in 1..ORBIT_FRAMES {
            scene.step();
        }
        let end = scene.square_center();
        assert!(close(end.x, 0.5) && close(end.y, -0.5));
    }

    #[test]
    fn the_motion_is_the_same_on_every_run() {
        let mut first = Scene::default();
        let mut second = Scene::default();
        first.set_animate(true);
        second.set_animate(true);
        for _ in 0..97 {
            first.step();
            second.step();
        }
        assert_eq!(first.square_rect(VIEW), second.square_rect(VIEW));
    }

    #[test]
    fn turning_the_motion_off_returns_the_square_to_where_it_was_authored() {
        let mut scene = scene_with(World { x: 1.0, y: 2.0 }, 1.0);
        let authored = scene.square_rect(VIEW);
        scene.set_animate(true);
        for _ in 0..50 {
            scene.step();
        }
        assert_ne!(scene.square_rect(VIEW), authored);
        scene.set_animate(false);
        assert_eq!(scene.square_rect(VIEW), authored);
    }

    #[test]
    fn a_square_needs_finite_values_and_a_side_of_at_least_the_smallest() {
        let origin = World { x: 0.0, y: 0.0 };
        assert!(Square::new(origin, 0.0, 0.0).is_none());
        assert!(Square::new(origin, -1.0, 0.0).is_none());
        assert!(Square::new(origin, f32::NAN, 0.0).is_none());
        assert!(Square::new(origin, f32::INFINITY, 0.0).is_none());
        assert!(
            Square::new(
                World {
                    x: f32::INFINITY,
                    y: 0.0
                },
                1.0,
                0.0
            )
            .is_none()
        );
        assert!(Square::new(origin, 1.0, f32::NAN).is_none());
        assert!(Square::new(origin, 0.01, 0.0).is_some());
    }

    #[test]
    fn hue_picks_the_dominant_channel() {
        let origin = World { x: 0.0, y: 0.0 };
        let dominant = |hue: f32| {
            let [r, g, b] = Square::new(origin, 1.0, hue).unwrap().color().0;
            if r > g && r > b {
                0
            } else if g > b {
                1
            } else {
                2
            }
        };
        assert_eq!(dominant(0.0), 0);
        assert_eq!(dominant(120.0), 1);
        assert_eq!(dominant(240.0), 2);
        assert_eq!(dominant(360.0), 0);
        assert_eq!(dominant(-120.0), 2);
    }

    #[test]
    fn a_hue_just_under_zero_is_red_not_past_the_last_sector() {
        let square = Square::new(World { x: 0.0, y: 0.0 }, 1.0, -1e-6).unwrap();
        let [r, g, b] = square.color().0;
        assert!(r > g && r > b);
        assert!(r <= 1.0 && g >= 0.0 && b >= 0.0);
    }

    #[test]
    fn linear_undoes_the_srgb_curve() {
        let [black, mid, white] = Srgb([0.0, 0.5, 1.0]).to_linear();
        assert!(close(black, 0.0));
        assert!(close(mid, 0.214_041));
        assert!(close(white, 1.0));
    }
}
