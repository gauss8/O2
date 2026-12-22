//! The solve: contacts and joints as soft constraints on the bodies' velocities, and the parts of a substep.
//!
//! Its design is in `docs/design/rigid-solver.md`.

use std::f32::consts::TAU;

use glam::{Mat3, Quat, Vec3};

use super::narrow::{GROUND, Manifold, Point};
use super::{
    ALLOWED_OVERLAP, CONTACT_DAMPING, CONTACT_SHARE, FRICTION, GROUND_SHARE, Joint, KeptContact,
    PUSH_OUT, TOUCH, world_inertia,
};

/// A body as the solve moves it through one step.
#[derive(Clone, Copy, Debug)]
pub(super) struct Body {
    pub(super) velocity: Vec3,
    pub(super) angular: Vec3,
    /// How far the centre has moved since the step began.
    pub(super) delta: Vec3,
    pub(super) rotation: Quat,
    /// `rotation` as a matrix: the turn from the body's frame to the world's.
    pub(super) turn: Mat3,
    /// Zero for a body that takes no impulse.
    pub(super) inv_mass: f32,
    /// The inverse moments of inertia about the body's own axes; zero for a body that takes no impulse.
    pub(super) inv_inertia: Vec3,
    /// The inverse inertia in the world's frame, as the body is turned now.
    pub(super) world_inv_inertia: Mat3,
    /// The centre when the step began.
    pub(super) centre: Vec3,
    /// Whether gravity pulls on it.
    pub(super) falls: bool,
    /// Whether its position, velocity, angular velocity or rotation is not finite, its size is not finite
    /// and above zero, or its rotation has no length: no constraint holds it, and its rotation is left as it
    /// is.
    pub(super) ghost: bool,
    /// The radius, where it is a ball. A ball's surface is the same however it is turned: a contact point
    /// then stays where it is as the ball rolls, and does not ride round with it.
    pub(super) ball: Option<f32>,
}

impl Body {
    /// The world as a body: the last of the solve's bodies, which nothing moves. The ground and a joint's
    /// world point are parts of it.
    pub(super) const WORLD: Self = Self {
        velocity: Vec3::ZERO,
        angular: Vec3::ZERO,
        delta: Vec3::ZERO,
        rotation: Quat::IDENTITY,
        turn: Mat3::IDENTITY,
        inv_mass: 0.0,
        inv_inertia: Vec3::ZERO,
        world_inv_inertia: Mat3::ZERO,
        centre: Vec3::ZERO,
        falls: false,
        ghost: false,
        ball: None,
    };
}

/// What a frequency and a damping ratio make of a constraint over one substep.
#[derive(Clone, Copy, Debug)]
pub(super) struct Softness {
    /// The share of a position error turned into velocity, per second.
    bias_rate: f32,
    /// The share of the rigid impulse applied.
    mass_scale: f32,
    /// The share of the summed impulse given back.
    impulse_scale: f32,
}

impl Softness {
    /// The soft constraint of `hertz` and `damping` over a substep of `h` seconds.
    pub(super) fn new(hertz: f32, damping: f32, h: f32) -> Self {
        let omega = TAU * hertz;
        let a1 = 2.0 * damping + h * omega;
        let a2 = h * omega * a1;
        let a3 = (1.0 + a2).recip();
        Self {
            bias_rate: omega / a1,
            mass_scale: a2 * a3,
            impulse_scale: a3,
        }
    }
}

/// The softness of a contact between two bodies, and of one with the ground or a body that takes no impulse.
#[derive(Clone, Copy, Debug)]
pub(super) struct ContactSoftness {
    bodies: Softness,
    ground: Softness,
}

impl ContactSoftness {
    /// The softness of contacts over a substep of `h` seconds.
    pub(super) fn new(h: f32) -> Self {
        Self {
            bodies: Softness::new(CONTACT_SHARE / h, CONTACT_DAMPING, h),
            ground: Softness::new(GROUND_SHARE / h, CONTACT_DAMPING, h),
        }
    }
}

/// One direction of a contact point as a constraint on the two bodies' velocities.
#[derive(Clone, Copy, Debug, Default)]
struct Row {
    /// The first body's anchor crossed with the direction, and the second's.
    arm_a: Vec3,
    arm_b: Vec3,
    /// Each arm through its body's inverse inertia: the spin a unit impulse gives.
    spin_a: Vec3,
    spin_b: Vec3,
}

impl Row {
    fn new(direction: Vec3, r_a: Vec3, r_b: Vec3, a: &Body, b: &Body) -> Self {
        let arm_a = r_a.cross(direction);
        let arm_b = r_b.cross(direction);
        Self {
            arm_a,
            arm_b,
            spin_a: a.world_inv_inertia * arm_a,
            spin_b: b.world_inv_inertia * arm_b,
        }
    }

    /// How much the relative velocity along the direction changes for a unit impulse.
    fn give(&self, inv_mass: f32) -> f32 {
        inv_mass + self.arm_a.dot(self.spin_a) + self.arm_b.dot(self.spin_b)
    }

    /// How much the two rows' velocities change together for a unit impulse along either.
    fn give_across(&self, other: &Self) -> f32 {
        self.arm_a.dot(other.spin_a) + self.arm_b.dot(other.spin_b)
    }
}

/// The velocities of a contact's two bodies while its points are solved.
struct Moving {
    va: Vec3,
    wa: Vec3,
    vb: Vec3,
    wb: Vec3,
    inv_mass_a: f32,
    inv_mass_b: f32,
}

impl Moving {
    /// The second body's speed against the first's along `direction`, at the row's point.
    fn speed(&self, direction: Vec3, row: &Row) -> f32 {
        direction.dot(self.vb - self.va) + row.arm_b.dot(self.wb) - row.arm_a.dot(self.wa)
    }

    /// Applies `impulse` along `direction` at the row's point: against the first body, on the second.
    fn push(&mut self, direction: Vec3, row: &Row, impulse: f32) {
        self.va -= direction * (impulse * self.inv_mass_a);
        self.wa -= row.spin_a * impulse;
        self.vb += direction * (impulse * self.inv_mass_b);
        self.wb += row.spin_b * impulse;
    }
}

impl ContactPoint {
    /// The separation now, along `normal`, of a contact whose second body has moved by `moved` against the
    /// first since the step began, and whose points turn by `turn_a` and `turn_b`.
    fn separation(&self, (moved, turn_a, turn_b): (Vec3, Mat3, Mat3), normal: Vec3) -> f32 {
        let anchors = turn_b * self.local_b - turn_a * self.local_a;
        (moved + anchors).dot(normal) + self.base
    }
}

/// One contact point as the solve holds it.
#[derive(Clone, Copy, Debug, Default)]
struct ContactPoint {
    /// The point of each body's surface from the body's centre: in the body's own frame, or for a ball in
    /// the world's.
    local_a: Vec3,
    local_b: Vec3,
    /// The separation when the point was made, less the part of it that the two anchors, and the way the
    /// bodies had moved since the step began, then made.
    base: f32,
    normal: Row,
    /// One over the normal row's give; zero where neither body takes an impulse.
    normal_mass: f32,
    tangents: [Row; 2],
    /// The inverse of the two tangent rows' give, as a symmetric matrix: xx, xy, yy.
    tangent_mass: [f32; 3],
    /// The summed impulses: along the normal, and along each tangent.
    normal_impulse: f32,
    tangent_impulse: [f32; 2],
    id: u32,
}

/// The contact points of one pair as the solve holds them.
#[derive(Clone, Copy, Debug)]
pub(super) struct Contact {
    /// The pair as the broad phase names it, its second place [`GROUND`] for the ground.
    pair: (usize, usize),
    /// The places of the two bodies among the solve's bodies.
    a: usize,
    b: usize,
    normal: Vec3,
    tangents: [Vec3; 2],
    softness: Softness,
    /// Whether each body's points turn with it: not a ball's.
    turns: (bool, bool),
    count: usize,
    points: [ContactPoint; 4],
}

impl Contact {
    /// Adds each point's summed impulse to `kept`.
    pub(super) fn keep(&self, kept: &mut Vec<KeptContact>) {
        kept.extend(self.kept_points());
    }

    /// Each point's summed impulse, in the points' order.
    fn kept_points(&self) -> impl Iterator<Item = KeptContact> {
        self.points[..self.count].iter().map(|point| KeptContact {
            a: self.pair.0,
            b: self.pair.1,
            id: point.id,
            normal: point.normal_impulse,
            friction: self.tangents[0] * point.tangent_impulse[0]
                + self.tangents[1] * point.tangent_impulse[1],
        })
    }

    /// How far the second body has moved against the first since the step began, and the turn of each
    /// body's points.
    fn frame(&self, bodies: &[Body]) -> (Vec3, Mat3, Mat3) {
        let turn = |turns: bool, body: usize| {
            if turns {
                bodies[body].turn
            } else {
                Mat3::IDENTITY
            }
        };
        (
            bodies[self.b].delta - bodies[self.a].delta,
            turn(self.turns.0, self.a),
            turn(self.turns.1, self.b),
        )
    }

    /// Applies each point's summed impulse, times `scale`, to the two bodies.
    fn apply(&self, bodies: &mut [Body], scale: f32) {
        let mut moving = self.moving(bodies);
        for point in &self.points[..self.count] {
            moving.push(self.normal, &point.normal, point.normal_impulse * scale);
            moving.push(
                self.tangents[0],
                &point.tangents[0],
                point.tangent_impulse[0] * scale,
            );
            moving.push(
                self.tangents[1],
                &point.tangents[1],
                point.tangent_impulse[1] * scale,
            );
        }
        self.store(&moving, bodies);
    }

    fn moving(&self, bodies: &[Body]) -> Moving {
        let (a, b) = (&bodies[self.a], &bodies[self.b]);
        Moving {
            va: a.velocity,
            wa: a.angular,
            vb: b.velocity,
            wb: b.angular,
            inv_mass_a: a.inv_mass,
            inv_mass_b: b.inv_mass,
        }
    }

    fn store(&self, moving: &Moving, bodies: &mut [Body]) {
        bodies[self.a].velocity = moving.va;
        bodies[self.a].angular = moving.wa;
        bodies[self.b].velocity = moving.vb;
        bodies[self.b].angular = moving.wb;
    }
}

/// Two unit vectors square to `normal` and to each other.
fn tangents(normal: Vec3) -> [Vec3; 2] {
    let first = if normal.x.abs() < 0.577_35 {
        Vec3::X.cross(normal)
    } else {
        Vec3::Y.cross(normal)
    }
    .normalize();
    [first, normal.cross(first)]
}

/// One point of a contact along `normal`, held by friction along `tangents`, of two bodies where they now
/// are, starting from the impulse `was` kept.
fn contact_point(
    found: &Point,
    (normal, tangents): (Vec3, [Vec3; 2]),
    body_a: &Body,
    body_b: &Body,
    was: Option<&KeptContact>,
) -> ContactPoint {
    let inv_mass = body_a.inv_mass + body_b.inv_mass;
    let moved = body_b.delta - body_a.delta;
    // Each body is held at the point of its own surface, half the separation to its side of the point:
    // friction then turns it about its surface, however far apart the two still are. A ball is held at its
    // surface along the normal: a normal taken where the two will meet need not point at the other now.
    let half_way = normal * (found.separation * 0.5);
    let r_a = body_a.ball.map_or(
        found.point - half_way - (body_a.centre + body_a.delta),
        |radius| normal * radius,
    );
    let r_b = body_b.ball.map_or(
        found.point + half_way - (body_b.centre + body_b.delta),
        |radius| normal * -radius,
    );
    let normal_row = Row::new(normal, r_a, r_b, body_a, body_b);
    let rows = [
        Row::new(tangents[0], r_a, r_b, body_a, body_b),
        Row::new(tangents[1], r_a, r_b, body_a, body_b),
    ];
    let give = normal_row.give(inv_mass);
    let (xx, xy, yy) = (
        rows[0].give(inv_mass),
        rows[0].give_across(&rows[1]),
        rows[1].give(inv_mass),
    );
    let determinant = xx * yy - xy * xy;
    let tangent_mass = if determinant > 0.0 {
        [yy / determinant, -xy / determinant, xx / determinant]
    } else {
        [0.0; 3]
    };
    ContactPoint {
        local_a: if body_a.ball.is_some() {
            r_a
        } else {
            body_a.turn.transpose() * r_a
        },
        local_b: if body_b.ball.is_some() {
            r_b
        } else {
            body_b.turn.transpose() * r_b
        },
        base: found.separation - (moved + r_b - r_a).dot(normal),
        normal: normal_row,
        normal_mass: if give > 0.0 { give.recip() } else { 0.0 },
        tangents: rows,
        tangent_mass,
        normal_impulse: was.map_or(0.0, |point| point.normal),
        tangent_impulse: was.map_or([0.0; 2], |point| {
            [
                point.friction.dot(tangents[0]),
                point.friction.dot(tangents[1]),
            ]
        }),
        id: found.id,
    }
}

/// The contact of `pair` from its manifold, which holds a point, each point starting from the impulse of the
/// same feature id among `kept_points`, the pair's kept points.
///
/// The manifold is of the bodies where they now are, which within a step is not where the step began.
pub(super) fn contact(
    pair: (usize, usize),
    manifold: &Manifold,
    bodies: &[Body],
    kept_points: &[KeptContact],
    softness: &ContactSoftness,
) -> Contact {
    let world = bodies.len().saturating_sub(1);
    let (a, b) = (pair.0, if pair.1 == GROUND { world } else { pair.1 });
    let (body_a, body_b) = (&bodies[a], &bodies[b]);
    let normal = manifold.normal;
    let tangents = tangents(normal);
    let both_pushed = body_a.inv_mass > 0.0 && body_b.inv_mass > 0.0;
    let mut contact = Contact {
        pair,
        a,
        b,
        normal,
        tangents,
        softness: if both_pushed {
            softness.bodies
        } else {
            softness.ground
        },
        turns: (body_a.ball.is_none(), body_b.ball.is_none()),
        count: manifold.count,
        points: [ContactPoint::default(); 4],
    };
    for (point, found) in contact
        .points
        .iter_mut()
        .zip(&manifold.points[..manifold.count])
    {
        let was = kept_points.iter().find(|point| point.id == found.id);
        *point = contact_point(found, (normal, tangents), body_a, body_b, was);
    }
    contact
}

/// Makes a contact of each manifold that holds a point, in the pairs' order, each point starting from the
/// kept impulse of the same pair and feature id.
pub(super) fn prepare_contacts(
    pairs: &[(usize, usize)],
    manifolds: &[Manifold],
    bodies: &[Body],
    kept: &[KeptContact],
    softness: &ContactSoftness,
    contacts: &mut Vec<Contact>,
) {
    contacts.clear();
    // `kept` is in the pairs' order too, so one pass finds each pair's kept points.
    let mut from = 0;
    for (pair, manifold) in pairs.iter().zip(manifolds) {
        if manifold.count == 0 {
            continue;
        }
        while kept
            .get(from)
            .is_some_and(|point| (point.a, point.b) < *pair)
        {
            from += 1;
        }
        let mut until = from;
        while kept
            .get(until)
            .is_some_and(|point| (point.a, point.b) == *pair)
        {
            until += 1;
        }
        contacts.push(contact(
            *pair,
            manifold,
            bodies,
            &kept[from..until],
            softness,
        ));
        from = until;
    }
}

/// Whether `contacts`, which are in the pairs' order, hold a contact of `pair`.
pub(super) fn holds(contacts: &[Contact], pair: (usize, usize)) -> bool {
    contacts
        .binary_search_by(|contact| contact.pair.cmp(&pair))
        .is_ok()
}

/// Whether the contact of `pair`, which `contacts` hold, has a point no farther apart now than [`TOUCH`].
pub(super) fn touches(contacts: &[Contact], pair: (usize, usize), bodies: &[Body]) -> bool {
    let Ok(at) = contacts.binary_search_by(|contact| contact.pair.cmp(&pair)) else {
        return false;
    };
    let contact = &contacts[at];
    let frame = contact.frame(bodies);
    contact.points[..contact.count]
        .iter()
        .any(|point| point.separation(frame, contact.normal) <= TOUCH)
}

/// Makes the contact of `pair`, which `contacts` hold, anew from `manifold`, of the two bodies where they
/// now are, or removes it where the manifold holds no point.
///
/// It first takes back from the two bodies the summed impulse of each of the contact's points, along its
/// normal and tangents: all it has applied in this substep. The new contact's normal and points are the
/// manifold's, each point starting from the summed impulse of the point of the same feature id the contact
/// held, and the impulse of the points the manifold lacks shared evenly among its points of new feature
/// ids. It then applies those along the new normal and tangents.
pub(super) fn renew(
    contacts: &mut Vec<Contact>,
    pair: (usize, usize),
    manifold: &Manifold,
    bodies: &mut [Body],
    softness: &ContactSoftness,
) {
    let Ok(at) = contacts.binary_search_by(|contact| contact.pair.cmp(&pair)) else {
        return;
    };
    let held = contacts[at];
    held.apply(bodies, -1.0);
    if manifold.count == 0 {
        contacts.remove(at);
        return;
    }
    let found = &manifold.points[..manifold.count];
    let mut kept = [KeptContact {
        a: pair.0,
        b: pair.1,
        id: 0,
        normal: 0.0,
        friction: Vec3::ZERO,
    }; 4];
    let (mut dropped_normal, mut dropped_friction) = (0.0, Vec3::ZERO);
    for point in held.kept_points() {
        if !found.iter().any(|new| new.id == point.id) {
            dropped_normal += point.normal;
            dropped_friction += point.friction;
        }
    }
    let gained = found
        .iter()
        .filter(|new| !held.points[..held.count].iter().any(|old| old.id == new.id))
        .count();
    let share = if gained > 0 { 1.0 / gained as f32 } else { 0.0 };
    for (slot, new) in kept.iter_mut().zip(found) {
        *slot = held
            .kept_points()
            .find(|old| old.id == new.id)
            .unwrap_or(KeptContact {
                a: pair.0,
                b: pair.1,
                id: new.id,
                normal: dropped_normal * share,
                friction: dropped_friction * share,
            });
    }
    let renewed = contact(pair, manifold, bodies, &kept[..found.len()], softness);
    renewed.apply(bodies, 1.0);
    contacts[at] = renewed;
}

/// Moves the contacts of `fresh`, each of a pair `contacts` does not hold, into `contacts`, and puts them
/// back in the pairs' order.
pub(super) fn add_contacts(contacts: &mut Vec<Contact>, fresh: &mut Vec<Contact>) {
    contacts.append(fresh);
    contacts.sort_unstable_by_key(|contact| contact.pair);
}

/// Applies each contact point's summed impulse to its two bodies.
pub(super) fn apply_kept_contacts(contacts: &[Contact], bodies: &mut [Body]) {
    for contact in contacts {
        contact.apply(bodies, 1.0);
    }
}

/// Which of a substep's two solves of the contacts a call is.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum Pass {
    /// Before the substep's move: a point that overlaps is solved as the contact's soft constraint, its
    /// overlap past [`ALLOWED_OVERLAP`] fed in as a speed of at most [`PUSH_OUT`].
    Soft,
    /// After the move: a point that overlaps is solved rigidly, with no overlap fed in.
    Rigid,
    /// After the step's last move: as [`Pass::Rigid`], and a point farther apart than [`TOUCH`] takes no
    /// more impulse than it has. The move that impulse would prepare is the next step's, which collides
    /// anew.
    LastRigid,
}

/// Solves each contact once, in order, as [`solve_contact`] does.
pub(super) fn solve_contacts(
    contacts: &mut [Contact],
    bodies: &mut [Body],
    inv_h: f32,
    pass: Pass,
) {
    for contact in contacts {
        solve_contact(contact, bodies, inv_h, pass);
    }
}

/// Solves once, in order, in the pass before the substep's move, each contact that holds a body `struck`
/// names by its place.
pub(super) fn solve_struck(
    contacts: &mut [Contact],
    bodies: &mut [Body],
    inv_h: f32,
    struck: impl Fn(usize) -> bool,
) {
    for contact in contacts {
        if struck(contact.a) || struck(contact.b) {
            solve_contact(contact, bodies, inv_h, Pass::Soft);
        }
    }
}

/// Solves a contact once: every point's normal, then every point's friction.
///
/// In every pass a point still apart is solved rigidly toward closing no faster than its separation times
/// `inv_h`, one over the substep; a normal impulse never pulls; and friction stays within the friction
/// coefficient times the point's normal impulse.
fn solve_contact(contact: &mut Contact, bodies: &mut [Body], inv_h: f32, pass: Pass) {
    let mut moving = contact.moving(bodies);
    let frame = contact.frame(bodies);
    let normal = contact.normal;
    let softness = contact.softness;
    for point in &mut contact.points[..contact.count] {
        let separation = point.separation(frame, normal);
        let (bias, mass_scale, impulse_scale) = if separation > 0.0 {
            (separation * inv_h, 1.0, 0.0)
        } else if pass == Pass::Soft {
            let overlap = (separation + ALLOWED_OVERLAP).min(0.0);
            (
                (softness.bias_rate * overlap).max(-PUSH_OUT),
                softness.mass_scale,
                softness.impulse_scale,
            )
        } else {
            (0.0, 1.0, 0.0)
        };
        let speed = moving.speed(normal, &point.normal);
        let impulse =
            -point.normal_mass * mass_scale * (speed + bias) - impulse_scale * point.normal_impulse;
        let mut summed = (point.normal_impulse + impulse).max(0.0);
        if pass == Pass::LastRigid && separation > TOUCH {
            summed = summed.min(point.normal_impulse);
        }
        moving.push(normal, &point.normal, summed - point.normal_impulse);
        point.normal_impulse = summed;
    }
    for point in &mut contact.points[..contact.count] {
        let speed = [
            moving.speed(contact.tangents[0], &point.tangents[0]),
            moving.speed(contact.tangents[1], &point.tangents[1]),
        ];
        let [xx, xy, yy] = point.tangent_mass;
        let mut summed = [
            point.tangent_impulse[0] - (xx * speed[0] + xy * speed[1]),
            point.tangent_impulse[1] - (xy * speed[0] + yy * speed[1]),
        ];
        let most = FRICTION * point.normal_impulse;
        let size = summed[0].hypot(summed[1]);
        if size > most {
            let scale = if size > 0.0 { most / size } else { 0.0 };
            summed = [summed[0] * scale, summed[1] * scale];
        }
        for axis in 0..2 {
            moving.push(
                contact.tangents[axis],
                &point.tangents[axis],
                summed[axis] - point.tangent_impulse[axis],
            );
        }
        point.tangent_impulse = summed;
    }
    contact.store(&moving, bodies);
}

/// One ball joint as the solve holds it.
#[derive(Clone, Copy, Debug)]
pub(super) struct JointRow {
    /// The places of the two bodies among the solve's bodies; the world is the last.
    a: usize,
    b: usize,
    /// The held point in each body's own frame.
    local_a: Vec3,
    local_b: Vec3,
    /// From the first body's centre to the second's, when the step began.
    apart: Vec3,
    /// Whether the joint is solved: not when a body of it is a ghost.
    held: bool,
    /// The summed impulse: against the first body, on the second.
    pub(super) impulse: Vec3,
}

/// Makes a joint of each of `joints`, in order, each starting from its kept impulse.
pub(super) fn prepare_joints(
    joints: &[Joint],
    bodies: &[Body],
    kept: &[Vec3],
    rows: &mut Vec<JointRow>,
) {
    rows.clear();
    let world = bodies.len().saturating_sub(1);
    for (index, joint) in joints.iter().enumerate() {
        let (a, b) = (joint.a, joint.b.unwrap_or(world));
        let held = !bodies[a].ghost && !bodies[b].ghost;
        // A count that differs is a run whose joints changed under it: the kept impulses then start at zero.
        let impulse = if held && kept.len() == joints.len() {
            kept[index]
        } else {
            Vec3::ZERO
        };
        rows.push(JointRow {
            a,
            b,
            local_a: joint.anchor_a,
            local_b: joint.anchor_b,
            apart: bodies[b].centre - bodies[a].centre,
            held,
            impulse,
        });
    }
}

/// The matrix `m` with `m * v` equal to `r` crossed with `v`.
fn cross_matrix(r: Vec3) -> Mat3 {
    Mat3::from_cols(r.cross(Vec3::X), r.cross(Vec3::Y), r.cross(Vec3::Z))
}

/// Applies `impulse` at the joint's two anchors: against the first body, on the second.
fn push_joint(bodies: &mut [Body], joint: &JointRow, r_a: Vec3, r_b: Vec3, impulse: Vec3) {
    let a = &mut bodies[joint.a];
    a.velocity -= impulse * a.inv_mass;
    a.angular -= a.world_inv_inertia * r_a.cross(impulse);
    let b = &mut bodies[joint.b];
    b.velocity += impulse * b.inv_mass;
    b.angular += b.world_inv_inertia * r_b.cross(impulse);
}

/// Applies each joint's summed impulse to its two bodies.
pub(super) fn apply_kept_joints(joints: &[JointRow], bodies: &mut [Body]) {
    for joint in joints {
        if joint.held {
            let r_a = bodies[joint.a].turn * joint.local_a;
            let r_b = bodies[joint.b].turn * joint.local_b;
            push_joint(bodies, joint, r_a, r_b, joint.impulse);
        }
    }
}

/// Solves each joint once, in order, as the soft constraint `soft` with the distance between its two
/// anchors fed in, or rigidly with none fed in.
pub(super) fn solve_joints(joints: &mut [JointRow], bodies: &mut [Body], soft: Option<Softness>) {
    for joint in joints {
        if !joint.held {
            continue;
        }
        let (a, b) = (&bodies[joint.a], &bodies[joint.b]);
        let r_a = a.turn * joint.local_a;
        let r_b = b.turn * joint.local_b;
        let (cross_a, cross_b) = (cross_matrix(r_a), cross_matrix(r_b));
        let give = Mat3::from_diagonal(Vec3::splat(a.inv_mass + b.inv_mass))
            + cross_a.transpose() * a.world_inv_inertia * cross_a
            + cross_b.transpose() * b.world_inv_inertia * cross_b;
        let determinant = give.determinant();
        // Neither body takes an impulse: nothing to solve.
        if !(determinant.is_finite() && determinant > 0.0) {
            continue;
        }
        let speed = b.velocity + b.angular.cross(r_b) - a.velocity - a.angular.cross(r_a);
        let impulse = match soft {
            Some(softness) => {
                let apart = (b.delta - a.delta) + (r_b - r_a) + joint.apart;
                -(give.inverse() * (speed + apart * softness.bias_rate)) * softness.mass_scale
                    - joint.impulse * softness.impulse_scale
            }
            None => -(give.inverse() * speed),
        };
        if !impulse.is_finite() {
            continue;
        }
        joint.impulse += impulse;
        push_joint(bodies, joint, r_a, r_b, impulse);
    }
}

/// Adds one substep of gravity, `fall` metres per second along -y, to each body gravity pulls on.
pub(super) fn add_gravity(bodies: &mut [Body], fall: f32) {
    for body in bodies {
        if body.falls {
            body.velocity.y -= fall;
        }
    }
}

/// Moves each body by its velocity over a substep of `h` seconds, and turns it by its spin.
pub(super) fn advance(bodies: &mut [Body], h: f32) {
    for body in bodies {
        body.delta += body.velocity * h;
        // A body that does not spin keeps its rotation to the bit.
        if body.ghost || body.angular == Vec3::ZERO {
            continue;
        }
        let spin = Quat::from_xyzw(body.angular.x, body.angular.y, body.angular.z, 0.0);
        let turned = (body.rotation + spin * body.rotation * (0.5 * h)).normalize();
        if turned.is_finite() {
            body.rotation = turned;
            body.turn = Mat3::from_quat(turned);
            body.world_inv_inertia = world_inertia(body.turn, body.inv_inertia);
        }
    }
}
