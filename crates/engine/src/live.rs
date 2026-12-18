//! The live state: what a run makes from the authored state, changed by the run and never by the editor.
//!
//! Its design is in `docs/design/editor.md`.

use std::time::Duration;

use crate::authored::{Action, AuthoredState, Body, Input, ObjectId, Shape};
use crate::units::{BodyToWorld, Kilograms, WorldMetres, WorldMetresPerSecond};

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
}

impl From<&Body> for LiveBody {
    fn from(body: &Body) -> Self {
        Self {
            shape: body.shape,
            mass: body.mass,
            position: body.position,
            rotation: body.rotation,
            velocity: body.velocity,
        }
    }
}

/// A run's state: one body for each object of the authored state it was made from, under the same id and
/// in the same order; the steps taken; and the scripted inputs not yet applied.
///
/// It owns its bodies and its inputs and borrows nothing, so a change to a run reaches neither the authored
/// state nor another run.
///
/// Two runs are equal when their bodies, step counts and pending inputs are: that is the whole of a run's
/// state, and no frame or clock is part of it.
#[derive(Clone, Debug)]
pub struct LiveState {
    bodies: Vec<(ObjectId, LiveBody)>,
    step: u64,
    /// The authored script, ordered by step; inputs of one step keep their order in the script.
    script: Vec<Input>,
    /// The index in `script` of the first input not yet applied.
    next_input: usize,
}

impl PartialEq for LiveState {
    fn eq(&self, other: &Self) -> bool {
        self.step == other.step && self.bodies == other.bodies && self.pending() == other.pending()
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
        };
        live.reset(self);
        live
    }
}

impl LiveState {
    /// Makes the run again from `from`, reusing its storage: the run then equals `from.start()`. Its step
    /// count is 0, and every input of `from`'s script is pending again, each once.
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
    }

    /// Advances the run by one [`TIME_STEP`]: the one way a run moves.
    ///
    /// It applies each pending input of the current step, in script order, so of two inputs on one target
    /// the later one stands; then moves every body by its velocity times the time step, leaving its
    /// rotation as it is; then counts the step. What a step does depends on the run's state alone.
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
        let seconds = TIME_STEP.as_secs_f32();
        for (_, body) in &mut self.bodies {
            body.position.0 += body.velocity.0 * seconds;
        }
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
}
