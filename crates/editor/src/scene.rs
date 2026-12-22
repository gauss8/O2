//! The scene the viewport shows: the engine's authored state, the selection, the scripted motion, and the
//! camera that frames them.
//!
//! The render thread owns the one `Scene`; the panels change it only through messages and see it only
//! through the `Outline` it gives. The scene keeps no copy of an object: each outline and each frame reads
//! the authored state. What a frame draws and what a click picks come from the same rectangles: a click
//! picks among the rectangles the last shown frame drew, so a pick matches what shows at any surface size,
//! even after the camera, the motion or an object has changed since. Design: `docs/design/editor.md`.

use std::f32::consts::TAU;
use std::fmt;

use o2_engine::{
    AuthoredState, Body, BodyMetres, BodyToWorld, Invalid, Kilograms, Metres, ObjectId, Quat,
    Shape, Vec3, WorldMetres, WorldMetresPerSecond,
};
use o2_renderer::{Extent, PixelRect, Quad, Srgb};
use serde::{Deserialize, Serialize};

/// The camera's zoom where the scene starts empty, in physical pixels per world unit.
const START_ZOOM: f32 = 100.0;
/// The view an empty scene starts with: the world's origin at the viewport's centre.
const ORIGIN_VIEW: Camera = Camera {
    center: World { x: 0.0, y: 0.0 },
    pixels_per_unit: START_ZOOM,
};
/// The view Tower fall starts with: the middle of the box around its objects, x from -6.45 to 1.2 and y
/// from 0 to 4, at a zoom that puts each object whole on a surface of 800 by 600 pixels.
const TOWER_FALL_VIEW: Camera = Camera {
    center: World { x: -2.625, y: 2.0 },
    pixels_per_unit: 80.0,
};
/// The zoom's bounds, in physical pixels per world unit.
const MIN_ZOOM: f32 = 5.0;
const MAX_ZOOM: f32 = 5_000.0;
/// One wheel line multiplies the zoom by this.
const ZOOM_PER_LINE: f32 = 1.1;
/// The scripted motion: a circle of this radius, in world units, once round in this many frames.
const ORBIT_RADIUS: f32 = 1.0;
const ORBIT_FRAMES: u64 = 240;
/// The smallest width or height an edit may give an object, in world units.
const MIN_SIZE: f32 = 0.01;
/// The largest magnitude an edit may give an object's centre, width or height, in world units, and the
/// farthest from zero a new object's centre is put.
const MAX_EXTENT: f32 = 1e6;
/// The selection outline's thickness, in physical pixels, drawn just outside the selected object.
const OUTLINE_WIDTH: f64 = 2.0;
/// The selection outline's colour.
const HIGHLIGHT: Srgb = Srgb([1.0, 1.0, 1.0]);
/// A new brick's half extents, half of Tower fall's whole brick, 0.8 x 0.5 x 0.4 m, and its mass, that
/// brick's 10 kg.
const NEW_BRICK_HALF: Vec3 = Vec3::new(0.4, 0.25, 0.2);
const NEW_BRICK_MASS: f32 = 10.0;
/// A new ball: Tower fall's, 0.25 m in radius and 200 kg.
const NEW_BALL_RADIUS: f32 = 0.25;
const NEW_BALL_MASS: f32 = 200.0;
/// The degrees between the hues of one id and the next: the golden angle, which spreads the hues of a run
/// of ids round the circle.
const HUE_PER_ID: f64 = 137.507_764;

/// A position or offset in world units, the authored state's metres: +x right, +y up.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct World {
    pub(crate) x: f32,
    pub(crate) y: f32,
}

/// Whether `pixel` is one of `rect`'s pixels.
fn contains(rect: PixelRect, pixel: Pixel) -> bool {
    let (x, y) = (i64::from(pixel.x), i64::from(pixel.y));
    let (left, top) = (i64::from(rect.x), i64::from(rect.y));
    (left..left + i64::from(rect.width)).contains(&x)
        && (top..top + i64::from(rect.height)).contains(&y)
}

/// One physical pixel of a surface: its column and row from the top-left corner, +y down.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct Pixel {
    pub(crate) x: i32,
    pub(crate) y: i32,
}

/// The colour of `hue`, in degrees within 0..=360, at a fixed saturation and value.
fn of_hue(hue: f32) -> Srgb {
    const SATURATION: f32 = 0.75;
    const VALUE: f32 = 0.95;
    // `hue` is in 0..=360, 360 itself included, so the sector is clamped below 6.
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
    Srgb([r + floor, g + floor, b + floor])
}

/// Which shape an object has, as the panels name it.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub(crate) enum Kind {
    Brick,
    Ball,
}

/// One authored field of an object, as the inspector names it.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "lowercase")]
pub(crate) enum Field {
    /// The position's x, in metres.
    X,
    /// The position's y, in metres.
    Y,
    /// A brick's size along its x axis, or a ball's diameter, in metres.
    Width,
    /// A brick's size along its y axis, or a ball's diameter, in metres.
    Height,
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
    /// When `value` is not finite; is of a magnitude over 1e6 world units; or is a width or height under
    /// the smallest, 0.01 world units.
    pub(crate) fn new(field: Field, value: f32) -> Result<Self, EditError> {
        if !value.is_finite() {
            return Err(EditError::NotFinite);
        }
        if value.abs() > MAX_EXTENT {
            return Err(EditError::TooLarge);
        }
        if matches!(field, Field::Width | Field::Height) && value < MIN_SIZE {
            return Err(EditError::TooSmall);
        }
        Ok(Self { field, value })
    }

    /// `body` with the one field changed. A brick's width and height are its x and y half extents doubled;
    /// a ball has one size, so either sets its radius to half the value.
    fn applied_to(self, mut body: Body) -> Body {
        let Self { field, value } = self;
        match (field, &mut body.shape) {
            (Field::X, _) => body.position.0.x = value,
            (Field::Y, _) => body.position.0.y = value,
            (Field::Width, Shape::Brick { half_extents }) => half_extents.0.x = value / 2.0,
            (Field::Height, Shape::Brick { half_extents }) => half_extents.0.y = value / 2.0,
            (Field::Width | Field::Height, Shape::Ball { radius }) => radius.0 = value / 2.0,
        }
        body
    }
}

/// The number the panels give each change they send, from one counter that rises with each send. The scene
/// keeps the last number it noted and makes only a change whose number is above it, so a change delivered
/// twice is made once, and the panels can tell which of their changes an outline already holds. Zero is no
/// change.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub(crate) struct EditNumber(u64);

impl fmt::Display for EditNumber {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.0)
    }
}

/// Which neighbour in the authored order a step of the selection, or a move of an object, goes toward.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Toward {
    Previous,
    Next,
}

impl Toward {
    /// The neighbour `offset` names: -1 for the previous, +1 for the next; `None` for any other.
    pub(crate) fn from_offset(offset: i32) -> Option<Self> {
        match offset {
            -1 => Some(Self::Previous),
            1 => Some(Self::Next),
            _ => None,
        }
    }
}

/// What the panels ask of the scene under a number: a change to the authored state, or a request for the
/// selection alone, `Select` or `Step`.
#[derive(Clone, Debug, PartialEq)]
pub(crate) enum Change {
    /// Select this object, or nothing.
    Select(Option<ObjectId>),
    /// Move the selection one object along the authored order; at either end it stays.
    Step(Toward),
    /// Add a new object of this kind where the camera looks, and select it.
    Add(Kind),
    /// Add a copy of this object right after it, and select the copy.
    Duplicate(ObjectId),
    /// Take this object out; where it was selected, nothing is selected after.
    Delete(ObjectId),
    /// Give this object this name: any text, which another object may share.
    Rename(ObjectId, String),
    /// Move this object one place along the authored order; at either end the order stays.
    Move(ObjectId, Toward),
    /// Change one authored field of this object.
    Edit(ObjectId, Edit),
}

impl Change {
    /// Whether this asks for the selection alone, and so is no change to the authored state.
    pub(crate) fn selects_only(&self) -> bool {
        match self {
            Self::Select(_) | Self::Step(_) => true,
            Self::Add(_)
            | Self::Duplicate(_)
            | Self::Delete(_)
            | Self::Rename(..)
            | Self::Move(..)
            | Self::Edit(..) => false,
        }
    }
}

/// Why the scene did not make a change.
#[derive(Debug, PartialEq)]
pub(crate) enum Refused {
    /// The change's number is not above the last the scene noted, so the change was delivered before, or
    /// after a later one. Nothing is changed, and the number noted stays.
    NotNew {
        /// The change's number.
        number: EditNumber,
        /// The last number the scene noted.
        noted: EditNumber,
    },
    /// The change names an object the scene does not hold, or breaks a rule of the authored state. The
    /// authored state and the selection are as they were; the change's number is noted.
    Invalid(Invalid),
}

impl fmt::Display for Refused {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::NotNew { number, noted } => write!(
                f,
                "its number, {number}, is not above the last noted, {noted}"
            ),
            Self::Invalid(invalid) => write!(f, "{invalid}"),
        }
    }
}

/// What the scene starts with.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Start {
    /// Tower fall, every object of it in view.
    TowerFall,
    /// No object.
    Empty,
}

/// An object as the viewport's front view shows it: the rectangle of its x and y position and its x and y
/// size. Its rotation is not drawn.
#[derive(Clone, Copy, Debug, PartialEq)]
struct Front {
    center: World,
    width: f32,
    height: f32,
}

impl Front {
    fn of(body: &Body) -> Self {
        let position = body.position.0;
        let (width, height) = match body.shape {
            Shape::Brick { half_extents } => (2.0 * half_extents.0.x, 2.0 * half_extents.0.y),
            Shape::Ball { radius } => (2.0 * radius.0, 2.0 * radius.0),
        };
        Self {
            center: World {
                x: position.x,
                y: position.y,
            },
            width,
            height,
        }
    }

    /// Whether the rectangle is one the draw and the pick can place: a centre within `MAX_EXTENT` of zero
    /// and a width and height from `MIN_SIZE` to `MAX_EXTENT`, every one finite. Tower fall's objects hold,
    /// and each change the scene makes keeps it so: `Edit::new` checks an edited value, and a new object's
    /// centre is clamped.
    fn holds(&self) -> bool {
        let side = |length: f32| (MIN_SIZE..=MAX_EXTENT).contains(&length);
        self.center.x.abs() <= MAX_EXTENT
            && self.center.y.abs() <= MAX_EXTENT
            && side(self.width)
            && side(self.height)
    }
}

/// The hue an object is drawn in, in degrees within 0..=360. It is not authored: it follows from the id, so
/// a copy and its original differ.
fn hue_of(id: ObjectId) -> f32 {
    // In f64, which holds the largest id times the angle to a small part of a degree; the result is under
    // 360, and rounds to an f32 of at most 360.
    (HUE_PER_ID * f64::from(id.0)).rem_euclid(360.0) as f32
}

/// What the panels are told of one object: its id, its name, its kind, the rectangle the viewport's front
/// view gives it, in metres, and the hue it is drawn in, in degrees.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub(crate) struct ObjectOutline {
    id: ObjectId,
    name: String,
    kind: Kind,
    x: f32,
    y: f32,
    width: f32,
    height: f32,
    hue: f32,
}

/// What the panels are told of the scene: every object in the authored order, the selection, whether the
/// scripted motion is on, the number of the last change noted, made or refused, and why the last change to
/// the authored state was refused, `None` where it was made.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub(crate) struct Outline {
    objects: Vec<ObjectOutline>,
    selected: Option<ObjectId>,
    animate: bool,
    applied: EditNumber,
    refused: Option<String>,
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

/// The authored state, the selection, the scripted motion and the camera.
#[derive(Clone, Debug)]
pub(crate) struct Scene {
    /// The objects: the scene's one copy of them.
    authored: AuthoredState,
    /// An object the authored state holds, or none: a change that takes the object out clears it.
    selected: Option<ObjectId>,
    animate: bool,
    /// The motion's only clock: frames stepped since it was turned on, modulo one turn of the circle.
    frame: u64,
    camera: Camera,
    /// The number of the last change noted, made or refused.
    noted: EditNumber,
    /// Why the last change to the authored state was refused; `None` where it was made, and before the
    /// first. A request for the selection leaves it, and so does a change whose number is not new.
    refused: Option<Invalid>,
    /// Each object of the last frame shown and its rectangle there, in draw order, `None` for one that
    /// showed no pixel; a click picks among these. Empty before the first frame is shown. Its storage is
    /// reused from frame to frame, and has room for every object before a frame is shown: `showing` and
    /// `make` give it, so `showed` never grows it.
    shown: Vec<(ObjectId, Option<PixelRect>)>,
}

impl Scene {
    /// The scene `start` names, with nothing selected and the scripted motion off.
    pub(crate) fn start(start: Start) -> Self {
        match start {
            Start::TowerFall => Self::showing(AuthoredState::tower_fall(), TOWER_FALL_VIEW),
            Start::Empty => Self::showing(AuthoredState::new(), ORIGIN_VIEW),
        }
    }

    /// A scene of `authored` seen through `camera`, with nothing selected and the scripted motion off.
    fn showing(authored: AuthoredState, camera: Camera) -> Self {
        let shown = Vec::with_capacity(authored.objects().len());
        Self {
            authored,
            selected: None,
            animate: false,
            frame: 0,
            camera,
            noted: EditNumber::default(),
            refused: None,
            shown,
        }
    }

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

    /// What the panels are told of the scene now: its `Outline`, read from the authored state.
    pub(crate) fn outline(&self) -> Outline {
        let objects = self
            .authored
            .objects()
            .iter()
            .map(|(id, body)| {
                let Front {
                    center,
                    width,
                    height,
                } = Front::of(body);
                ObjectOutline {
                    id: *id,
                    name: body.name.clone(),
                    kind: match body.shape {
                        Shape::Brick { .. } => Kind::Brick,
                        Shape::Ball { .. } => Kind::Ball,
                    },
                    x: center.x,
                    y: center.y,
                    width,
                    height,
                    hue: hue_of(*id),
                }
            })
            .collect();
        Outline {
            objects,
            selected: self.selected,
            animate: self.animate,
            applied: self.noted,
            refused: self.refused.as_ref().map(Invalid::to_string),
        }
    }

    /// Selects `id`, or nothing for `None`; `true` where the selection changed.
    ///
    /// # Errors
    ///
    /// [`Invalid::UnknownObject`] when the scene holds no object `id`; the selection is then left as it was.
    fn select(&mut self, id: Option<ObjectId>) -> Result<bool, Invalid> {
        if let Some(id) = id {
            self.body(id)?;
        }
        Ok(self.set_selected(id))
    }

    /// Moves the selection one object along the authored order. From no selection, `Next` selects the first
    /// object and `Previous` the last; at either end the selection stays, and in a scene of no object it
    /// stays none. `true` where the selection changed.
    fn move_selection(&mut self, toward: Toward) -> bool {
        let objects = self.authored.objects();
        let Some(last) = objects.len().checked_sub(1) else {
            return false;
        };
        let at = self.selected.and_then(|id| self.index_of(id).ok());
        let next = match (at, toward) {
            (None, Toward::Next) => 0,
            (None, Toward::Previous) => last,
            (Some(index), Toward::Next) => (index + 1).min(last),
            (Some(index), Toward::Previous) => index.saturating_sub(1),
        };
        let id = objects[next].0;
        self.set_selected(Some(id))
    }

    /// Makes one change, once: only where `number` is above the last number noted, which `number` then
    /// becomes, whether the change is made or refused. The outline gives the reason of a refused change to the
    /// authored state until the next one that is made.
    ///
    /// # Errors
    ///
    /// [`Refused::NotNew`] where `number` is not above the last noted: nothing is changed or noted.
    /// [`Refused::Invalid`] where the change names an object the scene does not hold or the authored state
    /// refuses it: the authored state and the selection are then as they were.
    pub(crate) fn change(&mut self, change: Change, number: EditNumber) -> Result<(), Refused> {
        if number <= self.noted {
            return Err(Refused::NotNew {
                number,
                noted: self.noted,
            });
        }
        self.noted = number;
        let selects_only = change.selects_only();
        let made = self.make(change);
        if !selects_only {
            self.refused = made.as_ref().err().cloned();
        }
        made.map_err(Refused::Invalid)
    }

    /// Makes `change`, and moves the selection as the change asks: where it names, onto a new object, and off
    /// one taken out.
    fn make(&mut self, change: Change) -> Result<(), Invalid> {
        match change {
            Change::Select(id) => {
                self.select(id)?;
            }
            Change::Step(toward) => {
                self.move_selection(toward);
            }
            Change::Add(kind) => {
                let body = self.new_body(kind);
                let id = self.authored.add(body)?;
                self.make_room();
                self.selected = Some(id);
            }
            Change::Duplicate(id) => {
                let copy = self.authored.duplicate(id)?;
                self.make_room();
                self.selected = Some(copy);
            }
            Change::Delete(id) => {
                self.authored.remove(id)?;
                if self.selected == Some(id) {
                    self.selected = None;
                }
            }
            Change::Rename(id, name) => {
                let mut body = self.body(id)?.clone();
                body.name = name;
                self.authored.set_body(id, body)?;
            }
            Change::Move(id, toward) => {
                let index = self.index_of(id)?;
                // `place` takes an index past the last as the last, so a move at either end changes nothing.
                let to = match toward {
                    Toward::Previous => index.saturating_sub(1),
                    Toward::Next => index + 1,
                };
                self.authored.place(id, to)?;
            }
            Change::Edit(id, edit) => {
                let body = edit.applied_to(self.body(id)?.clone());
                self.authored.set_body(id, body)?;
            }
        }
        Ok(())
    }

    /// Gives `shown` room for every object the authored state holds, here where the count rises and not in
    /// the frame that next shows them.
    fn make_room(&mut self) {
        let count = self.authored.objects().len();
        self.shown.reserve(count.saturating_sub(self.shown.len()));
    }

    /// A new object of `kind`: named `brick` or `ball`, at rest and unrotated, centred where the camera
    /// looks, at z = 0, each coordinate within `MAX_EXTENT` of zero.
    fn new_body(&self, kind: Kind) -> Body {
        let at = |coordinate: f32| coordinate.clamp(-MAX_EXTENT, MAX_EXTENT);
        let (name, shape, mass) = match kind {
            Kind::Brick => (
                "brick",
                Shape::Brick {
                    half_extents: BodyMetres(NEW_BRICK_HALF),
                },
                NEW_BRICK_MASS,
            ),
            Kind::Ball => (
                "ball",
                Shape::Ball {
                    radius: Metres(NEW_BALL_RADIUS),
                },
                NEW_BALL_MASS,
            ),
        };
        Body {
            name: name.to_owned(),
            shape,
            mass: Kilograms(mass),
            position: WorldMetres(Vec3::new(
                at(self.camera.center.x),
                at(self.camera.center.y),
                0.0,
            )),
            rotation: BodyToWorld(Quat::IDENTITY),
            velocity: WorldMetresPerSecond(Vec3::ZERO),
        }
    }

    /// Notes that a frame of the scene as it is now, drawn on a surface of `extent`, was shown: until the next
    /// is, a click picks among the rectangles it drew, whatever has changed since.
    pub(crate) fn showed(&mut self, extent: Extent) {
        let view = self.view(extent);
        let Self {
            authored, shown, ..
        } = self;
        shown.clear();
        shown.extend(
            authored
                .objects()
                .iter()
                .map(|(id, body)| (*id, edges(body, &view).clip(extent))),
        );
    }

    /// The topmost object the last shown frame drew at `pixel`, of those the scene still holds: the last in
    /// that frame's draw order whose rectangle there holds the pixel. The selection's outline is not an
    /// object, so a pixel of it picks what is beneath. Nothing is picked before the first frame is shown.
    pub(crate) fn pick(&self, pixel: Pixel) -> Option<ObjectId> {
        self.shown
            .iter()
            .rev()
            .find(|(id, rect)| {
                rect.is_some_and(|rect| contains(rect, pixel)) && self.authored.body(*id).is_some()
            })
            .map(|(id, _)| *id)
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
    /// on its rectangle, then the selected object's outline. Each rectangle is one `Edges::clip` gave, so it lies
    /// within the surface and has at least one pixel each way.
    pub(crate) fn drawn(&self, extent: Extent) -> impl Iterator<Item = Quad> + '_ {
        let view = self.view(extent);
        let objects = self
            .authored
            .objects()
            .iter()
            .filter_map(move |(id, body)| {
                let rect = edges(body, &view).clip(extent)?;
                Some(Quad {
                    rect,
                    color: of_hue(hue_of(*id)),
                })
            });
        let outline = self
            .selected
            .and_then(|id| self.authored.body(id))
            .into_iter()
            .flat_map(move |body| edges(body, &view).outline(OUTLINE_WIDTH))
            .filter_map(move |band| {
                Some(Quad {
                    rect: band.clip(extent)?,
                    color: HIGHLIGHT,
                })
            });
        objects.chain(outline)
    }

    fn body(&self, id: ObjectId) -> Result<&Body, Invalid> {
        self.authored.body(id).ok_or(Invalid::UnknownObject(id))
    }

    /// The place of object `id` in the authored order.
    fn index_of(&self, id: ObjectId) -> Result<usize, Invalid> {
        self.authored
            .objects()
            .iter()
            .position(|(held, _)| *held == id)
            .ok_or(Invalid::UnknownObject(id))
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
}

/// The edges of `body`'s front view in `view`, the one rectangle both the draw and the pick use.
fn edges(body: &Body, view: &View) -> Edges {
    let front = Front::of(body);
    debug_assert!(front.holds(), "{front:?}");
    let offset = offset(view.frame);
    let camera = &view.camera;
    let center = camera.project(
        WorldPoint {
            x: f64::from(front.center.x) + f64::from(offset.x),
            y: f64::from(front.center.y) + f64::from(offset.y),
        },
        view.extent,
    );
    let scale = f64::from(camera.pixels_per_unit);
    let half_width = f64::from(front.width) / 2.0 * scale;
    let half_height = f64::from(front.height) / 2.0 * scale;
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
    use o2_engine::{
        AuthoredState, Body, BodyMetres, BodyToWorld, Invalid, Kilograms, Metres, ObjectId, Quat,
        Shape, Vec3, WorldMetres, WorldMetresPerSecond,
    };

    use super::{
        Camera, Change, Edit, EditError, EditNumber, Extent, Field, Front, HIGHLIGHT, Kind,
        MAX_EXTENT, ORBIT_FRAMES, ORIGIN_VIEW, Outline, Pixel, PixelRect, Quad, Refused, Scene,
        Srgb, Start, TOWER_FALL_VIEW, Toward, World, contains, edges, hue_of, of_hue,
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

    fn body(name: &str, x: f32, y: f32, shape: Shape) -> Body {
        Body {
            name: name.to_owned(),
            shape,
            mass: Kilograms(1.0),
            position: WorldMetres(Vec3::new(x, y, 0.0)),
            rotation: BodyToWorld(Quat::IDENTITY),
            velocity: WorldMetresPerSecond(Vec3::ZERO),
        }
    }

    /// A brick whose front view is `width` by `height`, centred on `x`, `y`.
    fn brick(name: &str, x: f32, y: f32, width: f32, height: f32) -> Body {
        let half_extents = BodyMetres(Vec3::new(width / 2.0, height / 2.0, 0.2));
        body(name, x, y, Shape::Brick { half_extents })
    }

    fn ball(name: &str, x: f32, y: f32, radius: f32) -> Body {
        let radius = Metres(radius);
        body(name, x, y, Shape::Ball { radius })
    }

    /// A scene of these bodies in this order, their ids counted from 0, the world's origin at the viewport's
    /// centre.
    fn showing(bodies: impl IntoIterator<Item = Body>) -> Scene {
        let mut authored = AuthoredState::new();
        for body in bodies {
            authored.add(body).unwrap();
        }
        Scene::showing(authored, ORIGIN_VIEW)
    }

    /// Four objects in draw order: the crate and the plank overlap, and so do the ball and the floor.
    fn sample() -> Scene {
        showing([
            brick("Floor", 0.0, -1.5, 6.0, 0.4),
            brick("Crate", -1.2, -0.8, 1.0, 1.0),
            brick("Plank", -0.6, -0.3, 2.0, 0.2),
            ball("Ball", 1.2, -1.0, 0.4),
        ])
    }

    /// A scene of one brick, id 0, with this front view.
    fn one_object(center: World, width: f32, height: f32) -> Scene {
        showing([brick("Floor", center.x, center.y, width, height)])
    }

    /// Makes `change` under the next number after the last the scene noted.
    fn change(scene: &mut Scene, change: Change) -> Result<(), Refused> {
        let number = EditNumber(scene.noted.0 + 1);
        scene.change(change, number)
    }

    /// Sets one field of object `id`, under the next number.
    fn set(scene: &mut Scene, id: ObjectId, field: Field, value: f32) {
        let edit = Edit::new(field, value).unwrap();
        change(scene, Change::Edit(id, edit)).unwrap();
    }

    fn ids(scene: &Scene) -> Vec<ObjectId> {
        scene.authored.objects().iter().map(|(id, _)| *id).collect()
    }

    fn names(scene: &Scene) -> Vec<&str> {
        scene
            .authored
            .objects()
            .iter()
            .map(|(_, body)| body.name.as_str())
            .collect()
    }

    /// The outline's objects are the authored state's, id for id and name for name, in its order, and its
    /// selection is the scene's.
    fn assert_outline_agrees(scene: &Scene) {
        let outline = scene.outline();
        let listed: Vec<(ObjectId, &str)> = outline
            .objects
            .iter()
            .map(|object| (object.id, object.name.as_str()))
            .collect();
        let held: Vec<(ObjectId, &str)> = scene
            .authored
            .objects()
            .iter()
            .map(|(id, body)| (*id, body.name.as_str()))
            .collect();
        assert_eq!(listed, held);
        assert_eq!(outline.selected, scene.selected);
    }

    fn first_rect(scene: &Scene, extent: Extent) -> Option<PixelRect> {
        scene.drawn(extent).next().map(|drawn| drawn.rect)
    }

    /// The rectangle object `id` has on a surface of `extent`, clipped to it.
    fn rect_of(scene: &Scene, id: ObjectId, extent: Extent) -> PixelRect {
        let view = scene.view(extent);
        edges(scene.authored.body(id).unwrap(), &view)
            .clip(extent)
            .unwrap()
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
    fn a_ball_is_drawn_as_the_square_around_it() {
        let scene = showing([ball("Ball", 1.0, -1.0, 0.25)]);
        let rect = PixelRect {
            x: 475,
            y: 375,
            width: 50,
            height: 50,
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
        let scene = sample();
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
        let mut scene = sample();
        let start: Vec<Quad> = scene.drawn(VIEW).collect();
        scene.set_animate(true);
        scene.step();
        let moved: Vec<Quad> = scene.drawn(VIEW).collect();
        assert_ne!(moved, start);
        let shift = |drawn: &[Quad], index: usize| {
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
        let back: Vec<Quad> = scene.drawn(VIEW).collect();
        assert_eq!(back, start);
    }

    #[test]
    fn a_toggle_flips_the_motion_and_two_end_where_they_began() {
        let mut scene = sample();
        let authored: Vec<Quad> = scene.drawn(VIEW).collect();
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
        let mut first = sample();
        let mut second = sample();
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
        let mut scene = sample();
        let authored: Vec<Quad> = scene.drawn(VIEW).collect();
        let before = scene.authored.clone();
        scene.set_animate(true);
        for _ in 0..50 {
            scene.step();
        }
        assert!(!scene.drawn(VIEW).eq(authored.iter().copied()));
        // The motion moves what is drawn, never what is authored.
        assert_eq!(scene.authored, before);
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
        for field in [Field::X, Field::Y, Field::Width, Field::Height] {
            assert_eq!(Edit::new(field, f32::NAN), Err(EditError::NotFinite));
            assert_eq!(Edit::new(field, f32::INFINITY), Err(EditError::NotFinite));
        }
        assert!(Edit::new(Field::X, -1.0).is_ok());
    }

    #[test]
    fn an_edit_refuses_a_position_or_size_past_a_million_units() {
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
    }

    #[test]
    fn a_field_is_named_in_lowercase_and_hue_is_not_one() {
        for (text, field) in [
            ("\"x\"", Field::X),
            ("\"y\"", Field::Y),
            ("\"width\"", Field::Width),
            ("\"height\"", Field::Height),
        ] {
            assert_eq!(serde_json::from_str::<Field>(text).unwrap(), field);
        }
        for text in ["\"hue\"", "\"X\"", "\"depth\"", "0"] {
            assert!(serde_json::from_str::<Field>(text).is_err(), "{text}");
        }
    }

    #[test]
    fn the_largest_edits_still_project_to_finite_rectangles() {
        let mut scene = sample();
        scene.camera_mut().zoom(1_000.0);
        for (field, value) in [
            (Field::X, -1e6),
            (Field::Y, 1e6),
            (Field::Width, 1e6),
            (Field::Height, 1e6),
        ] {
            set(&mut scene, FLOOR, field, value);
        }
        let view = scene.view(VIEW);
        let edges = edges(scene.authored.body(FLOOR).unwrap(), &view);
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
        let mut scene = sample();
        for id in [FLOOR, BALL] {
            for (field, value) in [
                (Field::X, -1e6),
                (Field::Y, 1e6),
                (Field::Width, 0.01),
                (Field::Height, 1e6),
                (Field::Width, 1e6),
                (Field::Height, 0.01),
            ] {
                set(&mut scene, id, field, value);
                let front = Front::of(scene.authored.body(id).unwrap());
                assert!(front.holds(), "{id} {field:?} {value}: {front:?}");
            }
        }
    }

    #[test]
    fn an_edit_changes_one_field_of_one_object() {
        let mut scene = sample();
        let before = scene.outline();
        set(&mut scene, CRATE, Field::Width, 2.5);
        let after = scene.outline();
        for (index, (old, new)) in before.objects.iter().zip(&after.objects).enumerate() {
            if index == 1 {
                assert!(close(new.width, 2.5));
                assert_eq!((new.x, new.y, new.height), (old.x, old.y, old.height));
                assert_eq!((new.id, &new.name, new.kind), (old.id, &old.name, old.kind));
            } else {
                assert_eq!(new, old);
            }
        }
        set(&mut scene, CRATE, Field::Height, 0.75);
        set(&mut scene, CRATE, Field::X, -3.0);
        set(&mut scene, CRATE, Field::Y, 4.5);
        let Shape::Brick { half_extents } = scene.authored.body(CRATE).unwrap().shape else {
            panic!("the crate is a brick")
        };
        // The width and height are the x and y half extents doubled; the z half extent is not shown.
        assert_eq!(half_extents.0, Vec3::new(1.25, 0.375, 0.2));
        assert_eq!(
            scene.authored.body(CRATE).unwrap().position.0,
            Vec3::new(-3.0, 4.5, 0.0)
        );
    }

    #[test]
    fn a_balls_width_or_height_sets_its_radius_to_half_the_value() {
        let mut scene = sample();
        let radius = |scene: &Scene| match scene.authored.body(BALL).unwrap().shape {
            Shape::Ball { radius } => radius.0,
            Shape::Brick { .. } => panic!("the ball is a ball"),
        };
        let size = |scene: &Scene| {
            let outline = scene.outline();
            (outline.objects[3].width, outline.objects[3].height)
        };
        set(&mut scene, BALL, Field::Width, 3.0);
        assert_eq!(radius(&scene).to_bits(), 1.5_f32.to_bits());
        assert_eq!(size(&scene), (3.0, 3.0));
        set(&mut scene, BALL, Field::Height, 0.5);
        assert_eq!(radius(&scene).to_bits(), 0.25_f32.to_bits());
        assert_eq!(size(&scene), (0.5, 0.5));
    }

    #[test]
    fn a_selection_of_an_unknown_object_is_refused_and_changes_nothing() {
        let mut scene = sample();
        scene.select(Some(PLANK)).unwrap();
        let before = scene.outline();
        let unknown = ObjectId(4);
        assert_eq!(
            scene.select(Some(unknown)),
            Err(Invalid::UnknownObject(unknown))
        );
        assert_eq!(scene.outline(), before);
        assert_eq!(scene.selected, Some(PLANK));

        // An object taken out is unknown from then on, and its id is not handed out again.
        change(&mut scene, Change::Delete(CRATE)).unwrap();
        assert_eq!(
            scene.select(Some(CRATE)),
            Err(Invalid::UnknownObject(CRATE))
        );
        assert_eq!(scene.selected, Some(PLANK));
    }

    #[test]
    fn a_refused_selection_request_notes_its_number_and_changes_nothing_else() {
        let mut scene = sample();
        change(&mut scene, Change::Select(Some(PLANK))).unwrap();
        change(&mut scene, Change::Delete(ObjectId(9))).unwrap_err();
        scene.toggle_animate();
        let before = scene.outline();
        assert_eq!(before.selected, Some(PLANK));
        assert_eq!(before.refused.as_deref(), Some("no object has id 9"));

        let unknown = ObjectId(4);
        assert_eq!(
            scene.change(Change::Select(Some(unknown)), EditNumber(3)),
            Err(Refused::Invalid(Invalid::UnknownObject(unknown)))
        );
        let applied = EditNumber(3);
        assert_eq!(scene.outline(), Outline { applied, ..before });
    }

    #[test]
    fn a_selection_request_is_made_once_and_only_under_a_rising_number() {
        let mut scene = sample();
        let number = EditNumber;
        assert_eq!(scene.change(Change::Select(Some(FLOOR)), number(4)), Ok(()));
        assert_eq!(scene.change(Change::Step(Toward::Next), number(5)), Ok(()));
        assert_eq!(scene.selected, Some(CRATE));

        // The same step again, and a selection sent before it.
        let before = scene.outline();
        for (late, at) in [
            (Change::Step(Toward::Next), number(5)),
            (Change::Select(Some(BALL)), number(3)),
        ] {
            assert_eq!(
                scene.change(late.clone(), at),
                Err(Refused::NotNew {
                    number: at,
                    noted: number(5)
                }),
                "{late:?}"
            );
            assert_eq!(scene.outline(), before, "{late:?}");
        }

        assert_eq!(scene.change(Change::Step(Toward::Next), number(6)), Ok(()));
        assert_eq!(scene.selected, Some(PLANK));
        assert_eq!(scene.outline().applied, number(6));
    }

    #[test]
    fn a_refusal_stays_in_the_outline_until_a_change_to_the_authored_state_is_made() {
        let gone = ObjectId(4);
        let reason = Some("no object has id 4".to_owned());
        for refused in [Change::Delete(gone), Change::Duplicate(gone)] {
            let mut scene = sample();
            change(&mut scene, Change::Select(Some(PLANK))).unwrap();
            scene.showed(VIEW);
            let before = scene.outline();
            assert_eq!(before.refused, None);

            let number = EditNumber(2);
            assert_eq!(
                scene.change(refused.clone(), number),
                Err(Refused::Invalid(Invalid::UnknownObject(gone)))
            );
            let expected = Outline {
                applied: number,
                refused: reason.clone(),
                ..before
            };
            assert_eq!(scene.outline(), expected, "{refused:?}");

            // Nothing but a change to the authored state, under a new number, touches it.
            change(&mut scene, Change::Select(Some(FLOOR))).unwrap();
            assert_eq!(scene.outline().refused, reason);
            change(&mut scene, Change::Select(Some(ObjectId(7)))).unwrap_err();
            assert_eq!(scene.outline().refused, reason);
            change(&mut scene, Change::Step(Toward::Next)).unwrap();
            assert_eq!(scene.outline().refused, reason);
            scene.change(Change::Add(Kind::Ball), number).unwrap_err();
            assert_eq!(scene.outline().refused, reason);
            scene.toggle_animate();
            assert_eq!(scene.outline().refused, reason);
            assert!(scene.click(Pixel { x: 0, y: 0 }, true));
            assert_eq!(scene.outline().refused, reason);

            // A later refusal replaces it, and a change that is made clears it.
            change(&mut scene, Change::Rename(ObjectId(8), "box".to_owned())).unwrap_err();
            assert_eq!(
                scene.outline().refused.as_deref(),
                Some("no object has id 8")
            );
            change(&mut scene, Change::Delete(CRATE)).unwrap();
            assert_eq!(scene.outline().refused, None);
        }
    }

    #[test]
    fn the_outline_carries_the_number_of_the_last_change_noted_made_or_refused() {
        let mut scene = sample();
        assert_eq!(scene.outline().applied, EditNumber(0));
        let x = Change::Edit(FLOOR, Edit::new(Field::X, 1.0).unwrap());
        assert_eq!(scene.change(x.clone(), EditNumber(1)), Ok(()));
        assert_eq!(scene.outline().applied, EditNumber(1));
        // Numbers need only rise.
        assert_eq!(scene.change(x.clone(), EditNumber(5)), Ok(()));
        assert_eq!(scene.outline().applied, EditNumber(5));
        // A change the authored state refuses is noted too.
        let unknown = ObjectId(4);
        assert_eq!(
            scene.change(Change::Delete(unknown), EditNumber(6)),
            Err(Refused::Invalid(Invalid::UnknownObject(unknown)))
        );
        assert_eq!(scene.outline().applied, EditNumber(6));
        // A refused value makes no `Edit`, so it never reaches the scene: the number stays.
        assert!(Edit::new(Field::Width, 0.0).is_err());
        assert_eq!(scene.outline().applied, EditNumber(6));
        // Zero is no change.
        let mut fresh = sample();
        assert_eq!(
            fresh.change(x, EditNumber(0)),
            Err(Refused::NotNew {
                number: EditNumber(0),
                noted: EditNumber(0)
            })
        );
    }

    #[test]
    fn the_outline_names_every_object_in_the_authored_order_with_the_selection() {
        let mut scene = sample();
        let outline = scene.outline();
        assert_eq!(outline.selected, None);
        let names: Vec<&str> = outline
            .objects
            .iter()
            .map(|object| object.name.as_str())
            .collect();
        assert_eq!(names, ["Floor", "Crate", "Plank", "Ball"]);
        let kinds: Vec<Kind> = outline.objects.iter().map(|object| object.kind).collect();
        assert_eq!(kinds, [Kind::Brick, Kind::Brick, Kind::Brick, Kind::Ball]);
        for (index, object) in outline.objects.iter().enumerate() {
            assert_eq!(object.id, ObjectId(index as u32));
        }
        let floor = &outline.objects[0];
        assert_eq!(
            (floor.x, floor.y, floor.width, floor.height),
            (0.0, -1.5, 6.0, 0.4)
        );
        let ball = &outline.objects[3];
        assert_eq!(
            (ball.x, ball.y, ball.width, ball.height),
            (1.2, -1.0, 0.8, 0.8)
        );
        assert_eq!(scene.select(Some(BALL)), Ok(true));
        assert_eq!(scene.select(Some(BALL)), Ok(false));
        assert_eq!(scene.outline().selected, Some(BALL));
        assert_outline_agrees(&scene);
    }

    #[test]
    fn the_outline_is_written_with_bare_ids_and_lowercase_kinds() {
        let mut scene = showing([
            brick("a \"brick\"", 1.0, 2.0, 0.5, 0.25),
            ball("b", 0.0, 0.0, 1.0),
        ]);
        scene.select(Some(ObjectId(1))).unwrap();
        set(&mut scene, ObjectId(1), Field::X, 3.0);
        let written = serde_json::to_value(scene.outline()).unwrap();
        let expected = serde_json::json!({
            "objects": [
                { "id": 0, "name": "a \"brick\"", "kind": "brick",
                  "x": 1.0, "y": 2.0, "width": 0.5, "height": 0.25, "hue": 0.0 },
                { "id": 1, "name": "b", "kind": "ball",
                  "x": 3.0, "y": 0.0, "width": 2.0, "height": 2.0, "hue": hue_of(ObjectId(1)) },
            ],
            "selected": 1,
            "animate": false,
            "applied": 1,
            "refused": null,
        });
        assert_eq!(written, expected);
        assert_eq!(
            serde_json::from_str::<Kind>("\"ball\"").unwrap(),
            Kind::Ball
        );
        assert_eq!(
            serde_json::from_str::<Kind>("\"brick\"").unwrap(),
            Kind::Brick
        );
        assert!(serde_json::from_str::<Kind>("\"reservoir\"").is_err());
    }

    #[test]
    fn the_outline_agrees_with_the_authored_state_after_each_change_from_an_empty_scene() {
        let mut scene = Scene::start(Start::Empty);
        assert_outline_agrees(&scene);
        assert!(scene.outline().objects.is_empty());

        change(&mut scene, Change::Add(Kind::Brick)).unwrap();
        assert_outline_agrees(&scene);
        let brick = ObjectId(0);
        assert_eq!((ids(&scene), names(&scene)), (vec![brick], vec!["brick"]));

        change(&mut scene, Change::Add(Kind::Ball)).unwrap();
        assert_outline_agrees(&scene);
        let ball = ObjectId(1);
        assert_eq!(ids(&scene), [brick, ball]);
        assert_eq!(names(&scene), ["brick", "ball"]);

        change(&mut scene, Change::Duplicate(brick)).unwrap();
        assert_outline_agrees(&scene);
        let copy = ObjectId(2);
        assert_eq!(ids(&scene), [brick, copy, ball]);
        assert_eq!(names(&scene), ["brick", "brick", "ball"]);
        assert_eq!(scene.authored.body(copy), scene.authored.body(brick));

        change(&mut scene, Change::Rename(copy, "keystone".to_owned())).unwrap();
        assert_outline_agrees(&scene);
        assert_eq!(ids(&scene), [brick, copy, ball]);
        assert_eq!(names(&scene), ["brick", "keystone", "ball"]);

        change(&mut scene, Change::Delete(brick)).unwrap();
        assert_outline_agrees(&scene);
        assert_eq!(ids(&scene), [copy, ball]);
        assert_eq!(names(&scene), ["keystone", "ball"]);

        let kinds: Vec<Kind> = scene
            .outline()
            .objects
            .iter()
            .map(|object| object.kind)
            .collect();
        assert_eq!(kinds, [Kind::Brick, Kind::Ball]);
        assert_eq!(scene.outline().applied, EditNumber(5));
    }

    #[test]
    fn a_change_that_names_an_object_no_longer_held_changes_nothing_but_the_number_noted() {
        let mut scene = sample();
        scene.select(Some(PLANK)).unwrap();
        change(&mut scene, Change::Delete(CRATE)).unwrap();
        let x = Edit::new(Field::X, 2.0).unwrap();
        for gone in [
            Change::Duplicate(CRATE),
            Change::Delete(CRATE),
            Change::Rename(CRATE, "box".to_owned()),
            Change::Move(CRATE, Toward::Previous),
            Change::Move(CRATE, Toward::Next),
            Change::Edit(CRATE, x),
            // An id the authored state has never handed out.
            Change::Delete(ObjectId(4)),
        ] {
            let authored = scene.authored.clone();
            let selected = scene.selected;
            let number = EditNumber(scene.noted.0 + 1);
            let named = match &gone {
                Change::Delete(id) => *id,
                _ => CRATE,
            };
            assert_eq!(
                scene.change(gone.clone(), number),
                Err(Refused::Invalid(Invalid::UnknownObject(named))),
                "{gone:?}"
            );
            assert_eq!(scene.authored, authored, "{gone:?}");
            assert_eq!(scene.selected, selected, "{gone:?}");
            assert_eq!(scene.outline().applied, number, "{gone:?}");
            assert_outline_agrees(&scene);
        }
        assert_eq!(scene.selected, Some(PLANK));
    }

    #[test]
    fn a_change_delivered_twice_is_made_once_and_the_next_number_is_made() {
        let x = Edit::new(Field::X, 2.0).unwrap();
        for (delivered, next) in [
            (Change::Add(Kind::Brick), Change::Add(Kind::Ball)),
            (Change::Duplicate(CRATE), Change::Duplicate(CRATE)),
            (Change::Delete(CRATE), Change::Delete(PLANK)),
            (
                Change::Rename(CRATE, "box".to_owned()),
                Change::Rename(CRATE, "chest".to_owned()),
            ),
            (
                Change::Move(CRATE, Toward::Next),
                Change::Move(CRATE, Toward::Next),
            ),
            (Change::Edit(CRATE, x), Change::Edit(PLANK, x)),
        ] {
            let mut scene = sample();
            let start = scene.authored.clone();
            assert_eq!(scene.change(delivered.clone(), EditNumber(7)), Ok(()));
            let once = scene.authored.clone();
            let selected = scene.selected;
            assert_ne!(once, start, "{delivered:?}");

            // The same message again, and one that was sent before it.
            for number in [7, 3] {
                assert_eq!(
                    scene.change(delivered.clone(), EditNumber(number)),
                    Err(Refused::NotNew {
                        number: EditNumber(number),
                        noted: EditNumber(7)
                    }),
                    "{delivered:?}"
                );
                assert_eq!(scene.authored, once, "{delivered:?}");
                assert_eq!(scene.selected, selected, "{delivered:?}");
                assert_eq!(scene.outline().applied, EditNumber(7));
            }

            assert_eq!(scene.change(next.clone(), EditNumber(8)), Ok(()));
            assert_ne!(scene.authored, once, "{next:?}");
            assert_eq!(scene.outline().applied, EditNumber(8));
        }
    }

    #[test]
    fn the_selection_stays_on_its_object_through_a_rename_a_move_and_another_objects_deletion() {
        // Two objects of one name, so a name cannot tell them apart.
        let mut scene = showing([
            brick("twin", -1.0, 0.0, 1.0, 1.0),
            brick("twin", 1.0, 0.0, 1.0, 1.0),
            brick("other", 0.0, 2.0, 1.0, 1.0),
        ]);
        let (first, second, other) = (ObjectId(0), ObjectId(1), ObjectId(2));
        scene.select(Some(second)).unwrap();

        change(&mut scene, Change::Rename(second, "renamed".to_owned())).unwrap();
        assert_eq!(scene.selected, Some(second));
        assert_eq!(names(&scene), ["twin", "renamed", "other"]);
        change(&mut scene, Change::Rename(second, "twin".to_owned())).unwrap();
        assert_eq!(scene.selected, Some(second));

        // The selected object moves, then another moves past it.
        change(&mut scene, Change::Move(second, Toward::Previous)).unwrap();
        assert_eq!(ids(&scene), [second, first, other]);
        assert_eq!(scene.selected, Some(second));
        change(&mut scene, Change::Move(first, Toward::Previous)).unwrap();
        assert_eq!(ids(&scene), [first, second, other]);
        assert_eq!(scene.selected, Some(second));
        change(&mut scene, Change::Move(other, Toward::Previous)).unwrap();
        assert_eq!(ids(&scene), [first, other, second]);
        assert_eq!(scene.selected, Some(second));

        // Its twin goes, and the selection is still the one that was selected.
        let kept = scene.authored.body(second).unwrap().clone();
        change(&mut scene, Change::Delete(first)).unwrap();
        assert_eq!(ids(&scene), [other, second]);
        assert_eq!(scene.selected, Some(second));
        assert_eq!(scene.authored.body(second), Some(&kept));
        assert_eq!(scene.outline().selected, Some(second));
        assert_outline_agrees(&scene);
    }

    #[test]
    fn deleting_the_selected_object_selects_nothing_and_never_a_neighbour() {
        for selected in [FLOOR, PLANK, BALL] {
            let mut scene = sample();
            scene.select(Some(selected)).unwrap();
            change(&mut scene, Change::Delete(selected)).unwrap();
            assert_eq!(scene.selected, None, "{selected}");
            assert_eq!(scene.outline().selected, None);
            assert_eq!(scene.outline().objects.len(), 3);
            // The three objects left, and no highlight.
            assert_eq!(scene.drawn(VIEW).count(), 3);
        }
    }

    #[test]
    fn an_added_or_duplicated_object_is_selected() {
        let mut scene = sample();
        scene.select(Some(FLOOR)).unwrap();
        change(&mut scene, Change::Add(Kind::Ball)).unwrap();
        assert_eq!(scene.selected, Some(ObjectId(4)));
        change(&mut scene, Change::Duplicate(CRATE)).unwrap();
        assert_eq!(scene.selected, Some(ObjectId(5)));
        assert_eq!(
            ids(&scene),
            [FLOOR, CRATE, ObjectId(5), PLANK, BALL, ObjectId(4)]
        );
        assert_outline_agrees(&scene);
    }

    #[test]
    fn a_new_object_is_tower_falls_brick_or_ball_at_rest_where_the_camera_looks() {
        let tower_fall = AuthoredState::tower_fall();
        let of_tower_fall = |name: &str| {
            let (_, body) = tower_fall
                .objects()
                .iter()
                .find(|(_, body)| body.name == name)
                .unwrap();
            body.clone()
        };
        let mut scene = Scene::start(Start::Empty);
        scene.camera_mut().move_view(250.0, -100.0);
        change(&mut scene, Change::Add(Kind::Brick)).unwrap();
        change(&mut scene, Change::Add(Kind::Ball)).unwrap();
        // 250 pixels right and 100 up, at 100 pixels a metre.
        let at = WorldMetres(Vec3::new(2.5, 1.0, 0.0));
        for (id, name, like) in [
            (ObjectId(0), "brick", of_tower_fall("brick r0 c0")),
            (ObjectId(1), "ball", of_tower_fall("ball")),
        ] {
            let expected = Body {
                name: name.to_owned(),
                position: at,
                ..like
            };
            assert_eq!(scene.authored.body(id), Some(&expected));
            assert_eq!(expected.rotation, BodyToWorld(Quat::IDENTITY));
            assert_eq!(expected.velocity, WorldMetresPerSecond(Vec3::ZERO));
        }
        // The new object's centre is the viewport's.
        scene.showed(VIEW);
        assert_eq!(scene.pick(Pixel { x: 400, y: 300 }), Some(ObjectId(1)));
    }

    #[test]
    fn a_new_objects_centre_is_kept_within_the_largest_extent() {
        let mut scene = Scene::start(Start::Empty);
        scene.camera.center = World { x: -3e7, y: 2e6 };
        change(&mut scene, Change::Add(Kind::Brick)).unwrap();
        let body = scene.authored.body(ObjectId(0)).unwrap();
        assert_eq!(
            body.position.0,
            Vec3::new(-MAX_EXTENT, MAX_EXTENT, 0.0),
            "{body:?}"
        );
        assert!(Front::of(body).holds());
    }

    #[test]
    fn a_move_at_either_end_leaves_the_order_and_the_selection() {
        let mut scene = sample();
        scene.select(Some(FLOOR)).unwrap();
        let before = scene.authored.clone();
        let moved = |scene: &mut Scene, id, toward| change(scene, Change::Move(id, toward));
        assert_eq!(moved(&mut scene, FLOOR, Toward::Previous), Ok(()));
        assert_eq!(moved(&mut scene, BALL, Toward::Next), Ok(()));
        assert_eq!(scene.authored, before);
        assert_eq!(scene.selected, Some(FLOOR));
        assert_eq!(scene.outline().applied, EditNumber(2));

        assert_eq!(moved(&mut scene, FLOOR, Toward::Next), Ok(()));
        assert_eq!(ids(&scene), [CRATE, FLOOR, PLANK, BALL]);
        assert_eq!(moved(&mut scene, BALL, Toward::Previous), Ok(()));
        assert_eq!(ids(&scene), [CRATE, FLOOR, BALL, PLANK]);
        assert_eq!(scene.selected, Some(FLOOR));
    }

    #[test]
    fn a_step_moves_the_selection_along_the_authored_order_and_stops_at_the_ends() {
        let mut scene = sample();
        assert!(scene.move_selection(Toward::Next));
        assert_eq!(scene.selected, Some(FLOOR));
        assert!(!scene.move_selection(Toward::Previous));
        assert_eq!(scene.selected, Some(FLOOR));
        assert!(scene.move_selection(Toward::Next));
        assert!(scene.move_selection(Toward::Next));
        assert_eq!(scene.selected, Some(PLANK));

        scene.select(None).unwrap();
        assert!(scene.move_selection(Toward::Previous));
        assert_eq!(scene.selected, Some(BALL));
        assert!(!scene.move_selection(Toward::Next));
        assert_eq!(scene.selected, Some(BALL));

        // The order the steps follow is the authored one, as a move leaves it.
        change(&mut scene, Change::Move(BALL, Toward::Previous)).unwrap();
        assert_eq!(ids(&scene), [FLOOR, CRATE, BALL, PLANK]);
        assert!(scene.move_selection(Toward::Next));
        assert_eq!(scene.selected, Some(PLANK));
        assert!(scene.move_selection(Toward::Previous));
        assert!(scene.move_selection(Toward::Previous));
        assert_eq!(scene.selected, Some(CRATE));
    }

    #[test]
    fn a_step_in_a_scene_of_no_object_leaves_nothing_selected() {
        let mut scene = Scene::start(Start::Empty);
        for toward in [Toward::Next, Toward::Previous] {
            assert!(!scene.move_selection(toward));
            assert_eq!(scene.selected, None);
        }
    }

    #[test]
    fn a_neighbour_is_named_by_an_offset_of_one() {
        assert_eq!(Toward::from_offset(-1), Some(Toward::Previous));
        assert_eq!(Toward::from_offset(1), Some(Toward::Next));
        for offset in [0, 2, -2, i32::MAX] {
            assert_eq!(Toward::from_offset(offset), None);
        }
    }

    #[test]
    fn tower_fall_starts_with_each_object_whole_on_a_surface_of_800_by_600() {
        let scene = Scene::start(Start::TowerFall);
        assert_eq!(scene.authored, AuthoredState::tower_fall());
        assert_eq!(scene.selected, None);
        assert_eq!(scene.outline().objects.len(), 29);
        let view = scene.view(VIEW);
        let (mut low, mut high) = ((f32::MAX, f32::MAX), (f32::MIN, f32::MIN));
        for (id, body) in scene.authored.objects() {
            let front = Front::of(body);
            assert!(front.holds(), "{id}: {front:?}");
            low.0 = low.0.min(front.center.x - front.width / 2.0);
            low.1 = low.1.min(front.center.y - front.height / 2.0);
            high.0 = high.0.max(front.center.x + front.width / 2.0);
            high.1 = high.1.max(front.center.y + front.height / 2.0);
            let edges = edges(body, &view);
            assert!(edges.top_left.x >= 0.0 && edges.top_left.y >= 0.0, "{id}");
            assert!(
                edges.bottom_right.x <= 800.0 && edges.bottom_right.y <= 600.0,
                "{id}"
            );
            // Whole: clipping to the surface takes no pixel of it away.
            let whole = PixelRect {
                x: edges.top_left.x as i32,
                y: edges.top_left.y as i32,
                width: (edges.bottom_right.x - edges.top_left.x) as u32,
                height: (edges.bottom_right.y - edges.top_left.y) as u32,
            };
            assert!(whole.width > 0 && whole.height > 0, "{id}");
            assert_eq!(edges.clip(VIEW), Some(whole), "{id}");
        }
        assert_eq!(scene.drawn(VIEW).count(), 29);
        // The camera looks at the middle of the box around the objects.
        assert!(
            close(low.0, -6.45) && close(high.0, 1.2),
            "{low:?} {high:?}"
        );
        assert!(close(low.1, 0.0) && close(high.1, 4.0), "{low:?} {high:?}");
        assert!(close(TOWER_FALL_VIEW.center.x, (low.0 + high.0) / 2.0));
        assert!(close(TOWER_FALL_VIEW.center.y, (low.1 + high.1) / 2.0));
    }

    #[test]
    fn an_empty_start_holds_no_object_and_looks_at_the_origin() {
        let mut scene = Scene::start(Start::Empty);
        assert_eq!(scene.authored, AuthoredState::new());
        assert!(scene.outline().objects.is_empty());
        assert_eq!(scene.outline().selected, None);
        assert_eq!(scene.camera, ORIGIN_VIEW);
        assert_eq!(scene.drawn(VIEW).count(), 0);
        scene.showed(VIEW);
        assert_eq!(scene.pick(Pixel { x: 400, y: 300 }), None);
    }

    /// Which object's colour each pixel of a surface of `extent` shows, as the frame's clears in draw order
    /// leave it: an independent painter over `drawn`, for the pick to agree with. A pixel of the selection's
    /// outline shows no object's colour. The frame is then noted shown, as the viewport does after a frame it
    /// presented.
    fn painted(scene: &mut Scene, extent: Extent) -> Vec<Option<ObjectId>> {
        let colors: Vec<(ObjectId, Srgb)> = ids(scene)
            .into_iter()
            .map(|id| (id, of_hue(hue_of(id))))
            .collect();
        let width = extent.width as usize;
        let mut pixels = vec![None; width * extent.height as usize];
        for drawn in scene.drawn(extent) {
            let id = colors
                .iter()
                .find(|(_, color)| *color == drawn.color)
                .map(|(id, _)| *id);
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

    /// A pixel of a surface of `extent` that shows `id`'s colour in `painted`.
    fn pixel_showing(painted: &[Option<ObjectId>], id: ObjectId, extent: Extent) -> Pixel {
        let index = painted.iter().position(|shown| *shown == Some(id));
        pixel(index.unwrap(), extent)
    }

    #[test]
    fn the_objects_of_the_test_scenes_have_distinct_colours_so_the_painter_can_tell_them_apart() {
        // Tower fall's ids and the next few, which cover every id a test scene holds.
        let mut colors: Vec<[u32; 3]> = (0..32)
            .map(|id| of_hue(hue_of(ObjectId(id))).0.map(f32::to_bits))
            .collect();
        colors.push(HIGHLIGHT.0.map(f32::to_bits));
        colors.sort_unstable();
        colors.dedup();
        assert_eq!(colors.len(), 33);
    }

    #[test]
    fn a_hue_follows_from_the_id_and_stays_within_the_circle() {
        assert_eq!(hue_of(ObjectId(0)).to_bits(), 0.0_f32.to_bits());
        assert!(close(hue_of(ObjectId(1)), 137.507_77));
        assert!(close(hue_of(ObjectId(3)), 52.523_29));
        for id in [0, 1, 2, 24, 25, 1_000_003, u32::MAX - 1, u32::MAX] {
            let hue = hue_of(ObjectId(id));
            assert!((0.0..=360.0).contains(&hue), "{id}: {hue}");
            let [r, g, b] = of_hue(hue).0;
            for channel in [r, g, b] {
                assert!((0.0..=1.0).contains(&channel), "{id}: {channel}");
            }
        }
    }

    #[test]
    fn a_copy_and_its_original_are_drawn_in_different_colours() {
        let mut scene = sample();
        change(&mut scene, Change::Duplicate(CRATE)).unwrap();
        let outline = scene.outline();
        let (original, copy) = (&outline.objects[1], &outline.objects[2]);
        assert_eq!((original.id, copy.id), (CRATE, ObjectId(4)));
        assert_eq!(original.name, copy.name);
        assert!(!close(original.hue, copy.hue));
        let drawn: Vec<Quad> = scene.drawn(VIEW).collect();
        assert_eq!(drawn[1].rect, drawn[2].rect);
        assert_ne!(drawn[1].color, drawn[2].color);
    }

    #[test]
    fn a_pick_names_the_object_whose_colour_shows_at_every_pixel_of_several_surfaces() {
        let mut zoomed = sample();
        zoomed.camera_mut().zoom(4.0);
        zoomed.camera_mut().move_view(-37.0, 12.0);
        let mut animated = sample();
        animated.set_animate(true);
        for _ in 0..33 {
            animated.step();
        }
        // A changed order, and a copy of the ball moved off it, with nothing selected, so no pixel shows
        // the selection's outline.
        let mut reordered = sample();
        change(&mut reordered, Change::Move(PLANK, Toward::Previous)).unwrap();
        change(&mut reordered, Change::Duplicate(BALL)).unwrap();
        set(&mut reordered, ObjectId(4), Field::Y, -1.3);
        reordered.select(None).unwrap();
        for (scene, extent) in [
            (sample(), VIEW),
            (
                sample(),
                Extent {
                    width: 333,
                    height: 257,
                },
            ),
            (
                sample(),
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
            (reordered, VIEW),
            (
                Scene::start(Start::TowerFall),
                Extent {
                    width: 640,
                    height: 360,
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
        let mut scene = sample();
        for extent in [
            VIEW,
            Extent {
                width: 1920,
                height: 1080,
            },
        ] {
            let painted = painted(&mut scene, extent);
            for id in [FLOOR, CRATE, PLANK, BALL] {
                let at = pixel_showing(&painted, id, extent);
                assert_eq!(scene.pick(at), Some(id), "{id:?} {extent:?}");
            }
            for (below, above) in [(CRATE, PLANK), (FLOOR, BALL)] {
                let (lower, upper) = (
                    rect_of(&scene, below, extent),
                    rect_of(&scene, above, extent),
                );
                let both = (0..painted.len())
                    .map(|index| pixel(index, extent))
                    .find(|&at| contains(lower, at) && contains(upper, at));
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
        let scene = sample();
        assert_eq!(scene.pick(Pixel { x: 400, y: 300 }), None);
    }

    #[test]
    fn a_pick_before_the_next_draw_names_what_the_last_frame_showed() {
        let mut scene = sample();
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
        let mut scene = sample();
        painted(&mut scene, VIEW);
        // The ball, moved over the crate, would be topmost at this pixel; the frame shown drew the crate.
        let at = Pixel { x: 280, y: 390 };
        set(&mut scene, BALL, Field::X, -1.2);
        assert_eq!(scene.pick(at), Some(CRATE));
        assert!(scene.click(at, true));
        assert_eq!(scene.selected, Some(CRATE));
        painted(&mut scene, VIEW);
        assert_eq!(scene.pick(at), Some(BALL));
    }

    #[test]
    fn a_pick_before_the_next_draw_ignores_a_reorder_and_an_object_added_since() {
        let mut scene = sample();
        painted(&mut scene, VIEW);
        // Where the crate and the plank overlap, the frame shown drew the plank on top.
        let at = Pixel { x: 280, y: 335 };
        assert_eq!(scene.pick(at), Some(PLANK));
        change(&mut scene, Change::Move(CRATE, Toward::Next)).unwrap();
        assert_eq!(ids(&scene), [FLOOR, PLANK, CRATE, BALL]);
        // A new brick at the viewport's centre, which the frame shown did not draw.
        change(&mut scene, Change::Add(Kind::Brick)).unwrap();
        let centre = Pixel { x: 400, y: 300 };
        assert_eq!(scene.pick(at), Some(PLANK));
        assert_eq!(scene.pick(centre), None);
        painted(&mut scene, VIEW);
        assert_eq!(scene.pick(at), Some(CRATE));
        assert_eq!(scene.pick(centre), Some(ObjectId(4)));
    }

    #[test]
    fn after_a_reorder_the_selection_is_one_object_in_the_outline_the_highlight_and_the_pick() {
        let mut scene = sample();
        change(&mut scene, Change::Move(CRATE, Toward::Next)).unwrap();
        change(&mut scene, Change::Move(BALL, Toward::Previous)).unwrap();
        assert_eq!(ids(&scene), [FLOOR, PLANK, BALL, CRATE]);
        assert_eq!(scene.select(Some(PLANK)), Ok(true));

        // The outliner and the inspector: the outline's selection is that id, in its new place.
        let outline = scene.outline();
        assert_eq!(outline.selected, Some(PLANK));
        assert_eq!(outline.objects[1].id, PLANK);
        assert_eq!(outline.objects[1].name, "Plank");

        // The viewport: the four highlight bands lie just outside that object's rectangle.
        let plank = rect_of(&scene, PLANK, VIEW);
        let rect = |x, y, width, height| PixelRect {
            x,
            y,
            width,
            height,
        };
        assert_eq!(plank, rect(240, 320, 200, 20));
        let drawn: Vec<Quad> = scene.drawn(VIEW).collect();
        assert_eq!(drawn.len(), 8);
        assert_eq!(drawn[1].rect, plank);
        assert_eq!(drawn[1].color, of_hue(hue_of(PLANK)));
        assert!(drawn[4..].iter().all(|band| band.color == HIGHLIGHT));
        let bands: Vec<PixelRect> = drawn[4..].iter().map(|band| band.rect).collect();
        assert_eq!(
            bands,
            [
                rect(238, 318, 204, 2),
                rect(238, 340, 204, 2),
                rect(238, 320, 2, 20),
                rect(440, 320, 2, 20),
            ]
        );

        // The pick: a pixel that shows the object gives that id.
        let painted = painted(&mut scene, VIEW);
        let at = pixel_showing(&painted, PLANK, VIEW);
        assert!(contains(plank, at));
        assert_eq!(scene.pick(at), Some(PLANK));
        assert!(!scene.click(at, true));
        assert_eq!(scene.selected, Some(PLANK));
    }

    #[test]
    fn a_click_where_the_last_frame_drew_a_deleted_object_selects_no_such_object() {
        let mut scene = sample();
        scene.select(Some(FLOOR)).unwrap();
        let painted = painted(&mut scene, VIEW);
        // A pixel only the ball was drawn at, and one where it was drawn over the floor.
        let alone = Pixel { x: 520, y: 400 };
        let over_floor = Pixel { x: 520, y: 435 };
        for at in [alone, over_floor] {
            assert_eq!(
                painted[at.y as usize * VIEW.width as usize + at.x as usize],
                Some(BALL)
            );
        }
        change(&mut scene, Change::Delete(BALL)).unwrap();
        assert_eq!(scene.selected, Some(FLOOR));

        // No frame has been shown since: the ball's rectangle is still among those the last frame drew.
        assert!(scene.shown.iter().any(|(id, _)| *id == BALL));
        assert_eq!(scene.pick(alone), None);
        assert_eq!(scene.pick(over_floor), Some(FLOOR));

        // Where only the ball was drawn, the click is one on empty space.
        assert!(!scene.click(alone, false));
        assert_eq!(scene.selected, Some(FLOOR));
        assert!(scene.click(alone, true));
        assert_eq!(scene.selected, None);
        // Where the floor was drawn beneath it, the click selects the floor, which the scene still holds.
        assert!(scene.click(over_floor, true));
        assert_eq!(scene.selected, Some(FLOOR));
        // A click on an object still held selects it.
        let on_crate = Pixel { x: 280, y: 390 };
        assert!(scene.click(on_crate, false));
        assert_eq!(scene.selected, Some(CRATE));
        assert_outline_agrees(&scene);
    }

    #[test]
    fn the_frames_shown_reuse_one_list_of_rectangles() {
        let mut scene = sample();
        scene.showed(VIEW);
        let (storage, capacity) = (scene.shown.as_ptr(), scene.shown.capacity());
        assert_eq!(scene.shown.len(), 4);
        scene.camera_mut().move_view(10.0, 0.0);
        scene.showed(VIEW);
        change(&mut scene, Change::Delete(PLANK)).unwrap();
        scene.showed(VIEW);
        assert_eq!(scene.shown.len(), 3);
        assert_eq!(
            (scene.shown.as_ptr(), scene.shown.capacity()),
            (storage, capacity)
        );
        let listed: Vec<ObjectId> = scene.shown.iter().map(|(id, _)| *id).collect();
        assert_eq!(listed, [FLOOR, CRATE, BALL]);
    }

    #[test]
    fn the_list_of_shown_rectangles_has_its_room_before_a_frame_is_shown() {
        // What `showed` must not do: grow the list. Its capacity is at least the object count beforehand.
        let roomy = |scene: &mut Scene, what: &str| {
            let count = scene.authored.objects().len();
            let capacity = scene.shown.capacity();
            assert!(capacity >= count, "{what}: room for {capacity} of {count}");
            scene.showed(VIEW);
            assert_eq!(scene.shown.len(), count, "{what}");
            assert_eq!(scene.shown.capacity(), capacity, "{what}");
        };
        let mut scene = Scene::start(Start::TowerFall);
        roomy(&mut scene, "Tower fall at the start");
        // Each new object, with no frame shown since it came.
        for _ in 0..40 {
            change(&mut scene, Change::Add(Kind::Brick)).unwrap();
            roomy(&mut scene, "after an add");
            change(&mut scene, Change::Duplicate(ObjectId(0))).unwrap();
            roomy(&mut scene, "after a duplicate");
        }
        // Two new objects between one frame and the next.
        change(&mut scene, Change::Add(Kind::Ball)).unwrap();
        change(&mut scene, Change::Duplicate(ObjectId(1))).unwrap();
        roomy(&mut scene, "after an add and a duplicate");

        let mut empty = Scene::start(Start::Empty);
        roomy(&mut empty, "an empty scene at the start");
        change(&mut empty, Change::Add(Kind::Ball)).unwrap();
        roomy(&mut empty, "the first object of an empty scene");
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
        let drawn: Vec<Quad> = scene.drawn(VIEW).collect();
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
            let [r, g, b] = of_hue(hue.rem_euclid(360.0)).0;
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
    fn a_hue_of_the_whole_circle_is_red_not_past_the_last_sector() {
        let [r, g, b] = of_hue(360.0).0;
        assert!(r > g && r > b);
        assert!(r <= 1.0 && g >= 0.0 && b >= 0.0);
    }
}
