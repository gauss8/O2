//! Generated cases for what `Scene::drawn` yields over surfaces and object rectangles of many sizes and
//! places: every rectangle it returns lies inside the surface, and the rectangle of an object that is not turned
//! is its pixels' intersection with the surface, worked out here in whole pixels apart from the scene's
//! projection. Over bricks turned every way, the pixels drawn are those inside the brick's outline, tested here
//! against each pair of the outline's parallel edges, and a pick names the brick whose colour a pixel shows. Every
//! run draws the same cases from a fixed seed, count and generator, and writes nothing to disk.
//! `PROPTEST_RNG_SEED` and `PROPTEST_CASES` replace the seed and count for the properties, to replay a run.
//! `config()`, which every property is built from, refuses an environment that would check no case or draw
//! with another generator, so the refusal holds however a run is filtered. Design: `docs/design/editor.md`.

use std::cell::RefCell;
use std::ops::{Range, RangeInclusive};

use proptest::prelude::{
    ProptestConfig, Strategy, prop_assert, prop_assert_eq, prop_oneof, proptest,
};
use proptest::strategy::{BoxedStrategy, Just};
use proptest::test_runner::{RngAlgorithm, RngSeed, TestRunner, contextualize_config};

use o2_engine::{
    AuthoredState, Body, BodyMetres, BodyToWorld, Kilograms, ObjectId, Quat, Shape, Vec3,
    WorldDegrees, WorldMetres, WorldMetresPerSecond,
};

use super::{
    Change, Edit, EditNumber, Extent, Field, ORIGIN_VIEW, Pixel, PixelRect, START_ZOOM, Scene,
    hue_of, of_hue,
};

/// The seed every property's cases are drawn from. `PROPTEST_RNG_SEED` overrides it for a run of the
/// properties below.
const SEED: u64 = 0x5eed;
/// The cases each property draws. `PROPTEST_CASES` overrides it for a run of the properties below.
const CASES: u32 = 512;
/// The farthest a generated edge lies from the surface's top-left corner, in pixels: 2^14. At this bound
/// an object's authored f32 fields hold each of its edges to well under half a pixel, so the scene's
/// rounding gives back the generated edge.
const BOUND: i64 = 1 << 14;
/// The longest generated surface side, in pixels.
const MAX_SIDE: i64 = 4096;
/// The longest side of a surface whose every pixel is checked, in pixels.
const MAX_SMALL_SIDE: u32 = 48;
/// How near an edge of a turned brick's outline a point is taken to be on neither side of it, in pixels: well
/// over the f32 rounding of the outline worked out here, and well under a pixel.
const EDGE_SLACK: f64 = 1e-3;
/// The objects of a generated scene.
const OBJECTS: usize = 4;

/// What every property runs under: a fixed seed, case count and generator, and no regressions file, so a
/// run leaves the checkout as it found it.
///
/// # Panics
///
/// When the environment's `PROPTEST_` variables, applied over it as `proptest!` applies them, would
/// check no case or change the generator. Each property calls this, so the refusal holds for every one.
fn config() -> ProptestConfig {
    let config = ProptestConfig {
        cases: CASES,
        rng_seed: RngSeed::Fixed(SEED),
        // Named here, since the default the struct update takes already holds `PROPTEST_RNG_ALGORITHM`.
        rng_algorithm: RngAlgorithm::ChaCha,
        failure_persistence: None,
        ..ProptestConfig::default()
    };
    let run = contextualize_config(config.clone());
    assert!(
        run.cases > 0,
        "PROPTEST_CASES is 0, so the properties would check no case: unset it"
    );
    assert_eq!(
        run.rng_algorithm, config.rng_algorithm,
        "PROPTEST_RNG_ALGORITHM changes the cases a seed draws: unset it"
    );
    config
}

/// The pixels from `start` up to but not including `end` along one axis of a surface, from its top-left
/// corner.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Span {
    start: i64,
    end: i64,
}

impl Span {
    fn length(self) -> i64 {
        self.end - self.start
    }

    /// In pixels: a whole or a half.
    fn middle(self) -> f64 {
        (self.start + self.end) as f64 / 2.0
    }

    /// The part of the span within an axis `length` pixels long; `None` where no pixel is.
    fn within(self, length: i64) -> Option<Self> {
        let (start, end) = (self.start.max(0), self.end.min(length));
        (end > start).then_some(Self { start, end })
    }
}

/// A rectangle of whole pixels on a surface, +y down.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Rect {
    x: Span,
    y: Span,
}

impl Rect {
    fn of(rect: PixelRect) -> Self {
        let span = |start: i32, length: u32| Span {
            start: i64::from(start),
            end: i64::from(start) + i64::from(length),
        };
        Self {
            x: span(rect.x, rect.width),
            y: span(rect.y, rect.height),
        }
    }

    fn area(self) -> i64 {
        self.x.length() * self.y.length()
    }

    /// The pixels of the rectangle on a surface of `extent`; `None` where it has none.
    fn on(self, extent: Extent) -> Option<Self> {
        Some(Self {
            x: self.x.within(i64::from(extent.width))?,
            y: self.y.within(i64::from(extent.height))?,
        })
    }
}

/// How a generated rectangle meets its surface.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Class {
    /// Wholly inside it.
    Visible,
    /// Overlapping it and crossing at least one of its edges.
    Clipped,
    /// Sharing no pixel with it, touching an edge or not.
    Hidden,
    /// Any rectangle, on a surface with no pixels.
    NoSurface,
}

/// One input of the expected-result property: a surface, a rectangle, and how the two were made to meet.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Case {
    extent: Extent,
    rect: Rect,
    class: Class,
}

fn surface_of(width: i64, height: i64) -> Extent {
    let side = |length: i64| u32::try_from(length).unwrap();
    Extent {
        width: side(width),
        height: side(height),
    }
}

/// A surface of at least one pixel each way, as its width and height.
fn surface() -> impl Strategy<Value = (i64, i64)> {
    (1..=MAX_SIDE, 1..=MAX_SIDE)
}

/// A surface with no pixels: no width, no height or neither.
fn no_surface() -> impl Strategy<Value = Extent> {
    prop_oneof![
        (0..=MAX_SIDE).prop_map(|height| surface_of(0, height)),
        (1..=MAX_SIDE).prop_map(|width| surface_of(width, 0)),
    ]
}

/// A span starting within `starts` and ending within `ends(start)`.
fn span(
    starts: RangeInclusive<i64>,
    ends: impl Fn(i64) -> RangeInclusive<i64>,
) -> impl Strategy<Value = Span> {
    starts.prop_flat_map(move |start| ends(start).prop_map(move |end| Span { start, end }))
}

/// A span anywhere within the bound.
fn anywhere() -> impl Strategy<Value = Span> {
    span(-BOUND..=BOUND - 1, |start| start + 1..=BOUND)
}

/// A span wholly inside an axis `length` pixels long.
fn inside(length: i64) -> impl Strategy<Value = Span> {
    span(0..=length - 1, move |start| start + 1..=length)
}

/// A span crossing the start of an axis `length` pixels long, its end on the axis.
fn over_start(length: i64) -> impl Strategy<Value = Span> {
    span(-BOUND..=-1, move |_| 1..=length)
}

/// A span crossing the end of an axis `length` pixels long, its start on the axis.
fn over_end(length: i64) -> impl Strategy<Value = Span> {
    span(0..=length - 1, move |_| length + 1..=BOUND)
}

/// A span crossing both ends of an axis `length` pixels long.
fn across(length: i64) -> impl Strategy<Value = Span> {
    span(-BOUND..=-1, move |_| length + 1..=BOUND)
}

/// A span crossing one end of an axis `length` pixels long.
fn crossing(length: i64) -> impl Strategy<Value = Span> {
    prop_oneof![over_start(length), over_end(length)]
}

/// A span crossing one end of an axis `length` pixels long or both.
fn crossing_any(length: i64) -> impl Strategy<Value = Span> {
    prop_oneof![over_start(length), over_end(length), across(length)]
}

/// A span sharing at least one pixel with an axis `length` pixels long.
fn overlapping(length: i64) -> impl Strategy<Value = Span> {
    prop_oneof![
        inside(length),
        over_start(length),
        over_end(length),
        across(length)
    ]
}

/// A span sharing no pixel with an axis `length` pixels long: before its start or past its end, ending or
/// starting exactly on the edge included.
fn off(length: i64) -> impl Strategy<Value = Span> {
    prop_oneof![
        span(-BOUND..=-1, |start| start + 1..=0),
        span(-BOUND..=-1, |_| 0..=0),
        span(length..=BOUND - 1, |start| start + 1..=BOUND),
        span(length..=length, move |_| length + 1..=BOUND),
    ]
}

fn rect(
    x: impl Strategy<Value = Span>,
    y: impl Strategy<Value = Span>,
) -> impl Strategy<Value = Rect> {
    (x, y).prop_map(|(x, y)| Rect { x, y })
}

/// A rectangle wholly inside a surface `width` by `height` pixels.
fn visible(width: i64, height: i64) -> impl Strategy<Value = Rect> {
    rect(inside(width), inside(height))
}

/// A rectangle overlapping a surface `width` by `height` pixels and crossing at least one of its edges: one
/// edge, a corner, larger than the surface both ways, or a mix.
fn clipped(width: i64, height: i64) -> impl Strategy<Value = Rect> {
    prop_oneof![
        rect(crossing(width), inside(height)),
        rect(inside(width), crossing(height)),
        rect(crossing(width), crossing(height)),
        rect(across(width), across(height)),
        rect(crossing_any(width), overlapping(height)),
        rect(overlapping(width), crossing_any(height)),
    ]
}

/// A rectangle sharing no pixel with a surface `width` by `height` pixels.
fn hidden(width: i64, height: i64) -> impl Strategy<Value = Rect> {
    prop_oneof![rect(off(width), anywhere()), rect(anywhere(), off(height)),]
}

/// A rectangle anywhere within the bound.
fn any_rect() -> impl Strategy<Value = Rect> {
    rect(anywhere(), anywhere())
}

/// The cases of the expected-result property, a quarter of each class.
fn cases() -> impl Strategy<Value = Case> {
    let on_surface = |class, rects: fn(i64, i64) -> BoxedStrategy<Rect>| {
        surface().prop_flat_map(move |(width, height)| {
            rects(width, height).prop_map(move |rect| Case {
                extent: surface_of(width, height),
                rect,
                class,
            })
        })
    };
    prop_oneof![
        on_surface(Class::Visible, |width, height| visible(width, height)
            .boxed()),
        on_surface(Class::Clipped, |width, height| clipped(width, height)
            .boxed()),
        on_surface(Class::Hidden, |width, height| hidden(width, height).boxed()),
        (no_surface(), any_rect()).prop_map(|(extent, rect)| Case {
            extent,
            rect,
            class: Class::NoSurface,
        }),
    ]
}

/// A rectangle for one object of a scene on a surface of `extent`: visible, clipped or hidden where the
/// surface has pixels, and anywhere where it has none.
fn rect_on(extent: Extent) -> BoxedStrategy<Rect> {
    let (width, height) = (i64::from(extent.width), i64::from(extent.height));
    if width == 0 || height == 0 {
        return any_rect().boxed();
    }
    prop_oneof![
        visible(width, height),
        clipped(width, height),
        hidden(width, height),
    ]
    .boxed()
}

/// A surface, a rectangle for each object on it, and the selection: none, or one of the objects.
fn scenes() -> impl Strategy<Value = (Extent, [Rect; OBJECTS], Option<usize>)> {
    let extents = prop_oneof![
        3 => surface().prop_map(|(width, height)| surface_of(width, height)),
        1 => no_surface(),
    ];
    extents.prop_flat_map(|extent| {
        let rects = (
            rect_on(extent),
            rect_on(extent),
            rect_on(extent),
            rect_on(extent),
        )
            .prop_map(|(a, b, c, d)| [a, b, c, d]);
        let selected = prop_oneof![Just(None), (0..OBJECTS).prop_map(Some)];
        (Just(extent), rects, selected)
    })
}

/// A scene of `count` bricks at the world's origin, their ids counted from 0, seen through the starting
/// camera of an empty scene.
fn bricks(count: usize) -> Scene {
    let mut authored = AuthoredState::new();
    for index in 0..count {
        let brick = Body {
            name: format!("brick {index}"),
            shape: Shape::Brick {
                half_extents: BodyMetres(Vec3::new(0.5, 0.5, 0.5)),
            },
            mass: Kilograms(1.0),
            position: WorldMetres(Vec3::ZERO),
            rotation: BodyToWorld(Quat::IDENTITY),
            velocity: WorldMetresPerSecond(Vec3::ZERO),
        };
        authored.add(brick).unwrap();
    }
    Scene::showing(authored, ORIGIN_VIEW)
}

/// The id of the brick `bricks` made at `index`.
fn id_at(index: usize) -> ObjectId {
    ObjectId(u32::try_from(index).unwrap())
}

/// Sets brick `index`'s authored fields so that, at the starting camera on a surface of `extent`, it covers
/// exactly `rect`.
fn place(scene: &mut Scene, index: usize, rect: Rect, extent: Extent) {
    let zoom = f64::from(START_ZOOM);
    let (width, height) = (f64::from(extent.width), f64::from(extent.height));
    // The camera's centre is the world origin, at the surface's centre; world +y is up, the surface's down.
    for (field, value) in [
        (Field::X, (rect.x.middle() - width / 2.0) / zoom),
        (Field::Y, (height / 2.0 - rect.y.middle()) / zoom),
        (Field::Width, rect.x.length() as f64 / zoom),
        (Field::Height, rect.y.length() as f64 / zoom),
    ] {
        let edit = Edit::parse(field, &value.to_string()).unwrap();
        // The scene makes a change once, under a number above the last it noted.
        let number = EditNumber(scene.noted.0 + 1);
        scene
            .change(Change::Edit(id_at(index), edit), number)
            .unwrap();
    }
}

/// A scene of one brick covering `rect` on a surface of `extent`.
fn alone(rect: Rect, extent: Extent) -> Scene {
    let mut scene = bricks(1);
    place(&mut scene, 0, rect, extent);
    scene
}

/// A scene of bricks, each covering its rectangle of `rects` on a surface of `extent`, and brick `selected`
/// selected.
fn placed(extent: Extent, rects: [Rect; OBJECTS], selected: Option<usize>) -> Scene {
    let mut scene = bricks(OBJECTS);
    for (index, rect) in rects.into_iter().enumerate() {
        place(&mut scene, index, rect, extent);
    }
    scene.select(selected.map(id_at)).unwrap();
    scene
}

/// A generated brick turned some way: its centre and its size along each of its own axes in metres, and its
/// angles in tenths of a degree.
#[derive(Clone, Copy, Debug)]
struct Turned {
    center: (f32, f32),
    size: [f32; 3],
    tenths: [i16; 3],
}

impl Turned {
    fn body(self) -> Body {
        let [x, y, z] = self.tenths.map(|tenths| f32::from(tenths) / 10.0);
        Body {
            name: "turned".to_owned(),
            shape: Shape::Brick {
                half_extents: BodyMetres(Vec3::from_array(self.size) / 2.0),
            },
            mass: Kilograms(1.0),
            position: WorldMetres(Vec3::new(self.center.0, self.center.1, 0.0)),
            rotation: BodyToWorld::from_degrees(WorldDegrees { x, y, z }),
            velocity: WorldMetresPerSecond(Vec3::ZERO),
        }
    }

    /// The part of the row through `pixel`'s middle, from half a pixel left of the middle to half a pixel right,
    /// that lies in the brick's outline: its two ends as offsets from the middle, the first past the second
    /// where no part does. The outline is where the slabs between its pairs of parallel edges meet, each slab
    /// taken `slack` pixels wider on both sides.
    fn part_inside(self, pixel: Pixel, extent: Extent, slack: f64) -> (f64, f64) {
        let zoom = f64::from(START_ZOOM);
        let turn = self.body().rotation.0;
        let half = Vec3::from_array(self.size) / 2.0;
        // The half axes seen along -z, on a surface whose +y is down.
        let axes = [Vec3::X * half, Vec3::Y * half, Vec3::Z * half].map(|axis| {
            let axis = turn * axis;
            (f64::from(axis.x) * zoom, -f64::from(axis.y) * zoom)
        });
        let center = (
            f64::from(extent.width) / 2.0 + f64::from(self.center.0) * zoom,
            f64::from(extent.height) / 2.0 - f64::from(self.center.1) * zoom,
        );
        let from_center = (
            f64::from(pixel.x) + 0.5 - center.0,
            f64::from(pixel.y) + 0.5 - center.1,
        );
        let (mut start, mut end) = (-0.5_f64, 0.5_f64);
        for (x, y) in axes {
            let length = x.hypot(y);
            if length < EDGE_SLACK {
                // Seen end on, it gives the outline no edge to speak of.
                continue;
            }
            let across = |point: (f64, f64)| (x * point.1 - y * point.0) / length;
            let reach = axes.iter().map(|axis| across(*axis).abs()).sum::<f64>() + slack;
            let (middle, each_pixel) = (across(from_center), -y / length);
            if each_pixel.abs() < 1e-12 {
                if middle.abs() > reach {
                    return (0.5, -0.5);
                }
                continue;
            }
            let near = (-reach - middle) / each_pixel;
            let far = (reach - middle) / each_pixel;
            start = start.max(near.min(far));
            end = end.min(near.max(far));
        }
        (start, end)
    }
}

/// A turned brick up to 0.6 m a side, centred within 0.3 m of the middle of the surface each way.
fn turned() -> impl Strategy<Value = Turned> {
    let side = || prop_oneof![4 => 0.05_f32..0.6, 1 => 0.01_f32..0.02];
    let tenths = |most: i16| {
        prop_oneof![
            5 => -most..=most,
            1 => Just(0_i16),
            1 => Just(900_i16),
            1 => Just(most),
        ]
    };
    (
        (-0.3_f32..0.3, -0.3_f32..0.3),
        (side(), side(), side()),
        (tenths(900), tenths(1800), tenths(1800)),
    )
        .prop_map(|(center, (width, height, depth), (x, y, z))| Turned {
            center,
            size: [width, height, depth],
            tenths: [x, y, z],
        })
}

/// A surface small enough to check at every pixel.
fn small_surface() -> impl Strategy<Value = Extent> {
    (1..=MAX_SMALL_SIDE, 1..=MAX_SMALL_SIDE).prop_map(|(width, height)| Extent { width, height })
}

/// A scene of these bricks in this order, their ids counted from 0, nothing selected.
fn of_turned(bricks: &[Turned]) -> Scene {
    let mut authored = AuthoredState::new();
    for brick in bricks {
        authored.add(brick.body()).unwrap();
    }
    Scene::showing(authored, ORIGIN_VIEW)
}

/// Every pixel of a surface of `extent`.
fn every_pixel(extent: Extent) -> impl Iterator<Item = Pixel> {
    let side = |length: u32| i32::try_from(length).unwrap();
    let (width, height) = (side(extent.width), side(extent.height));
    (0..height).flat_map(move |y| (0..width).map(move |x| Pixel { x, y }))
}

fn has(rect: PixelRect, pixel: Pixel) -> bool {
    let Rect { x, y } = Rect::of(rect);
    (x.start..x.end).contains(&i64::from(pixel.x)) && (y.start..y.end).contains(&i64::from(pixel.y))
}

/// The rectangle covering pixels `x` by `y`.
fn pixels(x: Range<i64>, y: Range<i64>) -> Rect {
    let span = |range: Range<i64>| Span {
        start: range.start,
        end: range.end,
    };
    Rect {
        x: span(x),
        y: span(y),
    }
}

proptest! {
    #![proptest_config(config())]

    #[test]
    fn every_drawn_rectangle_has_pixels_and_lies_inside_the_surface(
        (extent, rects, selected) in scenes()
    ) {
        let scene = placed(extent, rects, selected);
        for drawn in scene.drawn(extent) {
            let PixelRect { x, y, width, height } = drawn.rect;
            let (x, y, width, height) = (
                i64::from(x),
                i64::from(y),
                i64::from(width),
                i64::from(height),
            );
            prop_assert!(width > 0 && height > 0, "{:?}", drawn.rect);
            prop_assert!(x >= 0 && y >= 0, "{:?}", drawn.rect);
            prop_assert!(
                x + width <= i64::from(extent.width) && y + height <= i64::from(extent.height),
                "{:?}",
                drawn.rect
            );
        }
    }

    #[test]
    fn an_object_draws_exactly_its_pixels_on_the_surface(case in cases()) {
        let Case { extent, rect, class } = case;
        let drawn: Vec<Rect> = alone(rect, extent)
            .drawn(extent)
            .map(|drawn| Rect::of(drawn.rect))
            .collect();
        let expected: Vec<Rect> = rect.on(extent).into_iter().collect();
        prop_assert_eq!(&drawn, &expected);
        match class {
            Class::Visible => prop_assert_eq!(drawn, [rect]),
            Class::Clipped => {
                prop_assert_eq!(drawn.len(), 1);
                let shown = drawn[0];
                prop_assert!(shown.area() < rect.area());
                let (width, height) = (i64::from(extent.width), i64::from(extent.height));
                for (crossed, edge, at) in [
                    (rect.x.start < 0, shown.x.start, 0),
                    (rect.x.end > width, shown.x.end, width),
                    (rect.y.start < 0, shown.y.start, 0),
                    (rect.y.end > height, shown.y.end, height),
                ] {
                    prop_assert!(!crossed || edge == at, "{:?}", shown);
                }
            }
            Class::Hidden | Class::NoSurface => prop_assert!(drawn.is_empty()),
        }
    }

    #[test]
    fn a_turned_brick_fills_the_pixels_inside_its_outline_and_no_others(
        (extent, brick) in (small_surface(), turned())
    ) {
        let scene = of_turned(&[brick]);
        let rects: Vec<PixelRect> = scene.drawn(extent).map(|quad| quad.rect).collect();
        prop_assert!(rects.len() <= extent.height as usize);
        for rect in &rects {
            let pixels = Rect::of(*rect);
            prop_assert!(pixels.area() > 0 && pixels.on(extent) == Some(pixels), "{:?}", rect);
        }
        for pixel in every_pixel(extent) {
            let filled = rects.iter().filter(|rect| has(**rect, pixel)).count();
            prop_assert!(filled <= 1, "{:?} is filled {} times", pixel, filled);
            let (start, end) = brick.part_inside(pixel, extent, -EDGE_SLACK);
            if start <= -0.5 && end >= 0.5 {
                prop_assert_eq!(filled, 1, "{:?} is inside", pixel);
            }
            let (start, end) = brick.part_inside(pixel, extent, EDGE_SLACK);
            if start > end {
                prop_assert_eq!(filled, 0, "{:?} is outside", pixel);
            }
        }
    }

    #[test]
    fn a_pick_names_the_turned_brick_whose_colour_shows_at_every_pixel(
        (extent, a, b, c) in (small_surface(), turned(), turned(), turned())
    ) {
        let mut scene = of_turned(&[a, b, c]);
        let quads: Vec<_> = scene.drawn(extent).collect();
        scene.showed(extent);
        for pixel in every_pixel(extent) {
            // The last clear of a pixel is the one that shows.
            let shows = quads.iter().rev().find(|quad| has(quad.rect, pixel));
            let picked = scene.pick(pixel).map(|id| of_hue(hue_of(id)));
            prop_assert_eq!(picked, shows.map(|quad| quad.color), "{:?}", pixel);
        }
    }
}

/// The generated turned bricks have pixels well inside their outlines, pixels well outside them, and outlines
/// that take more than one rectangle, so the properties over them check something.
#[test]
fn the_turned_bricks_drawn_meet_their_surfaces() {
    let seen = RefCell::new((0_u32, 0_u32, 0_u32));
    TestRunner::new(config())
        .run(&(small_surface(), turned()), |(extent, brick)| {
            let mut seen = seen.borrow_mut();
            for pixel in every_pixel(extent) {
                let (start, end) = brick.part_inside(pixel, extent, -EDGE_SLACK);
                seen.0 += u32::from(start <= -0.5 && end >= 0.5);
                let (start, end) = brick.part_inside(pixel, extent, EDGE_SLACK);
                seen.1 += u32::from(start > end);
            }
            seen.2 += u32::from(of_turned(&[brick]).drawn(extent).count() > 1);
            Ok(())
        })
        .unwrap();
    let (inside, outside, tilted) = seen.into_inner();
    assert!(
        inside > 10_000 && outside > 10_000 && tilted > 100,
        "{inside} pixels inside, {outside} outside, {tilted} bricks of more than one rectangle"
    );
}

/// An object whose pixels start at the corner of a surface with no columns draws nothing. The four
/// rectangles are a shrunk failing input of `every_drawn_rectangle_has_pixels_and_lies_inside_the_surface`,
/// kept whole, so they are checked on every run whatever the seed.
#[test]
fn a_surface_of_no_width_draws_nothing_where_an_object_starts_at_its_corner() {
    let extent = surface_of(0, 899);
    let rects = [
        pixels(0..1, 0..1),
        pixels(-101..0, -14656..-14617),
        pixels(-12574..-8345, 3984..10702),
        pixels(12435..13708, -6097..-6074),
    ];
    let scene = placed(extent, rects, None);
    assert_eq!(scene.drawn(extent).count(), 0);
}

/// An object one pixel wider than the surface, from its left edge, draws exactly the surface's width. The
/// input is a shrunk failing case of `an_object_draws_exactly_its_pixels_on_the_surface`, so it is checked
/// on every run whatever the seed.
#[test]
fn an_object_one_pixel_wider_than_the_surface_is_clipped_to_its_width() {
    let extent = surface_of(26, 2632);
    let scene = alone(pixels(0..27, -7..160), extent);
    let drawn: Vec<PixelRect> = scene.drawn(extent).map(|drawn| drawn.rect).collect();
    let clipped = PixelRect {
        x: 0,
        y: 0,
        width: 26,
        height: 160,
    };
    assert_eq!(drawn, [clipped]);
}

/// The inputs a run of the expected-result property draws from `seed`, in the order it draws them.
fn inputs(seed: u64) -> Vec<Case> {
    let seen = RefCell::new(Vec::new());
    let mut runner = TestRunner::new(ProptestConfig {
        rng_seed: RngSeed::Fixed(seed),
        ..config()
    });
    runner
        .run(&cases(), |case| {
            seen.borrow_mut().push(case);
            Ok(())
        })
        .unwrap();
    seen.into_inner()
}

#[test]
fn the_same_seed_draws_the_same_cases_and_every_class_among_them() {
    let first = inputs(SEED);
    assert_eq!(first.len(), usize::try_from(CASES).unwrap());
    assert_eq!(first, inputs(SEED));
    assert_ne!(first, inputs(SEED + 1));
    for class in [
        Class::Visible,
        Class::Clipped,
        Class::Hidden,
        Class::NoSurface,
    ] {
        assert!(first.iter().any(|case| case.class == class), "{class:?}");
    }
}

/// `config()` refuses an environment that would empty a run or change its generator, here as its own test
/// so a whole run reports it once by name.
#[test]
fn the_config_refuses_an_environment_that_empties_a_run_or_changes_its_generator() {
    config();
}
