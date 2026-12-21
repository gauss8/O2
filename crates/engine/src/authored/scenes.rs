//! The scenes the rigid solver is tried on, as authored states: a brick tower and the ball that strikes it,
//! chains that carry a heavy load, and heavy blocks on light ones.
//!
//! Their design is in `docs/design/rigid-solver.md`.

use std::f64::consts::PI;
use std::fmt;

use glam::{Quat, Vec3};

use super::{
    Action, AuthoredState, Body, Input, Invalid, Joint, JointTo, ObjectId, Shape, validate,
};
use crate::units::{BodyMetres, BodyToWorld, Kilograms, Metres, WorldMetres, WorldMetresPerSecond};

/// The most objects a scene constructor builds.
pub const MAX_SCENE_OBJECTS: u64 = 1_048_576;

/// The substeps the brick tower is stepped with. Run once at each of 4, 8, 16, 32 and 64 against the
/// tolerances of `crates/engine/tests/rigid_scenes.rs`: at 4 and 8 the tower does not stand within them; at
/// 16 it stands, and struck it stays up and still rocks at the step its pile must rest from; at 32 and 64
/// it stands, falls when struck, and its pile rests. Whether the struck tower falls does not follow the
/// count: it fell at 4, 32 and 64 and stayed up at 8 and 16.
const TOWER_SUBSTEPS: u32 = 64;
/// The substeps the loaded chain is stepped with: of those five counts, run once each, the fewest at which
/// its joints stay within their tolerance there.
const CHAIN_SUBSTEPS: u32 = 32;
/// The substeps the heavy stack is stepped with: of those five counts, run once each, the fewest at which
/// it settles within its tolerances there.
const STACK_SUBSTEPS: u32 = 32;

/// Half the size of a tower brick: 0.8 m along the ring, 0.5 m high, 0.4 m through the wall.
const BRICK_HALF: Vec3 = Vec3::new(0.4, 0.25, 0.2);
/// The distance between the nearest corners of two neighbours in a course of the tower.
const CORNER_GAP: f64 = 0.005;
/// The links of one chain.
const LINKS: u32 = 20;
/// Half the size of a chain link, which hangs along its own y axis.
const LINK_HALF: Vec3 = Vec3::new(0.025, 0.125, 0.025);
/// The radius of a chain's load.
const LOAD_RADIUS: f32 = 0.3;
/// The height of the world point a chain hangs from.
const CHAIN_TOP: f32 = 7.0;
/// The light cubes of one stack, under its heavy one.
const LIGHT_CUBES: u32 = 4;
/// Half the side of a stack's cube.
const CUBE_HALF: f32 = 0.25;
/// The distance along x between two chains, or two stacks.
const SPACING: f32 = 2.0;

/// Why a scene constructor refused a size.
#[derive(Clone, Debug, PartialEq)]
pub enum SceneError {
    /// A count is zero: the scene would hold nothing.
    Empty,
    /// A course of the tower has fewer than 4 bricks, which do not close a ring.
    RingTooSmall {
        /// The bricks asked for in a course.
        per_course: u32,
    },
    /// The scene would hold more than [`MAX_SCENE_OBJECTS`] objects.
    TooManyObjects {
        /// The objects it would hold.
        objects: u64,
    },
    /// The scene as assembled breaks a rule of the authored state: a fault of the constructor, not of the
    /// size given.
    Invalid(Invalid),
}

impl fmt::Display for SceneError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Empty => f.write_str("a count of 0 leaves the scene empty"),
            Self::RingTooSmall { per_course } => write!(
                f,
                "{per_course} bricks do not close a ring: a course takes at least 4"
            ),
            Self::TooManyObjects { objects } => write!(
                f,
                "the scene would hold {objects} objects, and a scene holds at most {MAX_SCENE_OBJECTS}"
            ),
            Self::Invalid(invalid) => write!(f, "the scene is not a valid state: {invalid}"),
        }
    }
}

impl std::error::Error for SceneError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            Self::Invalid(invalid) => Some(invalid),
            Self::Empty | Self::RingTooSmall { .. } | Self::TooManyObjects { .. } => None,
        }
    }
}

/// The objects of a scene, counted before any is made. `per_group` objects for each of `groups`, and
/// `extra` beside them.
fn object_count(groups: u32, per_group: u32, extra: u32) -> Result<usize, SceneError> {
    if groups == 0 || per_group == 0 {
        return Err(SceneError::Empty);
    }
    let objects = u64::from(groups) * u64::from(per_group) + u64::from(extra);
    if objects > MAX_SCENE_OBJECTS {
        return Err(SceneError::TooManyObjects { objects });
    }
    // A count this small fits a usize on every target the engine builds for.
    Ok(usize::try_from(objects).unwrap_or(usize::MAX))
}

/// A body at rest, turned as the world is.
fn at_rest(name: String, shape: Shape, mass: f32, position: Vec3) -> Body {
    Body {
        name,
        shape,
        mass: Kilograms(mass),
        position: WorldMetres(position),
        rotation: BodyToWorld(Quat::IDENTITY),
        velocity: WorldMetresPerSecond(Vec3::ZERO),
    }
}

/// The parts of a scene, assembled whole and then checked once.
struct Parts {
    objects: Vec<(ObjectId, Body)>,
    script: Vec<Input>,
    joints: Vec<Joint>,
    substeps: u32,
}

impl Parts {
    fn with_capacity(objects: usize, joints: usize, substeps: u32) -> Self {
        Self {
            objects: Vec::with_capacity(objects),
            script: Vec::new(),
            joints: Vec::with_capacity(joints),
            substeps,
        }
    }

    /// Adds `body` after the others, under the next id.
    fn push(&mut self, body: Body) -> ObjectId {
        // object_count holds a scene under MAX_SCENE_OBJECTS, which fits a u32.
        let id = ObjectId(u32::try_from(self.objects.len()).unwrap_or(u32::MAX));
        self.objects.push((id, body));
        id
    }

    fn set_velocity(&mut self, step: u64, target: ObjectId, velocity: Vec3) {
        self.script.push(Input {
            step,
            target,
            action: Action::SetVelocity(WorldMetresPerSecond(velocity)),
        });
    }

    /// The state the parts make, checked by the one `validate`.
    fn finish(self) -> Result<AuthoredState, SceneError> {
        let next_id = u32::try_from(self.objects.len()).unwrap_or(u32::MAX);
        validate(
            &self.objects,
            &self.script,
            &self.joints,
            self.substeps,
            next_id,
        )
        .map_err(SceneError::Invalid)?;
        Ok(AuthoredState {
            objects: self.objects,
            script: self.script,
            next_id,
            joints: self.joints,
            substeps: self.substeps,
        })
    }
}

impl AuthoredState {
    /// A round brick tower standing on the ground, and a heavy ball at rest beside it whose scripted input
    /// throws it at the tower's base: Tower fall of `docs/design/physics-goal.md` at a chosen size.
    ///
    /// The tower is `courses` rings of `per_course` bricks about the y axis, each brick 0.8 m along the
    /// ring, 0.5 m high and 0.4 m through the wall, 10 kg, named `brick c<course> n<place>`. Course `k`
    /// is centred at y = 0.25 + 0.5 `k`, and every other course is turned half a brick, so a brick rests
    /// on two. Neighbours in a course are 5 mm apart at their nearest corners. The ball, id 0 and named
    /// `ball`, is 0.5 m in radius and 1000 kg, on the ground along -x, its centre 5.5 m outside the wall's
    /// outer face; the one input sets its velocity at step 120 to 15 m/s along +x.
    ///
    /// # Errors
    ///
    /// [`SceneError::Empty`] when `courses` is 0, [`SceneError::RingTooSmall`] when `per_course` is under
    /// 4, and [`SceneError::TooManyObjects`] past [`MAX_SCENE_OBJECTS`]. Nothing is allocated then.
    pub fn brick_tower(courses: u32, per_course: u32) -> Result<Self, SceneError> {
        const BRICK_MASS: f32 = 10.0;
        const BALL_RADIUS: f32 = 0.5;
        const BALL_MASS: f32 = 1000.0;
        const BALL_GAP: f64 = 5.5;
        const BALL_SPEED: f32 = 15.0;
        const THROWN_AT: u64 = 120;

        if courses == 0 {
            return Err(SceneError::Empty);
        }
        if per_course < 4 {
            return Err(SceneError::RingTooSmall { per_course });
        }
        let count = object_count(courses, per_course, 1)?;
        let mut parts = Parts::with_capacity(count, 0, TOWER_SUBSTEPS);

        // Worked in f64 and rounded once, so a brick's place does not carry a sum's rounding.
        let half_wall = f64::from(BRICK_HALF.z);
        let half_angle = PI / f64::from(per_course);
        let radius = half_wall
            + (f64::from(BRICK_HALF.x) * half_angle.cos() + CORNER_GAP / 2.0) / half_angle.sin();

        let ball = parts.push(at_rest(
            "ball".to_owned(),
            Shape::Ball {
                radius: Metres(BALL_RADIUS),
            },
            BALL_MASS,
            Vec3::new(-((radius + half_wall + BALL_GAP) as f32), BALL_RADIUS, 0.0),
        ));
        parts.set_velocity(THROWN_AT, ball, Vec3::new(BALL_SPEED, 0.0, 0.0));

        for course in 0..courses {
            let shift = if course % 2 == 1 { 0.5 } else { 0.0 };
            let y = BRICK_HALF.y * (2.0 * course as f32 + 1.0);
            for place in 0..per_course {
                let angle = (f64::from(place) + shift) * 2.0 * half_angle;
                // A turn about y by `turn` carries the brick's x axis onto the ring's tangent at `angle`.
                let turn = -(angle + PI / 2.0);
                let mut brick = at_rest(
                    format!("brick c{course} n{place}"),
                    Shape::Brick {
                        half_extents: BodyMetres(BRICK_HALF),
                    },
                    BRICK_MASS,
                    Vec3::new(
                        (radius * angle.cos()) as f32,
                        y,
                        (radius * angle.sin()) as f32,
                    ),
                );
                brick.rotation = BodyToWorld(Quat::from_xyzw(
                    0.0,
                    (turn / 2.0).sin() as f32,
                    0.0,
                    (turn / 2.0).cos() as f32,
                ));
                parts.push(brick);
            }
        }
        parts.finish()
    }

    /// `count` chains, each carrying a load 1000 times a link's mass: part of Crane and truck of
    /// `docs/design/physics-goal.md`.
    ///
    /// Chain `i` hangs from the world point (2 `i`, 7, 0): 20 links, each a brick 0.05 x 0.25 x 0.05 m of
    /// 1 kg named `chain <i> link <k>`, end to end straight down and joined end to end by ball joints,
    /// the first to the world point. Under the last hangs the load, a ball of 0.3 m radius and 1000 kg
    /// named `chain <i> load`, joined at its top. One input for each chain sets its load's velocity at step
    /// 60 to 1 m/s along +x.
    ///
    /// # Errors
    ///
    /// [`SceneError::Empty`] when `count` is 0, and [`SceneError::TooManyObjects`] past
    /// [`MAX_SCENE_OBJECTS`]. Nothing is allocated then.
    pub fn loaded_chains(count: u32) -> Result<Self, SceneError> {
        const LINK_MASS: f32 = 1.0;
        const LOAD_MASS: f32 = 1000.0;
        const PUSHED_AT: u64 = 60;
        const PUSH: Vec3 = Vec3::new(1.0, 0.0, 0.0);

        let objects = object_count(count, LINKS + 1, 0)?;
        let mut parts = Parts::with_capacity(objects, objects, CHAIN_SUBSTEPS);
        let link_top = BodyMetres(Vec3::new(0.0, LINK_HALF.y, 0.0));
        let link_bottom = BodyMetres(Vec3::new(0.0, -LINK_HALF.y, 0.0));

        for chain in 0..count {
            let x = SPACING * chain as f32;
            let mut above: Option<ObjectId> = None;
            for link in 0..LINKS {
                let y = CHAIN_TOP - LINK_HALF.y * (2.0 * link as f32 + 1.0);
                let id = parts.push(at_rest(
                    format!("chain {chain} link {link}"),
                    Shape::Brick {
                        half_extents: BodyMetres(LINK_HALF),
                    },
                    LINK_MASS,
                    Vec3::new(x, y, 0.0),
                ));
                parts.joints.push(match above {
                    None => Joint {
                        a: id,
                        anchor_a: link_top,
                        to: JointTo::World(WorldMetres(Vec3::new(x, CHAIN_TOP, 0.0))),
                    },
                    Some(above) => Joint {
                        a: above,
                        anchor_a: link_bottom,
                        to: JointTo::Body {
                            id,
                            anchor: link_top,
                        },
                    },
                });
                above = Some(id);
            }
            let chain_bottom = CHAIN_TOP - 2.0 * LINK_HALF.y * LINKS as f32;
            let load = parts.push(at_rest(
                format!("chain {chain} load"),
                Shape::Ball {
                    radius: Metres(LOAD_RADIUS),
                },
                LOAD_MASS,
                Vec3::new(x, chain_bottom - LOAD_RADIUS, 0.0),
            ));
            if let Some(above) = above {
                parts.joints.push(Joint {
                    a: above,
                    anchor_a: link_bottom,
                    to: JointTo::Body {
                        id: load,
                        anchor: BodyMetres(Vec3::new(0.0, LOAD_RADIUS, 0.0)),
                    },
                });
            }
            parts.set_velocity(PUSHED_AT, load, PUSH);
        }
        parts.finish()
    }

    /// `count` stacks of a heavy block on light ones: part of Tower fall of
    /// `docs/design/physics-goal.md`.
    ///
    /// Stack `i` stands on the ground at x = 2 `i`: four cubes of 0.5 m and 10 kg in a column, named
    /// `stack <i> cube <k>` from the ground up, and on top a cube of 0.5 m and 1000 kg named
    /// `stack <i> heavy`. Nothing is scripted.
    ///
    /// # Errors
    ///
    /// [`SceneError::Empty`] when `count` is 0, and [`SceneError::TooManyObjects`] past
    /// [`MAX_SCENE_OBJECTS`]. Nothing is allocated then.
    pub fn heavy_stacks(count: u32) -> Result<Self, SceneError> {
        const LIGHT_MASS: f32 = 10.0;
        const HEAVY_MASS: f32 = 1000.0;

        let objects = object_count(count, LIGHT_CUBES + 1, 0)?;
        let mut parts = Parts::with_capacity(objects, 0, STACK_SUBSTEPS);
        let cube = Shape::Brick {
            half_extents: BodyMetres(Vec3::splat(CUBE_HALF)),
        };
        for stack in 0..count {
            let x = SPACING * stack as f32;
            for level in 0..=LIGHT_CUBES {
                let y = CUBE_HALF * (2.0 * level as f32 + 1.0);
                let (name, mass) = if level < LIGHT_CUBES {
                    (format!("stack {stack} cube {level}"), LIGHT_MASS)
                } else {
                    (format!("stack {stack} heavy"), HEAVY_MASS)
                };
                parts.push(at_rest(name, cube, mass, Vec3::new(x, y, 0.0)));
            }
        }
        parts.finish()
    }
}

#[cfg(test)]
mod tests {
    use super::{AuthoredState, MAX_SCENE_OBJECTS, SceneError};

    #[test]
    fn a_size_that_cannot_be_built_is_refused() {
        assert_eq!(AuthoredState::brick_tower(0, 8), Err(SceneError::Empty));
        assert_eq!(
            AuthoredState::brick_tower(40, 3),
            Err(SceneError::RingTooSmall { per_course: 3 })
        );
        assert_eq!(
            AuthoredState::brick_tower(40, 0),
            Err(SceneError::RingTooSmall { per_course: 0 })
        );
        // 1024 courses of 1024 bricks are the most a scene holds, and the ball is one more.
        assert_eq!(
            AuthoredState::brick_tower(1024, 1024),
            Err(SceneError::TooManyObjects {
                objects: MAX_SCENE_OBJECTS + 1
            })
        );
        assert_eq!(
            AuthoredState::brick_tower(u32::MAX, u32::MAX),
            Err(SceneError::TooManyObjects {
                objects: u64::from(u32::MAX) * u64::from(u32::MAX) + 1
            })
        );
        assert_eq!(AuthoredState::loaded_chains(0), Err(SceneError::Empty));
        assert_eq!(
            AuthoredState::loaded_chains(u32::MAX),
            Err(SceneError::TooManyObjects {
                objects: u64::from(u32::MAX) * 21
            })
        );
        assert_eq!(AuthoredState::heavy_stacks(0), Err(SceneError::Empty));
        assert_eq!(
            AuthoredState::heavy_stacks(u32::MAX),
            Err(SceneError::TooManyObjects {
                objects: u64::from(u32::MAX) * 5
            })
        );
    }

    #[test]
    fn each_scene_counts_its_objects_joints_and_inputs() {
        let tower = AuthoredState::brick_tower(40, 8).unwrap();
        assert_eq!(tower.objects().len(), 321);
        assert_eq!(tower.joints().len(), 0);
        assert_eq!(tower.script().len(), 1);

        let chains = AuthoredState::loaded_chains(3).unwrap();
        assert_eq!(chains.objects().len(), 63);
        assert_eq!(chains.joints().len(), 63);
        assert_eq!(chains.script().len(), 3);

        let stacks = AuthoredState::heavy_stacks(2).unwrap();
        assert_eq!(stacks.objects().len(), 10);
        assert_eq!(stacks.joints().len(), 0);
        assert_eq!(stacks.script().len(), 0);
    }
}
