//! The broad phase: the pairs of bodies whose boxes overlap, and the bodies whose boxes reach the ground.
//!
//! Its design is in `docs/design/rigid-solver.md`.

use glam::Vec3;

use super::Aabb;
use super::narrow::GROUND;

/// The axis along which the boxes' centres are spread the widest: the one a sweep cuts the most pairs on.
fn widest_axis(boxes: &[Aabb]) -> usize {
    let mut count = 0.0_f64;
    let mut sum = [0.0_f64; 3];
    let mut squares = [0.0_f64; 3];
    for aabb in boxes {
        let centre = (aabb.min + aabb.max) * 0.5;
        if !centre.is_finite() {
            continue;
        }
        count += 1.0;
        for (axis, value) in centre.to_array().into_iter().enumerate() {
            let value = f64::from(value);
            sum[axis] += value;
            squares[axis] += value * value;
        }
    }
    let mut widest = 0;
    let mut most = f64::NEG_INFINITY;
    for axis in 0..3 {
        let spread = squares[axis] - sum[axis] * sum[axis] / count;
        if spread > most {
            most = spread;
            widest = axis;
        }
    }
    widest
}

/// Whether two boxes overlap. A box that holds a NaN overlaps none.
fn overlap(a: &Aabb, b: &Aabb) -> bool {
    a.min.cmple(b.max).all() && b.min.cmple(a.max).all()
}

/// Lists in `pairs`, in ascending order, each pair of bodies whose boxes overlap, lower place first, but
/// those `joined` holds; and, as a pair with [`GROUND`], each body whose box reaches y = 0.
///
/// It sorts the boxes along one axis and sweeps them, so its cost is that of the sort and of the boxes that
/// overlap along that axis. The list follows from the boxes and their order alone: the axis changes which
/// boxes are compared, not which pairs are found.
pub(super) fn pairs(
    boxes: &[Aabb],
    joined: &[(usize, usize)],
    order: &mut Vec<usize>,
    pairs: &mut Vec<(usize, usize)>,
) {
    pairs.clear();
    order.clear();
    order.extend((0..boxes.len()).filter(|index| {
        let aabb = &boxes[*index];
        aabb.min.is_finite() && aabb.max.is_finite()
    }));
    let axis = widest_axis(boxes);
    let low = |index: usize| -> f32 { Vec3::to_array(&boxes[index].min)[axis] };
    order.sort_unstable_by(|a, b| low(*a).total_cmp(&low(*b)).then(a.cmp(b)));

    for (at, &first) in order.iter().enumerate() {
        let reach = boxes[first].max.to_array()[axis];
        for &second in &order[at + 1..] {
            if low(second) > reach {
                break;
            }
            if overlap(&boxes[first], &boxes[second]) {
                let pair = (first.min(second), first.max(second));
                if joined.binary_search(&pair).is_err() {
                    pairs.push(pair);
                }
            }
        }
        if boxes[first].min.y <= 0.0 {
            pairs.push((first, GROUND));
        }
    }
    pairs.sort_unstable();
}

#[cfg(test)]
mod tests {
    use glam::Vec3;

    use super::super::Aabb;
    use super::super::narrow::GROUND;
    use super::pairs;

    fn cube(centre: Vec3, half: f32) -> Aabb {
        Aabb {
            min: centre - Vec3::splat(half),
            max: centre + Vec3::splat(half),
        }
    }

    /// Every overlapping pair, found by comparing each box with each other.
    fn by_all_pairs(boxes: &[Aabb], joined: &[(usize, usize)]) -> Vec<(usize, usize)> {
        let mut found = Vec::new();
        for first in 0..boxes.len() {
            for second in first + 1..boxes.len() {
                let (a, b) = (&boxes[first], &boxes[second]);
                let apart = (0..3).any(|axis| {
                    a.min.to_array()[axis] > b.max.to_array()[axis]
                        || b.min.to_array()[axis] > a.max.to_array()[axis]
                });
                let whole = a.min.is_finite()
                    && a.max.is_finite()
                    && b.min.is_finite()
                    && b.max.is_finite();
                if whole && !apart && !joined.contains(&(first, second)) {
                    found.push((first, second));
                }
            }
            if boxes[first].min.y <= 0.0
                && boxes[first].min.is_finite()
                && boxes[first].max.is_finite()
            {
                found.push((first, GROUND));
            }
        }
        found.sort_unstable();
        found
    }

    /// A deterministic spread of values from 0 to 1: xorshift32 from a fixed seed.
    fn spread(count: usize) -> Vec<f32> {
        let mut x: u32 = 0x2545_f491;
        (0..count)
            .map(|_| {
                x ^= x << 13;
                x ^= x >> 17;
                x ^= x << 5;
                x as f32 / u32::MAX as f32
            })
            .collect()
    }

    #[test]
    fn the_sweep_finds_the_pairs_a_full_comparison_finds_along_any_axis() {
        // Each stretch spreads the boxes widest along another axis, so each axis is swept once.
        for stretch in [
            Vec3::new(30.0, 4.0, 4.0),
            Vec3::new(4.0, 30.0, 4.0),
            Vec3::new(4.0, 4.0, 30.0),
        ] {
            let values = spread(4 * 200);
            let mut boxes: Vec<Aabb> = values
                .as_chunks::<4>()
                .0
                .iter()
                .map(|&[x, y, z, size]| cube(Vec3::new(x, y, z) * stretch, 0.2 + size))
                .collect();
            boxes[7].min.x = f32::NAN;
            boxes[11].max = Vec3::INFINITY;
            let joined = [(0, 1), (2, 9), (3, 150)];
            let mut order = Vec::new();
            let mut found = Vec::new();
            pairs(&boxes, &joined, &mut order, &mut found);
            let expected = by_all_pairs(&boxes, &joined);
            assert!(expected.len() > 200, "{} pairs", expected.len());
            assert_eq!(found, expected, "stretch {stretch}");
        }
    }

    #[test]
    fn no_box_gives_no_pair() {
        let mut order = vec![3];
        let mut found = vec![(1, 2)];
        pairs(&[], &[], &mut order, &mut found);
        assert!(found.is_empty());
    }
}
