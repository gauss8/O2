//! The narrow phase: the contact points of one pair of bodies, or of one body and the ground.
//!
//! Its design is in `docs/design/rigid-solver.md`.

use glam::{Mat3, Vec3};

use super::{Collider, Form};

/// The second place of a pair whose first body meets the ground.
pub(super) const GROUND: usize = usize::MAX;

/// A length below which two points count as one, in metres.
const TINY: f32 = 1e-6;
/// How far outside a face's edge a point of the other body still counts as over the face, in metres. Two
/// boxes stacked edge on edge then keep the corners they share, whichever way rounding puts them.
const CLIP_SLOP: f32 = 0.001;
/// How much less two bricks must overlap along the second brick's face than along the first's before the
/// second's face is the one the points are made on, in metres: the choice then holds from step to step.
const FACE_SWITCH: f32 = 0.0005;
/// How much less two bricks must overlap along a pair of edges than along any face before the contact is
/// made on the edges, in metres.
const EDGE_SWITCH: f32 = 0.001;
/// Points no deeper than this below the deepest count as equally deep when four are chosen, in metres.
const DEPTH_TIE: f32 = 0.0001;
/// The bit of a feature id that marks a point made by two edges.
const EDGE_ID: u32 = 1 << 31;
/// The bit of a feature id that marks a point made by a corner of one brick and the other brick.
const CORNER_ID: u32 = 1 << 30;

/// One contact point.
#[derive(Clone, Copy, Debug)]
pub(super) struct Point {
    /// The point, in the world: midway between the two surfaces.
    pub(super) point: Vec3,
    /// The distance between the surfaces along the normal, below zero where they overlap.
    pub(super) separation: f32,
    /// The features that made the point: the same from step to step while the same features touch.
    pub(super) id: u32,
}

/// The contact points of one pair: at most four, ordered by id.
#[derive(Clone, Copy, Debug)]
pub(super) struct Manifold {
    /// The unit normal, from the pair's first body to its second; for the ground, straight down.
    pub(super) normal: Vec3,
    /// The points held in `points`.
    pub(super) count: usize,
    pub(super) points: [Point; 4],
}

impl Manifold {
    /// A pair that does not touch.
    pub(super) const NONE: Self = Self {
        normal: Vec3::Y,
        count: 0,
        points: [Point {
            point: Vec3::ZERO,
            separation: 0.0,
            id: 0,
        }; 4],
    };

    fn one(normal: Vec3, point: Vec3, separation: f32) -> Self {
        let mut manifold = Self::NONE;
        manifold.normal = normal;
        manifold.push(Point {
            point,
            separation,
            id: 0,
        });
        manifold
    }

    /// Adds a point, keeping the points ordered by id. A fifth point is dropped.
    fn push(&mut self, point: Point) {
        if self.count == self.points.len() {
            return;
        }
        let mut at = self.count;
        while at > 0 && self.points[at - 1].id > point.id {
            self.points[at] = self.points[at - 1];
            at -= 1;
        }
        self.points[at] = point;
        self.count += 1;
    }

    /// The same contact seen from the pair's other body.
    fn flipped(mut self) -> Self {
        self.normal = -self.normal;
        self
    }
}

/// -1 below zero, 1 otherwise.
fn sign(value: f32) -> f32 {
    if value < 0.0 { -1.0 } else { 1.0 }
}

/// The manifold of `pair`: two bodies by their places in `colliders`, or a body and [`GROUND`].
///
/// Two surfaces get a point when they are no farther apart than `margin` and the distance the pair can close
/// in one step. The manifold depends on the two colliders alone.
pub(super) fn collide(colliders: &[Collider], (a, b): (usize, usize), margin: f32) -> Manifold {
    let first = &colliders[a];
    if b == GROUND {
        return ground(first, margin + first.drift.length() + first.spin);
    }
    let second = &colliders[b];
    let reach = margin + (second.drift - first.drift).length() + first.spin + second.spin;
    match (first.form, second.form) {
        (Form::Ball { radius: ra }, Form::Ball { radius: rb }) => {
            ball_ball(first.centre, ra, second.centre, rb, reach)
        }
        (Form::Brick { half }, Form::Ball { radius }) => {
            brick_ball(first, half, second.centre, radius, reach)
        }
        (Form::Ball { radius }, Form::Brick { half }) => {
            brick_ball(second, half, first.centre, radius, reach).flipped()
        }
        (Form::Brick { half: ha }, Form::Brick { half: hb }) => {
            brick_brick(first, ha, second, hb, reach)
        }
        (Form::Ghost, _) | (_, Form::Ghost) => Manifold::NONE,
    }
}

fn ground(body: &Collider, reach: f32) -> Manifold {
    match body.form {
        Form::Ball { radius } => {
            let separation = body.centre.y - radius;
            if separation <= reach {
                let point = Vec3::new(body.centre.x, separation * 0.5, body.centre.z);
                Manifold::one(Vec3::NEG_Y, point, separation)
            } else {
                Manifold::NONE
            }
        }
        Form::Brick { half } => {
            let mut corners = [(0.0_f32, 0_u32, Vec3::ZERO); 8];
            for (index, corner) in (0_u32..).zip(&mut corners) {
                let local = Vec3::new(
                    if index & 1 == 0 { -half.x } else { half.x },
                    if index & 2 == 0 { -half.y } else { half.y },
                    if index & 4 == 0 { -half.z } else { half.z },
                );
                let world = body.centre + body.turn * local;
                *corner = (world.y, index, world);
            }
            // The four lowest corners, a tie going to the lower index.
            corners.sort_unstable_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
            let mut manifold = Manifold::NONE;
            manifold.normal = Vec3::NEG_Y;
            for (height, id, world) in corners.into_iter().take(4) {
                if height <= reach {
                    manifold.push(Point {
                        point: Vec3::new(world.x, height * 0.5, world.z),
                        separation: height,
                        id,
                    });
                }
            }
            manifold
        }
        Form::Ghost => Manifold::NONE,
    }
}

fn ball_ball(ca: Vec3, ra: f32, cb: Vec3, rb: f32, reach: f32) -> Manifold {
    let between = cb - ca;
    let distance = between.length();
    // Two centres at one point have no direction between them: the normal is then straight up.
    let (normal, distance) = if distance > TINY {
        (between / distance, distance)
    } else {
        (Vec3::Y, 0.0)
    };
    let separation = distance - ra - rb;
    if separation <= reach {
        Manifold::one(normal, ca + normal * (ra + separation * 0.5), separation)
    } else {
        Manifold::NONE
    }
}

/// The contact of a brick and a ball, its normal from the brick to the ball.
fn brick_ball(brick: &Collider, half: Vec3, centre: Vec3, radius: f32, reach: f32) -> Manifold {
    let local = brick.turn.transpose() * (centre - brick.centre);
    let nearest = local.clamp(-half, half);
    let between = local - nearest;
    let distance = between.length();
    let (normal, separation, surface) = if distance > TINY {
        (between / distance, distance - radius, nearest)
    } else {
        // The centre is inside the brick: it leaves by the nearest face.
        let depths = half - local.abs();
        let axis = depths.min_position();
        let normal = Vec3::AXES[axis] * sign(local[axis]);
        let depth = depths[axis];
        (normal, -depth - radius, local + normal * depth)
    };
    if separation <= reach {
        let point = brick.centre + brick.turn * (surface + normal * (separation * 0.5));
        Manifold::one(brick.turn * normal, point, separation)
    } else {
        Manifold::NONE
    }
}

/// The axis of least overlap among a brick's three face normals: the separation along it and its index.
fn widest_face(seen: Vec3) -> (f32, usize) {
    let mut best = (seen.x, 0);
    for axis in 1..3 {
        if seen[axis] > best.0 {
            best = (seen[axis], axis);
        }
    }
    best
}

fn brick_brick(a: &Collider, ha: Vec3, b: &Collider, hb: Vec3, reach: f32) -> Manifold {
    // B's axes and centre in A's frame.
    let rel = a.turn.transpose() * b.turn;
    let offset = a.turn.transpose() * (b.centre - a.centre);
    let rel_abs = rel.abs();

    // The separation along each face normal of A, then of B.
    let along_a = offset.abs() - ha - rel_abs * hb;
    let along_b = (rel.transpose() * offset).abs() - hb - rel_abs.transpose() * ha;
    let (sep_a, axis_a) = widest_face(along_a);
    let (sep_b, axis_b) = widest_face(along_b);

    // The separation along each cross product of an edge of A and an edge of B.
    let mut edge = (f32::NEG_INFINITY, 0, 0, Vec3::ZERO);
    for i in 0..3 {
        for j in 0..3 {
            let cross = Vec3::AXES[i].cross(rel.col(j));
            let length = cross.length();
            // Edges that are nearly parallel separate no better than a face does.
            if length < 1e-3 {
                continue;
            }
            let axis = cross / length;
            let separation = offset.dot(axis).abs()
                - ha.dot(axis.abs())
                - hb.dot((rel.transpose() * axis).abs());
            if separation > edge.0 {
                edge = (separation, i, j, axis);
            }
        }
    }

    let second_face = sep_b > sep_a + FACE_SWITCH;
    let face = if second_face { sep_b } else { sep_a };
    if face.max(edge.0) > reach {
        return Manifold::NONE;
    }
    if edge.0 > face + EDGE_SWITCH {
        let (separation, i, j, axis) = edge;
        let seen = Seen {
            reference: a,
            half: ha,
            other_half: hb,
            rel,
            offset,
        };
        return seen.edges((i, j), axis, separation);
    }
    if second_face {
        let seen = Seen {
            reference: b,
            half: hb,
            other_half: ha,
            rel: rel.transpose(),
            offset: -(rel.transpose() * offset),
        };
        seen.manifold(axis_b, reach, true)
    } else {
        let seen = Seen {
            reference: a,
            half: ha,
            other_half: hb,
            rel,
            offset,
        };
        seen.manifold(axis_a, reach, false)
    }
}

/// A corner of the polygon the other brick's face is cut to, in the reference brick's frame, with the two
/// lines that meet in it: each an edge of that face, 0 to 3, or a side of the reference face, 4 to 7.
#[derive(Clone, Copy)]
struct Corner {
    at: Vec3,
    line_in: u32,
    line_out: u32,
}

/// A candidate contact point of two faces.
#[derive(Clone, Copy)]
struct Candidate {
    /// The point in the reference brick's frame, midway between the faces.
    at: Vec3,
    separation: f32,
    id: u32,
}

/// Two bricks seen in the frame of one of them, the reference brick.
struct Seen<'a> {
    reference: &'a Collider,
    half: Vec3,
    other_half: Vec3,
    /// The other brick's axes, in the reference brick's frame.
    rel: Mat3,
    /// The other brick's centre, in the reference brick's frame.
    offset: Vec3,
}

impl Seen<'_> {
    /// The manifold on the reference brick's face along `axis`. `second` says the reference brick is the
    /// pair's second, so that the normal still points from the first to the second.
    fn manifold(&self, axis: usize, reach: f32, second: bool) -> Manifold {
        let side = sign(self.offset[axis]);
        let (u, v) = ((axis + 1) % 3, (axis + 2) % 3);

        // The face of the other brick that looks back the most squarely at the reference face.
        let mut facing = 0;
        for k in 1..3 {
            if self.rel.col(k)[axis].abs() > self.rel.col(facing)[axis].abs() {
                facing = k;
            }
        }
        let facing_side = -sign(self.rel.col(facing)[axis] * side);
        let centre = self.offset + self.rel.col(facing) * (facing_side * self.other_half[facing]);
        let (f1, f2) = ((facing + 1) % 3, (facing + 2) % 3);
        let e1 = self.rel.col(f1) * self.other_half[f1];
        let e2 = self.rel.col(f2) * self.other_half[f2];
        let quad = [
            centre + e1 + e2,
            centre - e1 + e2,
            centre - e1 - e2,
            centre + e1 - e2,
        ];

        let mut polygon = [Corner {
            at: Vec3::ZERO,
            line_in: 0,
            line_out: 0,
        }; 8];
        let mut count = 4;
        for (index, (corner, at)) in (0_u32..).zip(polygon.iter_mut().zip(quad)) {
            *corner = Corner {
                at,
                line_in: (index + 3) % 4,
                line_out: index,
            };
        }
        // Cut by the four sides of the reference face, each moved out by the slop.
        for (line, (along, towards)) in (4_u32..).zip([(u, 1.0), (u, -1.0), (v, 1.0), (v, -1.0)]) {
            let limit = self.half[along] + CLIP_SLOP;
            count = cut(&mut polygon, count, line, |at| towards * at[along] - limit);
        }

        if count == 0 {
            // No part of the other brick's face lies over the reference face: the bricks are nearest at
            // their corners.
            return self.corners(axis, reach, second);
        }

        let face_id = u32::from(second) << 20
            | (axis as u32) << 18
            | u32::from(side > 0.0) << 17
            | (facing as u32) << 15
            | u32::from(facing_side > 0.0) << 14;
        let mut candidates = [Candidate {
            at: Vec3::ZERO,
            separation: 0.0,
            id: 0,
        }; 8];
        let mut found = 0;
        for corner in &polygon[..count] {
            let separation = side * corner.at[axis] - self.half[axis];
            if separation <= reach {
                let mut at = corner.at;
                at[axis] -= side * separation * 0.5;
                let (low, high) = (
                    corner.line_in.min(corner.line_out),
                    corner.line_in.max(corner.line_out),
                );
                candidates[found] = Candidate {
                    at,
                    separation,
                    id: face_id | low << 4 | high,
                };
                found += 1;
            }
        }

        let mut manifold = Manifold::NONE;
        let normal = self.reference.turn * (Vec3::AXES[axis] * side);
        manifold.normal = if second { -normal } else { normal };
        let mut keep = |candidate: &Candidate| {
            manifold.push(Point {
                point: self.reference.centre + self.reference.turn * candidate.at,
                separation: candidate.separation,
                id: candidate.id,
            });
        };
        if found <= 4 {
            candidates[..found].iter().for_each(&mut keep);
        } else {
            four_of(&candidates[..found], (u, v))
                .into_iter()
                .flatten()
                .for_each(|index| keep(&candidates[index]));
        }
        manifold
    }

    /// The contact of the two bricks where they are nearest at a corner of one: at most two points, each a
    /// corner of one brick and the point of the other nearest to it. `axis` is the reference brick's face
    /// normal the bricks overlap least along, which is the normal where a corner is inside the other brick.
    fn corners(&self, axis: usize, reach: f32, second: bool) -> Manifold {
        /// A corner, the point of the other brick nearest to it, and how far apart they are.
        #[derive(Clone, Copy)]
        struct Nearest {
            distance: f32,
            on_reference: Vec3,
            on_other: Vec3,
            id: u32,
        }
        let corner = |index: u32, half: Vec3| {
            Vec3::new(
                if index & 1 == 0 { -half.x } else { half.x },
                if index & 2 == 0 { -half.y } else { half.y },
                if index & 4 == 0 { -half.z } else { half.z },
            )
        };
        let far = Nearest {
            distance: f32::INFINITY,
            on_reference: Vec3::ZERO,
            on_other: Vec3::ZERO,
            id: 0,
        };
        // The two nearest, the nearer first; of two equally near, the one found first.
        let mut nearest = [far; 2];
        let mut offer = |found: Nearest| {
            if found.distance < nearest[0].distance {
                nearest = [found, nearest[0]];
            } else if found.distance < nearest[1].distance {
                nearest[1] = found;
            }
        };
        for index in 0..8 {
            // A corner of the other brick against the reference brick, in the reference brick's frame.
            let on_other = self.offset + self.rel * corner(index, self.other_half);
            let on_reference = on_other.clamp(-self.half, self.half);
            offer(Nearest {
                distance: on_other.distance(on_reference),
                on_reference,
                on_other,
                id: index,
            });
        }
        for index in 0..8 {
            // A corner of the reference brick against the other brick, in the other brick's frame.
            let on_reference = corner(index, self.half);
            let seen = self.rel.transpose() * (on_reference - self.offset);
            let held = seen.clamp(-self.other_half, self.other_half);
            offer(Nearest {
                distance: seen.distance(held),
                on_reference,
                on_other: self.offset + self.rel * held,
                id: 8 + index,
            });
        }

        let first = nearest[0];
        if first.distance > reach {
            return Manifold::NONE;
        }
        let side = sign(self.offset[axis]);
        let (normal, inside) = if first.distance > TINY {
            ((first.on_other - first.on_reference) / first.distance, None)
        } else {
            let overlap = self.offset[axis].abs()
                - self.half[axis]
                - self.rel.abs().row(axis).dot(self.other_half);
            (Vec3::AXES[axis] * side, Some(overlap))
        };
        let mut manifold = Manifold::NONE;
        let world = self.reference.turn * normal;
        manifold.normal = if second { -world } else { world };
        for found in nearest {
            // The second point is kept where it is as near as the first and is another place: two
            // parallel edges are nearest at both their ends.
            let same_place =
                found.id != first.id && found.on_other.distance(first.on_other) <= CLIP_SLOP;
            if found.distance > first.distance + DEPTH_TIE || same_place {
                continue;
            }
            manifold.push(Point {
                point: self.reference.centre
                    + self.reference.turn * ((found.on_reference + found.on_other) * 0.5),
                separation: inside.unwrap_or(found.distance),
                id: CORNER_ID | found.id,
            });
        }
        manifold
    }

    /// The contact of an edge of the reference brick along its axis `i` and an edge of the other along its
    /// axis `j`, which are apart by `separation` along `axis`, a unit vector in the reference brick's frame.
    /// The reference brick is the pair's first, so the normal points from it to the other.
    fn edges(&self, (i, j): (usize, usize), axis: Vec3, separation: f32) -> Manifold {
        let normal = if axis.dot(self.offset) < 0.0 {
            -axis
        } else {
            axis
        };
        let normal_b = self.rel.transpose() * normal;

        // The reference brick's edge farthest along the normal and the other's farthest against it: a
        // point of each, and which of the four edges along its axis each is.
        let mut on_a = Vec3::ZERO;
        let mut on_b = Vec3::ZERO;
        let mut which = 0_u32;
        for k in 0..3 {
            if k != i {
                let side = sign(normal[k]);
                on_a[k] = side * self.half[k];
                which = (which << 1) | u32::from(side > 0.0);
            }
            if k != j {
                let side = -sign(normal_b[k]);
                on_b[k] = side * self.other_half[k];
                which = (which << 1) | u32::from(side > 0.0);
            }
        }
        let on_b = self.offset + self.rel * on_b;

        // The nearest points of the two edges' lines, each held to its edge's length.
        let along_a = Vec3::AXES[i];
        let along_b = self.rel.col(j);
        let between = on_a - on_b;
        let cosine = along_a.dot(along_b);
        let d1 = along_a.dot(between);
        let d2 = along_b.dot(between);
        let scale = 1.0 - cosine * cosine;
        let alpha = ((cosine * d2 - d1) / scale).clamp(-self.half[i], self.half[i]);
        let beta = ((d2 - cosine * d1) / scale).clamp(-self.other_half[j], self.other_half[j]);
        let nearest_a = on_a + along_a * alpha;
        let nearest_b = on_b + along_b * beta;

        let mut manifold = Manifold::NONE;
        manifold.normal = self.reference.turn * normal;
        manifold.push(Point {
            point: self.reference.centre + self.reference.turn * ((nearest_a + nearest_b) * 0.5),
            separation,
            id: EDGE_ID | (i as u32) << 8 | (j as u32) << 4 | which,
        });
        manifold
    }
}

/// Cuts the convex polygon in `polygon[..count]` to the side of a line where `outside` is not above zero,
/// and returns the count of the corners left. A corner the cut makes lies on `line`.
fn cut(polygon: &mut [Corner; 8], count: usize, line: u32, outside: impl Fn(Vec3) -> f32) -> usize {
    let before = *polygon;
    let mut kept = 0;
    let mut push = |corner: Corner| {
        if kept < polygon.len() {
            polygon[kept] = corner;
            kept += 1;
        }
    };
    for index in 0..count {
        let from = before[index];
        let to = before[(index + 1) % count];
        let (d_from, d_to) = (outside(from.at), outside(to.at));
        let crossing = || from.at + (to.at - from.at) * (d_from / (d_from - d_to));
        match (d_from <= 0.0, d_to <= 0.0) {
            (true, true) => push(to),
            (true, false) => push(Corner {
                at: crossing(),
                line_in: from.line_out,
                line_out: line,
            }),
            (false, true) => {
                push(Corner {
                    at: crossing(),
                    line_in: line,
                    line_out: from.line_out,
                });
                push(to);
            }
            (false, false) => {}
        }
    }
    kept
}

/// Chooses at most four of more than four candidate points, by their places `(u, v)` in the reference
/// face: the deepest, the one farthest from it, and the one farthest from the line through those two on
/// each side of it. So the four span the contact and hold the deepest overlap.
fn four_of(candidates: &[Candidate], (u, v): (usize, usize)) -> [Option<usize>; 4] {
    let place = |index: usize| (candidates[index].at[u], candidates[index].at[v]);
    let deepest = candidates
        .iter()
        .map(|candidate| candidate.separation)
        .fold(f32::INFINITY, f32::min);
    // Among points equally deep, the one farthest along a fixed slant of the face, so that rounding in
    // the depths of a flat contact does not change the choice from step to step.
    let slant = |index: usize| {
        let (pu, pv) = place(index);
        0.8 * pu + 0.6 * pv
    };
    let mut first = None;
    for (index, candidate) in candidates.iter().enumerate() {
        if candidate.separation <= deepest + DEPTH_TIE
            && first.is_none_or(|best| slant(index) < slant(best))
        {
            first = Some(index);
        }
    }
    let Some(first) = first else {
        return [None; 4];
    };
    let (au, av) = place(first);

    let mut second = first;
    let mut farthest = 0.0;
    for index in 0..candidates.len() {
        let (pu, pv) = place(index);
        let distance = (pu - au) * (pu - au) + (pv - av) * (pv - av);
        if distance > farthest {
            farthest = distance;
            second = index;
        }
    }
    if second == first {
        return [Some(first), None, None, None];
    }
    let (bu, bv) = place(second);

    let mut left = (0.0, None);
    let mut right = (0.0, None);
    for index in 0..candidates.len() {
        let (pu, pv) = place(index);
        let area = (bu - au) * (pv - av) - (bv - av) * (pu - au);
        if area > left.0 {
            left = (area, Some(index));
        }
        if area < right.0 {
            right = (area, Some(index));
        }
    }
    [Some(first), Some(second), left.1, right.1]
}

#[cfg(test)]
mod tests {
    use glam::{Mat3, Quat, Vec3};

    use super::super::{Collider, Form};
    use super::{GROUND, collide};

    const MARGIN: f32 = 0.004;

    fn brick(centre: Vec3, turn: Quat, half: Vec3) -> Collider {
        Collider {
            centre,
            turn: Mat3::from_quat(turn),
            form: Form::Brick { half },
            drift: Vec3::ZERO,
            spin: 0.0,
        }
    }

    fn ball(centre: Vec3, radius: f32) -> Collider {
        Collider {
            centre,
            turn: Mat3::IDENTITY,
            form: Form::Ball { radius },
            drift: Vec3::ZERO,
            spin: 0.0,
        }
    }

    fn close(a: Vec3, b: Vec3) -> bool {
        (a - b).abs().max_element() < 1e-5
    }

    #[test]
    fn a_cube_stacked_on_a_cube_touches_at_the_four_corners_of_the_shared_face() {
        let half = Vec3::splat(0.25);
        let bodies = [
            brick(Vec3::new(0.0, 0.25, 0.0), Quat::IDENTITY, half),
            brick(Vec3::new(0.0, 0.748, 0.0), Quat::IDENTITY, half),
        ];
        let manifold = collide(&bodies, (0, 1), MARGIN);
        assert!(close(manifold.normal, Vec3::Y), "{}", manifold.normal);
        assert_eq!(manifold.count, 4);
        let points = &manifold.points[..manifold.count];
        for point in points {
            assert!(
                (point.separation + 0.002).abs() < 1e-5,
                "{}",
                point.separation
            );
            assert!((point.point.y - 0.499).abs() < 1e-5, "{}", point.point);
            assert!((point.point.x.abs() - 0.25).abs() < 1e-5, "{}", point.point);
            assert!((point.point.z.abs() - 0.25).abs() < 1e-5, "{}", point.point);
        }
        assert!(points.is_sorted_by_key(|point| point.id));
        let mut ids: Vec<u32> = points.iter().map(|point| point.id).collect();
        ids.dedup();
        assert_eq!(ids.len(), 4, "each corner has an id of its own");

        // Moved by less than the slop along the face, the same four features touch.
        let mut nudged = bodies;
        nudged[1].centre += Vec3::new(0.0004, 0.0, -0.0003);
        let again = collide(&nudged, (0, 1), MARGIN);
        assert_eq!(
            again.points[..again.count]
                .iter()
                .map(|point| point.id)
                .collect::<Vec<u32>>(),
            points.iter().map(|point| point.id).collect::<Vec<u32>>()
        );
    }

    #[test]
    fn bricks_farther_apart_than_the_margin_do_not_touch_and_nearer_ones_do() {
        let half = Vec3::new(0.4, 0.25, 0.2);
        let lower = brick(Vec3::new(0.0, 0.25, 0.0), Quat::IDENTITY, half);
        let turn = Quat::from_rotation_y(0.4);
        let far = [lower, brick(Vec3::new(0.1, 0.755, 0.0), turn, half)];
        assert_eq!(collide(&far, (0, 1), MARGIN).count, 0);
        let near = [lower, brick(Vec3::new(0.1, 0.753, 0.0), turn, half)];
        let manifold = collide(&near, (0, 1), MARGIN);
        assert!(manifold.count >= 3, "{} points", manifold.count);
        for point in &manifold.points[..manifold.count] {
            assert!(
                (point.separation - 0.003).abs() < 1e-5,
                "{}",
                point.separation
            );
        }
    }

    #[test]
    fn a_turned_brick_on_a_brick_keeps_at_most_four_points_that_span_the_overlap() {
        let half = Vec3::new(0.4, 0.25, 0.2);
        let bodies = [
            brick(Vec3::new(0.0, 0.25, 0.0), Quat::IDENTITY, half),
            brick(
                Vec3::new(0.05, 0.75, 0.02),
                Quat::from_rotation_y(0.7),
                half,
            ),
        ];
        let manifold = collide(&bodies, (0, 1), MARGIN);
        assert_eq!(manifold.count, 4);
        let points = &manifold.points[..manifold.count];
        let spread = |axis: fn(Vec3) -> f32| {
            let values = points.iter().map(|point| axis(point.point));
            values.clone().fold(f32::MIN, f32::max) - values.fold(f32::MAX, f32::min)
        };
        assert!(spread(|point| point.x) > 0.5, "{points:?}");
        assert!(spread(|point| point.z) > 0.3, "{points:?}");
    }

    #[test]
    fn an_edge_against_the_second_bricks_face_touches_at_the_edges_two_ends() {
        // The first brick is rolled an eighth of a turn, so an edge along z points up into the slab above it:
        // the slab's face is the one the points are made on, and the normal still points from the first.
        let top = 0.25 * std::f32::consts::SQRT_2;
        let bodies = [
            brick(
                Vec3::ZERO,
                Quat::from_rotation_z(std::f32::consts::FRAC_PI_4),
                Vec3::splat(0.25),
            ),
            brick(
                Vec3::new(0.1, top + 0.1 - 0.002, 0.05),
                Quat::IDENTITY,
                Vec3::new(1.0, 0.1, 1.0),
            ),
        ];
        let manifold = collide(&bodies, (0, 1), MARGIN);
        assert!(close(manifold.normal, Vec3::Y), "{}", manifold.normal);
        assert_eq!(manifold.count, 2);
        let points = &manifold.points[..manifold.count];
        assert_ne!(points[0].id, points[1].id);
        for point in points {
            assert!(
                (point.separation + 0.002).abs() < 1e-5,
                "{}",
                point.separation
            );
            assert!(
                (point.point.y - (top - 0.001)).abs() < 1e-5,
                "{}",
                point.point
            );
            assert!(point.point.x.abs() < 1e-5, "{}", point.point);
            assert!((point.point.z.abs() - 0.25).abs() < 1e-5, "{}", point.point);
        }

        // Swapped, the slab is the first brick and the normal points down from it.
        let swapped = [bodies[1], bodies[0]];
        let manifold = collide(&swapped, (0, 1), MARGIN);
        assert!(close(manifold.normal, Vec3::NEG_Y), "{}", manifold.normal);
        assert_eq!(manifold.count, 2);
    }

    #[test]
    fn bricks_whose_faces_do_not_lie_over_each_other_meet_at_their_nearest_corners() {
        // Two cubes apart along the diagonal of x and z: their upright edges are parallel, and nearest
        // at both ends.
        let half = Vec3::splat(0.5);
        let mut bodies = [
            brick(Vec3::ZERO, Quat::IDENTITY, half),
            brick(Vec3::new(1.05, 0.0, 1.05), Quat::IDENTITY, half),
        ];
        assert_eq!(
            collide(&bodies, (0, 1), MARGIN).count,
            0,
            "farther than the margin"
        );
        bodies[1].drift = Vec3::new(-0.2, 0.0, -0.2);
        let manifold = collide(&bodies, (0, 1), MARGIN);
        let diagonal = Vec3::new(1.0, 0.0, 1.0).normalize();
        assert!(close(manifold.normal, diagonal), "{}", manifold.normal);
        assert_eq!(manifold.count, 2);
        let points = &manifold.points[..manifold.count];
        assert_ne!(points[0].id, points[1].id);
        for point in points {
            assert!((point.separation - 0.05 * std::f32::consts::SQRT_2).abs() < 1e-5);
            assert!(close(
                point.point * Vec3::new(1.0, 0.0, 1.0),
                Vec3::new(0.525, 0.0, 0.525)
            ));
            assert!((point.point.y.abs() - 0.5).abs() < 1e-5, "{}", point.point);
        }
        // Seen from the other cube, the normal turns round.
        let swapped = [bodies[1], bodies[0]];
        let manifold = collide(&swapped, (0, 1), MARGIN);
        assert!(close(manifold.normal, -diagonal), "{}", manifold.normal);
        assert_eq!(manifold.count, 2);

        // Apart along all three axes, the cubes are nearest at one corner each.
        bodies[1].centre = Vec3::new(1.05, 1.05, 1.05);
        bodies[1].drift = Vec3::splat(-0.2);
        let manifold = collide(&bodies, (0, 1), MARGIN);
        assert_eq!(manifold.count, 1);
        assert!(
            close(manifold.normal, Vec3::ONE.normalize()),
            "{}",
            manifold.normal
        );
        assert!((manifold.points[0].separation - 0.05 * 3.0_f32.sqrt()).abs() < 1e-5);
        assert!(close(manifold.points[0].point, Vec3::splat(0.525)));
    }

    #[test]
    fn crossed_edges_touch_at_one_point_between_them() {
        let half = Vec3::new(0.5, 0.1, 0.1);
        // The upper brick is rolled an eighth of a turn about its length, so an edge points down, and
        // turned across the lower one, which is rolled the same way, so an edge points up.
        let roll = Quat::from_rotation_x(std::f32::consts::FRAC_PI_4);
        let cross = Quat::from_rotation_y(std::f32::consts::FRAC_PI_2);
        let reach = 0.1 * std::f32::consts::SQRT_2;
        let bodies = [
            brick(Vec3::ZERO, roll, half),
            brick(Vec3::new(0.0, 2.0 * reach - 0.002, 0.0), cross * roll, half),
        ];
        let manifold = collide(&bodies, (0, 1), MARGIN);
        assert_eq!(manifold.count, 1);
        assert!(close(manifold.normal, Vec3::Y), "{}", manifold.normal);
        let point = manifold.points[0];
        assert!(
            (point.separation + 0.002).abs() < 1e-5,
            "{}",
            point.separation
        );
        assert!(
            close(point.point, Vec3::new(0.0, reach - 0.001, 0.0)),
            "{}",
            point.point
        );
    }

    #[test]
    fn a_ball_meets_a_brick_from_outside_and_from_inside() {
        let half = Vec3::new(0.4, 0.25, 0.2);
        let block = brick(Vec3::ZERO, Quat::IDENTITY, half);
        let outside = [block, ball(Vec3::new(0.0, 0.74, 0.0), 0.5)];
        let manifold = collide(&outside, (0, 1), MARGIN);
        assert_eq!(manifold.count, 1);
        assert!(close(manifold.normal, Vec3::Y));
        assert!((manifold.points[0].separation + 0.01).abs() < 1e-6);
        assert!(close(manifold.points[0].point, Vec3::new(0.0, 0.245, 0.0)));

        // The ball first: the normal still points from the first body to the second.
        let swapped = [outside[1], outside[0]];
        let manifold = collide(&swapped, (0, 1), MARGIN);
        assert!(close(manifold.normal, Vec3::NEG_Y));

        // A centre inside the brick leaves by the nearest face, here the one along -z.
        let inside = [block, ball(Vec3::new(0.1, 0.0, -0.15), 0.5)];
        let manifold = collide(&inside, (0, 1), MARGIN);
        assert_eq!(manifold.count, 1);
        assert!(close(manifold.normal, Vec3::NEG_Z), "{}", manifold.normal);
        assert!((manifold.points[0].separation + 0.55).abs() < 1e-6);
        assert!(manifold.points[0].point.is_finite());

        // A centre at the brick's own centre still gets a finite normal.
        let centred = [block, ball(Vec3::ZERO, 0.5)];
        let manifold = collide(&centred, (0, 1), MARGIN);
        assert_eq!(manifold.count, 1);
        assert!(manifold.normal.is_finite() && manifold.points[0].point.is_finite());
    }

    #[test]
    fn two_balls_at_one_point_get_the_normal_straight_up() {
        let bodies = [ball(Vec3::new(1.0, 2.0, 3.0), 0.25); 2];
        let manifold = collide(&bodies, (0, 1), MARGIN);
        assert_eq!(manifold.count, 1);
        assert!(close(manifold.normal, Vec3::Y));
        assert!((manifold.points[0].separation + 0.5).abs() < 1e-6);
        assert!(manifold.points[0].point.is_finite());
    }

    #[test]
    fn a_body_meets_the_ground_within_the_margin_and_the_distance_it_can_close() {
        let resting = [ball(Vec3::new(0.0, 0.503, 0.0), 0.5)];
        let manifold = collide(&resting, (0, GROUND), MARGIN);
        assert_eq!(manifold.count, 1);
        assert!(close(manifold.normal, Vec3::NEG_Y));
        assert!((manifold.points[0].separation - 0.003).abs() < 1e-6);

        let mut high = [ball(Vec3::new(0.0, 0.6, 0.0), 0.5)];
        assert_eq!(collide(&high, (0, GROUND), MARGIN).count, 0);
        // Falling 0.2 m a step, it can close the 0.1 m before the next collision.
        high[0].drift = Vec3::new(0.0, -0.2, 0.0);
        assert_eq!(collide(&high, (0, GROUND), MARGIN).count, 1);

        let half = Vec3::new(0.4, 0.25, 0.2);
        let flat = [brick(Vec3::new(0.0, 0.25, 0.0), Quat::IDENTITY, half)];
        let manifold = collide(&flat, (0, GROUND), MARGIN);
        assert_eq!(manifold.count, 4);
        for point in &manifold.points[..4] {
            assert!(point.separation.abs() < 1e-6 && point.point.y.abs() < 1e-6);
        }
        let tilted = [brick(
            Vec3::new(0.0, 0.3, 0.0),
            Quat::from_rotation_z(0.3),
            half,
        )];
        let manifold = collide(&tilted, (0, GROUND), MARGIN);
        assert_eq!(manifold.count, 2, "an edge rests on the ground");
    }
}
