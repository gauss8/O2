//! The live state: what a run makes from the authored state, changed by the run and never by the editor.
//!
//! Its design is in `docs/design/editor.md`.

use crate::authored::{AuthoredState, Body, ObjectId, Shape};
use crate::units::{BodyToWorld, Kilograms, WorldMetres, WorldMetresPerSecond};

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
/// in the same order.
///
/// It owns its bodies and borrows nothing, so a change to a run reaches neither the authored state nor
/// another run.
#[derive(Clone, Debug, PartialEq)]
pub struct LiveState {
    bodies: Vec<(ObjectId, LiveBody)>,
}

impl AuthoredState {
    /// A new run, made from this state.
    #[must_use]
    pub fn start(&self) -> LiveState {
        let mut live = LiveState {
            bodies: Vec::with_capacity(self.objects().len()),
        };
        live.reset(self);
        live
    }
}

impl LiveState {
    /// Makes the run again from `from`, reusing its storage: the run then equals `from.start()`.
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
