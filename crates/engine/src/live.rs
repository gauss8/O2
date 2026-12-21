//! The live state: what a run makes from the authored state, changed by the run and never by the editor.
//!
//! Its design is in `docs/design/editor.md`.

use std::num::NonZeroUsize;
use std::time::Duration;

use glam::Vec3;

use crate::authored::{Action, AuthoredState, Body, Input, JointTo, ObjectId, Shape};
use crate::rigid;
use crate::units::{
    BodyToWorld, Kilograms, WorldMetres, WorldMetresPerSecond, WorldRadiansPerSecond,
};

/// The time one step of a run advances its bodies by: 1/60 s, to the nanosecond.
///
/// A run counts steps, never reads the clock: a caller that draws frames turns the time between them into
/// steps of this length.
pub const TIME_STEP: Duration = Duration::from_nanos(16_666_667);

/// One body of a run, as the run has changed it.
#[derive(Clone, Debug, PartialEq)]
pub struct LiveBody {
    /// The body's shape.
    pub shape: Shape,
    /// The body's mass.
    pub mass: Kilograms,
    /// The centre.
    pub position: WorldMetres,
    /// The body's rotation.
    pub rotation: BodyToWorld,
    /// The body's velocity.
    pub velocity: WorldMetresPerSecond,
    /// The body's spin, zero at the start of a run.
    pub angular_velocity: WorldRadiansPerSecond,
}

impl From<&Body> for LiveBody {
    fn from(body: &Body) -> Self {
        Self {
            shape: body.shape,
            mass: body.mass,
            position: body.position,
            rotation: body.rotation,
            velocity: body.velocity,
            angular_velocity: WorldRadiansPerSecond(Vec3::ZERO),
        }
    }
}

/// A run's state: one body for each object of the authored state it was made from, under the same id and
/// in the same order; the steps taken; the scripted inputs not yet applied; the joints and the substep count
/// it was made with; and the kept impulses, which each step's solve starts from.
///
/// It owns all of that and borrows nothing, so a change to a run reaches neither the authored state nor
/// another run.
///
/// Two runs are equal when everything the next step reads is: their bodies, step counts, pending inputs,
/// joints, substep counts and kept impulses. No frame or clock is part of a run, and the thread count
/// changes no result, so it is not compared.
#[derive(Clone, Debug)]
pub struct LiveState {
    bodies: Vec<(ObjectId, LiveBody)>,
    step: u64,
    /// The authored script, ordered by step; inputs of one step keep their order in the script.
    script: Vec<Input>,
    /// The index in `script` of the first input not yet applied.
    next_input: usize,
    joints: rigid::Joints,
    substeps: u32,
    kept: rigid::Kept,
    /// The threads a step's collision is split among: the machine's setting, which `reset` leaves alone.
    threads: NonZeroUsize,
    /// The solver's buffers, and the ids `reset` finds each joint's bodies by: reused, never compared.
    scratch: rigid::Scratch,
    places: Vec<(ObjectId, usize)>,
}

impl PartialEq for LiveState {
    fn eq(&self, other: &Self) -> bool {
        self.step == other.step
            && self.bodies == other.bodies
            && self.pending() == other.pending()
            && self.joints == other.joints
            && self.substeps == other.substeps
            && self.kept == other.kept
    }
}

impl AuthoredState {
    /// A new run, made from this state.
    #[must_use]
    pub fn start(&self) -> LiveState {
        let mut live = LiveState {
            bodies: Vec::with_capacity(self.objects().len()),
            step: 0,
            script: Vec::with_capacity(self.script().len()),
            next_input: 0,
            joints: rigid::Joints::default(),
            substeps: self.substeps(),
            kept: rigid::Kept::default(),
            threads: NonZeroUsize::MIN,
            scratch: rigid::Scratch::default(),
            places: Vec::new(),
        };
        live.reset(self);
        live
    }
}

impl LiveState {
    /// Makes the run again from `from`, reusing its storage: the run then equals `from.start()`. Its step
    /// count is 0, every input of `from`'s script is pending again, each once, and no impulse is kept. The
    /// thread count stays as it was set.
    ///
    /// The run holds no copy of the authored state it was started from, so passing the current one shows
    /// every edit made since.
    pub fn reset(&mut self, from: &AuthoredState) {
        self.bodies.clear();
        self.bodies.extend(
            from.objects()
                .iter()
                .map(|(id, body)| (*id, LiveBody::from(body))),
        );
        self.step = 0;
        self.script.clear();
        self.script.extend_from_slice(from.script());
        // A stable sort, so inputs of one step apply in the order they were added to the script.
        self.script.sort_by_key(|input| input.step);
        self.next_input = 0;
        self.substeps = from.substeps();
        self.kept.clear();

        self.places.clear();
        self.places.extend(
            self.bodies
                .iter()
                .enumerate()
                .map(|(place, (id, _))| (*id, place)),
        );
        self.places.sort_unstable();
        let places = &self.places;
        let place_of = |id: ObjectId| {
            let found = places.binary_search_by_key(&id, |(held, _)| *held).ok()?;
            Some(places[found].1)
        };
        self.joints.clear();
        for joint in from.joints() {
            // Every end of an authored joint names an object, so a joint is never left out here.
            let (b, anchor_b) = match joint.to {
                JointTo::Body { id, anchor } => (place_of(id), anchor.0),
                JointTo::World(point) => (None, point.0),
            };
            let far_found = b.is_some() || matches!(joint.to, JointTo::World(_));
            if let (Some(a), true) = (place_of(joint.a), far_found) {
                self.joints.push(rigid::Joint {
                    a,
                    anchor_a: joint.anchor_a.0,
                    b,
                    anchor_b,
                });
            }
        }
        self.joints.finish();
    }

    /// Sets the threads a step's collision is split among. A new run has 1. More than
    /// [`MAX_THREADS`](crate::MAX_THREADS) are used as that many, and any count gives the same states.
    pub const fn set_threads(&mut self, threads: NonZeroUsize) {
        self.threads = threads;
    }

    /// The threads a step's collision is split among, as [`LiveState::set_threads`] set them.
    #[must_use]
    pub const fn threads(&self) -> NonZeroUsize {
        self.threads
    }

    /// The contact points of the last step: every point two bodies, or a body and the ground, were near
    /// enough to get, touching or not. None before the first step.
    #[must_use]
    pub fn contact_count(&self) -> usize {
        self.kept.contact_count()
    }

    /// Advances the run by one [`TIME_STEP`]: the one way a run moves.
    ///
    /// It applies each pending input of the current step, in script order, so of two inputs on one target
    /// the later one stands; then advances every body by one step of the rigid solver, under gravity, on
    /// the ground y = 0, through its contacts and joints; then counts the step. What a step does depends on
    /// the run's state alone, whatever the thread count.
    ///
    /// A body whose mass is not finite and above zero takes no gravity and no impulse: it moves at its
    /// velocity alone and pushes what it meets.
    pub fn step(&mut self) {
        while let Some(input) = self.script.get(self.next_input).copied() {
            if input.step != self.step {
                break;
            }
            let Action::SetVelocity(velocity) = input.action;
            if let Some(body) = self.body_mut(input.target) {
                body.velocity = velocity;
            }
            self.next_input += 1;
        }
        rigid::step(
            &mut self.bodies,
            &self.joints,
            self.substeps,
            &mut self.kept,
            self.threads,
            &mut self.scratch,
        );
        self.step += 1;
    }

    /// The steps taken since the run was made or last reset. The run's state is that after this many steps,
    /// before the inputs of the step it names apply.
    #[must_use]
    pub const fn step_count(&self) -> u64 {
        self.step
    }

    /// The scripted inputs not yet applied, in the order they will apply.
    #[must_use]
    pub fn pending(&self) -> &[Input] {
        self.script.get(self.next_input..).unwrap_or_default()
    }

    /// The body of the object `id` names, if one does.
    #[must_use]
    pub fn body(&self, id: ObjectId) -> Option<&LiveBody> {
        self.bodies
            .iter()
            .find(|(held, _)| *held == id)
            .map(|(_, body)| body)
    }

    /// The body of the object `id` names, to change, if one does.
    #[must_use]
    pub fn body_mut(&mut self, id: ObjectId) -> Option<&mut LiveBody> {
        self.bodies
            .iter_mut()
            .find(|(held, _)| *held == id)
            .map(|(_, body)| body)
    }

    /// Every body, in the authored state's order.
    #[must_use]
    pub fn bodies(&self) -> &[(ObjectId, LiveBody)] {
        &self.bodies
    }

    /// The substeps each step is cut into, as the authored state gave them when the run was made.
    #[must_use]
    pub const fn substeps(&self) -> u32 {
        self.substeps
    }
}
