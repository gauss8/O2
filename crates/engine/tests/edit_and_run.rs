//! An edit to the authored state, and the runs made from it: save and load keep the edit, a change to a run
//! reaches nothing else, and Reset makes the run again from the latest edit.

use std::error::Error;

use o2_engine::{
    Action, AuthoredState, Body, Input, Invalid, ObjectId, Shape, Vec3, WorldMetresPerSecond,
};

fn named(state: &AuthoredState, name: &str) -> Option<(ObjectId, Body)> {
    state
        .objects()
        .iter()
        .find(|(_, body)| body.name == name)
        .map(|(id, body)| (*id, body.clone()))
}

/// Tower fall with its ball moved 1.5 m toward the tower and 0.5 m along +z.
fn edited_tower_fall() -> Result<AuthoredState, Box<dyn Error>> {
    let mut state = AuthoredState::tower_fall();
    let (ball, mut body) = named(&state, "ball").ok_or("Tower fall has no ball")?;
    body.position.0 += Vec3::new(1.5, 0.0, 0.5);
    state.set_body(ball, body)?;
    Ok(state)
}

#[test]
fn an_edit_survives_save_and_load() {
    let start = AuthoredState::tower_fall();
    let edited = edited_tower_fall().unwrap();
    let (ball, moved) = named(&edited, "ball").unwrap();
    assert_ne!(start.body(ball), Some(&moved));

    let loaded = AuthoredState::load(&edited.save().unwrap()).unwrap();
    assert_eq!(loaded, edited);
    assert_eq!(loaded.body(ball), Some(&moved));

    assert_eq!(loaded.objects().len(), start.objects().len());
    let bricks: Vec<_> = start
        .objects()
        .iter()
        .filter(|(_, body)| body.name.starts_with("brick"))
        .collect();
    assert_eq!(bricks.len(), 28);
    for (id, brick) in bricks {
        assert_eq!(loaded.body(*id), Some(brick));
    }

    assert_eq!(loaded.script(), start.script());
    let [input] = loaded.script() else {
        panic!("Tower fall has one input, not {}", loaded.script().len())
    };
    assert_eq!(input.target, ball);
    assert_eq!(input.step, 0);
    assert_eq!(
        input.action,
        Action::SetVelocity(WorldMetresPerSecond(Vec3::new(12.0, 0.0, 0.0)))
    );
}

#[test]
fn a_change_to_one_run_reaches_nothing_else() {
    let edited = edited_tower_fall().unwrap();
    let before = edited.clone();
    let saved = edited.save().unwrap();
    let (ball, _) = named(&edited, "ball").unwrap();
    let (brick, _) = named(&edited, "brick r0 c0").unwrap();

    let mut a = edited.start();
    let b = edited.start();
    a.body_mut(ball).unwrap().velocity = WorldMetresPerSecond(Vec3::new(3.0, 1.0, 0.0));
    a.body_mut(brick).unwrap().position.0.y += 1.0;

    assert_ne!(a, b);
    assert_eq!(b, edited.start());
    assert_eq!(edited, before);
    assert_eq!(edited.save().unwrap(), saved);
}

#[test]
fn reset_makes_the_run_again_from_the_latest_edit() {
    let mut edited = edited_tower_fall().unwrap();
    let saved = edited.save().unwrap();
    let (ball, _) = named(&edited, "ball").unwrap();
    let (brick, _) = named(&edited, "brick r3 c1").unwrap();

    let mut a = edited.start();
    a.body_mut(ball).unwrap().position.0.x += 3.0;
    a.body_mut(brick).unwrap().velocity = WorldMetresPerSecond(Vec3::new(0.0, -2.0, 0.0));
    a.reset(&edited);
    assert_eq!(a, AuthoredState::load(&saved).unwrap().start());
    let first = a;

    let (_, mut body) = named(&edited, "ball").unwrap();
    body.position.0.z = -0.75;
    edited.set_body(ball, body).unwrap();
    let mut c = edited.start();
    c.body_mut(ball).unwrap().velocity = WorldMetresPerSecond(Vec3::new(12.0, 0.0, 0.0));
    c.body_mut(brick).unwrap().position.0.x -= 0.5;
    c.reset(&edited);
    assert_eq!(c, edited.start());
    assert_ne!(c, first);
    assert_eq!(
        c.body(ball).unwrap().position.0.z.to_bits(),
        (-0.75_f32).to_bits()
    );
}

#[test]
fn a_run_copies_every_body_in_order() {
    let edited = edited_tower_fall().unwrap();
    let run = edited.start();
    assert_eq!(run.bodies().len(), edited.objects().len());
    for ((authored_id, authored), (live_id, live)) in edited.objects().iter().zip(run.bodies()) {
        assert_eq!(authored_id, live_id);
        assert_eq!(authored.shape, live.shape);
        assert_eq!(authored.mass.0.to_bits(), live.mass.0.to_bits());
        assert_eq!(authored.position, live.position);
        assert_eq!(authored.rotation, live.rotation);
        assert_eq!(authored.velocity, live.velocity);
    }
}

#[test]
fn tower_fall_is_the_same_each_time_and_survives_save_and_load() {
    let state = AuthoredState::tower_fall();
    assert_eq!(state, AuthoredState::tower_fall());
    assert_eq!(AuthoredState::load(&state.save().unwrap()).unwrap(), state);
}

/// How far two touching bodies may overlap through rounding and still count as touching, in metres.
const TOUCH: f32 = 1e-5;

#[test]
fn tower_fall_stands_on_the_ground_with_nothing_overlapping() {
    let state = AuthoredState::tower_fall();
    let (ball, ball_body) = named(&state, "ball").unwrap();
    assert_eq!(ball, ObjectId(0));
    let Shape::Ball { radius } = ball_body.shape else {
        panic!("the ball is not a ball")
    };
    let radius = radius.0;
    let ball_centre = ball_body.position.0;

    let bricks: Vec<(Vec3, Vec3)> = state
        .objects()
        .iter()
        .filter_map(|(_, body)| match body.shape {
            Shape::Brick { half_extents } => Some((body.position.0, half_extents.0)),
            Shape::Ball { .. } => None,
        })
        .collect();
    assert_eq!(bricks.len(), 28);
    // Each row's bricks, from the bottom: 3 on an even row, 4 on an odd one.
    let rows: Vec<Vec<(Vec3, Vec3)>> = (0..8)
        .map(|row| {
            let columns = if row % 2 == 0 { 3 } else { 4 };
            (0..columns)
                .map(|column| {
                    let name = format!("brick r{row} c{column}");
                    let (_, body) =
                        named(&state, &name).unwrap_or_else(|| panic!("{name} is missing"));
                    let Shape::Brick { half_extents } = body.shape else {
                        panic!("{name} is not a brick")
                    };
                    (body.position.0, half_extents.0)
                })
                .collect()
        })
        .collect();
    assert_eq!(rows.iter().map(Vec::len).sum::<usize>(), bricks.len());

    // Each brick rests on the row under it, the bottom row on the ground, and its centre is well inside that
    // row's span along x, so the row holds it up.
    let mut under_top = 0.0;
    let mut under_span = None;
    for (row, laid) in rows.iter().enumerate() {
        for (column, (centre, half)) in laid.iter().enumerate() {
            let base = centre.y - half.y;
            assert!(
                (base - under_top).abs() <= TOUCH,
                "brick r{row} c{column} has its base at y = {base}, and the row under it its top at {under_top}"
            );
            if let Some((left, right)) = under_span {
                assert!(
                    centre.x >= left + 0.1 && centre.x <= right - 0.1,
                    "brick r{row} c{column} has its centre at x = {}, not 0.1 m inside {left} to {right}",
                    centre.x
                );
            }
        }
        under_top = laid
            .iter()
            .map(|(centre, half)| centre.y + half.y)
            .fold(f32::NEG_INFINITY, f32::max);
        under_span = Some((
            laid.iter()
                .map(|(centre, half)| centre.x - half.x)
                .fold(f32::INFINITY, f32::min),
            laid.iter()
                .map(|(centre, half)| centre.x + half.x)
                .fold(f32::NEG_INFINITY, f32::max),
        ));
    }

    let lowest = bricks
        .iter()
        .map(|(centre, half)| centre.y - half.y)
        .fold(f32::INFINITY, f32::min);
    assert!(
        lowest.abs() <= TOUCH,
        "the bottom row stands at y = {lowest}"
    );
    assert!(
        (ball_centre.y - radius).abs() <= TOUCH,
        "the ball does not rest on the ground"
    );

    let bottom_top = bricks
        .iter()
        .filter(|(centre, half)| (centre.y - half.y).abs() <= TOUCH)
        .map(|(centre, half)| centre.y + half.y)
        .fold(f32::NEG_INFINITY, f32::max);
    assert!(
        ball_centre.y > 0.0 && ball_centre.y < bottom_top,
        "the ball would not hit the base"
    );

    let nearest_face = bricks
        .iter()
        .map(|(centre, half)| centre.x - half.x)
        .fold(f32::INFINITY, f32::min);
    assert!((nearest_face - ball_centre.x - 5.0).abs() <= TOUCH);
    let middle_z = bricks.iter().map(|(centre, _)| centre.z).sum::<f32>() / 28.0;
    assert!((ball_centre.z - middle_z).abs() <= TOUCH);

    for (i, (centre_a, half_a)) in bricks.iter().enumerate() {
        for (centre_b, half_b) in &bricks[i + 1..] {
            let gap = (*centre_a - *centre_b).abs() - (*half_a + *half_b);
            assert!(
                gap.max_element() >= -TOUCH,
                "bricks at {centre_a} and {centre_b} overlap"
            );
        }
        let closest = ball_centre.clamp(*centre_a - *half_a, *centre_a + *half_a);
        assert!(
            closest.distance(ball_centre) >= radius - TOUCH,
            "the ball overlaps the brick at {centre_a}"
        );
    }
}

fn velocity(x: f32, y: f32, z: f32) -> WorldMetresPerSecond {
    WorldMetresPerSecond(Vec3::new(x, y, z))
}

fn input(step: u64, target: ObjectId, velocity: WorldMetresPerSecond) -> Input {
    Input {
        step,
        target,
        action: Action::SetVelocity(velocity),
    }
}

#[test]
fn a_launch_is_the_last_velocity_set_at_step_0_and_setting_it_changes_that_input_alone() {
    let mut state = AuthoredState::tower_fall();
    let (ball, brick) = (ObjectId(0), ObjectId(1));
    assert_eq!(state.launch(ball), Some(velocity(12.0, 0.0, 0.0)));
    assert_eq!(state.launch(brick), None);
    assert_eq!(state.launch(ObjectId(29)), None);

    for added in [
        input(0, ball, velocity(5.0, 1.0, 0.0)),
        input(1, ball, velocity(7.0, 0.0, 0.0)),
        input(0, brick, velocity(0.0, 3.0, 0.0)),
    ] {
        state.add_input(added).unwrap();
    }
    assert_eq!(state.launch(ball), Some(velocity(5.0, 1.0, 0.0)));
    assert_eq!(state.launch(brick), Some(velocity(0.0, 3.0, 0.0)));

    let before = state.clone();
    let set = velocity(-3.0, 0.0, 8.5);
    state.set_launch(ball, set).unwrap();
    assert_eq!(state.launch(ball), Some(set));
    let expected = [
        before.script()[0],
        input(0, ball, set),
        before.script()[2],
        before.script()[3],
    ];
    assert_eq!(state.script(), expected);
    assert_eq!(state.objects(), before.objects());
    // The edit is the only difference, so setting the launch back gives the state as it was.
    state.set_launch(ball, velocity(5.0, 1.0, 0.0)).unwrap();
    assert_eq!(state, before);
}

#[test]
fn a_run_started_after_a_launch_is_set_moves_the_ball_at_the_new_velocity() {
    let ball = ObjectId(0);
    let mut state = AuthoredState::new();
    let (_, mut body) = named(&AuthoredState::tower_fall(), "ball").unwrap();
    // Well above the ground, so nothing but gravity acts on it.
    body.position.0.y = 100.0;
    let from = body.position.0;
    assert_eq!(state.add(body), Ok(ball));
    state
        .add_input(input(0, ball, velocity(12.0, 0.0, 0.0)))
        .unwrap();
    let old = state.start();
    state.set_launch(ball, velocity(0.0, 0.0, -30.0)).unwrap();

    let moved = |mut run: o2_engine::LiveState| {
        run.step();
        run.body(ball).unwrap().position.0 - from
    };
    let (old, new) = (moved(old), moved(state.start()));
    // One step is 1/60 s: 0.2 m at 12 m/s and 0.5 m at 30 m/s.
    assert!((old.x - 0.2).abs() < 1e-4 && old.z.abs() < 1e-6, "{old}");
    assert!((new.z + 0.5).abs() < 1e-4 && new.x.abs() < 1e-6, "{new}");
}

#[test]
fn a_refused_launch_leaves_the_state_as_it_was() {
    let mut state = AuthoredState::tower_fall();
    let (ball, brick, gone) = (ObjectId(0), ObjectId(1), ObjectId(29));
    // The brick is set moving at step 1, which is no launch.
    state
        .add_input(input(1, brick, velocity(1.0, 0.0, 0.0)))
        .unwrap();
    let before = state.clone();
    let set = velocity(1.0, 2.0, 3.0);
    assert_eq!(state.set_launch(brick, set), Err(Invalid::NoLaunch(brick)));
    assert_eq!(state, before);
    assert_eq!(
        state.set_launch(gone, set),
        Err(Invalid::UnknownObject(gone))
    );
    assert_eq!(state, before);
    assert_eq!(
        state.set_launch(ball, velocity(0.0, f32::INFINITY, 0.0)),
        Err(Invalid::InputNotFinite {
            index: 0,
            value: f32::INFINITY
        })
    );
    assert_eq!(state, before);
    assert_eq!(state.set_launch(ball, set), Ok(()));
    assert_ne!(state, before);
}
