//! A run advanced in fixed steps: paused before a scripted input it holds still however many frames are
//! drawn, one step applies the input, and played on by frames of any length it matches an uninterrupted
//! headless replay at every step it ends on. Reset restores the edited start and a replay after it
//! reproduces the first run.

use std::collections::BTreeSet;
use std::error::Error;
use std::time::Duration;

use o2_engine::{
    Action, AuthoredState, Body, BodyToWorld, GRAVITY, Input, Kilograms, LiveState,
    MAX_STEPS_PER_FRAME, Metres, ObjectId, Playback, Quat, Shape, TIME_STEP, Vec3, WorldMetres,
    WorldMetresPerSecond,
};

/// Where the edit moves Tower fall's ball to: 1.5 m nearer the tower and 0.5 m along +z.
const BALL_AT: WorldMetres = WorldMetres(Vec3::new(-4.7, 0.25, 0.5));
/// The velocity Tower fall's own input gives the ball at step 0.
const BALL_SPEED: WorldMetresPerSecond = WorldMetresPerSecond(Vec3::new(12.0, 0.0, 0.0));
/// The step the edited script turns the ball and pushes a brick at.
const TURN: u64 = 30;
/// The ball's first input at `TURN`, which the second overrides.
const TURN_FIRST: WorldMetresPerSecond = WorldMetresPerSecond(Vec3::new(0.0, 0.0, 5.0));
/// The ball's second input at `TURN`, which stands.
const TURN_SECOND: WorldMetresPerSecond = WorldMetresPerSecond(Vec3::new(2.0, 3.0, -1.0));
/// The velocity the script gives the top row's left whole brick at `TURN`.
const PUSH: WorldMetresPerSecond = WorldMetresPerSecond(Vec3::new(0.0, 0.0, -1.5));
/// The step of the input added last to the script, though it applies before the `TURN` inputs.
const EARLY: u64 = 10;
/// The velocity that input gives the bottom right brick.
const EARLY_PUSH: WorldMetresPerSecond = WorldMetresPerSecond(Vec3::new(0.0, 0.8, 0.0));
/// The steps a run is played for.
const STEPS: u64 = 120;
/// The steps whose state each test compares.
const SELECTED: [u64; 9] = [0, 1, 9, 10, 11, 29, 30, 31, 120];

/// The inputs the script gives the ball at `TURN`, in the script's order.
#[derive(Clone, Copy)]
enum Order {
    /// `TURN_FIRST`, then `TURN_SECOND`.
    AsWritten,
    /// `TURN_SECOND`, then `TURN_FIRST`.
    Swapped,
    /// This one alone.
    Only(WorldMetresPerSecond),
    /// None: the ball keeps the velocity the run has given it.
    Neither,
}

struct Scene {
    authored: AuthoredState,
    ball: ObjectId,
    top: ObjectId,
}

fn named(state: &AuthoredState, name: &str) -> Result<ObjectId, Box<dyn Error>> {
    state
        .objects()
        .iter()
        .find(|(_, body)| body.name == name)
        .map(|(id, _)| *id)
        .ok_or_else(|| format!("Tower fall has no {name:?}").into())
}

fn set_velocity(step: u64, target: ObjectId, velocity: WorldMetresPerSecond) -> Input {
    Input {
        step,
        target,
        action: Action::SetVelocity(velocity),
    }
}

/// Tower fall with its ball moved to `BALL_AT`, and its script extended: at `TURN` the ball is given the
/// velocities of `order` and, between them, the top row's left whole brick one; and, added last, at `EARLY`
/// the bottom right brick one. With `Order::Neither` the top row's left whole brick is given none either.
fn scene(order: Order) -> Result<Scene, Box<dyn Error>> {
    let mut authored = AuthoredState::tower_fall();
    let ball = named(&authored, "ball")?;
    let top = named(&authored, "brick r7 c1")?;
    let bottom = named(&authored, "brick r0 c2")?;
    let mut body = authored.body(ball).ok_or("Tower fall has no ball")?.clone();
    body.position = BALL_AT;
    authored.set_body(ball, body)?;
    let (first, second) = match order {
        Order::AsWritten => (Some(TURN_FIRST), Some(TURN_SECOND)),
        Order::Swapped => (Some(TURN_SECOND), Some(TURN_FIRST)),
        Order::Only(velocity) => (Some(velocity), None),
        Order::Neither => (None, None),
    };
    let inputs = [
        first.map(|velocity| set_velocity(TURN, ball, velocity)),
        first.map(|_| set_velocity(TURN, top, PUSH)),
        second.map(|velocity| set_velocity(TURN, ball, velocity)),
        Some(set_velocity(EARLY, bottom, EARLY_PUSH)),
    ];
    for input in inputs.into_iter().flatten() {
        authored.add_input(input)?;
    }
    Ok(Scene {
        authored,
        ball,
        top,
    })
}

/// What a failing comparison prints to rerun it: the ball's start in `authored`, its script and the frames
/// drawn.
fn rerun(authored: &AuthoredState, frames: &str) -> String {
    let ball = authored
        .objects()
        .iter()
        .find(|(_, body)| body.name == "ball")
        .map_or_else(
            || "no ball".to_owned(),
            |(_, body)| format!("the ball at {:?}", body.position.0.to_array()),
        );
    format!(
        "Tower fall with {ball}; script {:?}; frames {frames}",
        authored.script()
    )
}

/// The first field in which `actual` differs from `expected`, named with its object, or `None`.
fn first_difference(
    expected: &LiveState,
    actual: &LiveState,
    authored: &AuthoredState,
) -> Option<String> {
    if expected.step_count() != actual.step_count() {
        return Some(format!(
            "step count: expected {}, got {}",
            expected.step_count(),
            actual.step_count()
        ));
    }
    for ((id, want), (got_id, got)) in expected.bodies().iter().zip(actual.bodies()) {
        let name = authored.body(*id).map_or("?", |body| body.name.as_str());
        let object = format!("object {id} ({name:?})");
        if id != got_id {
            return Some(format!("{object}: expected it here, got object {got_id}"));
        }
        let fields = [
            (
                "shape",
                format!("{:?}", want.shape),
                format!("{:?}", got.shape),
                want.shape == got.shape,
            ),
            (
                "mass",
                format!("{:?}", want.mass.0),
                format!("{:?}", got.mass.0),
                want.mass == got.mass,
            ),
            (
                "position",
                format!("{:?}", want.position.0.to_array()),
                format!("{:?}", got.position.0.to_array()),
                want.position == got.position,
            ),
            (
                "rotation",
                format!("{:?}", want.rotation.0.to_array()),
                format!("{:?}", got.rotation.0.to_array()),
                want.rotation == got.rotation,
            ),
            (
                "velocity",
                format!("{:?}", want.velocity.0.to_array()),
                format!("{:?}", got.velocity.0.to_array()),
                want.velocity == got.velocity,
            ),
            (
                "angular velocity",
                format!("{:?}", want.angular_velocity.0.to_array()),
                format!("{:?}", got.angular_velocity.0.to_array()),
                want.angular_velocity == got.angular_velocity,
            ),
        ];
        if let Some((field, want, got, _)) = fields.into_iter().find(|(.., same)| !same) {
            return Some(format!("{object}, {field}: expected {want}, got {got}"));
        }
    }
    if expected.bodies().len() != actual.bodies().len() {
        return Some(format!(
            "body count: expected {}, got {}",
            expected.bodies().len(),
            actual.bodies().len()
        ));
    }
    if expected.pending() != actual.pending() {
        return Some(format!(
            "pending inputs: expected {:?}, got {:?}",
            expected.pending(),
            actual.pending()
        ));
    }
    // What is left of a run's state: its joints, its substep count and its kept impulses.
    (expected != actual).then(|| "the states are unequal in no field named here".to_owned())
}

/// Panics, naming the checkpoint step, the object and field that differ, and how to rerun it, if `actual`
/// is not `expected`.
#[track_caller]
fn assert_same(
    checkpoint: u64,
    expected: &LiveState,
    actual: &LiveState,
    authored: &AuthoredState,
    frames: &str,
) {
    let difference = first_difference(expected, actual, authored);
    assert!(
        difference.is_none(),
        "the run differs at checkpoint step {checkpoint}: {}\nto rerun: {}",
        difference.unwrap_or_default(),
        rerun(authored, frames)
    );
}

/// An uninterrupted headless run, by `LiveState::step` alone: its state at each step from 0 to `last`.
fn replay(authored: &AuthoredState, last: u64) -> Vec<LiveState> {
    let mut run = authored.start();
    let mut states = vec![run.clone()];
    for _ in 0..last {
        run.step();
        states.push(run.clone());
    }
    states
}

/// The state at `step` of a [`replay`].
fn at(states: &[LiveState], step: u64) -> &LiveState {
    let index = usize::try_from(step).unwrap_or(usize::MAX);
    &states[index]
}

/// A run played by frames of one time step each to `TURN`, compared with `states` at every step on the
/// way, and paused there with the `TURN` inputs pending.
fn paused_at_turn(authored: &AuthoredState, states: &[LiveState]) -> Playback {
    let mut playback = Playback::new(authored);
    playback.play(authored);
    while playback.live().step_count() < TURN {
        assert_eq!(playback.frame(TIME_STEP), 1);
        let step = playback.live().step_count();
        assert_same(
            step,
            at(states, step),
            playback.live(),
            authored,
            "one time step each, to the turn",
        );
    }
    playback.pause();
    assert_eq!(playback.live().step_count(), TURN);
    assert_eq!(playback.live().pending().len(), 3);
    assert!(
        playback
            .live()
            .pending()
            .iter()
            .all(|input| input.step == TURN)
    );
    playback
}

/// Frames of every kind a caller draws: none, short, long and past the cap.
const IDLE_FRAMES: [Duration; 7] = [
    Duration::ZERO,
    Duration::from_nanos(1),
    Duration::from_millis(5),
    TIME_STEP,
    Duration::from_millis(250),
    Duration::from_secs(40),
    Duration::MAX,
];

#[test]
fn a_run_paused_before_an_input_holds_until_one_step_applies_it() {
    let scene = scene(Order::AsWritten).unwrap();
    let a = &scene.authored;
    let states = replay(a, STEPS + u64::from(MAX_STEPS_PER_FRAME));
    let mut playback = paused_at_turn(a, &states);
    let held = playback.live().clone();

    for elapsed in IDLE_FRAMES {
        for _ in 0..4 {
            assert_eq!(playback.frame(elapsed), 0);
        }
        assert_same(
            TURN,
            &held,
            playback.live(),
            a,
            &format!("{elapsed:?}, paused"),
        );
    }
    assert!(playback.is_paused() && playback.is_started());

    playback.step(a);
    let live = playback.live();
    assert_eq!(live.step_count(), TURN + 1);
    assert!(playback.is_paused() && playback.is_started());
    assert_eq!(live.pending().len(), held.pending().len() - 3);
    assert!(live.pending().iter().all(|input| input.step > TURN));
    // The step applied the inputs before it moved anything: it gives the state of a run whose script has
    // no input at the turn, with the velocities that stand set by hand before the same step.
    let unscripted = scene_at_turn(Order::Neither).unwrap();
    let mut by_hand = unscripted.run.clone();
    by_hand.body_mut(scene.ball).unwrap().velocity = TURN_SECOND;
    by_hand.body_mut(scene.top).unwrap().velocity = PUSH;
    by_hand.step();
    assert_same(TURN + 1, &by_hand, live, a, "one step from the pause");
    // And not the state the step gives with no velocity set.
    let mut untouched = unscripted.run;
    untouched.step();
    assert!(untouched != *live, "the inputs at the turn changed nothing");
    assert_same(
        TURN + 1,
        at(&states, TURN + 1),
        live,
        a,
        "one step from the pause",
    );

    let stepped = live.clone();
    for elapsed in IDLE_FRAMES {
        assert_eq!(playback.frame(elapsed), 0);
    }
    assert_same(
        TURN + 1,
        &stepped,
        playback.live(),
        a,
        "frames after the step",
    );

    playback.play(a);
    assert!(!playback.is_paused());
    assert_eq!(playback.frame(Duration::ZERO), 0);
    assert_same(TURN + 1, &stepped, playback.live(), a, "0 after Play");
    let frames =
        "0, a third of a time step, one time step, 2.5 time steps, over again, after the step";
    for elapsed in [Duration::ZERO, TIME_STEP / 3, TIME_STEP, TIME_STEP * 5 / 2]
        .into_iter()
        .cycle()
    {
        if playback.live().step_count() >= STEPS {
            break;
        }
        playback.frame(elapsed);
        let step = playback.live().step_count();
        assert_same(step, at(&states, step), playback.live(), a, frames);
    }
}

#[test]
fn a_resumed_run_matches_an_uninterrupted_replay_however_its_frames_fall() {
    let scene = scene(Order::AsWritten).unwrap();
    let a = &scene.authored;
    let states = replay(a, STEPS + u64::from(MAX_STEPS_PER_FRAME));
    let third = TIME_STEP / 3;
    let patterns: [(&str, Vec<Duration>); 8] = [
        ("one time step each", vec![TIME_STEP]),
        ("a third of a time step each", vec![third]),
        (
            "0, a third of a time step, one time step, over again",
            vec![Duration::ZERO, third, TIME_STEP],
        ),
        ("2.5 time steps each", vec![TIME_STEP * 5 / 2]),
        (
            "3 time steps and 1 ns each",
            vec![TIME_STEP * 3 + Duration::from_nanos(1)],
        ),
        ("9 time steps each, one past the cap", vec![TIME_STEP * 9]),
        ("Duration::MAX each", vec![Duration::MAX]),
        (
            "7 ms, 0, 40 ms, 1 ms, 100 ms, 200 ms, over again",
            [7, 0, 40, 1, 100, 200]
                .into_iter()
                .map(Duration::from_millis)
                .collect(),
        ),
    ];

    for (name, frames) in patterns {
        let mut playback = paused_at_turn(a, &states);
        for _ in 0..3 {
            assert_eq!(playback.frame(TIME_STEP), 0);
        }
        playback.play(a);
        let mut ended_on = BTreeSet::from([TURN]);
        for elapsed in frames.iter().cycle() {
            if playback.live().step_count() >= STEPS {
                break;
            }
            let before = playback.live().step_count();
            let taken = playback.frame(*elapsed);
            let step = playback.live().step_count();
            assert_eq!(step, before + u64::from(taken));
            assert!(taken <= MAX_STEPS_PER_FRAME);
            assert_same(step, at(&states, step), playback.live(), a, name);
            ended_on.insert(step);
        }
        if frames.iter().all(|elapsed| *elapsed <= TIME_STEP) {
            for selected in SELECTED.iter().filter(|selected| **selected >= TURN) {
                assert!(
                    ended_on.contains(selected),
                    "frames {name} never ended on step {selected}"
                );
            }
        }
    }
}

/// A scene's run stepped to `TURN`, with the inputs of that step pending.
struct AtTurn {
    scene: Scene,
    run: LiveState,
}

fn scene_at_turn(order: Order) -> Result<AtTurn, Box<dyn Error>> {
    let scene = scene(order)?;
    let mut run = scene.authored.start();
    for _ in 0..TURN {
        run.step();
    }
    Ok(AtTurn { scene, run })
}

/// How far a position worked out from the script may be from the run's, in metres: the run sums each
/// step's move in `f32`, at heights whose last bit is 4e-6 m.
const CHECKPOINT_TOLERANCE: Metres = Metres(1e-3);
/// How far a falling speed worked out from the script may be from the run's, in metres per second.
const SPEED_TOLERANCE: f32 = 1e-3;

/// The start of each ball in flight: far above the ground, and far from each other.
const FLIGHT_STARTS: [Vec3; 3] = [
    Vec3::new(-40.0, 60.0, 0.0),
    Vec3::new(0.0, 50.0, 35.0),
    Vec3::new(40.0, 45.0, -35.0),
];

/// Three balls at rest at `FLIGHT_STARTS`, with the script of [`scene`] in its `Order::AsWritten`: the first
/// ball is given a velocity at step 0 and two at `TURN`, the second one at `TURN`, the third one at `EARLY`.
fn flight() -> Result<(AuthoredState, [ObjectId; 3]), Box<dyn Error>> {
    let mut authored = AuthoredState::new();
    let mut ids = [ObjectId(0); 3];
    for (id, start) in ids.iter_mut().zip(FLIGHT_STARTS) {
        *id = authored.add(Body {
            name: "ball".to_owned(),
            shape: Shape::Ball {
                radius: Metres(0.5),
            },
            mass: Kilograms(2.0),
            position: WorldMetres(start),
            rotation: BodyToWorld(Quat::IDENTITY),
            velocity: WorldMetresPerSecond(Vec3::ZERO),
        })?;
    }
    let [first, second, third] = ids;
    for input in [
        set_velocity(0, first, BALL_SPEED),
        set_velocity(TURN, first, TURN_FIRST),
        set_velocity(TURN, second, PUSH),
        set_velocity(TURN, first, TURN_SECOND),
        set_velocity(EARLY, third, EARLY_PUSH),
    ] {
        authored.add_input(input)?;
    }
    Ok((authored, ids))
}

/// Where a body in free flight is after `steps` steps, and how fast it moves, worked out from the script by
/// hand rather than by the engine. It starts at `start`, at rest; each leg `(from, velocity)` sets its
/// velocity before step `from`. Each of a step's `substeps` substeps adds gravity to the velocity and then
/// moves the body by it. It sums in f64.
fn worked_out(
    start: Vec3,
    legs: &[(u64, WorldMetresPerSecond)],
    steps: u64,
    substeps: u32,
) -> ([f64; 3], [f64; 3]) {
    let h = f64::from(TIME_STEP.as_secs_f32()) / f64::from(substeps);
    let fall = f64::from(GRAVITY.0) * h;
    let mut position = start.to_array().map(f64::from);
    let mut velocity = [0.0; 3];
    for step in 0..steps {
        if let Some((_, set)) = legs.iter().rev().find(|(from, _)| *from == step) {
            velocity = set.0.to_array().map(f64::from);
        }
        for _ in 0..substeps {
            velocity[1] -= fall;
            for (axis, speed) in position.iter_mut().zip(velocity) {
                *axis += speed * h;
            }
        }
    }
    (position, velocity)
}

#[test]
fn the_run_reaches_checkpoints_worked_out_from_the_script() {
    let (a, [first, second, third]) = flight().unwrap();
    let states = replay(&a, STEPS);
    let bodies = [
        (first, vec![(0, BALL_SPEED), (TURN, TURN_SECOND)]),
        (second, vec![(TURN, PUSH)]),
        (third, vec![(EARLY, EARLY_PUSH)]),
    ];

    for step in SELECTED {
        let live = at(&states, step);
        assert_eq!(live.contact_count(), 0, "step {step}: the balls fly free");
        for ((id, legs), start) in bodies.iter().zip(FLIGHT_STARTS) {
            let body = live.body(*id).unwrap();
            let (position, velocity) = worked_out(start, legs, step, a.substeps());
            let rerun = "three balls in free flight; frames none: LiveState::step alone";
            for axis in 0..3 {
                let off = (f64::from(body.position.0.to_array()[axis]) - position[axis]).abs();
                assert!(
                    off <= f64::from(CHECKPOINT_TOLERANCE.0),
                    "checkpoint step {step}, object {id}, position: worked out {position:?}, the run \
                     has {:?}\nto rerun: {rerun}",
                    body.position.0.to_array(),
                );
                let off = (f64::from(body.velocity.0.to_array()[axis]) - velocity[axis]).abs();
                assert!(
                    off <= f64::from(SPEED_TOLERANCE),
                    "checkpoint step {step}, object {id}, velocity: worked out {velocity:?}, the run \
                     has {:?}\nto rerun: {rerun}",
                    body.velocity.0.to_array(),
                );
            }
            // Gravity pulls along y alone, so across it a velocity is the one last set, to the bit.
            let set = legs
                .iter()
                .rev()
                .find(|(from, _)| *from < step)
                .map_or(Vec3::ZERO, |(_, velocity)| velocity.0);
            assert_eq!(
                body.velocity.0.x.to_bits(),
                set.x.to_bits(),
                "step {step}, object {id}"
            );
            assert_eq!(
                body.velocity.0.z.to_bits(),
                set.z.to_bits(),
                "step {step}, object {id}"
            );
        }
    }
    // Each ball has fallen, so gravity is part of what the checkpoints hold.
    let fallen = FLIGHT_STARTS[1].y - at(&states, TURN).body(second).unwrap().position.0.y;
    assert!(
        fallen > 1.0,
        "the second ball has fallen {fallen} m by the turn"
    );
}

#[test]
fn reset_restores_the_edited_start_and_a_replay_reproduces_the_run() {
    let mut scene = scene(Order::AsWritten).unwrap();
    let states = replay(&scene.authored, STEPS);
    let mut playback = Playback::new(&scene.authored);
    playback.play(&scene.authored);
    let mut first = Vec::new();
    while playback.live().step_count() < STEPS {
        playback.frame(TIME_STEP);
        if SELECTED.contains(&playback.live().step_count()) {
            first.push(playback.live().clone());
        }
    }
    let a = &scene.authored;

    for _ in 0..2 {
        playback.reset(a);
        assert!(!playback.is_started() && playback.is_paused());
        assert_same(0, &a.start(), playback.live(), a, "after reset");
        assert_eq!(playback.live().step_count(), 0);
        assert_eq!(playback.live().pending().len(), a.script().len());
    }

    playback.play(a);
    while playback.live().step_count() < 20 {
        playback.frame(TIME_STEP);
    }
    assert_eq!(playback.live().pending().len(), 3);
    playback.reset(a);
    assert_same(
        0,
        &a.start(),
        playback.live(),
        a,
        "after a reset at step 20",
    );
    assert_eq!(playback.live().pending().len(), a.script().len());

    let mut again = vec![playback.live().clone()];
    playback.play(a);
    while playback.live().step_count() < STEPS {
        playback.frame(TIME_STEP / 3);
        let step = playback.live().step_count();
        if SELECTED.contains(&step) && again.last().map(LiveState::step_count) != Some(step) {
            again.push(playback.live().clone());
        }
    }
    assert_eq!(again.len(), SELECTED.len());
    let first = std::iter::once(a.start()).chain(first);
    for ((step, before), after) in SELECTED.into_iter().zip(first).zip(&again) {
        assert_same(
            step,
            &before,
            after,
            a,
            "a third of a time step each, after reset",
        );
        assert_same(
            step,
            at(&states, step),
            after,
            a,
            "a third of a time step each, after reset",
        );
    }
    // The replay applied the turn's inputs again: without them the run is another by the step after.
    let unscripted = scene_at_turn(Order::Neither).unwrap();
    let after_turn = SELECTED.iter().position(|s| *s == TURN + 1).unwrap();
    let mut untouched = unscripted.run;
    untouched.step();
    assert!(untouched != again[after_turn]);

    let mut body = a.body(scene.ball).unwrap().clone();
    body.position.0.z -= 1.0;
    let moved_to = body.position;
    scene.authored.set_body(scene.ball, body).unwrap();
    assert_ne!(playback.live().body(scene.ball).unwrap().position, moved_to);
    playback.reset(&scene.authored);
    assert_same(
        0,
        &scene.authored.start(),
        playback.live(),
        &scene.authored,
        "after an edit and reset",
    );
    assert_eq!(playback.live().body(scene.ball).unwrap().position, moved_to);
}

#[test]
fn inputs_of_one_step_apply_in_script_order() {
    // Of two inputs on one target the later stands: the step gives the state it gives when the script
    // holds the later one alone.
    let mut after = Vec::new();
    for (order, first, later) in [
        (Order::AsWritten, TURN_FIRST, TURN_SECOND),
        (Order::Swapped, TURN_SECOND, TURN_FIRST),
    ] {
        let AtTurn { scene, mut run } = scene_at_turn(order).unwrap();
        let on_ball: Vec<WorldMetresPerSecond> = run
            .pending()
            .iter()
            .filter(|input| input.target == scene.ball)
            .map(|input| {
                let Action::SetVelocity(velocity) = input.action;
                velocity
            })
            .collect();
        assert_eq!(on_ball, [first, later]);
        run.step();

        let mut later_alone = scene_at_turn(Order::Only(later)).unwrap().run;
        later_alone.step();
        assert_same(TURN + 1, &later_alone, &run, &scene.authored, "none");
        let mut first_alone = scene_at_turn(Order::Only(first)).unwrap().run;
        first_alone.step();
        assert!(first_alone != run, "the earlier input stands");
        after.push(run);
    }
    assert!(
        after[0] != after[1],
        "the order of the two inputs changes nothing"
    );
}

#[test]
fn an_edit_reaches_a_run_only_when_play_or_step_makes_it() {
    let mut scene = scene(Order::AsWritten).unwrap();
    let ball = scene.ball;
    let mut playback = Playback::new(&scene.authored);
    assert!(!playback.is_started());
    let nudge = |authored: &mut AuthoredState, by: Vec3| {
        let mut body = authored.body(ball).unwrap().clone();
        body.position.0 += by;
        authored.set_body(ball, body).unwrap();
    };

    nudge(&mut scene.authored, Vec3::new(0.0, 0.0, 1.0));
    playback.play(&scene.authored);
    assert_eq!(playback.frame(TIME_STEP), 1);
    let mut expected = scene.authored.start();
    expected.step();
    assert_same(
        1,
        &expected,
        playback.live(),
        &scene.authored,
        "play after an edit",
    );

    nudge(&mut scene.authored, Vec3::new(-0.5, 0.0, 0.0));
    assert_eq!(playback.frame(TIME_STEP), 1);
    expected.step();
    assert_same(
        2,
        &expected,
        playback.live(),
        &scene.authored,
        "an edit while running",
    );

    playback.reset(&scene.authored);
    nudge(&mut scene.authored, Vec3::new(0.0, 0.0, -2.0));
    playback.step(&scene.authored);
    assert!(playback.is_started() && playback.is_paused());
    let mut expected = scene.authored.start();
    expected.step();
    assert_same(
        1,
        &expected,
        playback.live(),
        &scene.authored,
        "step after reset and an edit",
    );
}

#[test]
fn a_frame_takes_at_most_the_cap_and_none_before_a_run_starts() {
    let scene = scene(Order::AsWritten).unwrap();
    let a = &scene.authored;
    let states = replay(a, STEPS);
    let mut playback = Playback::new(a);
    for elapsed in IDLE_FRAMES {
        assert_eq!(playback.frame(elapsed), 0);
    }
    assert!(!playback.is_started());
    assert_same(0, &a.start(), playback.live(), a, "frames before Play");

    playback.play(a);
    assert_eq!(playback.frame(TIME_STEP / 2), 0);
    assert_eq!(playback.frame(Duration::MAX), MAX_STEPS_PER_FRAME);
    // The remainder after Duration::MAX counts the half step carried before it, to the nanosecond.
    let left = (TIME_STEP / 2).as_nanos() + Duration::MAX.as_nanos();
    let left = Duration::from_nanos_u128(left % TIME_STEP.as_nanos());
    let short = TIME_STEP - left - Duration::from_nanos(1);
    assert_eq!(playback.frame(short), 0);
    assert_eq!(playback.frame(Duration::from_nanos(1)), 1);
    assert_eq!(playback.frame(Duration::ZERO), 0);
    // Nine steps owed: the cap takes eight and the ninth is dropped whole, so the next empty frame takes none.
    assert_eq!(playback.frame(TIME_STEP * 9), MAX_STEPS_PER_FRAME);
    assert_eq!(playback.frame(Duration::ZERO), 0);
    let step = playback.live().step_count();
    assert_eq!(step, 2 * u64::from(MAX_STEPS_PER_FRAME) + 1);
    assert_same(
        step,
        at(&states, step),
        playback.live(),
        a,
        "half a time step, Duration::MAX, the rest of a step less 1 ns, 1 ns, 0, 9 time steps, 0",
    );

    playback.reset(a);
    for elapsed in IDLE_FRAMES {
        assert_eq!(playback.frame(elapsed), 0);
    }
    assert_same(0, &a.start(), playback.live(), a, "frames after Reset");
}

#[test]
fn a_mismatch_names_its_step_object_and_field() {
    let scene = scene(Order::AsWritten).unwrap();
    let a = &scene.authored;
    let expected = a.start();
    let mut actual = expected.clone();
    actual.body_mut(scene.top).unwrap().velocity.0.y = 1.0;
    let difference = first_difference(&expected, &actual, a).unwrap();
    let top = scene.top;
    assert_eq!(
        difference,
        format!(
            "object {top} (\"brick r7 c1\"), velocity: expected [0.0, 0.0, 0.0], got [0.0, 1.0, 0.0]"
        )
    );
    let mut later = expected.clone();
    later.step();
    assert!(
        first_difference(&expected, &later, a)
            .unwrap()
            .starts_with("step count")
    );
    assert_eq!(first_difference(&expected, &expected.clone(), a), None);
}
