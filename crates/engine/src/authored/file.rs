//! The file an [`AuthoredState`] is saved to and loaded from: JSON, in the shape of the private wire types
//! below, which no other type of the crate shares, so a state made from data always passes through
//! [`validate`].
//!
//! Its design is in `docs/design/editor.md`.

use std::fmt;
use std::marker::PhantomData;

use glam::{Quat, Vec3};
use serde::de::value::MapAccessDeserializer;
use serde::de::{MapAccess, Visitor};
use serde::{Deserialize, Deserializer, Serialize, Serializer};

use super::{
    Action, AuthoredState, Body, Input, Invalid, Joint, JointTo, ObjectId, Shape, validate,
};
use crate::units::{BodyMetres, BodyToWorld, Kilograms, Metres, WorldMetres, WorldMetresPerSecond};

/// The one format this build reads and writes.
const FORMAT: u64 = 2;

/// Why [`AuthoredState::save`] failed.
#[derive(Debug)]
pub struct SaveError(serde_json::Error);

impl fmt::Display for SaveError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            f,
            "the authored state could not be written as JSON: {}",
            self.0
        )
    }
}

impl std::error::Error for SaveError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        Some(&self.0)
    }
}

/// Why [`AuthoredState::load`] refused a text.
#[derive(Clone, Debug, PartialEq)]
pub enum LoadError {
    /// The text is not JSON, or does not fit the file's shape: a field missing, misspelt or of the wrong type.
    Shape {
        /// The line the reader stopped at, from 1.
        line: usize,
        /// The column the reader stopped at: a line's first character is in column 1, and an error found
        /// before a line's first character, as in empty text, is in column 0.
        column: usize,
        /// The reader's message, which also gives the line and column.
        message: String,
    },
    /// The file's `format` is not the one this build reads.
    Format {
        /// The format the file gives.
        found: u64,
    },
    /// The file fits the shape, but the state it holds breaks a rule.
    Invalid(Invalid),
}

impl From<serde_json::Error> for LoadError {
    fn from(error: serde_json::Error) -> Self {
        Self::Shape {
            line: error.line(),
            column: error.column(),
            message: error.to_string(),
        }
    }
}

impl fmt::Display for LoadError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Shape { message, .. } => {
                write!(f, "the text is not an authored state's file: {message}")
            }
            Self::Format { found } => {
                write!(
                    f,
                    "the file is in format {found}, and this build reads format {FORMAT} only"
                )
            }
            Self::Invalid(invalid) => write!(f, "the file's state is not valid: {invalid}"),
        }
    }
}

impl std::error::Error for LoadError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            Self::Invalid(invalid) => Some(invalid),
            Self::Shape { .. } | Self::Format { .. } => None,
        }
    }
}

/// A struct read from a JSON object alone. serde's derived `Deserialize` also takes a struct's fields from
/// an array, by position, so a file could otherwise leave out every key and still load.
///
/// It is written exactly as the struct it holds.
struct Keyed<T>(T);

impl<T: Serialize> Serialize for Keyed<T> {
    fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        self.0.serialize(serializer)
    }
}

impl<'de, T: Deserialize<'de>> Deserialize<'de> for Keyed<T> {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        deserializer.deserialize_map(KeyedVisitor(PhantomData))
    }
}

/// Takes a map and nothing else, so anything but a JSON object is refused as the wrong type.
struct KeyedVisitor<T>(PhantomData<T>);

impl<'de, T: Deserialize<'de>> Visitor<'de> for KeyedVisitor<T> {
    type Value = Keyed<T>;

    fn expecting(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("a JSON object")
    }

    fn visit_map<A: MapAccess<'de>>(self, map: A) -> Result<Keyed<T>, A::Error> {
        T::deserialize(MapAccessDeserializer::new(map)).map(Keyed)
    }
}

/// The format alone, read before the rest of the file. The text must still be one JSON object, with nothing
/// after it, holding one `format` written as an integer that fits a `u64`; every other field is ignored. So a
/// text that passes this and gives another format is refused for its format, whatever its other fields hold,
/// and a text that fails it is refused as [`LoadError::Shape`].
#[derive(Deserialize)]
struct Probe {
    format: u64,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct WireFile {
    format: u64,
    next_id: u32,
    substeps: u32,
    objects: Vec<Keyed<WireObject>>,
    script: Vec<Keyed<WireInput>>,
    joints: Vec<Keyed<WireJoint>>,
}

/// One object entry: its id beside its body's fields, flat, since serde's `flatten` does not work together
/// with `deny_unknown_fields`.
#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct WireObject {
    id: u32,
    name: String,
    shape: WireShape,
    mass: f32,
    position: Vec3,
    rotation: Quat,
    velocity: Vec3,
}

/// Each variant holds a struct, not the fields themselves, so that its fields are read through [`Keyed`].
#[derive(Serialize, Deserialize)]
enum WireShape {
    Ball(Keyed<WireBall>),
    Brick(Keyed<WireBrick>),
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct WireBall {
    radius: f32,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct WireBrick {
    half_extents: Vec3,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct WireInput {
    step: u64,
    target: u32,
    action: WireAction,
}

#[derive(Serialize, Deserialize)]
enum WireAction {
    SetVelocity(Vec3),
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct WireJoint {
    a: u32,
    anchor_a: Vec3,
    to: WireJointTo,
}

/// The body variant holds a struct, as [`WireShape`]'s do, so that its fields are read through [`Keyed`].
#[derive(Serialize, Deserialize)]
enum WireJointTo {
    Body(Keyed<WireJointBody>),
    World(Vec3),
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct WireJointBody {
    id: u32,
    anchor: Vec3,
}

impl AuthoredState {
    /// The state as the text of its file: pretty JSON, the same text for the same state.
    ///
    /// The engine writes no file: the caller does, with the text this returns.
    ///
    /// # Errors
    ///
    /// [`SaveError`] if `serde_json` fails to write the state, which these types give it no cause to.
    pub fn save(&self) -> Result<String, SaveError> {
        let file = WireFile {
            format: FORMAT,
            next_id: self.next_id,
            substeps: self.substeps,
            objects: self
                .objects
                .iter()
                .map(|(id, body)| Keyed(wire_object(*id, body)))
                .collect(),
            script: self
                .script
                .iter()
                .map(|input| Keyed(wire_input(input)))
                .collect(),
            joints: self
                .joints
                .iter()
                .map(|joint| Keyed(wire_joint(joint)))
                .collect(),
        };
        serde_json::to_string_pretty(&file).map_err(SaveError)
    }

    /// The state a file's text holds. The engine reads no file: the caller does, and passes its text.
    ///
    /// # Errors
    ///
    /// [`LoadError::Shape`] when the text is not JSON or does not fit the file's shape,
    /// [`LoadError::Format`] when its format is not 2, and [`LoadError::Invalid`] when the state breaks a rule.
    pub fn load(text: &str) -> Result<Self, LoadError> {
        let Keyed(probe): Keyed<Probe> = serde_json::from_str(text)?;
        if probe.format != FORMAT {
            return Err(LoadError::Format {
                found: probe.format,
            });
        }
        let Keyed(file): Keyed<WireFile> = serde_json::from_str(text)?;
        let objects: Vec<(ObjectId, Body)> = file.objects.into_iter().map(body_of).collect();
        let script: Vec<Input> = file.script.into_iter().map(input_of).collect();
        let joints: Vec<Joint> = file.joints.into_iter().map(joint_of).collect();
        validate(&objects, &script, &joints, file.substeps, file.next_id)
            .map_err(LoadError::Invalid)?;
        Ok(Self {
            objects,
            script,
            next_id: file.next_id,
            joints,
            substeps: file.substeps,
        })
    }
}

fn wire_object(id: ObjectId, body: &Body) -> WireObject {
    WireObject {
        id: id.0,
        name: body.name.clone(),
        shape: match body.shape {
            Shape::Ball { radius } => WireShape::Ball(Keyed(WireBall { radius: radius.0 })),
            Shape::Brick { half_extents } => WireShape::Brick(Keyed(WireBrick {
                half_extents: half_extents.0,
            })),
        },
        mass: body.mass.0,
        position: body.position.0,
        rotation: body.rotation.0,
        velocity: body.velocity.0,
    }
}

fn wire_input(input: &Input) -> WireInput {
    WireInput {
        step: input.step,
        target: input.target.0,
        action: match input.action {
            Action::SetVelocity(velocity) => WireAction::SetVelocity(velocity.0),
        },
    }
}

fn body_of(Keyed(object): Keyed<WireObject>) -> (ObjectId, Body) {
    let shape = match object.shape {
        WireShape::Ball(Keyed(WireBall { radius })) => Shape::Ball {
            radius: Metres(radius),
        },
        WireShape::Brick(Keyed(WireBrick { half_extents })) => Shape::Brick {
            half_extents: BodyMetres(half_extents),
        },
    };
    let body = Body {
        name: object.name,
        shape,
        mass: Kilograms(object.mass),
        position: WorldMetres(object.position),
        rotation: BodyToWorld(object.rotation),
        velocity: WorldMetresPerSecond(object.velocity),
    };
    (ObjectId(object.id), body)
}

fn input_of(Keyed(input): Keyed<WireInput>) -> Input {
    let action = match input.action {
        WireAction::SetVelocity(velocity) => Action::SetVelocity(WorldMetresPerSecond(velocity)),
    };
    Input {
        step: input.step,
        target: ObjectId(input.target),
        action,
    }
}

fn wire_joint(joint: &Joint) -> WireJoint {
    WireJoint {
        a: joint.a.0,
        anchor_a: joint.anchor_a.0,
        to: match joint.to {
            JointTo::Body { id, anchor } => WireJointTo::Body(Keyed(WireJointBody {
                id: id.0,
                anchor: anchor.0,
            })),
            JointTo::World(point) => WireJointTo::World(point.0),
        },
    }
}

fn joint_of(Keyed(joint): Keyed<WireJoint>) -> Joint {
    Joint {
        a: ObjectId(joint.a),
        anchor_a: BodyMetres(joint.anchor_a),
        to: match joint.to {
            WireJointTo::Body(Keyed(WireJointBody { id, anchor })) => JointTo::Body {
                id: ObjectId(id),
                anchor: BodyMetres(anchor),
            },
            WireJointTo::World(point) => JointTo::World(WorldMetres(point)),
        },
    }
}
