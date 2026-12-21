//! The three changes an outliner makes to the authored state's objects: remove, place and duplicate. Each
//! keeps what it does not name, and a refused one leaves the state as it was.

use std::error::Error;

use o2_engine::{
    Action, AuthoredState, Body, BodyMetres, BodyToWorld, Input, Invalid, Joint, JointTo,
    Kilograms, ObjectId, Quat, Removed, Shape, Vec3, WorldMetres, WorldMetresPerSecond,
};

/// A brick of this name, at rest at `x` along the world's x axis.
fn brick(name: &str, x: f32) -> Body {
    Body {
        name: name.to_owned(),
        shape: Shape::Brick {
            half_extents: BodyMetres(Vec3::new(0.4, 0.25, 0.2)),
        },
        mass: Kilograms(10.0),
        position: WorldMetres(Vec3::new(x, 0.25, 0.0)),
        rotation: BodyToWorld(Quat::IDENTITY),
        velocity: WorldMetresPerSecond(Vec3::ZERO),
    }
}

/// A state of three bricks, a, b and c in that order, with ids 0, 1 and 2.
fn abc() -> Result<(AuthoredState, [ObjectId; 3]), Invalid> {
    let mut state = AuthoredState::new();
    let a = state.add(brick("a", 0.0))?;
    let b = state.add(brick("b", 0.0))?;
    let c = state.add(brick("c", 0.0))?;
    Ok((state, [a, b, c]))
}

fn names(state: &AuthoredState) -> Vec<&str> {
    state
        .objects()
        .iter()
        .map(|(_, body)| body.name.as_str())
        .collect()
}

fn ids(state: &AuthoredState) -> Vec<ObjectId> {
    state.objects().iter().map(|(id, _)| *id).collect()
}

/// An input at `step` that sets `target`'s velocity.
fn push(step: u64, target: ObjectId) -> Input {
    Input {
        step,
        target,
        action: Action::SetVelocity(WorldMetresPerSecond(Vec3::new(1.0, 0.0, 0.0))),
    }
}

/// `state` as its file gives it with the next id replaced by `next_id`.
fn with_next_id(state: &AuthoredState, next_id: u32) -> Result<AuthoredState, Box<dyn Error>> {
    let saved = state.save()?;
    let old = format!("\"next_id\": {}", state.objects().len());
    assert!(saved.contains(&old), "{saved}");
    let changed = saved.replace(&old, &format!("\"next_id\": {next_id}"));
    Ok(AuthoredState::load(&changed)?)
}

#[test]
fn removing_tower_falls_ball_leaves_its_bricks_in_order_and_an_empty_script() {
    let mut state = AuthoredState::tower_fall();
    let before = state.clone();
    let ball = ObjectId(0);

    let removed = state.remove(ball).unwrap();
    assert_eq!(
        removed,
        Removed {
            body: before.body(ball).unwrap().clone(),
            index: 0,
            inputs: before.script().to_vec(),
            joints: vec![],
        }
    );
    assert_eq!(removed.inputs.len(), 1);

    assert_eq!(state.body(ball), None);
    assert_eq!(state.objects().len(), 28);
    assert_eq!(state.objects(), &before.objects()[1..]);
    assert!(state.script().is_empty());

    // The next id stayed at 29, so the ball's id is not handed out again.
    assert_eq!(state.add(brick("new", 0.0)), Ok(ObjectId(29)));
    assert_eq!(AuthoredState::load(&state.save().unwrap()).unwrap(), state);
}

#[test]
fn remove_takes_only_the_inputs_that_target_the_object_in_script_order() {
    let (mut state, [a, b, c]) = abc().unwrap();
    for input in [push(3, b), push(0, a), push(7, b), push(1, c), push(2, b)] {
        state.add_input(input).unwrap();
    }
    let before = state.clone();

    let removed = state.remove(b).unwrap();
    assert_eq!(removed.index, 1);
    assert_eq!(removed.body, *before.body(b).unwrap());
    assert_eq!(removed.inputs, [push(3, b), push(7, b), push(2, b)]);

    assert_eq!(state.script(), &[push(0, a), push(1, c)]);
    assert_eq!(ids(&state), [a, c]);
    assert_eq!(state.body(a), before.body(a));
    assert_eq!(state.body(c), before.body(c));
    assert_eq!(state.add(brick("d", 0.0)), Ok(ObjectId(3)));
}

/// A joint that holds the point `offset` along `a`'s x axis to the point `-offset` along `b`'s.
fn link(a: ObjectId, b: ObjectId, offset: f32) -> Joint {
    Joint {
        a,
        anchor_a: BodyMetres(Vec3::new(offset, 0.0, 0.0)),
        to: JointTo::Body {
            id: b,
            anchor: BodyMetres(Vec3::new(-offset, 0.0, 0.0)),
        },
    }
}

/// A joint that holds `a` to the world's origin.
fn pin(a: ObjectId) -> Joint {
    Joint {
        a,
        anchor_a: BodyMetres(Vec3::ZERO),
        to: JointTo::World(WorldMetres(Vec3::ZERO)),
    }
}

#[test]
fn remove_takes_every_joint_with_an_end_on_the_object_in_list_order() {
    let (mut state, [a, b, c]) = abc().unwrap();
    let joints = [
        pin(a),
        link(a, b, 0.1),
        pin(c),
        link(b, c, 0.2),
        pin(b),
        link(c, a, 0.3),
    ];
    for joint in joints {
        state.add_joint(joint).unwrap();
    }
    assert_eq!(state.joints(), joints);
    let before = state.clone();

    // b is the first end of one joint and the far end of another: both go, with its pin.
    let removed = state.remove(b).unwrap();
    assert_eq!(removed.joints, [link(a, b, 0.1), link(b, c, 0.2), pin(b)]);
    assert_eq!(state.joints(), [pin(a), pin(c), link(c, a, 0.3)]);
    assert_eq!(ids(&state), [a, c]);
    assert_eq!(state.body(a), before.body(a));
    assert_eq!(AuthoredState::load(&state.save().unwrap()).unwrap(), state);

    // An object no joint names takes none with it.
    let d = state.add(brick("d", 0.0)).unwrap();
    assert!(state.remove(d).unwrap().joints.is_empty());
    assert_eq!(state.joints().len(), 3);

    // A copy takes no joint of the object it copies.
    let copy = state.duplicate(a).unwrap();
    assert_eq!(state.joints(), [pin(a), pin(c), link(c, a, 0.3)]);
    assert!(state.remove(copy).unwrap().joints.is_empty());
}

#[test]
fn remove_of_an_id_not_held_is_refused_and_changes_nothing() {
    let (mut state, [a, b, c]) = abc().unwrap();
    state.add_input(push(0, a)).unwrap();
    state.add_joint(link(a, b, 0.1)).unwrap();
    state.add_joint(pin(c)).unwrap();
    let before = state.clone();
    assert_eq!(
        state.remove(ObjectId(3)),
        Err(Invalid::UnknownObject(ObjectId(3)))
    );
    assert_eq!(state, before);
    assert_eq!(state.objects(), before.objects());
    assert_eq!(state.script(), before.script());
    assert_eq!(state.joints(), before.joints());

    // An id that was removed names no object from then on.
    state.remove(b).unwrap();
    let after = state.clone();
    assert_eq!(state.remove(b), Err(Invalid::UnknownObject(b)));
    assert_eq!(state, after);

    let mut empty = AuthoredState::new();
    assert_eq!(empty.remove(a), Err(Invalid::UnknownObject(a)));
    assert_eq!(empty, AuthoredState::new());
}

#[test]
fn place_moves_one_object_and_keeps_the_others_in_their_order() {
    let (state, [a, b, c]) = abc().unwrap();

    let mut last = state.clone();
    assert_eq!(last.place(a, 2), Ok(()));
    assert_eq!(names(&last), ["b", "c", "a"]);

    let mut past = state.clone();
    assert_eq!(past.place(a, 99), Ok(()));
    assert_eq!(past, last);
    let mut farthest = state.clone();
    assert_eq!(farthest.place(a, usize::MAX), Ok(()));
    assert_eq!(farthest, last);

    let mut same = state.clone();
    assert_eq!(same.place(a, 0), Ok(()));
    assert_eq!(same, state);
    assert_eq!(same.place(b, 1), Ok(()));
    assert_eq!(same, state);

    let mut first = state.clone();
    assert_eq!(first.place(c, 0), Ok(()));
    assert_eq!(names(&first), ["c", "a", "b"]);

    let mut middle = state.clone();
    assert_eq!(middle.place(a, 1), Ok(()));
    assert_eq!(names(&middle), ["b", "a", "c"]);
    assert_eq!(middle.place(c, 1), Ok(()));
    assert_eq!(names(&middle), ["b", "c", "a"]);
}

#[test]
fn place_changes_the_order_alone() {
    let mut state = AuthoredState::tower_fall();
    let before = state.clone();
    let ball = ObjectId(0);
    state.place(ball, 10).unwrap();

    assert_eq!(state.objects()[10].0, ball);
    let others = |state: &AuthoredState| -> Vec<(ObjectId, Body)> {
        state
            .objects()
            .iter()
            .filter(|(id, _)| *id != ball)
            .cloned()
            .collect()
    };
    assert_eq!(others(&state), others(&before));
    assert_eq!(state.body(ball), before.body(ball));
    assert_eq!(state.script(), before.script());
    // The next id is as it was.
    assert_eq!(state.add(brick("new", 0.0)), Ok(ObjectId(29)));
    state.remove(ObjectId(29)).unwrap();
    assert_eq!(AuthoredState::load(&state.save().unwrap()).unwrap(), state);
}

#[test]
fn place_of_an_id_not_held_is_refused_and_changes_nothing() {
    let (mut state, _) = abc().unwrap();
    let before = state.clone();
    assert_eq!(
        state.place(ObjectId(3), 0),
        Err(Invalid::UnknownObject(ObjectId(3)))
    );
    assert_eq!(state, before);

    let mut empty = AuthoredState::new();
    assert_eq!(
        empty.place(ObjectId(0), 0),
        Err(Invalid::UnknownObject(ObjectId(0)))
    );
    assert_eq!(empty, AuthoredState::new());
}

#[test]
fn duplicate_adds_an_equal_body_under_a_new_id_right_after_the_original() {
    let (mut state, [a, b, c]) = abc().unwrap();
    state.add_input(push(0, a)).unwrap();
    state.add_input(push(1, b)).unwrap();
    let before = state.clone();

    let copy = state.duplicate(a).unwrap();
    assert_eq!(copy, ObjectId(3));
    assert_eq!(ids(&state), [a, copy, b, c]);
    assert_eq!(state.body(copy), before.body(a));
    for id in [a, b, c] {
        assert_eq!(state.body(id), before.body(id));
    }
    // No input is copied: none targets the copy.
    assert_eq!(state.script(), before.script());

    // A copy of the last object is the new last, and each copy's id is new.
    let second = state.duplicate(c).unwrap();
    assert_eq!(second, ObjectId(4));
    assert_eq!(ids(&state), [a, copy, b, c, second]);
    assert_eq!(names(&state), ["a", "a", "b", "c", "c"]);
    assert_eq!(AuthoredState::load(&state.save().unwrap()).unwrap(), state);
}

#[test]
fn duplicating_tower_falls_ball_copies_no_scripted_input() {
    let mut state = AuthoredState::tower_fall();
    let before = state.clone();
    let ball = ObjectId(0);
    let copy = state.duplicate(ball).unwrap();
    assert_eq!(copy, ObjectId(29));
    assert_eq!(
        state.objects()[1],
        (copy, before.body(ball).unwrap().clone())
    );
    assert_eq!(state.objects()[0], before.objects()[0]);
    assert_eq!(&state.objects()[2..], &before.objects()[1..]);
    assert_eq!(state.script(), before.script());
}

#[test]
fn duplicate_of_an_id_not_held_is_refused_and_changes_nothing() {
    let (mut state, _) = abc().unwrap();
    let before = state.clone();
    assert_eq!(
        state.duplicate(ObjectId(3)),
        Err(Invalid::UnknownObject(ObjectId(3)))
    );
    assert_eq!(state, before);
    // The refusal handed out no id.
    assert_eq!(state.duplicate(ObjectId(0)), Ok(ObjectId(3)));
}

#[test]
fn duplicate_refuses_once_the_next_id_is_the_largest() {
    let (state, [a, _, _]) = abc().unwrap();

    let mut full = with_next_id(&state, u32::MAX).unwrap();
    let before = full.clone();
    assert_eq!(full.duplicate(a), Err(Invalid::NoIdLeft));
    assert_eq!(full, before);

    let mut one_left = with_next_id(&state, u32::MAX - 1).unwrap();
    assert_eq!(one_left.duplicate(a), Ok(ObjectId(u32::MAX - 1)));
    let after = one_left.clone();
    assert_eq!(one_left.duplicate(a), Err(Invalid::NoIdLeft));
    assert_eq!(one_left, after);
}

#[test]
fn a_rename_is_a_body_set_back_with_another_name_and_names_may_repeat() {
    let (mut state, [a, b, _]) = abc().unwrap();
    let before = state.clone();
    let mut body = state.body(b).unwrap().clone();
    body.name = "a".to_owned();
    state.set_body(b, body).unwrap();
    assert_eq!(names(&state), ["a", "a", "c"]);
    assert_eq!(ids(&state), ids(&before));
    assert_eq!(state.body(a), before.body(a));
}

#[test]
fn an_object_id_is_written_as_its_bare_number() {
    assert_eq!(serde_json::to_string(&ObjectId(7)).unwrap(), "7");
    assert_eq!(serde_json::from_str::<ObjectId>("7").unwrap(), ObjectId(7));
    assert_eq!(
        serde_json::from_str::<Option<ObjectId>>("null").unwrap(),
        None
    );
    for text in ["-1", "4294967296", "1.5", "\"7\"", "[7]", "{\"0\":7}"] {
        assert!(serde_json::from_str::<ObjectId>(text).is_err(), "{text}");
    }
}
