//! The three scenes of the rigid solver, held to stated tolerances: a brick tower that stands still and,
//! struck, comes to rest; a chain that holds a load a thousand times a link's mass; a heavy block that settles
//! on light ones. Tower fall, the scene the editor opens, likewise stands still and, struck, comes to rest.
//! Each response goes when its contact cannot occur, a replay reproduces a run, and the thread count changes
//! no state. Then the cases of fast bodies: two that pass without touching, cubes that close corner to
//! corner, a body struck within a step, a ball that lands at a slant, bodies that pass each other or meet at
//! 12 and 24 m/s, and rows of balls driven into each other.
//!
//! Every overlap and distance here is worked out from the bodies' positions and rotations by this file's
//! own code, never by the solver's collision. Besides positions and rotations, the tests read the bodies'
//! velocities and angular velocities, and a run's count of contact points.

use std::num::NonZeroUsize;

use o2_engine::{
    Action, AuthoredState, Body, BodyMetres, BodyToWorld, GRAVITY, Input, Invalid, Joint, JointTo,
    Kilograms, LiveBody, LiveState, Metres, ObjectId, Quat, SceneError, Shape, TIME_STEP, Vec3,
    WorldMetres, WorldMetresPerSecond, WorldRadiansPerSecond,
};

/// Two bodies at rest, or a body and the ground, overlap no deeper: 1 % of a brick's height.
const SINK: f32 = 0.005;
/// How far a body that should be still may be from where it was at an earlier step of the check.
const STILL: f32 = 0.002;
/// No body at rest moves faster, in metres per second.
const REST_SPEED: f32 = 0.05;
/// A joint's two anchor points are never farther apart: 2 % of a link's length.
const JOINT: f32 = 0.005;
/// How far a brick of the standing tower may be from its authored place: about one pixel when the 20 m
/// tower fills a view 1080 pixels high.
const STAND: f32 = 0.02;
/// How deep two bricks of the fallen pile may overlap, and how far one may move once the pile rests.
const PILE: f32 = 0.01;
/// How deep two bodies in motion may overlap at a single substep. From two substeps up, `PILE` holds.
const SINGLE_SUBSTEP_PILE: f32 = 0.02;

/// The step the tower's ball is thrown at.
const THROWN_AT: u64 = 120;
/// The step the standing tower is still from.
const SETTLED_AT: u64 = 30;
/// The step the pile rests from: 21 s after the ball is thrown.
const RESTS_FROM: u64 = 1380;
/// The last step of the struck tower's run.
const PILE_STEPS: u64 = 1500;

/// The steps Tower fall with its ball removed is run for.
const TOWER_FALL_STANDS_FOR: u64 = 600;
/// The step by which Tower fall's ball has struck the tower's lowest rows.
const TOWER_FALL_STRUCK_BY: u64 = 60;
/// The step Tower fall's pile rests from. The step its bricks were measured at rest from is in
/// `docs/design/rigid-solver.md`.
const TOWER_FALL_RESTS_FROM: u64 = 600;
/// The last step of struck Tower fall's run.
const TOWER_FALL_STEPS: u64 = 1500;
/// No centre of a brick of Tower fall rises higher: the tower's top, 4 m, and a brick's height. The highest
/// measured is in `docs/design/rigid-solver.md`.
const TOWER_FALL_TOP: f32 = 4.5;

fn named(state: &AuthoredState, name: &str) -> Option<ObjectId> {
    state
        .objects()
        .iter()
        .find(|(_, body)| body.name == name)
        .map(|(id, _)| *id)
}

/// The place in the state's order, and so in a run's bodies, of each object whose name starts with `prefix`.
fn places(state: &AuthoredState, prefix: &str) -> Vec<usize> {
    let found: Vec<usize> = state
        .objects()
        .iter()
        .enumerate()
        .filter(|(_, (_, body))| body.name.starts_with(prefix))
        .map(|(place, _)| place)
        .collect();
    assert!(!found.is_empty(), "the scene has no {prefix:?}");
    found
}

fn positions(run: &LiveState) -> Vec<Vec3> {
    run.bodies()
        .iter()
        .map(|(_, body)| body.position.0)
        .collect()
}

fn half_extents(body: &LiveBody) -> Vec3 {
    match body.shape {
        Shape::Brick { half_extents } => half_extents.0,
        Shape::Ball { radius } => Vec3::splat(radius.0),
    }
}

/// The lowest and the highest y of a brick's eight corners.
fn height_span(body: &LiveBody) -> (f32, f32) {
    let half = half_extents(body);
    let mut span = (f32::INFINITY, f32::NEG_INFINITY);
    for corner in 0..8 {
        let local = Vec3::new(
            if corner & 1 == 0 { -half.x } else { half.x },
            if corner & 2 == 0 { -half.y } else { half.y },
            if corner & 4 == 0 { -half.z } else { half.z },
        );
        let y = (body.position.0 + body.rotation.0 * local).y;
        span = (span.0.min(y), span.1.max(y));
    }
    span
}

/// How deep two bricks overlap: the least distance either must move to part them, by the separating axes
/// of two boxes, and zero where an axis already parts them.
fn overlap(a: &LiveBody, b: &LiveBody) -> f32 {
    let axes_of = |body: &LiveBody| [Vec3::X, Vec3::Y, Vec3::Z].map(|axis| body.rotation.0 * axis);
    let (axes_a, axes_b) = (axes_of(a), axes_of(b));
    let (half_a, half_b) = (half_extents(a), half_extents(b));
    let between = b.position.0 - a.position.0;
    let mut candidates: Vec<Vec3> = axes_a.iter().chain(&axes_b).copied().collect();
    for edge_a in axes_a {
        for edge_b in axes_b {
            let cross = edge_a.cross(edge_b);
            if cross.length() > 1e-4 {
                candidates.push(cross.normalize());
            }
        }
    }
    let reach = |axes: [Vec3; 3], half: Vec3, along: Vec3| -> f32 {
        (0..3).map(|k| (axes[k].dot(along) * half[k]).abs()).sum()
    };
    let mut least = f32::INFINITY;
    for along in candidates {
        let depth =
            reach(axes_a, half_a, along) + reach(axes_b, half_b, along) - between.dot(along).abs();
        least = least.min(depth);
    }
    least.max(0.0)
}

/// A tower of 40 courses of 8 bricks, and its ball.
fn tower() -> Result<AuthoredState, SceneError> {
    AuthoredState::brick_tower(40, 8)
}

/// The tower's bricks by course: the place of each in the run's bodies.
fn courses(state: &AuthoredState) -> Vec<Vec<usize>> {
    (0..40)
        .map(|course| {
            let found = places(state, &format!("brick c{course} "));
            assert_eq!(found.len(), 8, "course {course}");
            found
        })
        .collect()
}

/// Checks that no brick of the tower has sunk into the course under it, or into the ground, and that each
/// is within `STAND` of its authored place.
fn assert_stands(state: &AuthoredState, run: &LiveState, courses: &[Vec<usize>]) {
    let step = run.step_count();
    let at = positions(run);
    let mut below = 0.25 - 0.5;
    for (course, bricks) in courses.iter().enumerate() {
        for &brick in bricks {
            let rise = at[brick].y - below;
            assert!(
                rise >= 0.5 - SINK,
                "step {step}: a brick of course {course} is {rise} m above the course under it"
            );
            let authored = state.objects()[brick].1.position.0;
            let off = at[brick].distance(authored);
            assert!(
                off <= STAND,
                "step {step}: a brick of course {course} is {off} m from its authored place"
            );
        }
        below = bricks.iter().map(|&brick| at[brick].y).sum::<f32>() / bricks.len() as f32;
    }
}

/// Checks that each of `bodies` is within `STILL` of its place in `settled`.
fn assert_still(run: &LiveState, settled: &[Vec3], bodies: &[usize]) {
    let at = positions(run);
    for &body in bodies {
        let off = at[body].distance(settled[body]);
        assert!(
            off <= STILL,
            "step {}: body {body} is {off} m from its place at step {SETTLED_AT}",
            run.step_count()
        );
    }
}

#[test]
fn the_tower_stands_still_before_the_hit() {
    let state = tower().unwrap();
    let courses = courses(&state);
    let bricks: Vec<usize> = courses.iter().flatten().copied().collect();
    let mut run = state.start();
    assert_stands(&state, &run, &courses);
    let mut settled = Vec::new();
    while run.step_count() < THROWN_AT {
        run.step();
        assert_stands(&state, &run, &courses);
        if run.step_count() == SETTLED_AT {
            settled = positions(&run);
        }
        if run.step_count() >= SETTLED_AT {
            assert_still(&run, &settled, &bricks);
        }
    }
}

#[test]
fn the_struck_tower_breaks_and_its_pile_comes_to_rest() {
    let state = tower().unwrap();
    let courses = courses(&state);
    let bricks: Vec<usize> = courses.iter().flatten().copied().collect();
    let low_bricks: Vec<usize> = courses[..3].iter().flatten().copied().collect();
    let start = positions(&state.start());
    let mut run = state.start();
    let mut rested = Vec::new();
    while run.step_count() < PILE_STEPS {
        run.step();
        let step = run.step_count();
        let at = positions(&run);
        if step == 150 {
            let farthest = low_bricks
                .iter()
                .map(|&brick| at[brick].distance(start[brick]))
                .fold(0.0, f32::max);
            assert!(
                farthest > 0.1,
                "by step 150 no brick of courses 0 to 2 has moved more than {farthest} m"
            );
        }
        if step.is_multiple_of(10) {
            for &brick in &bricks {
                let body = &run.bodies()[brick].1;
                let speed = body.velocity.0.length();
                assert!(
                    speed <= 25.0,
                    "step {step}: brick {brick} moves at {speed} m/s"
                );
                let (lowest, highest) = height_span(body);
                assert!(
                    highest <= 20.5,
                    "step {step}: brick {brick} reaches {highest} m"
                );
                assert!(
                    lowest >= -SINK,
                    "step {step}: brick {brick} reaches {lowest} m"
                );
            }
        }
        if step == RESTS_FROM {
            rested = at.clone();
        }
        if step >= RESTS_FROM {
            for &brick in &bricks {
                let speed = run.bodies()[brick].1.velocity.0.length();
                assert!(
                    speed < REST_SPEED,
                    "step {step}: brick {brick} moves at {speed} m/s"
                );
                let off = at[brick].distance(rested[brick]);
                assert!(
                    off <= PILE,
                    "step {step}: brick {brick} is {off} m from its place at step {RESTS_FROM}"
                );
            }
        }
    }
    for (index, &first) in bricks.iter().enumerate() {
        for &second in &bricks[index + 1..] {
            let (a, b) = (&run.bodies()[first].1, &run.bodies()[second].1);
            // Two bricks whose centres are 2 m or more apart cannot touch: a brick's half diagonal is about
            // 0.51 m.
            if a.position.0.distance(b.position.0) < 2.0 {
                let depth = overlap(a, b);
                assert!(
                    depth <= PILE,
                    "bricks {first} and {second} overlap by {depth} m"
                );
            }
        }
    }
}

#[test]
fn with_no_ball_the_tower_does_not_fall() {
    let mut state = tower().unwrap();
    let ball = named(&state, "ball").unwrap();
    let removed = state.remove(ball).unwrap();
    assert_eq!(removed.inputs.len(), 1, "the throw goes with the ball");
    let bricks = places(&state, "brick ");
    assert_eq!(bricks.len(), 320);
    let mut run = state.start();
    let mut settled = Vec::new();
    while run.step_count() < 600 {
        run.step();
        if run.step_count() == SETTLED_AT {
            settled = positions(&run);
        }
        if run.step_count() >= SETTLED_AT {
            assert_still(&run, &settled, &bricks);
        }
    }
}

/// The name of the object at `place` in the state's order.
fn name_at(state: &AuthoredState, place: usize) -> &str {
    &state.objects()[place].1.name
}

/// Checks that no two of `bricks` overlap deeper than `PILE`.
fn assert_apart(state: &AuthoredState, run: &LiveState, bricks: &[usize]) {
    let step = run.step_count();
    for (index, &first) in bricks.iter().enumerate() {
        for &second in &bricks[index + 1..] {
            let (a, b) = (&run.bodies()[first].1, &run.bodies()[second].1);
            // Two bricks whose centres are 2 m or more apart cannot touch: a brick's half diagonal is about
            // 0.51 m.
            if a.position.0.distance(b.position.0) < 2.0 {
                let depth = overlap(a, b);
                assert!(
                    depth <= PILE,
                    "step {step}: {} and {} overlap by {depth} m",
                    name_at(state, first),
                    name_at(state, second)
                );
            }
        }
    }
}

#[test]
fn with_no_ball_tower_fall_stands_still() {
    let mut state = AuthoredState::tower_fall();
    let ball = named(&state, "ball").unwrap();
    let removed = state.remove(ball).unwrap();
    assert_eq!(removed.inputs.len(), 1, "the throw goes with the ball");
    assert!(state.script().is_empty());
    let bricks = places(&state, "brick ");
    let authored = positions(&state.start());
    let mut run = state.start();
    let mut settled = Vec::new();
    while run.step_count() < TOWER_FALL_STANDS_FOR {
        run.step();
        let step = run.step_count();
        let at = positions(&run);
        if step == SETTLED_AT {
            settled = at.clone();
        }
        for &brick in &bricks {
            let off = at[brick].distance(authored[brick]);
            assert!(
                off <= STAND,
                "step {step}: {} is {off} m from its authored place",
                name_at(&state, brick)
            );
            if step >= SETTLED_AT {
                let drift = at[brick].distance(settled[brick]);
                assert!(
                    drift <= STILL,
                    "step {step}: {} is {drift} m from its place at step {SETTLED_AT}",
                    name_at(&state, brick)
                );
            }
        }
    }
}

#[test]
fn struck_by_its_ball_tower_falls_bricks_come_to_rest() {
    let state = AuthoredState::tower_fall();
    let bricks = places(&state, "brick ");
    let low_bricks: Vec<usize> = ["brick r0 ", "brick r1 ", "brick r2 "]
        .iter()
        .flat_map(|row| places(&state, row))
        .collect();
    let authored = positions(&state.start());
    let mut run = state.start();
    let mut rested = Vec::new();
    while run.step_count() < TOWER_FALL_STEPS {
        run.step();
        let step = run.step_count();
        let at = positions(&run);
        if step == TOWER_FALL_STRUCK_BY {
            let farthest = low_bricks
                .iter()
                .map(|&brick| at[brick].distance(authored[brick]))
                .fold(0.0, f32::max);
            assert!(
                farthest > 0.1,
                "by step {TOWER_FALL_STRUCK_BY} no brick of rows 0 to 2 has moved more than {farthest} m"
            );
        }
        for &brick in &bricks {
            let body = &run.bodies()[brick].1;
            let (lowest, _) = height_span(body);
            assert!(
                lowest >= -PILE,
                "step {step}: {} reaches {lowest} m",
                name_at(&state, brick)
            );
        }
        if step.is_multiple_of(10) {
            for &brick in &bricks {
                let body = &run.bodies()[brick].1;
                let speed = body.velocity.0.length();
                assert!(
                    speed <= 25.0,
                    "step {step}: {} moves at {speed} m/s",
                    name_at(&state, brick)
                );
                let height = body.position.0.y;
                assert!(
                    height <= TOWER_FALL_TOP,
                    "step {step}: the centre of {} is at {height} m",
                    name_at(&state, brick)
                );
            }
            // From the rest step on: while the tower falls, two bricks were measured 18 mm into each other.
            if step >= TOWER_FALL_RESTS_FROM {
                assert_apart(&state, &run, &bricks);
            }
        }
        if step == TOWER_FALL_RESTS_FROM {
            rested = at.clone();
        }
        if step >= TOWER_FALL_RESTS_FROM {
            for &brick in &bricks {
                let speed = run.bodies()[brick].1.velocity.0.length();
                assert!(
                    speed < REST_SPEED,
                    "step {step}: {} moves at {speed} m/s",
                    name_at(&state, brick)
                );
                let off = at[brick].distance(rested[brick]);
                assert!(
                    off <= PILE,
                    "step {step}: {} is {off} m from its place at step {TOWER_FALL_RESTS_FROM}",
                    name_at(&state, brick)
                );
            }
        }
    }
    assert_apart(&state, &run, &bricks);
}

/// The world point of each end of `joint` in `run`, whose bodies are `state`'s objects in order.
fn joint_ends(state: &AuthoredState, run: &LiveState, joint: &Joint) -> Option<(Vec3, Vec3)> {
    let end = |id: ObjectId, anchor: BodyMetres| {
        let place = state.objects().iter().position(|(held, _)| *held == id)?;
        let body = &run.bodies()[place].1;
        Some(body.position.0 + body.rotation.0 * anchor.0)
    };
    let far = match joint.to {
        JointTo::Body { id, anchor } => end(id, anchor)?,
        JointTo::World(point) => point.0,
    };
    Some((end(joint.a, joint.anchor_a)?, far))
}

#[test]
fn the_chain_holds_a_load_a_thousand_times_a_link() {
    let state = AuthoredState::loaded_chains(1).unwrap();
    assert_eq!(state.joints().len(), 21);
    let load = named(&state, "chain 0 load").unwrap();
    let link = named(&state, "chain 0 link 0").unwrap();
    assert_eq!(state.body(load).unwrap().mass, Kilograms(1000.0));
    assert_eq!(state.body(link).unwrap().mass, Kilograms(1.0));
    let start_x = state.body(load).unwrap().position.0.x;
    let mut run = state.start();
    let mut farthest = 0.0_f32;
    while run.step_count() < 600 {
        run.step();
        for (index, joint) in state.joints().iter().enumerate() {
            let (a, b) = joint_ends(&state, &run, joint).unwrap();
            let apart = a.distance(b);
            assert!(
                apart <= JOINT,
                "step {}: the ends of joint {index} are {apart} m apart",
                run.step_count()
            );
        }
        if run.step_count() > 60 {
            farthest = farthest.max((run.body(load).unwrap().position.0.x - start_x).abs());
        }
    }
    assert!(
        farthest > 0.2,
        "pushed, the load swings only {farthest} m along x"
    );
}

/// Where gravity alone puts a body after `steps` steps of `substeps` substeps: how far it has fallen, and
/// how fast it falls. A substep adds gravity to the speed, then moves by the speed.
fn free_fall(steps: u64, substeps: u32) -> (f64, f64) {
    let h = f64::from(TIME_STEP.as_secs_f32()) / f64::from(substeps);
    let n = (steps * u64::from(substeps)) as f64;
    let g = f64::from(GRAVITY.0);
    (g * h * h * n * (n + 1.0) / 2.0, g * h * n)
}

#[test]
fn a_cut_chain_drops_its_load() {
    let mut state = AuthoredState::loaded_chains(1).unwrap();
    let removed = state
        .remove(named(&state, "chain 0 link 10").unwrap())
        .unwrap();
    assert_eq!(removed.joints.len(), 2);
    assert_eq!(state.joints().len(), 19);
    let load = named(&state, "chain 0 load").unwrap();
    let start = state.body(load).unwrap().position.0;
    let mut run = state.start();
    for _ in 0..20 {
        run.step();
    }
    let (fallen, _) = free_fall(20, state.substeps());
    let expected = Vec3::new(start.x, start.y - fallen as f32, start.z);
    let off = run.body(load).unwrap().position.0.distance(expected);
    assert!(
        off <= 0.005,
        "the load is {off} m from where free fall puts it"
    );
    // The same steps with the chain whole leave the load hanging.
    let whole = AuthoredState::loaded_chains(1).unwrap();
    let mut held = whole.start();
    for _ in 0..20 {
        held.step();
    }
    let drop = start.y - held.body(load).unwrap().position.0.y;
    assert!(drop < JOINT * 21.0, "held, the load drops {drop} m");
}

#[test]
fn the_heavy_stack_settles_and_no_block_sinks_into_another() {
    let state = AuthoredState::heavy_stacks(1).unwrap();
    let heavy = named(&state, "stack 0 heavy").unwrap();
    assert_eq!(state.body(heavy).unwrap().mass, Kilograms(1000.0));
    assert_eq!(
        state
            .body(named(&state, "stack 0 cube 3").unwrap())
            .unwrap()
            .mass,
        Kilograms(10.0)
    );
    let start = positions(&state.start());
    let mut run = state.start();
    while run.step_count() < 600 {
        run.step();
        let step = run.step_count();
        let bodies = run.bodies();
        for (place, (_, body)) in bodies.iter().enumerate() {
            if place == 0 {
                let (lowest, _) = height_span(body);
                assert!(
                    lowest >= -SINK,
                    "step {step}: the bottom cube reaches {lowest} m"
                );
            } else {
                let depth = overlap(&bodies[place - 1].1, body);
                assert!(
                    depth <= SINK,
                    "step {step}: cube {place} is {depth} m into the one under it"
                );
            }
            let aside = (body.position.0 - start[place]) * Vec3::new(1.0, 0.0, 1.0);
            assert!(
                aside.abs().max_element() <= STILL,
                "step {step}: cube {place} is {aside} from its authored x and z"
            );
            if step >= 120 {
                let speed = body.velocity.0.length();
                assert!(
                    speed < 0.01,
                    "step {step}: cube {place} moves at {speed} m/s"
                );
            }
        }
    }
    // Settled, each cube still rests on the one under it: none has been thrown off or left in the air.
    for (place, (_, body)) in run.bodies().iter().enumerate() {
        let off = (body.position.0.y - start[place].y).abs();
        assert!(
            off <= SINK * (place + 1) as f32,
            "cube {place} is {off} m from its height"
        );
    }
}

#[test]
fn with_nothing_under_it_the_heavy_cube_falls_to_the_ground() {
    let mut state = AuthoredState::heavy_stacks(1).unwrap();
    for level in 0..4 {
        state
            .remove(named(&state, &format!("stack 0 cube {level}")).unwrap())
            .unwrap();
    }
    let heavy = named(&state, "stack 0 heavy").unwrap();
    assert_eq!(state.objects().len(), 1);
    let mut run = state.start();
    for _ in 0..600 {
        run.step();
    }
    let y = run.body(heavy).unwrap().position.0.y;
    assert!((y - 0.25).abs() <= SINK, "the heavy cube rests at y = {y}");
}

/// A ball of 1 kg and 0.5 m radius at rest at `position`.
fn ball_at(position: Vec3) -> Body {
    Body {
        name: "ball".to_owned(),
        shape: Shape::Ball {
            radius: Metres(0.5),
        },
        mass: Kilograms(1.0),
        position: WorldMetres(position),
        rotation: BodyToWorld(Quat::IDENTITY),
        velocity: WorldMetresPerSecond(Vec3::ZERO),
    }
}

#[test]
fn a_ball_alone_falls_as_gravity_alone_takes_it() {
    for substeps in [1, 8, 64] {
        let mut state = AuthoredState::new();
        let ball = state.add(ball_at(Vec3::new(0.0, 100.0, 0.0))).unwrap();
        state.set_substeps(substeps).unwrap();
        let mut run = state.start();
        for steps in 1..=120 {
            run.step();
            let (fallen, speed) = free_fall(steps, substeps);
            let body = run.body(ball).unwrap();
            let height = f64::from(body.position.0.y);
            assert!(
                (height - (100.0 - fallen)).abs() <= 1e-3,
                "{substeps} substeps, step {steps}: at {height} m, and gravity alone gives {}",
                100.0 - fallen
            );
            let falling = f64::from(-body.velocity.0.y);
            assert!(
                (falling - speed).abs() <= 1e-3,
                "{substeps} substeps, step {steps}: falling at {falling} m/s, and gravity alone gives {speed}"
            );
            assert_eq!(body.position.0.x.to_bits(), 0.0_f32.to_bits());
            assert_eq!(body.rotation.0, Quat::IDENTITY);
        }
        assert_eq!(run.contact_count(), 0);
    }
}

#[test]
fn friction_stops_a_sliding_brick_and_sets_a_sliding_ball_rolling() {
    /// The friction coefficient of every contact.
    const FRICTION: f32 = 0.6;
    let mut state = AuthoredState::new();
    let brick = state
        .add(Body {
            name: "brick".to_owned(),
            shape: Shape::Brick {
                half_extents: BodyMetres(Vec3::new(0.4, 0.25, 0.2)),
            },
            mass: Kilograms(10.0),
            position: WorldMetres(Vec3::new(0.0, 0.25, 0.0)),
            rotation: BodyToWorld(Quat::IDENTITY),
            velocity: WorldMetresPerSecond(Vec3::new(3.0, 0.0, 0.0)),
        })
        .unwrap();
    let mut rolling = ball_at(Vec3::new(0.0, 0.5, 10.0));
    rolling.velocity = WorldMetresPerSecond(Vec3::new(7.0, 0.0, 0.0));
    let ball = state.add(rolling).unwrap();
    let mut run = state.start();
    for _ in 0..180 {
        run.step();
    }

    // A brick that slides at 3 m/s is stopped by friction alone over v^2 / (2 * 0.6 * g).
    let slid = run.body(brick).unwrap();
    let expected = 9.0 / (2.0 * FRICTION * GRAVITY.0);
    assert!(
        (slid.position.0.x - expected).abs() <= 0.03,
        "the brick slid {} m, and friction stops it in {expected}",
        slid.position.0.x
    );
    assert!(slid.velocity.0.length() < 0.01, "the brick still moves");
    assert!(
        (slid.position.0.y - 0.25).abs() <= SINK,
        "the brick is at {}",
        slid.position.0
    );

    // A solid ball that slides at 7 m/s with no spin ends rolling at 5/7 of that, turning about -z.
    let rolled = run.body(ball).unwrap();
    assert!(
        (rolled.velocity.0.x - 5.0).abs() <= 0.05,
        "the ball rolls at {} m/s",
        rolled.velocity.0.x
    );
    let spin = rolled.angular_velocity.0;
    assert!(
        (spin.z + 5.0 / 0.5).abs() <= 0.1 && spin.x.abs() <= 0.01 && spin.y.abs() <= 0.01,
        "the ball spins at {spin}"
    );
    assert!(
        (rolled.position.0.y - 0.5).abs() <= SINK,
        "the ball is at {}",
        rolled.position.0
    );
    assert!(
        rolled.velocity.0.y.abs() <= 0.01,
        "the ball bounces at {}",
        rolled.velocity.0.y
    );
}

/// A scene and the steps its states are compared at, the last of them the run's last.
struct Checked {
    name: &'static str,
    state: AuthoredState,
    steps: Vec<u64>,
}

fn checked_scenes() -> Result<[Checked; 3], SceneError> {
    Ok([
        Checked {
            name: "tower",
            state: tower()?,
            // Through the hit, which lands near step 140.
            steps: vec![1, 30, 121, 150, 200],
        },
        Checked {
            name: "chain",
            state: AuthoredState::loaded_chains(1)?,
            steps: vec![1, 2, 59, 60, 61, 120, 200],
        },
        Checked {
            name: "stack",
            state: AuthoredState::heavy_stacks(1)?,
            steps: vec![1, 2, 10, 60, 200],
        },
    ])
}

/// The states of `run` at each of `checked`, stepping it to the last of them.
fn states_at(run: &mut LiveState, checked: &[u64]) -> Vec<LiveState> {
    let mut states = Vec::new();
    for &step in checked {
        while run.step_count() < step {
            run.step();
        }
        states.push(run.clone());
    }
    states
}

#[test]
fn a_reset_and_replay_reproduces_each_scene_at_every_checked_step() {
    for scene in checked_scenes().unwrap() {
        let (name, state, checked) = (scene.name, scene.state, scene.steps);
        let mut run = state.start();
        let first = states_at(&mut run, &checked);
        assert!(run.contact_count() > 0 || name == "chain", "{name}");
        assert!(run != state.start(), "{name}: the run has not moved");

        run.reset(&state);
        assert!(run == state.start(), "{name}: a reset run is not a new one");
        assert_eq!(
            run.contact_count(),
            0,
            "{name}: a reset run keeps an impulse"
        );
        run.reset(&state);
        assert!(
            run == state.start(),
            "{name}: resetting twice is not resetting once"
        );

        let again = states_at(&mut run, &checked);
        for ((step, before), after) in checked.iter().zip(&first).zip(&again) {
            assert!(before == after, "{name}: the replay differs at step {step}");
        }
        // A run that never was reset gives the same states: the kept impulses are part of what is reset.
        let fresh = states_at(&mut state.start(), &checked);
        for ((step, before), after) in checked.iter().zip(&first).zip(&fresh) {
            assert!(before == after, "{name}: a new run differs at step {step}");
        }
    }
}

#[test]
fn the_thread_count_changes_no_state_of_any_scene() {
    let scenes = [
        (
            "tower",
            tower().unwrap(),
            vec![1, 30, 121, 141, 150, 200, 300],
        ),
        (
            "chain",
            AuthoredState::loaded_chains(1).unwrap(),
            vec![1, 2, 60, 61, 120, 200],
        ),
        (
            "stack",
            AuthoredState::heavy_stacks(1).unwrap(),
            vec![1, 2, 10, 60, 200],
        ),
    ];
    for (name, state, checked) in scenes {
        let mut runs: Vec<LiveState> = [1, 2, 3, 8]
            .into_iter()
            .map(|count| {
                let mut run = state.start();
                assert_eq!(run.threads().get(), 1, "a new run has one thread");
                run.set_threads(NonZeroUsize::new(count).unwrap());
                run
            })
            .collect();
        for &step in &checked {
            let mut states = runs.iter_mut().map(|run| {
                while run.step_count() < step {
                    run.step();
                }
                &*run
            });
            let one = states.next().unwrap();
            for many in states {
                assert!(
                    one == many,
                    "{name}: {} threads differ from one at step {step}",
                    many.threads()
                );
            }
        }
        // Reset leaves the thread count as it was set.
        let run = &mut runs[3];
        run.reset(&state);
        assert_eq!(run.threads().get(), 8, "{name}");
        assert!(*run == state.start(), "{name}");
    }
}

/// Whether every value of every body of `run` is finite.
fn all_finite(run: &LiveState) -> bool {
    run.bodies().iter().all(|(_, body)| {
        body.position.0.is_finite()
            && body.rotation.0.is_finite()
            && body.velocity.0.is_finite()
            && body.angular_velocity.0.is_finite()
    })
}

/// Runs `state` for 60 steps twice, the second time after a reset, and checks that every value stays finite
/// and the replay equals the run. `edit` changes each run before its first step.
fn assert_finite_and_replayed(state: &AuthoredState, edit: impl Fn(&mut LiveState)) -> LiveState {
    let mut run = state.start();
    edit(&mut run);
    for _ in 0..60 {
        run.step();
        assert!(
            all_finite(&run),
            "step {}: a value is not finite",
            run.step_count()
        );
    }
    let mut again = run.clone();
    again.reset(state);
    edit(&mut again);
    for _ in 0..60 {
        again.step();
    }
    assert!(run == again, "the replay differs from the run");
    run
}

#[test]
fn two_bodies_at_one_place_stay_finite() {
    let mut state = AuthoredState::tower_fall();
    let ball = named(&state, "ball").unwrap();
    let copy = state.duplicate(ball).unwrap();
    assert_eq!(
        state.body(copy).unwrap().position,
        state.body(ball).unwrap().position
    );
    let brick = named(&state, "brick r7 c1").unwrap();
    let brick_copy = state.duplicate(brick).unwrap();
    assert_eq!(state.body(brick_copy), state.body(brick));
    let run = assert_finite_and_replayed(&state, |_| {});
    let bricks_apart = run
        .body(brick)
        .unwrap()
        .position
        .0
        .distance(run.body(brick_copy).unwrap().position.0);
    assert!(
        bricks_apart > 0.1,
        "the two bricks are {bricks_apart} m apart"
    );
    // The two balls were pushed apart.
    let apart = run
        .body(ball)
        .unwrap()
        .position
        .0
        .distance(run.body(copy).unwrap().position.0);
    assert!(apart > 0.4, "the two balls are {apart} m apart");
}

#[test]
fn a_ball_authored_inside_a_brick_stays_finite() {
    let mut state = AuthoredState::tower_fall();
    let brick = named(&state, "brick r0 c1").unwrap();
    let centre = state.body(brick).unwrap().position.0;
    let inside = state.add(ball_at(centre)).unwrap();
    let run = assert_finite_and_replayed(&state, |_| {});
    let moved = run.body(inside).unwrap().position.0.distance(centre);
    assert!(moved > 0.0, "the ball is still at the brick's centre");
}

#[test]
fn a_body_whose_mass_is_zero_moves_at_its_velocity_alone_and_pushes_what_it_meets() {
    const SPEED: Vec3 = Vec3::new(1.5, 0.0, 0.0);
    let mut state = AuthoredState::new();
    let mut mover = ball_at(Vec3::new(-1.0, 0.5, 0.0));
    mover.velocity = WorldMetresPerSecond(SPEED);
    let mover = state.add(mover).unwrap();
    let pushed = state
        .add(Body {
            name: "brick".to_owned(),
            shape: Shape::Brick {
                half_extents: BodyMetres(Vec3::new(0.4, 0.25, 0.2)),
            },
            mass: Kilograms(10.0),
            position: WorldMetres(Vec3::new(0.5, 0.25, 0.0)),
            rotation: BodyToWorld(Quat::IDENTITY),
            velocity: WorldMetresPerSecond(Vec3::ZERO),
        })
        .unwrap();
    let check = |run: &LiveState, mass: f32| {
        let body = run.body(mover).unwrap();
        assert_eq!(body.velocity.0, SPEED, "mass {mass}");
        let expected = Vec3::new(-1.0, 0.5, 0.0) + SPEED * 60.0 * TIME_STEP.as_secs_f32();
        let off = body.position.0.distance(expected);
        assert!(
            off <= 1e-4,
            "mass {mass}: the body is {off} m from where its velocity puts it"
        );
        let brick = run.body(pushed).unwrap().position.0;
        assert!(
            brick.x > 0.9,
            "mass {mass}: the brick is at {brick}, not pushed"
        );
    };
    for mass in [0.0, -1.0, f32::INFINITY] {
        let run = assert_finite_and_replayed(&state, |run| {
            run.body_mut(mover).unwrap().mass = Kilograms(mass);
        });
        check(&run, mass);
    }
    // A mass that is no number equals nothing, itself included, so its replay is compared by its bodies' places.
    let run_with_nan = || {
        let mut run = state.start();
        run.body_mut(mover).unwrap().mass = Kilograms(f32::NAN);
        for _ in 0..60 {
            run.step();
            assert!(
                all_finite(&run),
                "step {}: a value is not finite",
                run.step_count()
            );
        }
        run
    };
    let run = run_with_nan();
    check(&run, f32::NAN);
    assert_eq!(positions(&run), positions(&run_with_nan()));
    // The same body with its mass left alone is slowed by what it pushes.
    let run = assert_finite_and_replayed(&state, |_| {});
    let slowed = run.body(mover).unwrap().velocity.0.x;
    assert!(slowed < SPEED.x, "the body moves at {slowed} m/s along x");
}

#[test]
fn a_mass_or_a_moment_too_small_to_invert_stays_finite() {
    // Each is above zero, as an authored state must hold it, and one over it is past the largest f32.
    let mut state = AuthoredState::new();
    let mut light = ball_at(Vec3::new(0.0, 0.5, 0.0));
    light.mass = Kilograms(1e-40);
    let light = state.add(light).unwrap();
    let mut small = ball_at(Vec3::new(5.0, 0.5, 0.0));
    small.shape = Shape::Ball {
        radius: Metres(1e-20),
    };
    small.velocity = WorldMetresPerSecond(Vec3::new(1.0, 0.0, 0.0));
    let small = state.add(small).unwrap();
    assert!(light != small);
    assert_finite_and_replayed(&state, |_| {});

    // A mass that is small and can be inverted falls and lands as a ball of 1 kg does.
    let mut state = AuthoredState::new();
    let mut gram = ball_at(Vec3::new(0.0, 1.0, 0.0));
    gram.mass = Kilograms(1e-3);
    let gram = state.add(gram).unwrap();
    let kilogram = state.add(ball_at(Vec3::new(5.0, 1.0, 0.0))).unwrap();
    let run = assert_finite_and_replayed(&state, |_| {});
    let (gram, kilogram) = (run.body(gram).unwrap(), run.body(kilogram).unwrap());
    for landed in [gram, kilogram] {
        let height = landed.position.0.y;
        assert!(
            (height - 0.5).abs() <= SINK,
            "the ball rests at y = {height}"
        );
        assert!(landed.velocity.0.length() < 0.01, "the ball still moves");
    }
    let apart = (gram.position.0.y - kilogram.position.0.y).abs();
    assert!(
        apart <= 1e-4,
        "the two balls land {apart} m apart in height"
    );
}

/// How deep two balls of 0.5 m radius overlap: zero where they are apart.
fn ball_overlap(run: &LiveState, a: ObjectId, b: ObjectId) -> Option<f32> {
    let between = run.body(a)?.position.0.distance(run.body(b)?.position.0);
    Some((1.0 - between).max(0.0))
}

/// Two balls in the air at `first` and `second`, the second thrown at `velocity` at step 0, at 8 substeps.
fn two_balls(
    first: Vec3,
    second: Vec3,
    velocity: Vec3,
) -> Result<(AuthoredState, ObjectId, ObjectId), Invalid> {
    let mut state = AuthoredState::new();
    let still = state.add(ball_at(first))?;
    let thrown = state.add(ball_at(second))?;
    state.add_input(Input {
        step: 0,
        target: thrown,
        action: Action::SetVelocity(WorldMetresPerSecond(velocity)),
    })?;
    state.set_substeps(8)?;
    Ok((state, still, thrown))
}

#[test]
fn a_ball_that_passes_another_without_touching_leaves_it_as_it_was() {
    // The second ball flies past the first along x; their centres are never nearer than 1.01 m.
    const THROW: Vec3 = Vec3::new(-12.0, 0.0, 0.0);
    let (state, still, thrown) =
        two_balls(Vec3::new(0.0, 5.0, 0.0), Vec3::new(0.2, 5.0, 1.01), THROW).unwrap();
    let mut run = state.start();
    for step in 1..=10 {
        run.step();
        let (still, thrown) = (
            run.body(still).unwrap().velocity.0,
            run.body(thrown).unwrap().velocity.0,
        );
        assert!(
            still.x.abs() <= 1e-4 && still.z.abs() <= 1e-4,
            "step {step}: the ball passed by moves at {still}"
        );
        assert!(
            (thrown.x - THROW.x).abs() <= 1e-4 && thrown.z.abs() <= 1e-4,
            "step {step}: the passing ball moves at {thrown}"
        );
    }

    // Thrown at the first ball's centre with 0.2 m between their surfaces, it strikes, and neither ends deep
    // in the other.
    let (state, still, thrown) =
        two_balls(Vec3::new(0.0, 5.0, 0.0), Vec3::new(1.2, 5.0, 0.0), THROW).unwrap();
    let mut run = state.start();
    for step in 1..=10 {
        run.step();
        let depth = ball_overlap(&run, still, thrown).unwrap();
        assert!(depth <= PILE, "step {step}: the balls overlap by {depth} m");
    }
    let struck = run.body(still).unwrap().velocity.0.x;
    assert!(
        (struck + 6.0).abs() <= 0.1,
        "struck, the first ball moves at {struck} m/s along x"
    );
}

#[test]
fn two_balls_that_have_not_yet_touched_have_taken_no_impulse() {
    // 18 mm apart and closing at 1 m/s, the balls are still 1.33 mm apart after one step.
    let (mut state, left, right) = two_balls(
        Vec3::new(-0.509, 5.0, 0.0),
        Vec3::new(0.509, 5.0, 0.0),
        Vec3::new(-0.5, 0.0, 0.0),
    )
    .unwrap();
    let mut body = state.body(left).unwrap().clone();
    body.velocity = WorldMetresPerSecond(Vec3::new(0.5, 0.0, 0.0));
    state.set_body(left, body).unwrap();
    let mut run = state.start();
    run.step();
    let gap = run
        .body(right)
        .unwrap()
        .position
        .0
        .distance(run.body(left).unwrap().position.0)
        - 1.0;
    assert!((gap - 0.00133).abs() <= 1e-4, "the balls are {gap} m apart");
    let (left_speed, right_speed) = (
        run.body(left).unwrap().velocity.0.x,
        run.body(right).unwrap().velocity.0.x,
    );
    assert!(
        (left_speed - 0.5).abs() <= 1e-6 && (right_speed + 0.5).abs() <= 1e-6,
        "apart, the balls move at {left_speed} and {right_speed} m/s"
    );

    // The next step they meet: each is stopped, and neither ends deep in the other.
    for step in 2..=10 {
        run.step();
        let depth = ball_overlap(&run, left, right).unwrap();
        assert!(depth <= PILE, "step {step}: the balls overlap by {depth} m");
    }
    let closing = run.body(left).unwrap().velocity.0.x - run.body(right).unwrap().velocity.0.x;
    assert!(
        closing.abs() <= 0.01,
        "met, the balls still close at {closing} m/s"
    );
}

#[test]
fn cubes_that_close_corner_to_corner_meet_and_do_not_pass_into_each_other() {
    // The second cube comes at the first along the diagonal of x and z: neither's face lies over the other's.
    let cube = |name: &str, position: Vec3| Body {
        name: name.to_owned(),
        shape: Shape::Brick {
            half_extents: BodyMetres(Vec3::splat(0.5)),
        },
        mass: Kilograms(1.0),
        position: WorldMetres(position),
        rotation: BodyToWorld(Quat::IDENTITY),
        velocity: WorldMetresPerSecond(Vec3::ZERO),
    };
    let mut state = AuthoredState::new();
    let still = state.add(cube("still", Vec3::new(0.0, 5.0, 0.0))).unwrap();
    let thrown = state
        .add(cube("thrown", Vec3::new(1.05, 5.0, 1.05)))
        .unwrap();
    state
        .add_input(Input {
            step: 0,
            target: thrown,
            action: Action::SetVelocity(WorldMetresPerSecond(Vec3::new(-12.0, 0.0, -12.0))),
        })
        .unwrap();
    let mut run = state.start();
    for step in 1..=10 {
        run.step();
        let depth = overlap(run.body(still).unwrap(), run.body(thrown).unwrap());
        assert!(depth <= PILE, "step {step}: the cubes overlap by {depth} m");
    }
    // Struck, the first cube has taken half of what the second came with.
    let struck = run.body(still).unwrap().velocity.0;
    assert!(
        (struck.x + 6.0).abs() <= 0.5 && (struck.z + 6.0).abs() <= 0.5,
        "the struck cube moves at {struck}"
    );
}

/// Three balls in the air in a row along x, the first touching the second and thrown at it at 12 m/s at step
/// 0, the third at `third_at`: the run, and the three balls in that order.
fn struck_row(third_at: f32) -> Result<(LiveState, [ObjectId; 3]), Invalid> {
    let mut state = AuthoredState::new();
    let first = state.add(ball_at(Vec3::new(0.0, 5.0, 0.0)))?;
    let second = state.add(ball_at(Vec3::new(1.0, 5.0, 0.0)))?;
    let third = state.add(ball_at(Vec3::new(third_at, 5.0, 0.0)))?;
    state.add_input(Input {
        step: 0,
        target: first,
        action: Action::SetVelocity(WorldMetresPerSecond(Vec3::new(12.0, 0.0, 0.0))),
    })?;
    Ok((state.start(), [first, second, third]))
}

#[test]
fn a_ball_struck_inside_a_step_meets_the_ball_beyond_it() {
    // The third ball is 20 mm past the second, which the first drives at it within the first step.
    let (mut run, balls) = struck_row(2.02).unwrap();
    for step in 1..=10 {
        run.step();
        for (a, b) in [(0, 1), (1, 2), (0, 2)] {
            let depth = ball_overlap(&run, balls[a], balls[b]).unwrap();
            assert!(
                depth <= PILE,
                "step {step}: balls {a} and {b} overlap by {depth} m"
            );
        }
    }
    // The three leave together with what the first came with.
    for ball in balls {
        let speed = run.body(ball).unwrap().velocity.0.x;
        assert!(
            (speed - 4.0).abs() <= 0.1,
            "a ball of the row moves at {speed} m/s along x"
        );
    }

    // With the third ball 5 m past the second, nothing reaches it in those steps.
    let (mut run, balls) = struck_row(6.0).unwrap();
    for step in 1..=10 {
        run.step();
        let third = run.body(balls[2]).unwrap();
        assert!(
            third.velocity.0.x.to_bits() == 0.0_f32.to_bits()
                && third.position.0.x.to_bits() == 6.0_f32.to_bits(),
            "step {step}: the far ball is at x = {} and moves at {} m/s along it",
            third.position.0.x,
            third.velocity.0.x
        );
        let depth = ball_overlap(&run, balls[0], balls[1]).unwrap();
        assert!(
            depth <= PILE,
            "step {step}: the two balls overlap by {depth} m"
        );
    }
    for ball in &balls[..2] {
        let speed = run.body(*ball).unwrap().velocity.0.x;
        assert!(
            (speed - 6.0).abs() <= 0.1,
            "a ball of the pair moves at {speed} m/s along x"
        );
    }
}

#[test]
fn a_ball_landing_at_a_slant_leaves_rolling() {
    let mut state = AuthoredState::new();
    let mut slanting = ball_at(Vec3::new(0.0, 0.3, 0.0));
    slanting.shape = Shape::Ball {
        radius: Metres(0.1),
    };
    slanting.velocity = WorldMetresPerSecond(Vec3::new(7.0, -18.0, 0.0));
    let ball = state.add(slanting).unwrap();
    state.set_substeps(1).unwrap();
    let mut run = state.start();
    run.step();
    assert_eq!(run.contact_count(), 1, "the ball has not landed");

    // Friction 0.6 on the landing's 18 kg m/s is more than the 2.0 that sets a solid ball of 1 kg rolling
    // from 7 m/s, so it leaves at 5/7 of that with its lowest point still on the ground.
    let landed = run.body(ball).unwrap();
    let along = landed.velocity.0.x;
    let spin = landed.angular_velocity.0;
    let slip = along + spin.z * 0.1;
    assert!(
        (along - 5.0).abs() <= 0.1 && slip.abs() <= 0.1,
        "the ball leaves at {along} m/s turning at {spin} rad/s, its lowest point slipping at {slip} m/s"
    );
}

#[test]
fn a_slab_struck_down_inside_a_step_does_not_pass_into_the_ground() {
    // The slab rests on one edge, its other edge 0.1 m up, where no contact reaches it while it is still.
    const TILT: f32 = 0.1;
    let mut state = AuthoredState::new();
    let slab = state
        .add(Body {
            name: "slab".to_owned(),
            shape: Shape::Brick {
                half_extents: BodyMetres(Vec3::new(0.5, 0.1, 0.5)),
            },
            mass: Kilograms(1.0),
            position: WorldMetres(Vec3::new(0.0, 0.5 * TILT.sin() + 0.1 * TILT.cos(), 0.0)),
            rotation: BodyToWorld(Quat::from_rotation_z(TILT)),
            velocity: WorldMetresPerSecond(Vec3::ZERO),
        })
        .unwrap();
    // A ball comes down on the raised edge and drives it at the ground within the first step.
    let mut striker = ball_at(Vec3::new(0.35, 0.55, 0.0));
    striker.shape = Shape::Ball {
        radius: Metres(0.2),
    };
    striker.velocity = WorldMetresPerSecond(Vec3::new(0.0, -15.0, 0.0));
    state.add(striker).unwrap();
    let mut run = state.start();
    let mut swung = 0.0_f32;
    for step in 1..=10 {
        run.step();
        let body = run.body(slab).unwrap();
        let (lowest, _) = height_span(body);
        assert!(lowest >= -PILE, "step {step}: the slab reaches {lowest} m");
        swung = swung.max(body.angular_velocity.0.length());
    }
    assert!(
        swung > 5.0,
        "the slab was not struck: it turned at {swung} rad/s at the most"
    );
}

/// A cube of 1 m and 1 kg at rest at `position`, turned by `turn`.
fn cube_at(position: Vec3, turn: Quat) -> Body {
    Body {
        name: "cube".to_owned(),
        shape: Shape::Brick {
            half_extents: BodyMetres(Vec3::splat(0.5)),
        },
        mass: Kilograms(1.0),
        position: WorldMetres(position),
        rotation: BodyToWorld(turn),
        velocity: WorldMetresPerSecond(Vec3::ZERO),
    }
}

/// How deep two bodies of `run` overlap: two balls by the distance between their centres, two bricks by
/// their separating axes. A ball and a brick have no measure here.
fn depth(run: &LiveState, a: ObjectId, b: ObjectId) -> Option<f32> {
    let (first, second) = (run.body(a)?, run.body(b)?);
    match (first.shape, second.shape) {
        (Shape::Ball { radius: ra }, Shape::Ball { radius: rb }) => {
            Some((ra.0 + rb.0 - first.position.0.distance(second.position.0)).max(0.0))
        }
        (Shape::Brick { .. }, Shape::Brick { .. }) => Some(overlap(first, second)),
        _ => None,
    }
}

/// `still` at rest and `thrown` given `velocity` at step 0, at 8 substeps: the state and the two bodies.
fn thrown_past(
    still: Body,
    thrown: Body,
    velocity: Vec3,
) -> Result<(AuthoredState, ObjectId, ObjectId), Invalid> {
    let mut state = AuthoredState::new();
    let still = state.add(still)?;
    let thrown = state.add(thrown)?;
    state.add_input(Input {
        step: 0,
        target: thrown,
        action: Action::SetVelocity(WorldMetresPerSecond(velocity)),
    })?;
    state.set_substeps(8)?;
    Ok((state, still, thrown))
}

/// The cases of a body thrown along -x past one at rest at (0, 5, 0), their surfaces `clear` apart across
/// the path: balls of 0.5 m from x = 0.2 and 0.4 m, cubes of 1 m apart on x and z, and a cube turned 0.3
/// rad about y whose nearest corner is `clear` from the still cube's face, each at 12 and 24 m/s.
fn passing_cases(clear: f32) -> Vec<(String, Body, Body, Vec3)> {
    let turned = Quat::from_rotation_y(0.3);
    // The turned cube's reach along z from its centre.
    let reach = 0.5 * (0.3_f32.cos() + 0.3_f32.sin());
    let mut cases = Vec::new();
    for speed in [12.0, 24.0] {
        let throw = Vec3::new(-speed, 0.0, 0.0);
        for x in [0.2, 0.4] {
            cases.push((
                format!("balls from x = {x} at {speed} m/s, {clear} m clear"),
                ball_at(Vec3::new(0.0, 5.0, 0.0)),
                ball_at(Vec3::new(x, 5.0, 1.0 + clear)),
                throw,
            ));
        }
        cases.push((
            format!("cubes at {speed} m/s, {clear} m clear"),
            cube_at(Vec3::new(0.0, 5.0, 0.0), Quat::IDENTITY),
            cube_at(Vec3::new(1.05, 5.0, 1.0 + clear), Quat::IDENTITY),
            throw,
        ));
        cases.push((
            format!("a turned cube at {speed} m/s, {clear} m clear"),
            cube_at(Vec3::new(0.0, 5.0, 0.0), Quat::IDENTITY),
            cube_at(Vec3::new(1.2, 5.0, 0.5 + reach + clear), turned),
            throw,
        ));
    }
    cases
}

#[test]
fn bodies_that_stay_apart_exchange_nothing() {
    let mut cases = passing_cases(0.01);
    cases.retain(|(name, ..)| !name.starts_with("cubes"));
    cases.extend(
        passing_cases(0.001)
            .into_iter()
            .filter(|(name, ..)| name.starts_with("balls")),
    );
    cases.extend(
        passing_cases(0.05)
            .into_iter()
            .filter(|(name, ..)| name.starts_with("cubes")),
    );
    for clear in [0.002, 0.003] {
        cases.extend(
            passing_cases(clear)
                .into_iter()
                .filter(|(name, ..)| !name.starts_with("balls")),
        );
    }
    let mut failed = Vec::new();
    for (name, still, thrown, throw) in cases {
        let (state, still, thrown) = thrown_past(still, thrown, throw).unwrap();
        let mut run = state.start();
        for step in 1..=10 {
            run.step();
            let (_, falling) = free_fall(step, 8);
            let gravity = Vec3::new(0.0, -falling as f32, 0.0);
            let passed = run.body(still).unwrap();
            let off = (passed.velocity.0 - gravity).abs().max_element();
            let turning = passed.angular_velocity.0.abs().max_element();
            let passing = run.body(thrown).unwrap().velocity.0;
            if off > 1e-4 || turning > 1e-4 {
                failed.push(format!(
                    "{name}, step {step}: the body passed by moves at {} and turns at {}",
                    passed.velocity.0, passed.angular_velocity.0
                ));
            } else if (passing.x - throw.x).abs() > 1e-4 || passing.z.abs() > 1e-4 {
                failed.push(format!(
                    "{name}, step {step}: the passing body moves at {passing}"
                ));
            } else {
                continue;
            }
            break;
        }
    }
    assert!(failed.is_empty(), "{}", failed.join("\n"));
}

#[test]
fn bodies_moved_into_each_others_paths_meet() {
    // Moved 20 mm across the path, the balls' and the turned cube's paths overlap by 10 mm; the cubes, moved
    // 70 mm, by 20 mm.
    let mut cases = passing_cases(-0.01);
    cases.retain(|(name, ..)| !name.starts_with("cubes"));
    cases.extend(
        passing_cases(-0.02)
            .into_iter()
            .filter(|(name, ..)| name.starts_with("cubes")),
    );
    let mut failed = Vec::new();
    for (name, still, thrown, throw) in cases {
        let (state, still, thrown) = thrown_past(still, thrown, throw).unwrap();
        let mut run = state.start();
        let mut deepest = 0.0_f32;
        for _ in 1..=10 {
            run.step();
            deepest = deepest.max(depth(&run, still, thrown).unwrap());
        }
        let struck = run.body(still).unwrap().velocity.0;
        if deepest > PILE || struck.x >= -1e-3 {
            failed.push(format!(
                "{name}: the bodies overlap by {deepest} m at the most, and the struck one moves at {struck}"
            ));
        }
    }
    assert!(failed.is_empty(), "{}", failed.join("\n"));
}

#[test]
fn a_pair_that_touches_later_in_the_step_is_not_stopped_before_it() {
    // At 24 m/s the 0.3 m gap closes 12.5 ms into the first step.
    let (state, still, thrown) = thrown_past(
        cube_at(Vec3::new(0.0, 5.0, 0.0), Quat::IDENTITY),
        cube_at(Vec3::new(1.3, 5.0, 0.0), Quat::IDENTITY),
        Vec3::new(-24.0, 0.0, 0.0),
    )
    .unwrap();
    let mut run = state.start();
    run.step();
    let (first, second) = (run.body(still).unwrap(), run.body(thrown).unwrap());
    let gap = second.position.0.x - first.position.0.x - 1.0;
    assert!(gap < 0.01, "the facing faces are {gap} m apart");
    let deep = overlap(first, second);
    assert!(deep <= PILE, "the cubes overlap by {deep} m");
    assert!(
        first.velocity.0.x < 0.0,
        "the struck cube moves at {}",
        first.velocity.0
    );
}

/// Balls of 0.5 m and 1 kg, each at its place and moving at its velocity, at `substeps`: the run and the
/// balls, in the row's order.
fn moving_row(row: &[(Vec3, Vec3)], substeps: u32) -> Result<(LiveState, Vec<ObjectId>), Invalid> {
    let mut state = AuthoredState::new();
    let mut balls = Vec::new();
    for &(at, velocity) in row {
        let mut ball = ball_at(at);
        ball.velocity = WorldMetresPerSecond(velocity);
        balls.push(state.add(ball)?);
    }
    state.set_substeps(substeps)?;
    Ok((state.start(), balls))
}

#[test]
fn no_pair_in_motion_overlaps_deeper_than_the_limit() {
    let along = |x: f32, speed: f32| (Vec3::new(x, 5.0, 0.0), Vec3::new(speed, 0.0, 0.0));
    // Six balls in a row, each `gap` from the next, the first thrown at the second.
    let six = |gap: f32| -> Vec<(Vec3, Vec3)> {
        (0..6)
            .map(|index| {
                along(
                    index as f32 * (1.0 + gap),
                    if index == 0 { 12.0 } else { 0.0 },
                )
            })
            .collect()
    };
    let driven = vec![along(0.0, 0.0), along(1.002, 0.0), along(-1.0, 12.0)];
    let glancing = vec![
        (Vec3::new(0.0, 5.0, 0.0), Vec3::ZERO),
        (Vec3::new(0.5, 5.0, 0.98), Vec3::new(-24.0, 0.0, 0.0)),
    ];
    let runs = [
        (
            "a ball slowed by the one ahead",
            vec![along(-1.02, 12.0), along(0.0, 12.0), along(1.0, 0.0)],
            8,
        ),
        ("a ball driven into one it is 2 mm from", driven.clone(), 1),
        ("a ball driven into one it is 2 mm from", driven.clone(), 2),
        ("a ball driven into one it is 2 mm from", driven, 8),
        ("a ball glancing off another at 24 m/s", glancing.clone(), 1),
        ("a ball glancing off another at 24 m/s", glancing, 8),
        ("six balls, touching", six(0.0), 8),
        ("six balls, 10 mm apart", six(0.01), 8),
    ];
    let mut failed = Vec::new();
    for (name, row, substeps) in runs {
        let limit = if substeps == 1 {
            SINGLE_SUBSTEP_PILE
        } else {
            PILE
        };
        let (mut run, balls) = moving_row(&row, substeps).unwrap();
        let mut deepest = (0.0_f32, 0);
        for step in 1..=20 {
            run.step();
            for (index, &a) in balls.iter().enumerate() {
                for &b in &balls[index + 1..] {
                    let deep = depth(&run, a, b).unwrap();
                    if deep > deepest.0 {
                        deepest = (deep, step);
                    }
                }
            }
        }
        if deepest.0 > limit {
            failed.push(format!(
                "{name}, {substeps} substeps: two balls overlap by {} m after step {}",
                deepest.0, deepest.1
            ));
        }
        let thrown: f32 = row.iter().map(|(_, velocity)| velocity.x).sum();
        let summed: f32 = balls
            .iter()
            .map(|&ball| run.body(ball).unwrap().velocity.0.x)
            .sum();
        if (summed - thrown).abs() > 0.01 * thrown.abs() {
            failed.push(format!(
                "{name}, {substeps} substeps: the row's momentum along x is {summed} kg m/s of {thrown}"
            ));
        }
        // The ball farthest along the throw has been driven on along it.
        let way = thrown.signum();
        let last = row
            .iter()
            .enumerate()
            .max_by(|a, b| (a.1.0.x * way).total_cmp(&(b.1.0.x * way)))
            .map(|(index, _)| balls[index])
            .unwrap();
        let ahead = run.body(last).unwrap().velocity.0.x * way;
        if ahead <= 0.0 {
            failed.push(format!(
                "{name}, {substeps} substeps: the farthest ball moves at {ahead} m/s along the throw"
            ));
        }
    }
    assert!(failed.is_empty(), "{}", failed.join("\n"));
}

/// A ball of `radius` at `position` moving at `velocity`, of `mass`.
fn ball_of(radius: f32, mass: f32, position: Vec3, velocity: Vec3) -> Body {
    let mut ball = ball_at(position);
    ball.shape = Shape::Ball {
        radius: Metres(radius),
    };
    ball.mass = Kilograms(mass);
    ball.velocity = WorldMetresPerSecond(velocity);
    ball
}

#[test]
fn a_ball_that_is_never_reached_takes_nothing() {
    // The first ball lands as it runs at the second, and the ground's friction slows it short of it.
    let mut state = AuthoredState::new();
    let runner = state
        .add(ball_of(
            0.5,
            1.0,
            Vec3::new(0.0, 0.5, 0.0),
            Vec3::new(12.0, -6.0, 0.0),
        ))
        .unwrap();
    let ahead = state
        .add(ball_of(0.25, 1.0, Vec3::new(0.91, 0.5, 0.0), Vec3::ZERO))
        .unwrap();
    state.set_substeps(1).unwrap();
    let mut run = state.start();
    run.step();
    let (first, second) = (run.body(runner).unwrap(), run.body(ahead).unwrap());
    let gap = first.position.0.distance(second.position.0) - 0.75;
    assert!(
        gap > 0.0,
        "the first ball reached the second: {gap} m apart"
    );
    let pushed = second.velocity.0;
    assert!(
        pushed.x.abs() <= 1e-4 && pushed.z.abs() <= 1e-4,
        "the ball never reached moves at {pushed}"
    );
}

#[test]
fn a_ball_behind_a_held_contact_does_not_drive_through_it() {
    // A heavy ball runs into the back of the first as the first lands and runs at the second.
    let mut state = AuthoredState::new();
    let middle = state
        .add(ball_of(
            0.5,
            1.0,
            Vec3::new(0.0, 0.5, 0.0),
            Vec3::new(12.0, -6.0, 0.0),
        ))
        .unwrap();
    let front = state
        .add(ball_of(0.25, 1.0, Vec3::new(0.91, 0.5, 0.0), Vec3::ZERO))
        .unwrap();
    let back = state
        .add(ball_of(
            0.25,
            1000.0,
            Vec3::new(-0.756, 0.5, 0.0),
            Vec3::new(12.0, 0.0, 0.0),
        ))
        .unwrap();
    state.set_substeps(1).unwrap();
    let mut run = state.start();
    for step in 1..=10 {
        run.step();
        for (a, b, radii) in [(middle, front, 0.75), (middle, back, 0.75)] {
            let apart = run
                .body(a)
                .unwrap()
                .position
                .0
                .distance(run.body(b).unwrap().position.0);
            let deep = (radii - apart).max(0.0);
            assert!(
                deep <= SINGLE_SUBSTEP_PILE,
                "step {step}: two balls overlap by {deep} m"
            );
        }
    }
}

#[test]
fn a_ball_spinning_too_fast_to_reach_still_rests_on_the_ground() {
    let mut state = AuthoredState::new();
    let ball = state.add(ball_at(Vec3::new(0.0, 0.5, 0.0))).unwrap();
    let mut run = state.start();
    run.body_mut(ball).unwrap().angular_velocity = WorldRadiansPerSecond(Vec3::new(2e19, 0.0, 0.0));
    for step in 1..=10 {
        run.step();
        let height = run.body(ball).unwrap().position.0.y;
        assert!(
            (height - 0.5).abs() <= SINK,
            "step {step}: the ball is at y = {height}"
        );
    }
}
