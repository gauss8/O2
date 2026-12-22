//! The authored state: what the editor edits and a file holds, and the one owner of a run's starting state.
//!
//! Its design is in `docs/design/editor.md`.

mod file;
mod scenes;

use std::collections::BTreeSet;
use std::fmt;

use glam::{Quat, Vec3};
use serde::{Deserialize, Serialize};

use crate::units::{BodyMetres, BodyToWorld, Kilograms, Metres, WorldMetres, WorldMetresPerSecond};

pub use file::{LoadError, SaveError};
pub use scenes::{MAX_SCENE_OBJECTS, SceneError};

/// The most substeps a step of a run may be cut into.
pub const MAX_SUBSTEPS: u32 = 256;

/// The substeps a step of a run is cut into where no scene sets its own: [`AuthoredState::new`] and
/// [`AuthoredState::tower_fall`] hold it.
pub const DEFAULT_SUBSTEPS: u32 = 8;

/// How far a rotation's length may be from 1 and still count as a unit quaternion.
const UNIT_TOLERANCE: f32 = 1e-4;

/// The name of one object in an [`AuthoredState`], and of its body in every run started from it.
///
/// An id is handed out once, by [`AuthoredState::add`] or [`AuthoredState::duplicate`], and never reused, so an
/// id held across edits names the same object or none. It is written as its bare number.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
#[serde(transparent)]
pub struct ObjectId(pub u32);

impl fmt::Display for ObjectId {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.0)
    }
}

/// A body's shape, centred on its position.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Shape {
    /// A sphere.
    Ball {
        /// Above zero.
        radius: Metres,
    },
    /// A box.
    Brick {
        /// Half the box's size along each of the body's axes, each above zero.
        half_extents: BodyMetres,
    },
}

/// One object of the authored state, as it stands before a run starts.
#[derive(Clone, Debug, PartialEq)]
pub struct Body {
    /// Any text; two objects may share one.
    pub name: String,
    /// The body's shape.
    pub shape: Shape,
    /// Above zero.
    pub mass: Kilograms,
    /// The centre.
    pub position: WorldMetres,
    /// The body's rotation.
    pub rotation: BodyToWorld,
    /// The body's velocity.
    pub velocity: WorldMetresPerSecond,
}

/// What a scripted input does to its target.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Action {
    /// Sets the target's velocity, in metres per second.
    SetVelocity(WorldMetresPerSecond),
}

/// One scripted input: at a step of the run, an action on one object.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Input {
    /// The step of the run the input applies at, counted from 0.
    pub step: u64,
    /// The object it acts on, which must exist.
    pub target: ObjectId,
    /// What it does.
    pub action: Action,
}

/// What the far end of a [`Joint`] is held to.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum JointTo {
    /// A point of another object.
    Body {
        /// The object, which must exist and must not be the joint's own [`Joint::a`].
        id: ObjectId,
        /// The point, from the object's centre along its own axes.
        anchor: BodyMetres,
    },
    /// A point of the world, which does not move.
    World(WorldMetres),
}

/// A ball joint: it holds a point of one object to a point of another object or of the world, and leaves
/// rotation free. Two objects a joint holds together do not collide with each other.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Joint {
    /// The object it holds, which must exist.
    pub a: ObjectId,
    /// The held point of `a`, from its centre along its own axes.
    pub anchor_a: BodyMetres,
    /// What that point is held to.
    pub to: JointTo,
}

/// A field of a [`Body`] that a refusal names.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Field {
    /// A ball's radius.
    Radius,
    /// A brick's half extents.
    HalfExtents,
    /// [`Body::mass`].
    Mass,
    /// [`Body::position`].
    Position,
    /// [`Body::rotation`].
    Rotation,
    /// [`Body::velocity`].
    Velocity,
}

impl fmt::Display for Field {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            Self::Radius => "radius",
            Self::HalfExtents => "half_extents",
            Self::Mass => "mass",
            Self::Position => "position",
            Self::Rotation => "rotation",
            Self::Velocity => "velocity",
        })
    }
}

/// Why an [`AuthoredState`] refused a change or a file.
///
/// [`Invalid::UnknownObject`], [`Invalid::NoLaunch`] and [`Invalid::NoIdLeft`] refuse a change the state cannot
/// make. Each other variant is a rule every state keeps, which the change or the file breaks.
#[derive(Clone, Debug, PartialEq)]
pub enum Invalid {
    /// A field of an object holds a NaN or an infinity.
    NotFinite {
        /// The object.
        id: ObjectId,
        /// The object's name.
        name: String,
        /// The field.
        field: Field,
        /// The value found.
        value: f32,
    },
    /// A radius, half extent or mass is not above zero.
    NotPositive {
        /// The object.
        id: ObjectId,
        /// The object's name.
        name: String,
        /// The field.
        field: Field,
        /// The value found.
        value: f32,
    },
    /// A rotation's length is not 1, within 1e-4.
    NotUnit {
        /// The object.
        id: ObjectId,
        /// The object's name.
        name: String,
        /// The rotation's length.
        length: f32,
    },
    /// An input's action holds a NaN or an infinity.
    InputNotFinite {
        /// The input's place in the script, from 0.
        index: usize,
        /// The value found.
        value: f32,
    },
    /// The id names no object.
    UnknownObject(ObjectId),
    /// The object has no launch to set: no input sets its velocity at step 0.
    NoLaunch(ObjectId),
    /// Two objects share the id.
    RepeatedId(ObjectId),
    /// An object's id is not below the state's next id.
    IdNotBelowNext {
        /// The object's id.
        id: ObjectId,
        /// The state's next id.
        next_id: u32,
    },
    /// The next id is `u32::MAX`, so no object can be added: every object's id is below the next id, and no
    /// `u32` is above `u32::MAX`.
    NoIdLeft,
    /// An input's target is not an object of the state.
    MissingTarget {
        /// The input's place in the script, from 0.
        index: usize,
        /// The target it names.
        target: ObjectId,
    },
    /// An end of a joint is not an object of the state.
    JointMissingEnd {
        /// The joint's place in the list of joints, from 0.
        index: usize,
        /// The object the end names.
        end: ObjectId,
    },
    /// Both ends of a joint are one object.
    JointOneObject {
        /// The joint's place in the list of joints, from 0.
        index: usize,
        /// The object.
        id: ObjectId,
    },
    /// An anchor of a joint holds a NaN or an infinity.
    JointNotFinite {
        /// The joint's place in the list of joints, from 0.
        index: usize,
        /// The value found.
        value: f32,
    },
    /// The substep count is not from 1 to [`MAX_SUBSTEPS`].
    SubstepsOutOfRange {
        /// The count given.
        substeps: u32,
    },
}

impl fmt::Display for Invalid {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::NotFinite {
                id,
                name,
                field,
                value,
            } => {
                write!(
                    f,
                    "object {id} ({name:?}): its {field} holds {value}, which is not finite"
                )
            }
            Self::NotPositive {
                id,
                name,
                field,
                value,
            } => {
                write!(
                    f,
                    "object {id} ({name:?}): its {field} holds {value}, which is not above zero"
                )
            }
            Self::NotUnit { id, name, length } => write!(
                f,
                "object {id} ({name:?}): its rotation has length {length}, which is not 1 within {UNIT_TOLERANCE}"
            ),
            Self::InputNotFinite { index, value } => {
                write!(
                    f,
                    "input {index}: its action holds {value}, which is not finite"
                )
            }
            Self::UnknownObject(id) => write!(f, "no object has id {id}"),
            Self::NoLaunch(id) => write!(
                f,
                "object {id} has no launch: no input sets its velocity at step 0"
            ),
            Self::RepeatedId(id) => {
                write!(f, "two objects have id {id}, and an id names one object")
            }
            Self::IdNotBelowNext { id, next_id } => write!(
                f,
                "object {id} is not below the next id, {next_id}, so that id could be handed out again"
            ),
            Self::NoIdLeft => write!(
                f,
                "the next object id is {}, the largest there is, so no object can be added",
                u32::MAX
            ),
            Self::MissingTarget { index, target } => {
                write!(
                    f,
                    "input {index} targets object {target}, which does not exist"
                )
            }
            Self::JointMissingEnd { index, end } => {
                write!(f, "joint {index} holds object {end}, which does not exist")
            }
            Self::JointOneObject { index, id } => write!(
                f,
                "joint {index} holds object {id} to itself, and a joint's two ends differ"
            ),
            Self::JointNotFinite { index, value } => {
                write!(
                    f,
                    "joint {index}: an anchor holds {value}, which is not finite"
                )
            }
            Self::SubstepsOutOfRange { substeps } => {
                write!(f, "{substeps} substeps is not from 1 to {MAX_SUBSTEPS}")
            }
        }
    }
}

impl std::error::Error for Invalid {}

/// What [`AuthoredState::remove`] took out of a state.
#[derive(Clone, Debug, PartialEq)]
pub struct Removed {
    /// The object's body.
    pub body: Body,
    /// The place the object had in the state's order, counted from 0.
    pub index: usize,
    /// The scripted inputs that targeted the object, in script order.
    pub inputs: Vec<Input>,
    /// The joints that had an end on the object, in the order of the state's list.
    pub joints: Vec<Joint>,
}

/// The starting state of a run: its objects, its scripted inputs, its joints and its substep count.
///
/// It is the one owner of that state, and every value of it is valid: each change is checked, and a refused
/// change leaves the state as it was. A run is made from it with [`AuthoredState::start`], and no
/// change to a run reaches it.
#[derive(Clone, Debug, PartialEq)]
pub struct AuthoredState {
    objects: Vec<(ObjectId, Body)>,
    script: Vec<Input>,
    /// Every object's id is below it. [`AuthoredState::add`] and [`AuthoredState::duplicate`] give it to the
    /// object they add, and refuse when it is `u32::MAX`.
    next_id: u32,
    joints: Vec<Joint>,
    /// From 1 to [`MAX_SUBSTEPS`].
    substeps: u32,
}

impl Default for AuthoredState {
    fn default() -> Self {
        Self::new()
    }
}

impl AuthoredState {
    /// An empty state: no objects, no inputs, no joints, and [`DEFAULT_SUBSTEPS`] substeps.
    #[must_use]
    pub const fn new() -> Self {
        Self {
            objects: Vec::new(),
            script: Vec::new(),
            next_id: 0,
            joints: Vec::new(),
            substeps: DEFAULT_SUBSTEPS,
        }
    }

    /// Adds an object after the others and returns its id, one never handed out before.
    ///
    /// # Errors
    ///
    /// [`Invalid::NoIdLeft`] when the next id is `u32::MAX`, or the rule of [`Invalid`] the body breaks. The
    /// state is then unchanged.
    pub fn add(&mut self, body: Body) -> Result<ObjectId, Invalid> {
        let id = ObjectId(self.next_id);
        let next_id = self.next_id.checked_add(1).ok_or(Invalid::NoIdLeft)?;
        self.objects.push((id, body));
        if let Err(refusal) = self.check_with(&self.script, &self.joints, next_id) {
            self.objects.pop();
            return Err(refusal);
        }
        self.next_id = next_id;
        Ok(id)
    }

    /// Replaces the body of one object whole. To change one field, clone the body, change it and set it back.
    ///
    /// # Errors
    ///
    /// [`Invalid::UnknownObject`] when `id` names no object, or the rule of [`Invalid`] the body breaks. The
    /// state is then unchanged.
    pub fn set_body(&mut self, id: ObjectId, body: Body) -> Result<(), Invalid> {
        let index = self.index_of(id)?;
        let old = std::mem::replace(&mut self.objects[index].1, body);
        if let Err(refusal) = self.check_with(&self.script, &self.joints, self.next_id) {
            self.objects[index].1 = old;
            return Err(refusal);
        }
        Ok(())
    }

    /// Takes one object out of the state, with every scripted input that targets it and every joint with an
    /// end on it. The other objects keep their order, and the id is never handed out again.
    ///
    /// # Errors
    ///
    /// [`Invalid::UnknownObject`] when `id` names no object. The state is then unchanged.
    pub fn remove(&mut self, id: ObjectId) -> Result<Removed, Invalid> {
        let index = self.index_of(id)?;
        let (kept, inputs): (Vec<Input>, Vec<Input>) = self
            .script
            .iter()
            .copied()
            .partition(|input| input.target != id);
        let (kept_joints, joints): (Vec<Joint>, Vec<Joint>) =
            self.joints.iter().copied().partition(|joint| {
                joint.a != id && !matches!(joint.to, JointTo::Body { id: other, .. } if other == id)
            });
        let (_, body) = self.objects.remove(index);
        if let Err(refusal) = self.check_with(&kept, &kept_joints, self.next_id) {
            self.objects.insert(index, (id, body));
            return Err(refusal);
        }
        self.script = kept;
        self.joints = kept_joints;
        Ok(Removed {
            body,
            index,
            inputs,
            joints,
        })
    }

    /// Moves one object to `index` in the state's order, counted from 0, the others keeping their relative
    /// order. An `index` past the last place is the last place.
    ///
    /// # Errors
    ///
    /// [`Invalid::UnknownObject`] when `id` names no object. The state is then unchanged.
    pub fn place(&mut self, id: ObjectId, index: usize) -> Result<(), Invalid> {
        let from = self.index_of(id)?;
        // The state holds the object at `from`, so it has a last place.
        let to = index.min(self.objects.len() - 1);
        self.shift(from, to);
        if let Err(refusal) = self.check_with(&self.script, &self.joints, self.next_id) {
            self.shift(to, from);
            return Err(refusal);
        }
        Ok(())
    }

    /// Adds a copy of one object's body, name included, right after the object, and returns the copy's id, one
    /// never handed out before. No scripted input and no joint is copied.
    ///
    /// # Errors
    ///
    /// [`Invalid::UnknownObject`] when `id` names no object, or [`Invalid::NoIdLeft`] when the next id is
    /// `u32::MAX`. The state is then unchanged.
    pub fn duplicate(&mut self, id: ObjectId) -> Result<ObjectId, Invalid> {
        let index = self.index_of(id)?;
        let copy = ObjectId(self.next_id);
        let next_id = self.next_id.checked_add(1).ok_or(Invalid::NoIdLeft)?;
        let body = self.objects[index].1.clone();
        self.objects.insert(index + 1, (copy, body));
        if let Err(refusal) = self.check_with(&self.script, &self.joints, next_id) {
            self.objects.remove(index + 1);
            return Err(refusal);
        }
        self.next_id = next_id;
        Ok(copy)
    }

    /// Adds an input after the others in the script.
    ///
    /// # Errors
    ///
    /// [`Invalid::MissingTarget`] when its target is not an object of the state, or
    /// [`Invalid::InputNotFinite`]. The state is then unchanged.
    pub fn add_input(&mut self, input: Input) -> Result<(), Invalid> {
        self.script.push(input);
        if let Err(refusal) = self.check_with(&self.script, &self.joints, self.next_id) {
            self.script.pop();
            return Err(refusal);
        }
        Ok(())
    }

    /// Sets the launch of one object, in the input [`AuthoredState::launch`] reads. No other input changes, and
    /// none is added.
    ///
    /// # Errors
    ///
    /// [`Invalid::UnknownObject`] when `id` names no object, [`Invalid::NoLaunch`] when the object has no launch,
    /// or [`Invalid::InputNotFinite`]. The state is then unchanged.
    pub fn set_launch(
        &mut self,
        id: ObjectId,
        velocity: WorldMetresPerSecond,
    ) -> Result<(), Invalid> {
        self.index_of(id)?;
        let index = self.launch_index(id).ok_or(Invalid::NoLaunch(id))?;
        let launch = Action::SetVelocity(velocity);
        let old = std::mem::replace(&mut self.script[index].action, launch);
        if let Err(refusal) = self.check_with(&self.script, &self.joints, self.next_id) {
            self.script[index].action = old;
            return Err(refusal);
        }
        Ok(())
    }

    /// Adds a joint after the others in the list of joints.
    ///
    /// # Errors
    ///
    /// [`Invalid::JointMissingEnd`] when an end is not an object of the state, [`Invalid::JointOneObject`]
    /// when both ends are one object, or [`Invalid::JointNotFinite`]. The state is then unchanged.
    pub fn add_joint(&mut self, joint: Joint) -> Result<(), Invalid> {
        self.joints.push(joint);
        if let Err(refusal) = self.check_with(&self.script, &self.joints, self.next_id) {
            self.joints.pop();
            return Err(refusal);
        }
        Ok(())
    }

    /// Sets the substeps each step of a run is cut into.
    ///
    /// # Errors
    ///
    /// [`Invalid::SubstepsOutOfRange`] when `substeps` is not from 1 to [`MAX_SUBSTEPS`]. The state is then
    /// unchanged.
    pub fn set_substeps(&mut self, substeps: u32) -> Result<(), Invalid> {
        validate_substeps(substeps)?;
        self.substeps = substeps;
        Ok(())
    }

    /// The body of the object `id` names, if one does.
    #[must_use]
    pub fn body(&self, id: ObjectId) -> Option<&Body> {
        self.objects
            .iter()
            .find(|(held, _)| *held == id)
            .map(|(_, body)| body)
    }

    /// Every object, in the state's order, which save and load keep.
    #[must_use]
    pub fn objects(&self) -> &[(ObjectId, Body)] {
        &self.objects
    }

    /// The scripted inputs, in the order they were added.
    #[must_use]
    pub fn script(&self) -> &[Input] {
        &self.script
    }

    /// The launch of the object `id` names: the velocity the script sets it to at step 0, by the last input that
    /// does, since a later input of a step stands over an earlier one. `None` where no input does, or no object
    /// has the id.
    #[must_use]
    pub fn launch(&self, id: ObjectId) -> Option<WorldMetresPerSecond> {
        let Action::SetVelocity(velocity) = self.script[self.launch_index(id)?].action;
        Some(velocity)
    }

    /// The joints, in the order they were added.
    #[must_use]
    pub fn joints(&self) -> &[Joint] {
        &self.joints
    }

    /// The substeps each step of a run is cut into, from 1 to [`MAX_SUBSTEPS`].
    #[must_use]
    pub const fn substeps(&self) -> u32 {
        self.substeps
    }

    /// Checks the state's objects, as they stand, with the script, joints and next id given.
    fn check_with(&self, script: &[Input], joints: &[Joint], next_id: u32) -> Result<(), Invalid> {
        validate(&self.objects, script, joints, self.substeps, next_id)
    }

    /// The place in the script of the input that gives the object `id` names its launch.
    fn launch_index(&self, id: ObjectId) -> Option<usize> {
        self.script.iter().rposition(|input| {
            input.step == 0 && input.target == id && matches!(input.action, Action::SetVelocity(_))
        })
    }

    /// The place in the state's order of the object `id` names.
    fn index_of(&self, id: ObjectId) -> Result<usize, Invalid> {
        self.objects
            .iter()
            .position(|(held, _)| *held == id)
            .ok_or(Invalid::UnknownObject(id))
    }

    /// Moves the object at `from` to `to`, the others keeping their relative order.
    fn shift(&mut self, from: usize, to: usize) {
        if from <= to {
            self.objects[from..=to].rotate_left(1);
        } else {
            self.objects[to..=from].rotate_right(1);
        }
    }

    /// Tower fall, the first scene of `docs/design/physics-goal.md`: a brick tower standing on the ground and
    /// a heavy ball at rest beside it, whose scripted input sets its velocity toward the tower's base.
    ///
    /// The ground is the plane y = 0. The tower is 8 rows laid along x from -1.2 to 1.2 m, the bottom row on
    /// the ground, of whole bricks 0.8 x 0.5 x 0.4 m and 10 kg and half bricks 0.4 x 0.5 x 0.4 m and 5 kg.
    /// Rows 0, 2, 4 and 6 are 3 whole bricks; rows 1, 3, 5 and 7 are a half brick at each end and 2 whole
    /// bricks between, so every brick's centre lies over the row under it. A brick is named
    /// `brick r{row} c{column}`, its column counted from 0 along +x in its own row. The ball, id 0 and named
    /// `ball`, is 0.25 m in radius and 200 kg, resting on the ground in line with the tower's middle in z, its
    /// centre 5 m from the tower's nearest face along -x. The bricks follow it, row by row from the bottom and
    /// each row from -x to +x, with ids from 1. The script's one input sets the ball's velocity at step 0 to
    /// 12 m/s along +x. It has no joint, and [`DEFAULT_SUBSTEPS`] substeps.
    #[must_use]
    pub fn tower_fall() -> Self {
        const ROWS: u8 = 8;
        const BRICK_HALF: Vec3 = Vec3::new(0.4, 0.25, 0.2);
        const HALF_BRICK_HALF: Vec3 = Vec3::new(0.2, 0.25, 0.2);
        const BRICK_MASS: f32 = 10.0;
        const HALF_BRICK_MASS: f32 = 5.0;
        const BALL_RADIUS: f32 = 0.25;
        const BALL_MASS: f32 = 200.0;
        const GAP: f32 = 5.0;
        const BALL_SPEED: f32 = 12.0;

        // Each row's bricks from -x to +x: the centre's x in whole brick lengths, the half extents and the
        // mass. Both kinds of row span -1.5 to 1.5 brick lengths.
        let whole = (BRICK_HALF, BRICK_MASS);
        let half = (HALF_BRICK_HALF, HALF_BRICK_MASS);
        let even_row = [(-1.0, whole), (0.0, whole), (1.0, whole)];
        let odd_row = [(-1.25, half), (-0.5, whole), (0.5, whole), (1.25, half)];

        let brick_width = 2.0 * BRICK_HALF.x;
        let nearest_face = -1.5 * brick_width;

        let ball = ObjectId(0);
        let mut objects = vec![(
            ball,
            Body {
                name: "ball".to_owned(),
                shape: Shape::Ball {
                    radius: Metres(BALL_RADIUS),
                },
                mass: Kilograms(BALL_MASS),
                position: WorldMetres(Vec3::new(nearest_face - GAP, BALL_RADIUS, 0.0)),
                rotation: BodyToWorld(Quat::IDENTITY),
                velocity: WorldMetresPerSecond(Vec3::ZERO),
            },
        )];
        let mut next_id = 1;
        for row in 0..ROWS {
            let bricks: &[(f32, (Vec3, f32))] = if row % 2 == 1 { &odd_row } else { &even_row };
            let y = BRICK_HALF.y * (2.0 * f32::from(row) + 1.0);
            for (column, &(centre, (half_extents, mass))) in bricks.iter().enumerate() {
                let x = centre * brick_width;
                objects.push((
                    ObjectId(next_id),
                    Body {
                        name: format!("brick r{row} c{column}"),
                        shape: Shape::Brick {
                            half_extents: BodyMetres(half_extents),
                        },
                        mass: Kilograms(mass),
                        position: WorldMetres(Vec3::new(x, y, 0.0)),
                        rotation: BodyToWorld(Quat::IDENTITY),
                        velocity: WorldMetresPerSecond(Vec3::ZERO),
                    },
                ));
                next_id += 1;
            }
        }
        let script = vec![Input {
            step: 0,
            target: ball,
            action: Action::SetVelocity(WorldMetresPerSecond(Vec3::new(BALL_SPEED, 0.0, 0.0))),
        }];
        Self {
            objects,
            script,
            next_id,
            joints: Vec::new(),
            substeps: DEFAULT_SUBSTEPS,
        }
    }
}

/// Checks every rule an [`AuthoredState`] keeps, over the parts of one. Each change and each load goes
/// through it, so no rule has a second home.
fn validate(
    objects: &[(ObjectId, Body)],
    script: &[Input],
    joints: &[Joint],
    substeps: u32,
    next_id: u32,
) -> Result<(), Invalid> {
    let mut ids = BTreeSet::new();
    for (id, body) in objects {
        if id.0 >= next_id {
            return Err(Invalid::IdNotBelowNext { id: *id, next_id });
        }
        if !ids.insert(*id) {
            return Err(Invalid::RepeatedId(*id));
        }
        validate_body(*id, body)?;
    }
    for (index, input) in script.iter().enumerate() {
        let Action::SetVelocity(WorldMetresPerSecond(velocity)) = input.action;
        if let Some(value) = first_not_finite(&velocity.to_array()) {
            return Err(Invalid::InputNotFinite { index, value });
        }
        if !ids.contains(&input.target) {
            return Err(Invalid::MissingTarget {
                index,
                target: input.target,
            });
        }
    }
    for (index, joint) in joints.iter().enumerate() {
        if !ids.contains(&joint.a) {
            return Err(Invalid::JointMissingEnd {
                index,
                end: joint.a,
            });
        }
        let far = match joint.to {
            JointTo::Body { id, anchor } => {
                if !ids.contains(&id) {
                    return Err(Invalid::JointMissingEnd { index, end: id });
                }
                if id == joint.a {
                    return Err(Invalid::JointOneObject { index, id });
                }
                anchor.0
            }
            JointTo::World(point) => point.0,
        };
        let anchors = [joint.anchor_a.0.to_array(), far.to_array()];
        if let Some(value) = first_not_finite(anchors.as_flattened()) {
            return Err(Invalid::JointNotFinite { index, value });
        }
    }
    validate_substeps(substeps)
}

fn validate_substeps(substeps: u32) -> Result<(), Invalid> {
    if (1..=MAX_SUBSTEPS).contains(&substeps) {
        Ok(())
    } else {
        Err(Invalid::SubstepsOutOfRange { substeps })
    }
}

fn validate_body(id: ObjectId, body: &Body) -> Result<(), Invalid> {
    let not_finite = |field, value| Invalid::NotFinite {
        id,
        name: body.name.clone(),
        field,
        value,
    };
    let not_positive = |field, value| Invalid::NotPositive {
        id,
        name: body.name.clone(),
        field,
        value,
    };
    let positive = |field, values: &[f32]| match first_not_finite(values) {
        Some(value) => Err(not_finite(field, value)),
        None => match values.iter().find(|value| **value <= 0.0) {
            Some(value) => Err(not_positive(field, *value)),
            None => Ok(()),
        },
    };
    let finite = |field, values: &[f32]| match first_not_finite(values) {
        Some(value) => Err(not_finite(field, value)),
        None => Ok(()),
    };

    match body.shape {
        Shape::Ball { radius } => positive(Field::Radius, &[radius.0])?,
        Shape::Brick { half_extents } => positive(Field::HalfExtents, &half_extents.0.to_array())?,
    }
    positive(Field::Mass, &[body.mass.0])?;
    finite(Field::Position, &body.position.0.to_array())?;
    finite(Field::Rotation, &body.rotation.0.to_array())?;
    let length = body.rotation.0.length();
    if (length - 1.0).abs() > UNIT_TOLERANCE {
        return Err(Invalid::NotUnit {
            id,
            name: body.name.clone(),
            length,
        });
    }
    finite(Field::Velocity, &body.velocity.0.to_array())
}

fn first_not_finite(values: &[f32]) -> Option<f32> {
    values.iter().copied().find(|value| !value.is_finite())
}

#[cfg(test)]
mod tests {
    use super::{AuthoredState, validate};

    #[test]
    fn tower_fall_keeps_every_rule() {
        let state = AuthoredState::tower_fall();
        assert_eq!(
            validate(
                &state.objects,
                &state.script,
                &state.joints,
                state.substeps,
                state.next_id
            ),
            Ok(())
        );
    }
}
