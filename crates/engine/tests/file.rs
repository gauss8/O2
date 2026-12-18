//! The authored state's file: every float survives save and load bit for bit, and each way a text or a change
//! can break the state's rules is refused, leaving the state as it was.

use o2_engine::{
    Action, AuthoredState, Body, BodyMetres, BodyToWorld, Field, Input, Invalid, Kilograms,
    LoadError, Metres, ObjectId, Quat, Shape, Vec3, WorldMetres, WorldMetresPerSecond,
};

/// A deterministic spread of 32-bit patterns: xorshift32 from a fixed seed.
fn spread(count: usize) -> Vec<u32> {
    let mut x: u32 = 0x9e37_79b9;
    (0..count)
        .map(|_| {
            x ^= x << 13;
            x ^= x >> 17;
            x ^= x << 5;
            x
        })
        .collect()
}

/// Finite values of every kind: zeros of both signs, subnormals, the extremes, and a spread of bit patterns
/// with NaN and the infinities skipped.
fn any_finite(count: usize) -> Vec<f32> {
    let special = [
        0.0,
        -0.0,
        f32::from_bits(1),
        -f32::from_bits(1),
        f32::from_bits(0x007f_ffff),
        f32::MIN_POSITIVE,
        f32::EPSILON,
        1e-30,
        -1e-30,
        1e30,
        f32::MAX,
        f32::MIN,
        0.1,
        -12.345,
        16_777_217.0,
    ];
    let spread = spread(count)
        .into_iter()
        .map(f32::from_bits)
        .filter(|value| value.is_finite());
    special.into_iter().chain(spread).collect()
}

fn positive_finite(count: usize) -> Vec<f32> {
    any_finite(count)
        .into_iter()
        .map(f32::abs)
        .filter(|value| *value > 0.0)
        .collect()
}

/// Unit quaternions from a spread of axes and angles.
fn rotations(count: usize) -> Vec<Quat> {
    let unit = |bits: u32| bits as f32 / u32::MAX as f32 * 2.0 - 1.0;
    let bits = spread(4 * count);
    let made = bits.as_chunks::<4>().0.iter().filter_map(|&[x, y, z, w]| {
        let axis = Vec3::new(unit(x), unit(y), unit(z));
        let angle = unit(w) * 2.0 * std::f32::consts::PI;
        (axis.length() > 1e-3).then(|| Quat::from_axis_angle(axis.normalize(), angle))
    });
    [
        Quat::IDENTITY,
        Quat::from_xyzw(0.0, 0.0, 0.0, -1.0),
        Quat::from_xyzw(1.0, 0.0, 0.0, 0.0),
    ]
    .into_iter()
    .chain(made)
    .collect()
}

fn bits(values: &[f32]) -> Vec<u32> {
    values.iter().map(|value| value.to_bits()).collect()
}

#[test]
fn every_float_survives_save_and_load_bit_for_bit() {
    const BODIES: usize = 1000;
    let any = any_finite(6 * BODIES + 100);
    let positive = positive_finite(8 * BODIES + 100);
    let rotations = rotations(BODIES + 100);
    let mut any = any.iter().copied().cycle();
    let mut positive = positive.iter().copied().cycle();
    let mut rotations = rotations.iter().copied().cycle();
    let next = |values: &mut dyn Iterator<Item = f32>| {
        Vec3::new(
            values.next().unwrap(),
            values.next().unwrap(),
            values.next().unwrap(),
        )
    };

    let mut state = AuthoredState::new();
    for index in 0..BODIES {
        let shape = if index % 2 == 0 {
            Shape::Ball {
                radius: Metres(positive.next().unwrap()),
            }
        } else {
            Shape::Brick {
                half_extents: BodyMetres(next(&mut positive)),
            }
        };
        let body = Body {
            name: format!("body {index}"),
            shape,
            mass: Kilograms(positive.next().unwrap()),
            position: WorldMetres(next(&mut any)),
            rotation: BodyToWorld(rotations.next().unwrap()),
            velocity: WorldMetresPerSecond(next(&mut any)),
        };
        state.add(body).unwrap();
    }
    let target = state.objects()[0].0;
    state
        .add_input(Input {
            step: 7,
            target,
            action: Action::SetVelocity(WorldMetresPerSecond(next(&mut any))),
        })
        .unwrap();

    let loaded = AuthoredState::load(&state.save().unwrap()).unwrap();
    assert_eq!(loaded.objects().len(), BODIES);
    for ((id, sent), (loaded_id, got)) in state.objects().iter().zip(loaded.objects()) {
        assert_eq!(id, loaded_id);
        let shape_bits = |shape: Shape| match shape {
            Shape::Ball { radius } => bits(&[radius.0]),
            Shape::Brick { half_extents } => bits(&half_extents.0.to_array()),
        };
        assert_eq!(
            shape_bits(sent.shape),
            shape_bits(got.shape),
            "{}",
            sent.name
        );
        assert_eq!(sent.mass.0.to_bits(), got.mass.0.to_bits(), "{}", sent.name);
        assert_eq!(
            bits(&sent.position.0.to_array()),
            bits(&got.position.0.to_array()),
            "{}",
            sent.name
        );
        assert_eq!(
            bits(&sent.rotation.0.to_array()),
            bits(&got.rotation.0.to_array()),
            "{}",
            sent.name
        );
        assert_eq!(
            bits(&sent.velocity.0.to_array()),
            bits(&got.velocity.0.to_array()),
            "{}",
            sent.name
        );
    }
    let [
        Input {
            action: Action::SetVelocity(sent),
            ..
        },
    ] = state.script()
    else {
        panic!("one input")
    };
    let [
        Input {
            action: Action::SetVelocity(got),
            ..
        },
    ] = loaded.script()
    else {
        panic!("one input")
    };
    assert_eq!(bits(&sent.0.to_array()), bits(&got.0.to_array()));
}

/// A valid file of two objects and one input, which most tests below load as it stands or as `file_with`
/// changes it.
const FILE: &str = r#"{
  "format": 1,
  "next_id": 2,
  "objects": [
    { "id": 0, "name": "ball", "shape": { "Ball": { "radius": 0.5 } }, "mass": 50.0,
      "position": [0.0, 0.5, 0.0], "rotation": [0.0, 0.0, 0.0, 1.0], "velocity": [0.0, 0.0, 0.0] },
    { "id": 1, "name": "brick", "shape": { "Brick": { "half_extents": [0.4, 0.25, 0.2] } }, "mass": 10.0,
      "position": [2.0, 0.25, 0.0], "rotation": [0.0, 0.0, 0.0, 1.0], "velocity": [0.0, 0.0, 0.0] }
  ],
  "script": [ { "step": 0, "target": 0, "action": { "SetVelocity": [12.0, 0.0, 0.0] } } ]
}"#;

/// `FILE` with each `from` replaced, once, by its `to`.
fn file_with(changes: &[(&str, &str)]) -> String {
    let mut text = FILE.to_owned();
    for (from, to) in changes {
        assert!(text.contains(from), "the file holds no {from:?}");
        text = text.replacen(from, to, 1);
    }
    text
}

/// The line and message of the shape error loading `text` gives, or what it gave instead.
fn shape_error(text: &str) -> Result<(usize, String), Result<AuthoredState, LoadError>> {
    match AuthoredState::load(text) {
        Err(LoadError::Shape { line, message, .. }) => Ok((line, message)),
        other => Err(other),
    }
}

/// The rule loading `text` finds broken, or what it gave instead.
fn invalid(text: &str) -> Result<Invalid, Result<AuthoredState, LoadError>> {
    match AuthoredState::load(text) {
        Err(LoadError::Invalid(invalid)) => Ok(invalid),
        other => Err(other),
    }
}

#[test]
fn the_base_file_loads() {
    let state = AuthoredState::load(FILE).unwrap();
    assert_eq!(state.objects().len(), 2);
    assert_eq!(state.script().len(), 1);
}

#[test]
fn text_that_is_not_json_is_refused_with_its_line() {
    let (line, message) =
        shape_error(&file_with(&[(r#""next_id": 2,"#, r#""next_id": 2"#)])).unwrap();
    assert_eq!(line, 4, "{message}");
}

#[test]
fn an_unknown_field_is_refused_wherever_it_is() {
    let top = shape_error(&file_with(&[(
        r#""format": 1,"#,
        r#""format": 1, "colour": 3,"#,
    )]))
    .unwrap()
    .1;
    assert!(top.contains("unknown field `colour`"), "{top}");
    let entry = shape_error(&file_with(&[(
        r#""mass": 50.0,"#,
        r#""mass": 50.0, "spin": 1.0,"#,
    )]))
    .unwrap()
    .1;
    assert!(entry.contains("unknown field `spin`"), "{entry}");
    let shape = shape_error(&file_with(&[(
        r#"{ "radius": 0.5 }"#,
        r#"{ "radius": 0.5, "hollow": true }"#,
    )]))
    .unwrap()
    .1;
    assert!(shape.contains("unknown field `hollow`"), "{shape}");
}

#[test]
fn another_format_is_refused_for_its_format_whatever_its_other_fields_hold() {
    let text = file_with(&[
        (r#""format": 1,"#, r#""format": 2,"#),
        (r#""mass": 50.0,"#, r#""mass": 50.0, "spin": 1.0,"#),
    ]);
    assert_eq!(
        AuthoredState::load(&text),
        Err(LoadError::Format { found: 2 })
    );
}

#[test]
fn a_file_with_no_format_is_refused() {
    let message = shape_error(&file_with(&[(r#""format": 1,"#, "")]))
        .unwrap()
        .1;
    assert!(message.contains("missing field `format`"), "{message}");
}

#[test]
fn a_mass_of_zero_is_refused() {
    let refusal = invalid(&file_with(&[(r#""mass": 50.0"#, r#""mass": 0.0"#)])).unwrap();
    assert_eq!(
        refusal,
        Invalid::NotPositive {
            id: ObjectId(0),
            name: "ball".to_owned(),
            field: Field::Mass,
            value: 0.0
        }
    );
}

#[test]
fn a_number_too_large_for_f32_is_refused_as_not_finite() {
    let refusal = invalid(&file_with(&[("[2.0, 0.25, 0.0]", "[1e39, 0.25, 0.0]")])).unwrap();
    assert!(
        matches!(refusal, Invalid::NotFinite { id: ObjectId(1), field: Field::Position, value, .. } if value.is_infinite()),
        "{refusal:?}"
    );
}

#[test]
fn a_rotation_that_is_not_unit_is_refused() {
    let refusal = invalid(&file_with(&[(
        "[0.0, 0.0, 0.0, 1.0]",
        "[0.0, 0.0, 0.0, 2.0]",
    )]))
    .unwrap();
    assert_eq!(
        refusal,
        Invalid::NotUnit {
            id: ObjectId(0),
            name: "ball".to_owned(),
            length: 2.0
        }
    );
}

#[test]
fn two_objects_with_one_id_are_refused() {
    let refusal = invalid(&file_with(&[(r#""id": 1"#, r#""id": 0"#)])).unwrap();
    assert_eq!(refusal, Invalid::RepeatedId(ObjectId(0)));
}

#[test]
fn an_id_not_below_the_next_id_is_refused() {
    let refusal = invalid(&file_with(&[(r#""next_id": 2"#, r#""next_id": 1"#)])).unwrap();
    assert_eq!(
        refusal,
        Invalid::IdNotBelowNext {
            id: ObjectId(1),
            next_id: 1
        }
    );
}

#[test]
fn an_input_whose_target_is_missing_is_refused() {
    let refusal = invalid(&file_with(&[(r#""target": 0"#, r#""target": 7"#)])).unwrap();
    assert_eq!(
        refusal,
        Invalid::MissingTarget {
            index: 0,
            target: ObjectId(7)
        }
    );
}

#[test]
fn set_body_refuses_a_nan_position_and_an_unknown_id_and_changes_nothing() {
    let mut state = AuthoredState::load(FILE).unwrap();
    let before = state.clone();
    let mut body = state.body(ObjectId(0)).unwrap().clone();
    body.position.0.y = f32::NAN;
    let refusal = state.set_body(ObjectId(0), body.clone()).unwrap_err();
    assert!(
        matches!(refusal, Invalid::NotFinite { id: ObjectId(0), field: Field::Position, value, .. } if value.is_nan()),
        "{refusal:?}"
    );
    assert_eq!(state, before);

    body.position.0.y = 1.0;
    assert_eq!(
        state.set_body(ObjectId(9), body),
        Err(Invalid::UnknownObject(ObjectId(9)))
    );
    assert_eq!(state, before);
}

#[test]
fn add_and_add_input_refuse_a_broken_rule_and_change_nothing() {
    let mut state = AuthoredState::load(FILE).unwrap();
    let before = state.clone();
    let mut body = state.body(ObjectId(1)).unwrap().clone();
    body.shape = Shape::Brick {
        half_extents: BodyMetres(Vec3::new(0.4, -0.25, 0.2)),
    };
    assert_eq!(
        state.add(body),
        Err(Invalid::NotPositive {
            id: ObjectId(2),
            name: "brick".to_owned(),
            field: Field::HalfExtents,
            value: -0.25
        })
    );
    assert_eq!(state, before);

    let missing = Input {
        step: 3,
        target: ObjectId(5),
        action: Action::SetVelocity(WorldMetresPerSecond(Vec3::ZERO)),
    };
    assert_eq!(
        state.add_input(missing),
        Err(Invalid::MissingTarget {
            index: 1,
            target: ObjectId(5)
        })
    );
    let infinite = Input {
        step: 3,
        target: ObjectId(1),
        action: Action::SetVelocity(WorldMetresPerSecond(Vec3::new(0.0, f32::INFINITY, 0.0))),
    };
    assert_eq!(
        state.add_input(infinite),
        Err(Invalid::InputNotFinite {
            index: 1,
            value: f32::INFINITY
        })
    );
    assert_eq!(state, before);
}

#[test]
fn add_refuses_once_the_next_id_is_the_largest() {
    let body = AuthoredState::load(FILE)
        .unwrap()
        .body(ObjectId(1))
        .unwrap()
        .clone();

    let mut full = AuthoredState::load(&file_with(&[(
        r#""next_id": 2"#,
        r#""next_id": 4294967295"#,
    )]))
    .unwrap();
    let before = full.clone();
    assert_eq!(full.add(body.clone()), Err(Invalid::NoIdLeft));
    assert_eq!(full, before);

    let mut one_left = AuthoredState::load(&file_with(&[(
        r#""next_id": 2"#,
        r#""next_id": 4294967294"#,
    )]))
    .unwrap();
    assert_eq!(one_left.add(body.clone()), Ok(ObjectId(u32::MAX - 1)));
    let after = one_left.clone();
    assert_eq!(one_left.add(body), Err(Invalid::NoIdLeft));
    assert_eq!(one_left, after);
    let saved = one_left.save().unwrap();
    assert_eq!(AuthoredState::load(&saved).unwrap(), one_left);
}

#[test]
fn each_refusal_says_what_and_why() {
    let refusal = invalid(&file_with(&[(r#""mass": 50.0"#, r#""mass": 0.0"#)])).unwrap();
    assert_eq!(
        refusal.to_string(),
        r#"object 0 ("ball"): its mass holds 0, which is not above zero"#
    );
    let format = file_with(&[(r#""format": 1,"#, r#""format": 3,"#)]);
    let message = AuthoredState::load(&format).unwrap_err().to_string();
    assert!(message.contains("format 3"), "{message}");
}

/// `FILE` as `save` writes it.
const SAVED: &str = r#"{
  "format": 1,
  "next_id": 2,
  "objects": [
    {
      "id": 0,
      "name": "ball",
      "shape": {
        "Ball": {
          "radius": 0.5
        }
      },
      "mass": 50.0,
      "position": [
        0.0,
        0.5,
        0.0
      ],
      "rotation": [
        0.0,
        0.0,
        0.0,
        1.0
      ],
      "velocity": [
        0.0,
        0.0,
        0.0
      ]
    },
    {
      "id": 1,
      "name": "brick",
      "shape": {
        "Brick": {
          "half_extents": [
            0.4,
            0.25,
            0.2
          ]
        }
      },
      "mass": 10.0,
      "position": [
        2.0,
        0.25,
        0.0
      ],
      "rotation": [
        0.0,
        0.0,
        0.0,
        1.0
      ],
      "velocity": [
        0.0,
        0.0,
        0.0
      ]
    }
  ],
  "script": [
    {
      "step": 0,
      "target": 0,
      "action": {
        "SetVelocity": [
          12.0,
          0.0,
          0.0
        ]
      }
    }
  ]
}"#;

#[test]
fn the_base_file_saves_to_its_pinned_text() {
    let saved = AuthoredState::load(FILE).unwrap().save().unwrap();
    assert_eq!(saved, SAVED);
    assert_eq!(AuthoredState::load(SAVED).unwrap().save().unwrap(), SAVED);
}

#[test]
fn fields_given_by_position_are_refused_wherever_they_are() {
    let file = shape_error("[1, 2, [], []]").unwrap();
    let entry = shape_error(&file_with(&[
        (
            r#"{ "id": 1, "name": "brick", "shape": { "Brick": { "half_extents": [0.4, 0.25, 0.2] } }, "mass": 10.0,"#,
            r#"[1, "brick", { "Brick": { "half_extents": [0.4, 0.25, 0.2] } }, 10.0,"#,
        ),
        (
            r#""position": [2.0, 0.25, 0.0], "rotation": [0.0, 0.0, 0.0, 1.0], "velocity": [0.0, 0.0, 0.0] }"#,
            "[2.0, 0.25, 0.0], [0.0, 0.0, 0.0, 1.0], [0.0, 0.0, 0.0]]",
        ),
    ]))
    .unwrap();
    let shape = shape_error(&file_with(&[(r#"{ "radius": 0.5 }"#, "[0.5]")])).unwrap();
    let input = shape_error(&file_with(&[(
        r#"{ "step": 0, "target": 0, "action": { "SetVelocity": [12.0, 0.0, 0.0] } }"#,
        r#"[0, 1, { "SetVelocity": [12.0, 0.0, 0.0] }]"#,
    )]))
    .unwrap();
    for ((line, message), expected_line) in [(file, 1), (entry, 7), (shape, 5), (input, 10)] {
        assert_eq!(line, expected_line, "{message}");
        assert!(message.contains("expected a JSON object"), "{message}");
    }
}

#[test]
fn empty_text_is_refused_where_the_reader_stopped() {
    match AuthoredState::load("") {
        Err(LoadError::Shape {
            line,
            column,
            message,
        }) => {
            assert_eq!((line, column), (1, 0), "{message}");
        }
        other => panic!("expected a shape error, got {other:?}"),
    }
}
