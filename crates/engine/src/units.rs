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

/// A rotation as three angles in degrees: a turn about the world's z axis by `z`, then about the world's x axis
/// by `x`, then about the world's y axis by `y`, each by the right-hand rule. Where `x` is 90 or -90 the turns
/// about z and y are one, so there two triples with different `y` and `z` can be the same rotation.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct WorldDegrees {
    /// About the world's x axis, second.
    pub x: f32,
    /// About the world's y axis, last.
    pub y: f32,
    /// About the world's z axis, first.
    pub z: f32,
}

impl WorldDegrees {
    /// `degrees`, within -180..=180, as [`BodyToWorld::to_degrees`] writes an angle: rounded to 0.1 degree, and
    /// away from 0 where it is halfway, with -180 written as 180 and -0 as 0.
    ///
    /// It takes an f64 because an f32 rounds a halfway angle such as 0.35 to one side.
    #[must_use]
    pub fn to_tenth(degrees: f64) -> f32 {
        // A whole number has no -0. The cast is exact: the rounded value is within -1800..=1800.
        let tenths = match (degrees * 10.0).round() as i32 {
            -1800 => 1800,
            other => other,
        };
        (f64::from(tenths) / 10.0) as f32
    }
}

impl BodyToWorld {
    /// The rotation that `angles` name. It is worked in f64 and rounded to f32 once.
    #[must_use]
    pub fn from_degrees(angles: WorldDegrees) -> Self {
        let half = |degrees: f32| (f64::from(degrees).to_radians() / 2.0).sin_cos();
        let ((sx, cx), (sy, cy), (sz, cz)) = (half(angles.x), half(angles.y), half(angles.z));
        // The product of the three turns' quaternions, y's times x's times z's.
        Self(Quat::from_xyzw(
            (cy * sx * cz + sy * cx * sz) as f32,
            (sy * cx * cz - cy * sx * sz) as f32,
            (cy * cx * sz - sy * sx * cz) as f32,
            (cy * cx * cz + sy * sx * sz) as f32,
        ))
    }

    /// The angles that give this rotation, each rounded to 0.1 degree: `x` from -90 to 90, `y` and `z` above -180
    /// and up to 180, and none of them -0. Where `x` rounds to 90 or -90, `z` is 0 and `y` holds the whole turn left.
    ///
    /// Angles on that grid whose `x` is not 90 or -90 come back from [`BodyToWorld::from_degrees`] as they were.
    #[must_use]
    pub fn to_degrees(self) -> WorldDegrees {
        let [along_x, along_y, along_z] = self.axes();
        let x = WorldDegrees::to_tenth(
            (-along_z[1])
                .atan2(along_x[1].hypot(along_y[1]))
                .to_degrees(),
        );
        // `x` is a whole number of tenths, so it is 90 or -90 itself or at least 0.1 short of it.
        let (y, z) = if x.abs() > 89.95 {
            ((-along_x[2]).atan2(along_x[0]), 0.0)
        } else {
            (along_z[0].atan2(along_z[2]), along_x[1].atan2(along_y[1]))
        };
        WorldDegrees {
            x,
            y: WorldDegrees::to_tenth(y.to_degrees()),
            z: WorldDegrees::to_tenth(z.to_degrees()),
        }
    }

    /// The body's x, y and z axes in the world's coordinate frame, each an `[x, y, z]` of unit length, worked in
    /// f64. A quaternion that is not of unit length gives the axes of the one it scales.
    #[must_use]
    pub fn axes(self) -> [[f64; 3]; 3] {
        let [x, y, z, w] = self.0.to_array().map(f64::from);
        let scale = 2.0 / (x * x + y * y + z * z + w * w);
        [
            [
                1.0 - scale * (y * y + z * z),
                scale * (x * y + w * z),
                scale * (x * z - w * y),
            ],
            [
                scale * (x * y - w * z),
                1.0 - scale * (x * x + z * z),
                scale * (y * z + w * x),
            ],
            [
                scale * (x * z + w * y),
                scale * (y * z - w * x),
                1.0 - scale * (x * x + y * y),
            ],
        ]
    }
}

/// An angular velocity in radians per second: a turn about the vector's direction, by the right-hand rule,
/// in the world's coordinate frame that [`WorldMetres`] is in.
#[repr(transparent)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct WorldRadiansPerSecond(pub Vec3);

/// An acceleration's size, in metres per second squared.
#[repr(transparent)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct MetresPerSecondSquared(pub f32);

#[cfg(test)]
mod tests {
    use glam::Vec3;

    use super::{BodyToWorld, WorldDegrees};

    /// The f32 nearest `tenths` tenths of a degree.
    fn degrees(tenths: i32) -> f32 {
        (f64::from(tenths) / 10.0) as f32
    }

    fn angles(x: i32, y: i32, z: i32) -> WorldDegrees {
        WorldDegrees {
            x: degrees(x),
            y: degrees(y),
            z: degrees(z),
        }
    }

    fn bits(angles: WorldDegrees) -> [u32; 3] {
        [angles.x, angles.y, angles.z].map(f32::to_bits)
    }

    /// The farthest apart that two rotations put one corner of a unit cube, in edge lengths.
    fn apart(a: BodyToWorld, b: BodyToWorld) -> f32 {
        let mut farthest = 0.0_f32;
        for corner in 0..8_u8 {
            let side = |bit: u8| if corner & bit == 0 { -0.5 } else { 0.5 };
            let corner = Vec3::new(side(1), side(2), side(4));
            farthest = farthest.max((a.0 * corner).distance(b.0 * corner));
        }
        farthest
    }

    #[test]
    fn angles_on_the_grid_come_back_as_the_same_values() {
        // Every x short of 90 either way, each with the next 40 of a run of y and z that takes every tenth of
        // their ranges in turn, both ends included: neither stride shares a factor with their 3600.
        let mut turn = 0_i32;
        for x in -899..=899 {
            for _ in 0..40 {
                turn += 1;
                let y = (turn * 1801).rem_euclid(3600) - 1799;
                let z = (turn * 7 + turn / 3600).rem_euclid(3600) - 1799;
                let given = angles(x, y, z);
                let back = BodyToWorld::from_degrees(given).to_degrees();
                assert_eq!(bits(back), bits(given), "{given:?} came back as {back:?}");
            }
        }
        // Every y against every whole ten degrees of z, at the steepest x and level.
        for x in [-899, 0, 899] {
            for y in -1799..=1800 {
                for z in (-1700..=1800).step_by(100) {
                    let given = angles(x, y, z);
                    let back = BodyToWorld::from_degrees(given).to_degrees();
                    assert_eq!(bits(back), bits(given), "{given:?} came back as {back:?}");
                }
            }
        }
        let steep = WorldDegrees {
            x: 89.9,
            y: 170.0,
            z: -170.0,
        };
        assert_eq!(BodyToWorld::from_degrees(steep).to_degrees(), steep);
    }

    #[test]
    fn at_an_x_of_90_the_angles_come_back_with_no_z_and_name_the_same_turn() {
        for x in [-900, 900] {
            for y in (-1799..=1800).step_by(61) {
                for z in (-1799..=1800).step_by(83) {
                    let given = angles(x, y, z);
                    let turn = BodyToWorld::from_degrees(given);
                    let back = turn.to_degrees();
                    assert_eq!(back.x.to_bits(), given.x.to_bits(), "{given:?}");
                    assert_eq!(back.z.to_bits(), 0.0_f32.to_bits(), "{given:?}");
                    let off = apart(BodyToWorld::from_degrees(back), turn);
                    assert!(off < 1e-5, "{given:?} came back as {back:?}, {off} off");
                }
            }
        }
        let typed = angles(900, 200, 300);
        let back = BodyToWorld::from_degrees(typed).to_degrees();
        assert_eq!(bits(back), bits(angles(900, -100, 0)));
    }

    #[test]
    fn the_turn_is_about_the_worlds_z_then_x_then_y_by_the_right_hand_rule() {
        let close = |a: Vec3, b: Vec3| a.distance(b) < 1e-6;
        let turned = |x, y, z, body: Vec3| BodyToWorld::from_degrees(angles(x, y, z)).0 * body;
        assert!(close(turned(0, 0, 900, Vec3::X), Vec3::Y));
        assert!(close(turned(900, 0, 0, Vec3::Y), Vec3::Z));
        assert!(close(turned(0, 900, 0, Vec3::Z), Vec3::X));
        // About z, x goes to y; then about x, y goes to z; then about y, z goes to x.
        assert!(close(turned(900, 900, 900, Vec3::X), Vec3::X));
        // About z, x goes to y; then the turn about y leaves it.
        assert!(close(turned(0, 900, 900, Vec3::X), Vec3::Y));

        // The three turns made one after another with glam's own.
        for given in [
            angles(123, -456, 1789),
            angles(-899, 1800, 3),
            angles(450, 1, -900),
        ] {
            let radians = |degrees: f32| degrees.to_radians();
            let expected = glam::Quat::from_rotation_y(radians(given.y))
                * glam::Quat::from_rotation_x(radians(given.x))
                * glam::Quat::from_rotation_z(radians(given.z));
            let off = apart(BodyToWorld::from_degrees(given), BodyToWorld(expected));
            assert!(off < 1e-6, "{given:?}: {off} off");
        }
    }

    #[test]
    fn no_turn_is_the_identity_and_no_angle_is_written_as_minus_0_or_minus_180() {
        let level = BodyToWorld::from_degrees(angles(0, 0, 0));
        assert_eq!(level, BodyToWorld(glam::Quat::IDENTITY));
        assert_eq!(bits(level.to_degrees()), [0; 3]);
        assert_eq!(
            bits(BodyToWorld(-glam::Quat::IDENTITY).to_degrees()),
            [0; 3]
        );
        let half = WorldDegrees {
            x: -0.0,
            y: -180.0,
            z: -180.0,
        };
        assert_eq!(
            bits(BodyToWorld::from_degrees(half).to_degrees()),
            bits(angles(0, 1800, 1800))
        );
    }

    #[test]
    fn an_angle_is_rounded_to_a_tenth_as_the_angles_of_a_turn_are() {
        for (given, expected) in [
            (12.04, 12.0),
            (12.06, 12.1),
            (-12.06, -12.1),
            (0.15, 0.2),
            (0.35, 0.4),
            (-0.35, -0.4),
            (7.25, 7.3),
            (0.04, 0.0),
            (-0.04, 0.0),
            (-0.0, 0.0),
            (90.0, 90.0),
            (-90.0, -90.0),
            (180.0, 180.0),
            (-180.0, 180.0),
            (-179.96, 180.0),
            (-179.9, -179.9),
        ] {
            let rounded: f32 = WorldDegrees::to_tenth(given);
            let expected: f32 = expected;
            assert_eq!(rounded.to_bits(), expected.to_bits(), "{given}");
        }
    }

    #[test]
    fn a_bodys_axes_are_where_its_rotation_takes_them_whatever_the_quaternions_length() {
        let turn = BodyToWorld::from_degrees(angles(301, -1204, 77));
        // Within the length an authored body may have.
        let longer = BodyToWorld(turn.0 * 1.000_09);
        for rotation in [turn, longer] {
            let axes = rotation.axes();
            for (axis, body) in axes.iter().zip([Vec3::X, Vec3::Y, Vec3::Z]) {
                let world = Vec3::from_array(axis.map(|part| part as f32));
                assert!(world.distance(turn.0 * body) < 1e-6, "{axis:?} {body:?}");
                let length = axis.iter().map(|part| part * part).sum::<f64>().sqrt();
                assert!((length - 1.0).abs() < 1e-12, "{length}");
            }
        }
    }
}
