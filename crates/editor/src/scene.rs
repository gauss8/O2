//! The scene the viewport shows: a small fixed sample of named rectangles, the selection, the scripted
//! motion, and the camera that frames them.
//!
//! The render thread owns the one `Scene`; the panels change it only through messages and see it only
//! through the `Outline` it gives. What a frame draws and what a click picks come from the same rectangles:
//! a click picks among the rectangles the last shown frame drew, so a pick matches what shows at any surface
//! size, even after the camera, the motion or an object has changed since. Design: `docs/design/editor.md`.

use std::f32::consts::TAU;
use std::fmt;

use serde::{Deserialize, Serialize};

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
/// The smallest width or height an object may have, in world units.
const MIN_SIZE: f32 = 0.01;
/// The largest magnitude an object's centre, width or height may have, in world units. The sample's objects
/// are a few units across and the zoom stays within 5 to 5000 pixels per unit, so this keeps every
/// projection finite.
const MAX_EXTENT: f32 = 1e6;
/// The selection outline's thickness, in physical pixels, drawn just outside the selected object.
const OUTLINE_WIDTH: f64 = 2.0;
/// The selection outline's colour.
const HIGHLIGHT: Srgb = Srgb([1.0, 1.0, 1.0]);

/// The sample the scene starts with, in draw order: the crate and the plank overlap, and so do the ball and
/// the floor.
const SAMPLE: [Object; 4] = [
    Object {
        name: "Floor",
        center: World { x: 0.0, y: -1.5 },
        width: 6.0,
        height: 0.4,
        hue: 30.0,
    },
    Object {
        name: "Crate",
        center: World { x: -1.2, y: -0.8 },
        width: 1.0,
        height: 1.0,
        hue: 200.0,
    },
    Object {
        name: "Plank",
        center: World { x: -0.6, y: -0.3 },
        width: 2.0,
        height: 0.2,
        hue: 50.0,
    },
    Object {
        name: "Ball",
        center: World { x: 1.2, y: -1.0 },
        width: 0.8,
        height: 0.8,
        hue: 280.0,
    },
];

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

impl PixelRect {
    /// Whether `pixel` is one of the rectangle's pixels.
    fn contains(&self, pixel: Pixel) -> bool {
        let (x, y) = (i64::from(pixel.x), i64::from(pixel.y));
        let (left, top) = (i64::from(self.x), i64::from(self.y));
        (left..left + i64::from(self.width)).contains(&x)
            && (top..top + i64::from(self.height)).contains(&y)
    }
}

/// One physical pixel of a surface: its column and row from the top-left corner, +y down.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct Pixel {
    pub(crate) x: i32,
    pub(crate) y: i32,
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

    /// The colour of `hue`, in degrees within 0..=360, at a fixed saturation and value.
    fn of_hue(hue: f32) -> Self {
        const SATURATION: f32 = 0.75;
        const VALUE: f32 = 0.95;
        // `hue` is in 0..=360: `rem_euclid` gives 360 itself for a tiny negative hue, so the sector is clamped
        // below 6.
        let sector = (hue / 60.0).min(5.999_999);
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
        Self([r + floor, g + floor, b + floor])
    }
}

/// An object of the scene, named by its place in scene order. No object is added or removed, so an id
/// names the same object for the whole run. A message may carry an id the scene does not hold: the scene
/// refuses it.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub(crate) struct ObjectId(usize);

/// An object the scene does not hold, named in a message.
#[derive(Debug, PartialEq, Eq)]
pub(crate) struct UnknownObject(ObjectId);

impl fmt::Display for UnknownObject {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "the scene holds no object {}", self.0.0)
    }
}

/// One authored field of an object, as the inspector names it.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "lowercase")]
pub(crate) enum Field {
    /// The centre's x, in world units.
    X,
    /// The centre's y, in world units.
    Y,
    /// In world units.
    Width,
    /// In world units.
    Height,
    /// In degrees.
    Hue,
}

/// A new value for one authored field, already checked: only `Edit::new` makes one.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Edit {
    field: Field,
    value: f32,
}

/// Why an edit was refused.
#[derive(Debug, PartialEq, Eq)]
pub(crate) enum EditError {
    NotFinite,
    TooSmall,
    TooLarge,
}

impl fmt::Display for EditError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::NotFinite => f.write_str("the value must be a finite number"),
            Self::TooSmall => write!(f, "the width and height must be at least {MIN_SIZE}"),
            Self::TooLarge => write!(
                f,
                "the position, width and height must be within {MAX_EXTENT} world units of zero"
            ),
        }
    }
}

impl Edit {
    /// `value` for `field`.
    ///
    /// # Errors
    ///
    /// When `value` is not finite; is a centre, width or height of a magnitude over 1e6 world units; or is
    /// a width or height under the smallest, 0.01 world units. A hue may be any finite number.
    pub(crate) fn new(field: Field, value: f32) -> Result<Self, EditError> {
        if !value.is_finite() {
            return Err(EditError::NotFinite);
        }
        if field != Field::Hue && value.abs() > MAX_EXTENT {
            return Err(EditError::TooLarge);
        }
        if matches!(field, Field::Width | Field::Height) && value < MIN_SIZE {
            return Err(EditError::TooSmall);
        }
        Ok(Self { field, value })
    }
}

/// The number the panels give each edit they send, from one counter that rises with each send. The scene
/// keeps the number of the last edit it applied, so the panels can tell which of their edits an outline
/// already holds. Zero is no edit.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub(crate) struct EditNumber(u64);

/// Which way a step of the selection goes, in scene order.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum SelectionStep {
    Previous,
    Next,
}

impl SelectionStep {
    /// The step `offset` names: -1 for the previous object, +1 for the next; `None` for any other.
    pub(crate) fn from_offset(offset: i32) -> Option<Self> {
        match offset {
            -1 => Some(Self::Previous),
            1 => Some(Self::Next),
            _ => None,
        }
    }
}

/// An object's authored state: a named rectangle of one hue.
#[derive(Clone, Copy, Debug, PartialEq)]
struct Object {
    name: &'static str,
    center: World,
    width: f32,
    height: f32,
    hue: f32,
}

impl Object {
    /// Whether the object is one the draw and the pick can place: a centre within `MAX_EXTENT` of zero, a
    /// width and height from `MIN_SIZE` to `MAX_EXTENT`, and a hue within 0..=360, every one finite. Each
    /// sample object is checked at compile time below, and `apply` keeps it so.
    const fn holds(&self) -> bool {
        const fn side(length: f32) -> bool {
            length >= MIN_SIZE && length <= MAX_EXTENT
        }
        self.center.x.abs() <= MAX_EXTENT
            && self.center.y.abs() <= MAX_EXTENT
            && side(self.width)
            && side(self.height)
            && self.hue >= 0.0
            && self.hue <= 360.0
    }

    /// Changes one authored field: the only write to an object's fields after it is made. `Edit::new`
    /// checked the value, and a hue is wrapped into 0..=360, so the object still holds.
    fn apply(&mut self, edit: Edit) {
        let Edit { field, value } = edit;
        match field {
            Field::X => self.center.x = value,
            Field::Y => self.center.y = value,
            Field::Width => self.width = value,
            Field::Height => self.height = value,
            Field::Hue => self.hue = value.rem_euclid(360.0),
        }
        debug_assert!(self.holds(), "an edit Edit::new accepted broke {self:?}");
    }
}

// Every sample object holds, checked by the compiler.
const _: () = {
    let mut index = 0;
    while index < SAMPLE.len() {
        assert!(SAMPLE[index].holds());
        index += 1;
    }
};

/// What the panels are told of one object: its id, its name and its authored fields.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub(crate) struct ObjectOutline {
    id: ObjectId,
    name: &'static str,
    x: f32,
    y: f32,
    width: f32,
    height: f32,
    hue: f32,
}

/// What the panels are told of the scene: every object in scene order, the selection, whether the scripted
/// motion is on, and the number of the last edit applied.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub(crate) struct Outline {
    objects: Vec<ObjectOutline>,
    selected: Option<ObjectId>,
    animate: bool,
    applied: EditNumber,
}

/// One rectangle a frame clears, in draw order: each object that shows, then the selection's outline. Only
/// `Scene::drawn` makes one, from a rectangle `Edges::clip` gave, so its rectangle lies within the surface it
/// was made for and has at least one pixel each way.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Drawn {
    rect: PixelRect,
    color: Srgb,
}

impl Drawn {
    /// The rectangle: within the surface `Scene::drawn` was given, and at least one pixel each way.
    pub(crate) fn rect(&self) -> PixelRect {
        self.rect
    }

    /// Its colour.
    pub(crate) fn color(&self) -> Srgb {
        self.color
    }
}

/// A point in world units, in f64 for projecting: +x right, +y up.
#[derive(Clone, Copy, Debug, PartialEq)]
struct WorldPoint {
    x: f64,
    y: f64,
}

/// A point on a surface in physical pixels, in f64 until it is rounded: from the top-left corner, +y down.
#[derive(Clone, Copy, Debug, PartialEq)]
struct SurfacePoint {
    x: f64,
    y: f64,
}

/// A rectangle's corners in physical pixels on a surface, rounded to whole pixels but not clipped to it. In
/// f64: at an accepted extreme (a centre and width of a million units at the largest zoom) an edge is some
/// billions of pixels out, where an f32 is hundreds of pixels apart.
#[derive(Clone, Copy, Debug)]
struct Edges {
    top_left: SurfacePoint,
    bottom_right: SurfacePoint,
}

impl Edges {
    /// The pixels of these edges that fall within a surface of `extent`; `None` where none do.
    fn clip(self, extent: Extent) -> Option<PixelRect> {
        let (width, height) = (f64::from(extent.width), f64::from(extent.height));
        let left = self.top_left.x.clamp(0.0, width);
        let right = self.bottom_right.x.clamp(0.0, width);
        let top = self.top_left.y.clamp(0.0, height);
        let bottom = self.bottom_right.y.clamp(0.0, height);
        // Each edge is a whole number within 0..=extent, so the casts are exact.
        (right > left && bottom > top).then_some(PixelRect {
            x: left as i32,
            y: top as i32,
            width: (right - left) as u32,
            height: (bottom - top) as u32,
        })
    }

    /// The four bands of an outline `thickness` pixels wide just outside these edges: above, below, left
    /// and right.
    fn outline(self, thickness: f64) -> [Self; 4] {
        let Self {
            top_left: near,
            bottom_right: far,
        } = self;
        let at = |x: f64, y: f64| SurfacePoint { x, y };
        let band = |top_left, bottom_right| Self {
            top_left,
            bottom_right,
        };
        [
            band(
                at(near.x - thickness, near.y - thickness),
                at(far.x + thickness, near.y),
            ),
            band(
                at(near.x - thickness, far.y),
                at(far.x + thickness, far.y + thickness),
            ),
            band(at(near.x - thickness, near.y), at(near.x, far.y)),
            band(at(far.x, near.y), at(far.x + thickness, far.y)),
        ]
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

    /// Where `point` falls on a surface of `extent`.
    fn project(&self, point: WorldPoint, extent: Extent) -> SurfacePoint {
        let scale = f64::from(self.pixels_per_unit);
        SurfacePoint {
            x: f64::from(extent.width) / 2.0 + (point.x - f64::from(self.center.x)) * scale,
            y: f64::from(extent.height) / 2.0 - (point.y - f64::from(self.center.y)) * scale,
        }
    }
}

/// What places the objects on a surface: the camera, the motion's step and the surface's size.
#[derive(Clone, Copy, Debug, PartialEq)]
struct View {
    camera: Camera,
    frame: u64,
    extent: Extent,
}

/// The objects, the selection, the scripted motion and the camera.
#[derive(Clone, Debug)]
pub(crate) struct Scene {
    objects: [Object; SAMPLE.len()],
    selected: Option<ObjectId>,
    animate: bool,
    /// The motion's only clock: frames stepped since it was turned on, modulo one turn of the circle.
    frame: u64,
    camera: Camera,
    /// The number of the last edit applied, to any object.
    applied: EditNumber,
    /// Each object's rectangle in the last frame shown, in scene order, `None` for one that showed no
    /// pixel; a click picks among these. `None` before the first frame is shown.
    shown: Option<[Option<PixelRect>; SAMPLE.len()]>,
}

impl Default for Scene {
    fn default() -> Self {
        Self {
            objects: SAMPLE,
            selected: None,
            animate: false,
            frame: 0,
            camera: Camera {
                center: World { x: 0.0, y: 0.0 },
                pixels_per_unit: START_ZOOM,
            },
            applied: EditNumber::default(),
            shown: None,
        }
    }
}

impl Scene {
    /// Turns the scripted motion on where it is off, and off where it is on.
    pub(crate) fn toggle_animate(&mut self) {
        self.set_animate(!self.animate);
    }

    /// Turns the scripted motion on or off. Off puts every object back where it was authored.
    fn set_animate(&mut self, animate: bool) {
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

    /// What the panels are told of the scene now: its `Outline`.
    pub(crate) fn outline(&self) -> Outline {
        let objects = self
            .objects
            .iter()
            .enumerate()
            .map(|(index, object)| ObjectOutline {
                id: ObjectId(index),
                name: object.name,
                x: object.center.x,
                y: object.center.y,
                width: object.width,
                height: object.height,
                hue: object.hue,
            })
            .collect();
        Outline {
            objects,
            selected: self.selected,
            animate: self.animate,
            applied: self.applied,
        }
    }

    /// Selects `id`, or nothing for `None`; `true` where the selection changed.
    ///
    /// # Errors
    ///
    /// When the scene holds no object `id`; the selection is then left as it was.
    pub(crate) fn select(&mut self, id: Option<ObjectId>) -> Result<bool, UnknownObject> {
        if let Some(id) = id {
            self.object(id)?;
        }
        Ok(self.set_selected(id))
    }

    /// Moves the selection one object along scene order. From no selection, `Next` selects the first object
    /// and `Previous` the last; at either end the selection stays. `true` where the selection changed.
    pub(crate) fn move_selection(&mut self, step: SelectionStep) -> bool {
        let last = self.objects.len() - 1;
        let next = match (self.selected, step) {
            (None, SelectionStep::Next) => 0,
            (None, SelectionStep::Previous) => last,
            (Some(ObjectId(index)), SelectionStep::Next) => (index + 1).min(last),
            (Some(ObjectId(index)), SelectionStep::Previous) => index.saturating_sub(1),
        };
        self.set_selected(Some(ObjectId(next)))
    }

    /// Changes one authored field of object `id`, and notes `number` as the last edit applied.
    ///
    /// # Errors
    ///
    /// When the scene holds no object `id`; nothing is changed then, and the last edit applied stays as it
    /// was.
    pub(crate) fn edit(
        &mut self,
        id: ObjectId,
        edit: Edit,
        number: EditNumber,
    ) -> Result<(), UnknownObject> {
        let object = self.objects.get_mut(id.0).ok_or(UnknownObject(id))?;
        self.applied = number;
        object.apply(edit);
        Ok(())
    }

    /// Notes that a frame of the scene as it is now, drawn on a surface of `extent`, was shown: until the next
    /// is, a click picks among the rectangles it drew, whatever has changed since.
    pub(crate) fn showed(&mut self, extent: Extent) {
        let view = self.view(extent);
        self.shown = Some(std::array::from_fn(|index| {
            self.edges(index, &view).clip(extent)
        }));
    }

    /// The topmost object the last shown frame drew at `pixel`: the last in draw order whose rectangle in
    /// that frame holds it. The selection's outline is not an object, so a pixel of it picks what is
    /// beneath. Nothing is picked before the first frame is shown.
    pub(crate) fn pick(&self, pixel: Pixel) -> Option<ObjectId> {
        let shown = self.shown.as_ref()?;
        shown
            .iter()
            .rposition(|rect| rect.is_some_and(|rect| rect.contains(pixel)))
            .map(ObjectId)
    }

    /// A left click at `pixel` of the last shown frame: an object there is selected; empty space clears the
    /// selection only where the viewport `had_keyboard` before the click, so the click that returns the
    /// keyboard to the viewport never empties the inspector. `true` where the selection changed.
    pub(crate) fn click(&mut self, pixel: Pixel, had_keyboard: bool) -> bool {
        match self.pick(pixel) {
            Some(id) => self.set_selected(Some(id)),
            None if had_keyboard => self.set_selected(None),
            None => false,
        }
    }

    /// The rectangles a frame on a surface of `extent` clears, in order: each object that shows, its colour
    /// on its rectangle, then the selected object's outline. Each rectangle is clipped to the surface.
    pub(crate) fn drawn(&self, extent: Extent) -> impl Iterator<Item = Drawn> + '_ {
        let view = self.view(extent);
        let objects = self
            .objects
            .iter()
            .enumerate()
            .filter_map(move |(index, object)| {
                let rect = self.edges(index, &view).clip(extent)?;
                Some(Drawn {
                    rect,
                    color: Srgb::of_hue(object.hue),
                })
            });
        let outline = self
            .selected
            .into_iter()
            .flat_map(move |ObjectId(index)| self.edges(index, &view).outline(OUTLINE_WIDTH))
            .filter_map(move |band| {
                Some(Drawn {
                    rect: band.clip(extent)?,
                    color: HIGHLIGHT,
                })
            });
        objects.chain(outline)
    }

    fn object(&self, id: ObjectId) -> Result<&Object, UnknownObject> {
        self.objects.get(id.0).ok_or(UnknownObject(id))
    }

    /// Sets the selection; `true` where it changed.
    fn set_selected(&mut self, selected: Option<ObjectId>) -> bool {
        let changed = self.selected != selected;
        self.selected = selected;
        changed
    }

    /// The view a frame drawn now on a surface of `extent` uses.
    fn view(&self, extent: Extent) -> View {
        View {
            camera: self.camera,
            frame: self.frame,
            extent,
        }
    }

    /// The edges of object `index` in `view`, the one rectangle both the draw and the pick use.
    fn edges(&self, index: usize, view: &View) -> Edges {
        let object = &self.objects[index];
        debug_assert!(object.holds(), "{object:?}");
        let offset = offset(view.frame);
        let camera = &view.camera;
        let center = camera.project(
            WorldPoint {
                x: f64::from(object.center.x) + f64::from(offset.x),
                y: f64::from(object.center.y) + f64::from(offset.y),
            },
            view.extent,
        );
        let scale = f64::from(camera.pixels_per_unit);
        let half_width = f64::from(object.width) / 2.0 * scale;
        let half_height = f64::from(object.height) / 2.0 * scale;
        Edges {
            top_left: SurfacePoint {
                x: (center.x - half_width).round(),
                y: (center.y - half_height).round(),
            },
            bottom_right: SurfacePoint {
                x: (center.x + half_width).round(),
                y: (center.y + half_height).round(),
            },
        }
    }
}

/// Where the scripted motion has moved every object at step `frame`: along a circle that starts at no
/// offset.
fn offset(frame: u64) -> World {
    let angle = TAU * frame as f32 / ORBIT_FRAMES as f32;
    World {
        x: ORBIT_RADIUS * (angle.cos() - 1.0),
        y: ORBIT_RADIUS * angle.sin(),
    }
}

/// Property tests of what a frame draws, over generated surfaces and object rectangles.
#[cfg(test)]
mod props;

#[cfg(test)]
mod tests {
    use super::{
        Camera, Drawn, Edit, EditError, EditNumber, Extent, Field, HIGHLIGHT, ORBIT_FRAMES,
        ObjectId, Pixel, PixelRect, SAMPLE, Scene, SelectionStep, Srgb, UnknownObject, World,
    };

    const VIEW: Extent = Extent {
        width: 800,
        height: 600,
    };
    const FLOOR: ObjectId = ObjectId(0);
    const CRATE: ObjectId = ObjectId(1);
    const PLANK: ObjectId = ObjectId(2);
    const BALL: ObjectId = ObjectId(3);

    fn close(a: f32, b: f32) -> bool {
        (a - b).abs() < 1e-4
    }

    /// The sample scene with the floor given these authored fields and the other three objects moved far off
    /// every surface, so only the floor shows.
    fn one_object(center: World, width: f32, height: f32) -> Scene {
        let mut scene = Scene::default();
        let far = |field| Edit::new(field, 1e6).unwrap();
        for index in 1..SAMPLE.len() {
            for field in [Field::X, Field::Y] {
                scene
                    .edit(ObjectId(index), far(field), EditNumber(1))
                    .unwrap();
            }
        }
        for (field, value) in [
            (Field::X, center.x),
            (Field::Y, center.y),
            (Field::Width, width),
            (Field::Height, height),
        ] {
            scene
                .edit(FLOOR, Edit::new(field, value).unwrap(), EditNumber(1))
                .unwrap();
        }
        scene
    }

    fn first_rect(scene: &Scene, extent: Extent) -> Option<PixelRect> {
        scene.drawn(extent).next().map(|drawn| drawn.rect)
    }

    #[test]
    fn an_object_at_the_origin_sits_at_the_viewport_centre() {
        let scene = one_object(World { x: 0.0, y: 0.0 }, 1.0, 0.5);
        let rect = PixelRect {
            x: 350,
            y: 275,
            width: 100,
            height: 50,
        };
        assert_eq!(first_rect(&scene, VIEW), Some(rect));
    }

    #[test]
    fn world_up_is_screen_up() {
        let scene = one_object(World { x: 1.0, y: 1.0 }, 1.0, 1.0);
        let rect = PixelRect {
            x: 450,
            y: 150,
            width: 100,
            height: 100,
        };
        assert_eq!(first_rect(&scene, VIEW), Some(rect));
    }

    #[test]
    fn an_object_over_an_edge_is_clipped_to_the_surface() {
        let scene = one_object(World { x: -4.0, y: 0.0 }, 1.0, 1.0);
        let rect = PixelRect {
            x: 0,
            y: 250,
            width: 50,
            height: 100,
        };
        assert_eq!(first_rect(&scene, VIEW), Some(rect));
    }

    #[test]
    fn an_object_off_the_surface_is_not_drawn() {
        let scene = one_object(World { x: 10.0, y: 0.0 }, 1.0, 1.0);
        assert_eq!(scene.drawn(VIEW).count(), 0);
    }

    #[test]
    fn a_surface_of_no_size_shows_nothing() {
        let scene = Scene::default();
        for extent in [
            Extent {
                width: 0,
                height: 600,
            },
            Extent {
                width: 800,
                height: 0,
            },
        ] {
            assert_eq!(scene.drawn(extent).count(), 0);
        }
    }

    #[test]
    fn moving_the_view_moves_the_objects_the_other_way_by_as_many_pixels() {
        let mut scene = one_object(World { x: 0.0, y: 0.0 }, 1.0, 1.0);
        scene.camera_mut().move_view(30.0, -20.0);
        let rect = PixelRect {
            x: 320,
            y: 270,
            width: 100,
            height: 100,
        };
        assert_eq!(first_rect(&scene, VIEW), Some(rect));
    }

    #[test]
    fn zoom_keeps_the_viewport_centre_still() {
        let mut scene = one_object(World { x: 0.0, y: 0.0 }, 1.0, 1.0);
        scene.camera_mut().zoom(1.0);
        let rect = first_rect(&scene, VIEW).unwrap();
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
    fn the_motion_moves_every_object_together_and_comes_back() {
        let mut scene = Scene::default();
        let start: Vec<Drawn> = scene.drawn(VIEW).collect();
        scene.set_animate(true);
        scene.step();
        let moved: Vec<Drawn> = scene.drawn(VIEW).collect();
        assert_ne!(moved, start);
        let shift = |drawn: &[Drawn], index: usize| {
            (
                drawn[index].rect.x - start[index].rect.x,
                drawn[index].rect.y - start[index].rect.y,
            )
        };
        assert!(!close(super::offset(scene.frame).y, 0.0));
        // Every object is wholly inside the view, so each moves by the same pixels as the first, give or take
        // the rounding of its own edges.
        let (dx0, dy0) = shift(&moved, 0);
        for index in 1..start.len() {
            let (dx, dy) = shift(&moved, index);
            assert!((dx - dx0).abs() <= 1 && (dy - dy0).abs() <= 1, "{index}");
        }
        for _ in 1..ORBIT_FRAMES {
            scene.step();
        }
        let back: Vec<Drawn> = scene.drawn(VIEW).collect();
        assert_eq!(back, start);
    }

    #[test]
    fn a_toggle_flips_the_motion_and_two_end_where_they_began() {
        let mut scene = Scene::default();
        let authored: Vec<Drawn> = scene.drawn(VIEW).collect();
        assert!(!scene.outline().animate);
        scene.toggle_animate();
        assert!(scene.outline().animate);
        scene.step();
        assert!(!scene.drawn(VIEW).eq(authored.iter().copied()));
        scene.toggle_animate();
        assert!(!scene.outline().animate);
        assert!(scene.drawn(VIEW).eq(authored.iter().copied()));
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
        assert!(first.drawn(VIEW).eq(second.drawn(VIEW)));
    }

    #[test]
    fn turning_the_motion_off_returns_the_objects_to_where_they_were_authored() {
        let mut scene = Scene::default();
        let authored: Vec<Drawn> = scene.drawn(VIEW).collect();
        scene.set_animate(true);
        for _ in 0..50 {
            scene.step();
        }
        assert!(!scene.drawn(VIEW).eq(authored.iter().copied()));
        scene.set_animate(false);
        assert!(scene.drawn(VIEW).eq(authored.iter().copied()));
    }

    #[test]
    fn an_edit_needs_a_finite_value_and_a_size_of_at_least_the_smallest() {
        for field in [Field::Width, Field::Height] {
            assert_eq!(Edit::new(field, 0.0), Err(EditError::TooSmall));
            assert_eq!(Edit::new(field, -1.0), Err(EditError::TooSmall));
            assert!(Edit::new(field, 0.01).is_ok());
        }
        for field in [Field::X, Field::Y, Field::Width, Field::Height, Field::Hue] {
            assert_eq!(Edit::new(field, f32::NAN), Err(EditError::NotFinite));
            assert_eq!(Edit::new(field, f32::INFINITY), Err(EditError::NotFinite));
        }
        assert!(Edit::new(Field::X, -1.0).is_ok());
        assert!(Edit::new(Field::Hue, -120.0).is_ok());
    }

    #[test]
    fn an_edit_refuses_a_position_or_size_past_a_million_units_but_not_a_hue() {
        for field in [Field::X, Field::Y, Field::Width, Field::Height] {
            assert_eq!(
                Edit::new(field, 1.000_001e6),
                Err(EditError::TooLarge),
                "{field:?}"
            );
            assert!(Edit::new(field, 1e6).is_ok(), "{field:?}");
        }
        for field in [Field::X, Field::Y] {
            assert_eq!(Edit::new(field, -4e36), Err(EditError::TooLarge));
            assert!(Edit::new(field, -1e6).is_ok());
        }
        assert_eq!(Edit::new(Field::Width, 1e37), Err(EditError::TooLarge));
        assert!(Edit::new(Field::Hue, 1e37).is_ok());
    }

    #[test]
    fn the_largest_edits_still_project_to_finite_rectangles() {
        let mut scene = Scene::default();
        scene.camera_mut().zoom(1_000.0);
        for (field, value) in [
            (Field::X, -1e6),
            (Field::Y, 1e6),
            (Field::Width, 1e6),
            (Field::Height, 1e6),
        ] {
            scene
                .edit(FLOOR, Edit::new(field, value).unwrap(), EditNumber(1))
                .unwrap();
        }
        let view = scene.view(VIEW);
        let edges = scene.edges(0, &view);
        for edge in [
            edges.top_left.x,
            edges.top_left.y,
            edges.bottom_right.x,
            edges.bottom_right.y,
        ] {
            assert!(edge.is_finite());
        }
    }

    #[test]
    fn at_the_largest_accepted_values_an_edge_lands_on_its_pixel() {
        // At the largest zoom, an object a million units wide centred half a million units right has its
        // left edge at the world's origin, the surface's centre.
        let mut scene = one_object(World { x: 5e5, y: 0.0 }, 1e6, 1.0);
        scene.camera_mut().zoom(1_000.0);
        let rect = PixelRect {
            x: 400,
            y: 0,
            width: 400,
            height: 600,
        };
        assert_eq!(first_rect(&scene, VIEW), Some(rect));
    }

    #[test]
    fn every_accepted_edit_leaves_an_object_that_holds() {
        let mut scene = Scene::default();
        for (field, value) in [
            (Field::X, -1e6),
            (Field::Y, 1e6),
            (Field::Width, 0.01),
            (Field::Height, 1e6),
            (Field::Hue, -1e-6),
            (Field::Hue, 1e30),
            (Field::Hue, -720.5),
        ] {
            scene
                .edit(FLOOR, Edit::new(field, value).unwrap(), EditNumber(1))
                .unwrap();
            assert!(scene.objects[0].holds(), "{field:?} {value}");
        }
    }

    #[test]
    fn an_edit_changes_one_field_of_one_object() {
        let mut scene = Scene::default();
        let before = scene.outline();
        scene
            .edit(CRATE, Edit::new(Field::Width, 2.5).unwrap(), EditNumber(2))
            .unwrap();
        let after = scene.outline();
        for (index, (old, new)) in before.objects.iter().zip(&after.objects).enumerate() {
            if index == 1 {
                assert!(close(new.width, 2.5));
                assert_eq!(
                    (new.x, new.y, new.height, new.hue),
                    (old.x, old.y, old.height, old.hue)
                );
            } else {
                assert_eq!(new, old);
            }
        }
        scene
            .edit(BALL, Edit::new(Field::Hue, -90.0).unwrap(), EditNumber(3))
            .unwrap();
        assert!(close(scene.outline().objects[3].hue, 270.0));
    }

    #[test]
    fn an_edit_or_a_selection_of_an_unknown_object_changes_nothing() {
        let mut scene = Scene::default();
        scene.select(Some(PLANK)).unwrap();
        let before = scene.outline();
        let unknown = ObjectId(SAMPLE.len());
        assert_eq!(
            scene.edit(unknown, Edit::new(Field::X, 1.0).unwrap(), EditNumber(4)),
            Err(UnknownObject(unknown))
        );
        assert_eq!(scene.select(Some(unknown)), Err(UnknownObject(unknown)));
        assert_eq!(scene.outline(), before);
    }

    #[test]
    fn the_outline_carries_the_number_of_the_last_edit_applied_to_any_object() {
        let mut scene = Scene::default();
        assert_eq!(scene.outline().applied, EditNumber(0));
        let x = Edit::new(Field::X, 1.0).unwrap();
        scene.edit(FLOOR, x, EditNumber(1)).unwrap();
        assert_eq!(scene.outline().applied, EditNumber(1));
        scene.edit(BALL, x, EditNumber(2)).unwrap();
        assert_eq!(scene.outline().applied, EditNumber(2));
        // An edit naming an object the scene lacks is dropped, and the number stays.
        let unknown = ObjectId(SAMPLE.len());
        assert!(scene.edit(unknown, x, EditNumber(3)).is_err());
        assert_eq!(scene.outline().applied, EditNumber(2));
        // A refused value makes no `Edit`, so it never reaches the scene: the number stays.
        assert!(Edit::new(Field::Width, 0.0).is_err());
        assert_eq!(scene.outline().applied, EditNumber(2));
        scene.edit(CRATE, x, EditNumber(4)).unwrap();
        assert_eq!(scene.outline().applied, EditNumber(4));
    }

    #[test]
    fn the_outline_names_every_object_in_scene_order_with_the_selection() {
        let mut scene = Scene::default();
        let outline = scene.outline();
        assert_eq!(outline.selected, None);
        let names: Vec<&str> = outline.objects.iter().map(|object| object.name).collect();
        assert_eq!(names, ["Floor", "Crate", "Plank", "Ball"]);
        for (index, object) in outline.objects.iter().enumerate() {
            assert_eq!(object.id, ObjectId(index));
        }
        assert_eq!(scene.select(Some(BALL)), Ok(true));
        assert_eq!(scene.select(Some(BALL)), Ok(false));
        assert_eq!(scene.outline().selected, Some(BALL));
    }

    #[test]
    fn a_step_moves_the_selection_along_scene_order_and_stops_at_the_ends() {
        let mut scene = Scene::default();
        assert!(scene.move_selection(SelectionStep::Next));
        assert_eq!(scene.selected, Some(FLOOR));
        assert!(!scene.move_selection(SelectionStep::Previous));
        assert_eq!(scene.selected, Some(FLOOR));
        assert!(scene.move_selection(SelectionStep::Next));
        assert!(scene.move_selection(SelectionStep::Next));
        assert_eq!(scene.selected, Some(PLANK));

        scene.select(None).unwrap();
        assert!(scene.move_selection(SelectionStep::Previous));
        assert_eq!(scene.selected, Some(BALL));
        assert!(!scene.move_selection(SelectionStep::Next));
        assert_eq!(scene.selected, Some(BALL));
    }

    #[test]
    fn a_step_is_named_by_an_offset_of_one() {
        assert_eq!(
            SelectionStep::from_offset(-1),
            Some(SelectionStep::Previous)
        );
        assert_eq!(SelectionStep::from_offset(1), Some(SelectionStep::Next));
        for offset in [0, 2, -2, i32::MAX] {
            assert_eq!(SelectionStep::from_offset(offset), None);
        }
    }

    /// Which object's colour each pixel of a surface of `extent` shows, as the frame's clears in draw order
    /// leave it: an independent painter over `drawn`, for the pick to agree with. The frame is then noted
    /// shown, as the viewport does after a frame it presented.
    fn painted(scene: &mut Scene, extent: Extent) -> Vec<Option<ObjectId>> {
        let colors: Vec<Srgb> = scene
            .objects
            .iter()
            .map(|object| Srgb::of_hue(object.hue))
            .collect();
        let width = extent.width as usize;
        let mut pixels = vec![None; width * extent.height as usize];
        for drawn in scene.drawn(extent) {
            let id = colors
                .iter()
                .position(|color| *color == drawn.color)
                .map(ObjectId);
            let PixelRect { x, y, .. } = drawn.rect;
            for row in y as usize..y as usize + drawn.rect.height as usize {
                for column in x as usize..x as usize + drawn.rect.width as usize {
                    pixels[row * width + column] = id;
                }
            }
        }
        scene.showed(extent);
        pixels
    }

    fn pixel(index: usize, extent: Extent) -> Pixel {
        let width = extent.width as usize;
        Pixel {
            x: (index % width) as i32,
            y: (index / width) as i32,
        }
    }

    #[test]
    fn the_sample_has_distinct_hues_so_the_painter_can_tell_its_objects_apart() {
        let mut colors: Vec<[u32; 3]> = SAMPLE
            .iter()
            .map(|object| Srgb::of_hue(object.hue).0.map(f32::to_bits))
            .collect();
        colors.sort_unstable();
        colors.dedup();
        assert_eq!(colors.len(), SAMPLE.len());
    }

    #[test]
    fn a_pick_names_the_object_whose_colour_shows_at_every_pixel_of_several_surfaces() {
        let mut zoomed = Scene::default();
        zoomed.camera_mut().zoom(4.0);
        zoomed.camera_mut().move_view(-37.0, 12.0);
        let mut animated = Scene::default();
        animated.set_animate(true);
        for _ in 0..33 {
            animated.step();
        }
        for (scene, extent) in [
            (Scene::default(), VIEW),
            (
                Scene::default(),
                Extent {
                    width: 333,
                    height: 257,
                },
            ),
            (
                Scene::default(),
                Extent {
                    width: 64,
                    height: 48,
                },
            ),
            (
                zoomed,
                Extent {
                    width: 640,
                    height: 480,
                },
            ),
            (
                animated,
                Extent {
                    width: 501,
                    height: 377,
                },
            ),
        ] {
            let mut scene = scene;
            for (index, shown) in painted(&mut scene, extent).into_iter().enumerate() {
                let at = pixel(index, extent);
                assert_eq!(scene.pick(at), shown, "{extent:?} {at:?}");
            }
        }
    }

    #[test]
    fn at_the_start_each_object_shows_somewhere_and_an_overlap_picks_the_later_object() {
        let mut scene = Scene::default();
        for extent in [
            VIEW,
            Extent {
                width: 1920,
                height: 1080,
            },
        ] {
            let painted = painted(&mut scene, extent);
            for id in [FLOOR, CRATE, PLANK, BALL] {
                let shows = painted.iter().position(|shown| *shown == Some(id));
                let at = pixel(shows.unwrap(), extent);
                assert_eq!(scene.pick(at), Some(id), "{id:?} {extent:?}");
            }
            for (below, above) in [(CRATE, PLANK), (FLOOR, BALL)] {
                let view = scene.view(extent);
                let rect = |id: ObjectId| scene.edges(id.0, &view).clip(extent).unwrap();
                let (lower, upper) = (rect(below), rect(above));
                let both = (0..painted.len())
                    .map(|index| pixel(index, extent))
                    .find(|&at| lower.contains(at) && upper.contains(at));
                assert_eq!(scene.pick(both.unwrap()), Some(above), "{extent:?}");
            }
            let corner = Pixel { x: 0, y: 0 };
            assert_eq!(scene.pick(corner), None);
            assert_eq!(scene.pick(Pixel { x: -1, y: 5 }), None);
            let past = Pixel {
                x: extent.width as i32,
                y: 0,
            };
            assert_eq!(scene.pick(past), None);
        }
    }

    #[test]
    fn nothing_is_picked_before_a_frame_is_drawn() {
        let scene = Scene::default();
        assert_eq!(scene.pick(Pixel { x: 400, y: 300 }), None);
    }

    #[test]
    fn a_pick_before_the_next_draw_names_what_the_last_frame_showed() {
        let mut scene = Scene::default();
        scene.set_animate(true);
        let shown = painted(&mut scene, VIEW);
        // A pixel near the crate's right edge, which a one-line zoom about the centre moves off it.
        let at = Pixel { x: 325, y: 380 };
        assert_eq!(shown[380 * VIEW.width as usize + 325], Some(CRATE));
        scene.camera_mut().zoom(1.0);
        scene.camera_mut().move_view(40.0, -25.0);
        scene.step();
        let wider = Extent {
            width: 1000,
            height: 700,
        };
        assert_eq!(scene.pick(at), Some(CRATE));
        // Once the changed view is drawn, a pick follows it.
        let now = painted(&mut scene, wider);
        let index = 380 * wider.width as usize + 325;
        assert_ne!(now[index], Some(CRATE));
        assert_eq!(scene.pick(at), now[index]);
    }

    #[test]
    fn a_pick_before_the_next_draw_ignores_an_edit_made_since() {
        let mut scene = Scene::default();
        painted(&mut scene, VIEW);
        // The ball, moved over the crate, would be topmost at this pixel; the frame shown drew the crate.
        let at = Pixel { x: 280, y: 390 };
        scene
            .edit(BALL, Edit::new(Field::X, -1.2).unwrap(), EditNumber(5))
            .unwrap();
        assert_eq!(scene.pick(at), Some(CRATE));
        assert!(scene.click(at, true));
        assert_eq!(scene.selected, Some(CRATE));
        painted(&mut scene, VIEW);
        assert_eq!(scene.pick(at), Some(BALL));
    }

    #[test]
    fn a_pixel_just_outside_an_object_picks_nothing() {
        let mut scene = one_object(World { x: 0.0, y: 0.0 }, 1.0, 1.0);
        scene.showed(VIEW);
        // The object's pixels are 350..450 by 250..350.
        assert_eq!(scene.pick(Pixel { x: 350, y: 250 }), Some(FLOOR));
        assert_eq!(scene.pick(Pixel { x: 449, y: 349 }), Some(FLOOR));
        for at in [
            Pixel { x: 349, y: 300 },
            Pixel { x: 450, y: 300 },
            Pixel { x: 400, y: 249 },
            Pixel { x: 400, y: 350 },
        ] {
            assert_eq!(scene.pick(at), None, "{at:?}");
        }
    }

    #[test]
    fn a_click_selects_what_it_hits_and_clears_only_when_the_viewport_had_the_keyboard() {
        let mut scene = one_object(World { x: 0.0, y: 0.0 }, 1.0, 1.0);
        scene.showed(VIEW);
        let on = Pixel { x: 400, y: 300 };
        let off = Pixel { x: 10, y: 10 };
        assert!(scene.click(on, false));
        assert_eq!(scene.selected, Some(FLOOR));
        assert!(!scene.click(off, false));
        assert_eq!(scene.selected, Some(FLOOR));
        assert!(scene.click(off, true));
        assert_eq!(scene.selected, None);
        assert!(!scene.click(off, true));
    }

    #[test]
    fn the_selection_is_outlined_after_every_object_just_outside_its_rectangle() {
        let mut scene = one_object(World { x: 0.0, y: 0.0 }, 1.0, 1.0);
        assert_eq!(scene.drawn(VIEW).count(), 1);
        scene.select(Some(FLOOR)).unwrap();
        let drawn: Vec<Drawn> = scene.drawn(VIEW).collect();
        assert_eq!(drawn.len(), 5);
        assert!(drawn[1..].iter().all(|band| band.color == HIGHLIGHT));
        let bands: Vec<PixelRect> = drawn[1..].iter().map(|band| band.rect).collect();
        let rect = |x, y, width, height| PixelRect {
            x,
            y,
            width,
            height,
        };
        assert_eq!(
            bands,
            [
                rect(348, 248, 104, 2),
                rect(348, 350, 104, 2),
                rect(348, 250, 2, 100),
                rect(450, 250, 2, 100),
            ]
        );
    }

    #[test]
    fn an_outline_over_an_edge_is_clipped_and_one_past_it_is_left_out() {
        let mut scene = one_object(World { x: -3.5, y: 0.0 }, 1.0, 1.0);
        scene.select(Some(FLOOR)).unwrap();
        // The object's pixels are 0..100 by 250..350, so the left band falls wholly off the surface.
        let bands: Vec<PixelRect> = scene.drawn(VIEW).skip(1).map(|band| band.rect).collect();
        assert_eq!(bands.len(), 3);
        assert!(bands.iter().all(|band| band.x >= 0));
    }

    #[test]
    fn hue_picks_the_dominant_channel() {
        let dominant = |hue: f32| {
            let [r, g, b] = Srgb::of_hue(hue.rem_euclid(360.0)).0;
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
        let mut scene = Scene::default();
        scene
            .edit(FLOOR, Edit::new(Field::Hue, -1e-6).unwrap(), EditNumber(6))
            .unwrap();
        let [r, g, b] = Srgb::of_hue(scene.objects[0].hue).0;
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
