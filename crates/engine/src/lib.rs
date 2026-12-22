//! The O2 engine: the crate a game links against.
//!
//! It holds the authored state, which an editor edits and a file keeps, the live state a run makes from it,
//! and the playback that steps a run as frames are drawn. Their design is in `docs/design/editor.md`. A
//! step moves a run's bodies by the rigid solver, whose design is in `docs/design/rigid-solver.md`.
//!
//! Edit Tower fall's ball, save the state, load it again and start a run from it:
//!
//! ```
//! use o2_engine::AuthoredState;
//!
//! let mut authored = AuthoredState::tower_fall();
//! let (ball, mut body) = authored
//!     .objects()
//!     .iter()
//!     .find(|(_, body)| body.name == "ball")
//!     .map(|(id, body)| (*id, body.clone()))
//!     .ok_or("Tower fall has no ball")?;
//! body.position.0.z += 1.0;
//! authored.set_body(ball, body)?;
//!
//! // The caller writes this text to a file, and reads it back.
//! let text = authored.save()?;
//! let loaded = AuthoredState::load(&text)?;
//! assert_eq!(loaded, authored);
//!
//! let mut run = loaded.start();
//! if let Some(live) = run.body_mut(ball) {
//!     live.position.0.x += 2.0;
//! }
//! assert_ne!(run, loaded.start());
//! run.reset(&loaded);
//! assert_eq!(run, loaded.start());
//! # Ok::<(), Box<dyn std::error::Error>>(())
//! ```

mod authored;
mod live;
mod playback;
mod rigid;
mod units;

pub use authored::{
    Action, AuthoredState, Body, DEFAULT_SUBSTEPS, Field, Input, Invalid, Joint, JointTo,
    LoadError, MAX_SCENE_OBJECTS, MAX_SUBSTEPS, ObjectId, Removed, SaveError, SceneError, Shape,
};
pub use glam::{Quat, Vec3};
pub use live::{LiveBody, LiveState, TIME_STEP};
pub use playback::{MAX_STEPS_PER_FRAME, Playback};
pub use rigid::{GRAVITY, MAX_THREADS};
pub use units::{
    BodyMetres, BodyToWorld, Kilograms, Metres, MetresPerSecondSquared, WorldDegrees, WorldMetres,
    WorldMetresPerSecond, WorldRadiansPerSecond,
};

/// The engine's version, as set in the workspace manifest.
#[must_use]
pub fn version() -> &'static str {
    env!("CARGO_PKG_VERSION")
}

#[cfg(test)]
mod tests {
    use super::version;

    #[test]
    fn version_has_three_numeric_parts() {
        let parts: Vec<&str> = version().split('.').collect();
        assert_eq!(parts.len(), 3);
        assert!(parts.iter().all(|part| part.parse::<u32>().is_ok()));
    }
}
