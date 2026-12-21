//! The types that name a value's unit and, for a vector or a rotation, its coordinate frame.
//!
//! Their design is in `docs/design/editor.md`.

use glam::{Quat, Vec3};

/// A mass, in kilograms.
#[repr(transparent)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Kilograms(pub f32);

/// A length, in metres.
#[repr(transparent)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Metres(pub f32);

/// A vector in metres along a body's own axes: in the body's coordinate frame, before [`BodyToWorld`] turns
/// it into the world's.
#[repr(transparent)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BodyMetres(pub Vec3);

/// A point in metres, in the world's coordinate frame, whose +y is up.
#[repr(transparent)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct WorldMetres(pub Vec3);

/// A velocity in metres per second, in the world's coordinate frame that [`WorldMetres`] is in.
#[repr(transparent)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct WorldMetresPerSecond(pub Vec3);

/// The turn from a body's coordinate frame into the world's, as a quaternion. It holds any quaternion; an
/// authored [`Body`] must hold one of unit length, which the authored state checks ([`Invalid::NotUnit`]).
///
/// [`Body`]: crate::Body
/// [`Invalid::NotUnit`]: crate::Invalid::NotUnit
#[repr(transparent)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BodyToWorld(pub Quat);

/// An angular velocity in radians per second: a turn about the vector's direction, by the right-hand rule,
/// in the world's coordinate frame that [`WorldMetres`] is in.
#[repr(transparent)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct WorldRadiansPerSecond(pub Vec3);

/// An acceleration's size, in metres per second squared.
#[repr(transparent)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct MetresPerSecondSquared(pub f32);
