//! The rigid solver: one step of a run's bodies, by collision, soft constraints and substeps.
//!
//! It is given the run's bodies, joints and kept impulses and touches nothing else, and nothing in it reads
//! a clock, a hash map's order or a thread's timing. Its design is in `docs/design/rigid-solver.md`.

mod broad;
mod narrow;
mod solve;
mod split;

use std::num::NonZeroUsize;

use glam::{Mat3, Vec3};

use crate::authored::{ObjectId, Shape};
use crate::live::{LiveBody, TIME_STEP};
use crate::units::MetresPerSecondSquared;

pub use split::MAX_THREADS;

/// The acceleration of gravity, along -y, in every run.
pub const GRAVITY: MetresPerSecondSquared = MetresPerSecondSquared(9.81);

/// The friction coefficient of every pair of bodies, and of a body and the ground.
const FRICTION: f32 = 0.6;
/// How near two surfaces must come within a step to get a contact, in metres: at rest, how far apart they
/// may be and still get one. It is also how far a body's way over the rest of a step may change, at any
/// point of the body, before it is collided again.
const MARGIN: f32 = 0.004;
/// Two surfaces no farther apart than this count as touching, in metres: past it, a contact point takes no
/// new impulse once the step's last move is made, so bodies that have not met leave a step as they came.
const TOUCH: f32 = 0.0001;
/// The most times in a substep the bodies struck in it are looked for.
const STRUCK_ROUNDS: u32 = 16;
/// How deep two surfaces may overlap before the solver pushes them apart, in metres.
const ALLOWED_OVERLAP: f32 = 0.0;
/// The fastest an overlap is pushed apart, in metres per second.
const PUSH_OUT: f32 = 3.0;
/// The frequency of a contact between two bodies as a soft constraint, as a share of the substep rate: an
/// eighth of the substeps a second. Held at 240 Hz whatever the rate, the 40-course tower shook at 16
/// substeps, a quarter of the rate, and stood still at 32, an eighth.
const CONTACT_SHARE: f32 = 0.125;
/// The frequency of a contact with the ground, or with a body that takes no impulse, as such a share.
const GROUND_SHARE: f32 = 0.25;
/// The damping ratio of a contact as a soft constraint.
const CONTACT_DAMPING: f32 = 10.0;
/// The frequency of a joint as a soft constraint, as a share of the substep rate.
const JOINT_SHARE: f32 = 0.25;
/// The damping ratio of a joint as a soft constraint.
const JOINT_DAMPING: f32 = 2.0;

/// A ball joint of a run, its ends named by their bodies' places in the run.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Joint {
    /// The place of the first body.
    pub(crate) a: usize,
    /// The held point of the first body, in its own frame.
    pub(crate) anchor_a: Vec3,
    /// The place of the second body, or `None` for the world.
    pub(crate) b: Option<usize>,
    /// The held point of the second body, in its own frame; for the world, the point itself.
    pub(crate) anchor_b: Vec3,
}

/// The joints of a run, in authored order.
#[derive(Clone, Debug, Default)]
pub(crate) struct Joints {
    list: Vec<Joint>,
    /// Each pair of bodies a joint holds together, lower place first, sorted: the pairs that do not collide.
    joined: Vec<(usize, usize)>,
}

impl PartialEq for Joints {
    fn eq(&self, other: &Self) -> bool {
        // `joined` follows from `list`.
        self.list == other.list
    }
}

impl Joints {
    /// Empties the list, keeping its storage.
    pub(crate) fn clear(&mut self) {
        self.list.clear();
        self.joined.clear();
    }

    /// Adds a joint after the others.
    pub(crate) fn push(&mut self, joint: Joint) {
        self.list.push(joint);
        if let Some(b) = joint.b {
            self.joined.push((joint.a.min(b), joint.a.max(b)));
        }
    }

    /// Call once every joint is pushed, before a step reads them.
    pub(crate) fn finish(&mut self) {
        self.joined.sort_unstable();
        self.joined.dedup();
    }
}

/// The summed impulse of one contact point over a step.
#[derive(Clone, Copy, Debug, PartialEq)]
struct KeptContact {
    /// The pair's first body, by its place in the run.
    a: usize,
    /// The pair's second body, or [`narrow::GROUND`].
    b: usize,
    /// The id of the features that made the point.
    id: u32,
    /// The impulse along the contact's normal.
    normal: f32,
    /// The friction impulse, in the world's frame.
    friction: Vec3,
}

/// The kept impulses: the summed impulse of each contact point and each joint over the last step, which
/// start the next step's solve.
#[derive(Clone, Debug, Default, PartialEq)]
pub(crate) struct Kept {
    /// Ordered by pair, then by feature id.
    contacts: Vec<KeptContact>,
    /// One for each joint, in the joints' order.
    joints: Vec<Vec3>,
}

impl Kept {
    /// Forgets every impulse, keeping the storage.
    pub(crate) fn clear(&mut self) {
        self.contacts.clear();
        self.joints.clear();
    }

    /// The contact points of the last step.
    pub(crate) fn contact_count(&self) -> usize {
        self.contacts.len()
    }
}

/// What a body is to the collision: its shape with the units taken off, or nothing.
#[derive(Clone, Copy, Debug)]
enum Form {
    Ball {
        radius: f32,
    },
    Brick {
        half: Vec3,
    },
    /// A body whose position, velocity, angular velocity or rotation is not finite, whose size is not finite
    /// and above zero, or whose rotation has no length: nothing meets it.
    Ghost,
}

/// One body as the collision sees it: at the start of a step, or where it is when it is struck within one.
/// Over the time the collision looks ahead, it moves in a straight line by its drift.
#[derive(Clone, Copy, Debug)]
struct Collider {
    centre: Vec3,
    /// The turn from the body's frame to the world's.
    turn: Mat3,
    form: Form,
    /// How far the centre moves at the body's velocity in the time the collision looks ahead: the step, or
    /// what is left of it.
    drift: Vec3,
    /// How far the body's farthest point moves in that time by its spin alone.
    spin: f32,
}

/// A body as the collision sees it at `centre` and `turn`, and the box that holds it while it moves for
/// `time` seconds at `velocity` and `angular`, grown by `margin`.
fn swept(
    form: Form,
    (centre, turn): (Vec3, Mat3),
    (velocity, angular): (Vec3, Vec3),
    time: f32,
    margin: f32,
) -> (Collider, Aabb) {
    let extent = match form {
        Form::Ball { radius } => Vec3::splat(radius),
        Form::Brick { half } => turn.abs() * half,
        Form::Ghost => Vec3::NAN,
    };
    let spin = farthest(form).map_or(0.0, |reach| angular.length() * reach * time);
    let drift = velocity * time;
    let reach = Vec3::splat(margin + drift.length() + spin);
    let collider = Collider {
        centre,
        turn,
        form,
        drift,
        spin,
    };
    let aabb = Aabb {
        min: centre - extent - reach,
        max: centre + extent + reach,
    };
    (collider, aabb)
}

/// How far a brick's farthest point is from its centre, which its spin moves; `None` for a ball, whose
/// surface the collision sees the same however it is turned, so that its spin moves nothing, and for a
/// ghost. A ball's spin is never multiplied by a reach of zero: a spin past the largest `f32` would make
/// that product not a number.
fn farthest(form: Form) -> Option<f32> {
    match form {
        Form::Brick { half } => Some(half.length()),
        Form::Ball { .. } | Form::Ghost => None,
    }
}

/// A box along the world's axes.
#[derive(Clone, Copy, Debug)]
struct Aabb {
    min: Vec3,
    max: Vec3,
}

/// The solver's buffers, cleared and reused each step and never freed. Their contents mean nothing between
/// steps, so a clone starts empty.
#[derive(Debug, Default)]
pub(crate) struct Scratch {
    colliders: Vec<Collider>,
    boxes: Vec<Aabb>,
    order: Vec<usize>,
    pairs: Vec<(usize, usize)>,
    manifolds: Vec<narrow::Manifold>,
    bodies: Vec<solve::Body>,
    contacts: Vec<solve::Contact>,
    joints: Vec<solve::JointRow>,
    /// How each body is struck, in one round of [`meet_struck`].
    struck: Vec<Struck>,
    /// Each body's velocity and angular velocity when its pairs were last collided, or when it was last
    /// struck.
    ways: Vec<(Vec3, Vec3)>,
    /// The contacts one round of [`meet_struck`] makes for pairs that had none.
    fresh: Vec<solve::Contact>,
}

impl Clone for Scratch {
    fn clone(&self) -> Self {
        Self::default()
    }
}

/// One over a moment or a mass, or zero where that is no finite number above zero: the value is not finite
/// and above zero, or it is so small that one over it is past the largest `f32`. The body then takes no
/// impulse there.
fn inverse(value: f32) -> f32 {
    let inverted = value.recip();
    if inverted.is_finite() && inverted > 0.0 {
        inverted
    } else {
        0.0
    }
}

/// A body's form, and the inverse of its moments of inertia about its own axes as a uniform solid of `mass`.
fn form_and_inertia(shape: Shape, mass: f32) -> (Form, Vec3) {
    match shape {
        Shape::Ball { radius } => {
            let radius = radius.0;
            if radius.is_finite() && radius > 0.0 {
                let moment = 0.4 * mass * radius * radius;
                (Form::Ball { radius }, Vec3::splat(inverse(moment)))
            } else {
                (Form::Ghost, Vec3::ZERO)
            }
        }
        Shape::Brick { half_extents } => {
            let half = half_extents.0;
            if half.is_finite() && half.min_element() > 0.0 {
                let square = half * half;
                let third = mass / 3.0;
                let inertia = Vec3::new(
                    inverse(third * (square.y + square.z)),
                    inverse(third * (square.x + square.z)),
                    inverse(third * (square.x + square.y)),
                );
                (Form::Brick { half }, inertia)
            } else {
                (Form::Ghost, Vec3::ZERO)
            }
        }
    }
}

/// The inverse inertia in the world's frame of a body turned by `turn`.
fn world_inertia(turn: Mat3, inv_inertia: Vec3) -> Mat3 {
    turn * Mat3::from_diagonal(inv_inertia) * turn.transpose()
}

/// Fills the scratch's solver bodies, colliders and boxes from the run's bodies.
fn read_bodies(bodies: &[(ObjectId, LiveBody)], dt: f32, scratch: &mut Scratch) {
    scratch.bodies.clear();
    scratch.colliders.clear();
    scratch.boxes.clear();
    scratch.ways.clear();
    for (_, body) in bodies {
        let (form, inv_inertia) = form_and_inertia(body.shape, body.mass.0);
        let length = body.rotation.0.length();
        let finite = body.position.0.is_finite()
            && body.velocity.0.is_finite()
            && body.angular_velocity.0.is_finite()
            && length.is_finite()
            && length > 1e-6;
        let form = if finite { form } else { Form::Ghost };
        // An authored rotation is a unit quaternion within 1e-4; one a caller has stretched is made unit.
        let rotation = if !finite || (length - 1.0).abs() <= 1e-3 {
            body.rotation.0
        } else {
            body.rotation.0 / length
        };
        let turn = if finite {
            Mat3::from_quat(rotation)
        } else {
            Mat3::IDENTITY
        };
        let ghost = matches!(form, Form::Ghost);
        // A ghost takes no impulse, and a body that takes none does not turn under one either.
        let inv_mass = if ghost { 0.0 } else { inverse(body.mass.0) };
        let inv_inertia = if inv_mass > 0.0 {
            inv_inertia
        } else {
            Vec3::ZERO
        };
        scratch.bodies.push(solve::Body {
            velocity: body.velocity.0,
            angular: body.angular_velocity.0,
            delta: Vec3::ZERO,
            rotation,
            turn,
            inv_mass,
            inv_inertia,
            world_inv_inertia: world_inertia(turn, inv_inertia),
            centre: body.position.0,
            falls: inv_mass > 0.0,
            ghost,
            ball: match form {
                Form::Ball { radius } => Some(radius),
                Form::Brick { .. } | Form::Ghost => None,
            },
        });

        let (collider, aabb) = swept(
            form,
            (body.position.0, turn),
            (body.velocity.0, body.angular_velocity.0),
            dt,
            MARGIN,
        );
        scratch.colliders.push(collider);
        scratch.boxes.push(aabb);
        scratch
            .ways
            .push((body.velocity.0, body.angular_velocity.0));
    }
    scratch.bodies.push(solve::Body::WORLD);
}

/// The body at `index` as the collision sees it where the solve now has it, looking `time` seconds ahead,
/// and the box that holds it for that time, grown by `margin`.
fn swept_now(
    colliders: &[Collider],
    bodies: &[solve::Body],
    index: usize,
    time: f32,
    margin: f32,
) -> (Collider, Aabb) {
    let body = &bodies[index];
    swept(
        colliders[index].form,
        (body.centre + body.delta, body.turn),
        (body.velocity, body.angular),
        time,
        margin,
    )
}

/// How a body is struck in one round of [`meet_struck`].
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Struck {
    /// Its way is as it was recorded, and within its box.
    Not,
    /// Its way is within its box, and may differ from the recorded way by more than [`MARGIN`] at some point
    /// of the body: an upper bound on that difference is above it.
    Changed,
    /// Its way has left its box.
    Left,
}

/// Collides again the pairs of each body whose way has changed within the step, and solves every contact
/// of such a body once more in the pass before the move.
///
/// A body is struck where its way over the `time` seconds left of the step leaves the box it was given, which
/// is then grown to hold the way, the boxes paired again; or where an upper bound on how far any point of the
/// body moves otherwise than by its recorded way, the change of velocity times the time left plus the
/// change of spin times the time left times the body's farthest reach, is above [`MARGIN`]. A ball's spin
/// is not counted: no surface the collision sees moves with it. A struck body's way is recorded anew.
///
/// Each pair of a struck body that holds no contact is collided where the two bodies now are, and gets a
/// contact if it meets. A pair that holds one is collided again where a body of it left its box, or where
/// no point of the contact is within [`TOUCH`]; it then takes the new manifold whole, as [`solve::renew`]
/// makes it, and a contact renewed to no points is removed. Then each contact that holds a struck body is
/// solved, in the pairs' order. It returns whether a body was struck: the solve may strike another in turn.
fn meet_struck(
    joints: &Joints,
    time: f32,
    softness: &solve::ContactSoftness,
    inv_h: f32,
    scratch: &mut Scratch,
) -> bool {
    scratch.struck.clear();
    scratch.struck.resize(scratch.colliders.len(), Struck::Not);
    let mut any = false;
    let mut grown = false;
    for index in 0..scratch.colliders.len() {
        let (_, way) = swept_now(&scratch.colliders, &scratch.bodies, index, time, 0.0);
        // A ghost's way is not finite, and it meets nothing.
        if !(way.min.is_finite() && way.max.is_finite()) {
            continue;
        }
        let body = &scratch.bodies[index];
        let held = &mut scratch.boxes[index];
        let (velocity, angular) = scratch.ways[index];
        let change = (body.velocity - velocity).length() * time
            + farthest(scratch.colliders[index].form).map_or(0.0, |reach| {
                (body.angular - angular).length() * reach * time
            });
        scratch.struck[index] = if !(held.min.cmple(way.min).all() && way.max.cmple(held.max).all())
        {
            held.min = held.min.min(way.min - MARGIN);
            held.max = held.max.max(way.max + MARGIN);
            grown = true;
            Struck::Left
        } else if change > MARGIN {
            Struck::Changed
        } else {
            continue;
        };
        scratch.ways[index] = (body.velocity, body.angular);
        any = true;
    }
    if !any {
        return false;
    }

    if grown {
        broad::pairs(
            &scratch.boxes,
            &joints.joined,
            &mut scratch.order,
            &mut scratch.pairs,
        );
    }
    scratch.fresh.clear();
    for &(a, b) in &scratch.pairs {
        let first = scratch.struck[a];
        let second = if b == narrow::GROUND {
            Struck::Not
        } else {
            scratch.struck[b]
        };
        if first == Struck::Not && second == Struck::Not {
            continue;
        }
        let held = solve::holds(&scratch.contacts, (a, b));
        if held
            && first != Struck::Left
            && second != Struck::Left
            && solve::touches(&scratch.contacts, (a, b), &scratch.bodies)
        {
            continue;
        }
        let now = |index: usize| swept_now(&scratch.colliders, &scratch.bodies, index, time, 0.0).0;
        let manifold = if b == narrow::GROUND {
            narrow::collide(&[now(a)], (0, narrow::GROUND), MARGIN)
        } else {
            narrow::collide(&[now(a), now(b)], (0, 1), MARGIN)
        };
        if held {
            solve::renew(
                &mut scratch.contacts,
                (a, b),
                &manifold,
                &mut scratch.bodies,
                softness,
            );
        } else if manifold.count > 0 {
            let contact = solve::contact((a, b), &manifold, &scratch.bodies, &[], softness);
            scratch.fresh.push(contact);
        }
    }
    if !scratch.fresh.is_empty() {
        solve::add_contacts(&mut scratch.contacts, &mut scratch.fresh);
    }
    let struck = &scratch.struck;
    solve::solve_struck(&mut scratch.contacts, &mut scratch.bodies, inv_h, |index| {
        // The world, after the run's bodies, is never struck.
        struck.get(index).is_some_and(|how| *how != Struck::Not)
    });
    true
}

/// Advances `bodies` by one [`TIME_STEP`], cut into `substeps`.
///
/// It collides the bodies, starts each contact point and joint from its kept impulse, runs the substeps and
/// keeps the impulses they sum to. A body struck within the step is collided again in the substep it is
/// struck in, as [`meet_struck`] says, in rounds until none is struck, at most [`STRUCK_ROUNDS`]. The
/// result depends on its arguments' values alone, `threads` left out: any count gives the same bits.
pub(crate) fn step(
    bodies: &mut [(ObjectId, LiveBody)],
    joints: &Joints,
    substeps: u32,
    kept: &mut Kept,
    threads: NonZeroUsize,
    scratch: &mut Scratch,
) {
    let dt = TIME_STEP.as_secs_f32();
    let substeps = substeps.max(1);
    let h = dt / substeps as f32;

    read_bodies(bodies, dt, scratch);
    broad::pairs(
        &scratch.boxes,
        &joints.joined,
        &mut scratch.order,
        &mut scratch.pairs,
    );
    scratch
        .manifolds
        .resize(scratch.pairs.len(), narrow::Manifold::NONE);
    split::collide(
        &scratch.colliders,
        &scratch.pairs,
        &mut scratch.manifolds,
        MARGIN,
        threads,
        None,
    );

    let contact_softness = solve::ContactSoftness::new(h);
    solve::prepare_contacts(
        &scratch.pairs,
        &scratch.manifolds,
        &scratch.bodies,
        &kept.contacts,
        &contact_softness,
        &mut scratch.contacts,
    );
    solve::prepare_joints(
        &joints.list,
        &scratch.bodies,
        &kept.joints,
        &mut scratch.joints,
    );
    let joint_softness = solve::Softness::new(JOINT_SHARE / h, JOINT_DAMPING, h);
    let inv_h = h.recip();

    for substep in 0..substeps {
        solve::add_gravity(&mut scratch.bodies, GRAVITY.0 * h);
        solve::apply_kept_joints(&scratch.joints, &mut scratch.bodies);
        solve::apply_kept_contacts(&scratch.contacts, &mut scratch.bodies);
        solve::solve_joints(
            &mut scratch.joints,
            &mut scratch.bodies,
            Some(joint_softness),
        );
        solve::solve_contacts(
            &mut scratch.contacts,
            &mut scratch.bodies,
            inv_h,
            solve::Pass::Soft,
        );
        // A contact solved here may strike a body in turn; a chain longer than the rounds is met a substep
        // late.
        let left = (substeps - substep) as f32 * h;
        for _ in 0..STRUCK_ROUNDS {
            if !meet_struck(joints, left, &contact_softness, inv_h, scratch) {
                break;
            }
        }
        solve::advance(&mut scratch.bodies, h);
        solve::solve_joints(&mut scratch.joints, &mut scratch.bodies, None);
        let pass = if substep + 1 == substeps {
            solve::Pass::LastRigid
        } else {
            solve::Pass::Rigid
        };
        solve::solve_contacts(&mut scratch.contacts, &mut scratch.bodies, inv_h, pass);
    }

    for ((_, body), solved) in bodies.iter_mut().zip(&scratch.bodies) {
        body.position.0 = solved.centre + solved.delta;
        body.rotation.0 = solved.rotation;
        body.velocity.0 = solved.velocity;
        body.angular_velocity.0 = solved.angular;
    }
    kept.contacts.clear();
    for contact in &scratch.contacts {
        contact.keep(&mut kept.contacts);
    }
    kept.joints.clear();
    kept.joints
        .extend(scratch.joints.iter().map(|joint| joint.impulse));
}
