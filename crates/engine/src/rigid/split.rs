//! The narrow phase over every pair, split among threads: each part of the pairs is collided into its own
//! slice of the manifolds, so any thread count gives the manifolds one thread gives.
//!
//! Its design is in `docs/design/rigid-solver.md`.

use std::num::NonZeroUsize;
use std::ops::Range;
use std::sync::{Mutex, PoisonError};
use std::thread;

use super::Collider;
use super::narrow::{self, Manifold};

/// The most threads one step's collision is split among, whatever count a run is given.
pub const MAX_THREADS: usize = 256;

/// The parts `pairs` pairs are split into for `threads` threads: the least of the thread count,
/// [`MAX_THREADS`] and the pair count.
fn part_count(pairs: usize, threads: NonZeroUsize) -> usize {
    threads.get().min(MAX_THREADS).min(pairs)
}

/// The pairs of part `part` when `pairs` pairs are split into `parts`: the parts are contiguous, in order
/// and not empty, and cover every pair once.
fn part(pairs: usize, parts: usize, part: usize) -> Range<usize> {
    // A u128 holds the product of any two usize values.
    let edge = |part: usize| {
        let edge = part as u128 * pairs as u128 / parts.max(1) as u128;
        usize::try_from(edge).unwrap_or(pairs)
    };
    edge(part)..edge(part + 1)
}

/// Collides each pair into the manifold at the same place.
fn fill(colliders: &[Collider], pairs: &[(usize, usize)], manifolds: &mut [Manifold], margin: f32) {
    for (manifold, pair) in manifolds.iter_mut().zip(pairs) {
        *manifold = narrow::collide(colliders, *pair, margin);
    }
}

/// One part's work, held where both the thread started for it and the thread that started it can take it:
/// the part's items and the slots their results go to.
type Job<'a, I, O> = Mutex<Option<(&'a [I], &'a mut [O])>>;

/// Takes the job, if it is still there, and does it.
fn run<I, O>(job: &Job<'_, I, O>, work: &impl Fn(&[I], &mut [O])) {
    let taken = job.lock().unwrap_or_else(PoisonError::into_inner).take();
    if let Some((items, out)) = taken {
        work(items, out);
    }
}

/// Gives `work` the first `left` parts of the split of `total` items into `parts`, which `items` and `out`
/// hold: the last of them on a new thread, the rest by calling itself, so the calling thread ends on the
/// first part. It returns how many threads the system refused.
fn give_parts<I: Sync, O: Send>(
    items: &[I],
    out: &mut [O],
    work: &(impl Fn(&[I], &mut [O]) + Sync),
    (total, parts, left): (usize, usize, usize),
    stack: Option<usize>,
) -> usize {
    if left <= 1 {
        work(items, out);
        return 0;
    }
    let last = part(total, parts, left - 1).start;
    let (items, last_items) = items.split_at(last.min(items.len()));
    let (out, last_out) = out.split_at_mut(last.min(out.len()));
    let job: Job<'_, I, O> = Mutex::new(Some((last_items, last_out)));
    thread::scope(|scope| {
        let mut builder = thread::Builder::new();
        if let Some(stack) = stack {
            builder = builder.stack_size(stack);
        }
        let started = builder.spawn_scoped(scope, || run(&job, work));
        let refused = usize::from(started.is_err());
        if refused == 1 {
            // The system refused the thread: its part is done here, and the results are the same.
            run(&job, work);
        }
        refused + give_parts(items, out, work, (total, parts, left - 1), stack)
    })
}

/// Splits `items` and `out`, which holds a slot for each item at the same place, into the parts of the split
/// for `threads` threads, and gives each part to `work`: the calling thread takes the first, and each other
/// part goes to a thread of its own.
///
/// `stack` is the stack a started thread asks for, in bytes; `None` takes the system's. A thread the system
/// refuses to start is no failure: its part is done on the calling thread, and the count of such threads is
/// returned.
fn split_among<I: Sync, O: Send>(
    items: &[I],
    out: &mut [O],
    threads: NonZeroUsize,
    stack: Option<usize>,
    work: &(impl Fn(&[I], &mut [O]) + Sync),
) -> usize {
    let parts = part_count(items.len(), threads);
    give_parts(items, out, work, (items.len(), parts, parts), stack)
}

/// Fills `manifolds` with the manifold of each of `pairs`, at the same place, split among `threads` threads
/// as [`split_among`] splits them, and returns the count of threads the system refused.
pub(super) fn collide(
    colliders: &[Collider],
    pairs: &[(usize, usize)],
    manifolds: &mut [Manifold],
    margin: f32,
    threads: NonZeroUsize,
    stack: Option<usize>,
) -> usize {
    split_among(pairs, manifolds, threads, stack, &|pairs, manifolds| {
        fill(colliders, pairs, manifolds, margin);
    })
}

#[cfg(test)]
mod tests {
    use std::num::NonZeroUsize;

    use glam::{Mat3, Vec3};

    use super::super::narrow::{GROUND, Manifold};
    use super::super::{Collider, Form};
    use super::{MAX_THREADS, collide, part, part_count, split_among};

    fn threads(count: usize) -> NonZeroUsize {
        NonZeroUsize::new(count).unwrap()
    }

    #[test]
    fn the_parts_are_not_empty_contiguous_in_order_and_cover_every_pair_once() {
        let pair_counts = [
            0,
            1,
            2,
            3,
            7,
            8,
            9,
            255,
            256,
            257,
            1000,
            100_003,
            usize::MAX,
        ];
        let thread_counts = [1, 2, 3, 8, 255, 256, 257, 100_000, usize::MAX];
        for pairs in pair_counts {
            for count in thread_counts {
                let parts = part_count(pairs, threads(count));
                assert_eq!(
                    parts,
                    count.min(MAX_THREADS).min(pairs),
                    "{pairs} pairs, {count} threads"
                );
                let mut next = 0;
                for index in 0..parts {
                    let range = part(pairs, parts, index);
                    assert_eq!(
                        range.start, next,
                        "{pairs} pairs, {count} threads, part {index}"
                    );
                    assert!(
                        range.end > range.start,
                        "{pairs} pairs, {count} threads, part {index}"
                    );
                    next = range.end;
                }
                assert_eq!(next, pairs, "{pairs} pairs, {count} threads");
            }
        }
    }

    #[test]
    fn each_thread_is_given_a_part_of_the_split_and_the_calling_thread_the_first() {
        let calling = std::thread::current().id();
        for (count, thread_count) in [(79, 4), (8, 8), (1000, 3), (5, 256), (7, 2), (1, 9)] {
            let items: Vec<usize> = (0..count).collect();
            // Each slot takes the first item and the length of the part it was given in, and its thread.
            let mut given = vec![(usize::MAX, 0, calling); count];
            let refused = split_among(
                &items,
                &mut given,
                threads(thread_count),
                None,
                &|items, out| {
                    let thread = std::thread::current().id();
                    out.fill((
                        items.first().copied().unwrap_or(usize::MAX),
                        items.len(),
                        thread,
                    ));
                },
            );
            assert_eq!(refused, 0, "{count} items, {thread_count} threads");
            let parts = part_count(count, threads(thread_count));
            let mut ranges = Vec::new();
            let mut at = 0;
            while at < count {
                let (first, length, thread) = given[at];
                assert_eq!(
                    first, at,
                    "{count} items, {thread_count} threads: the part at {at}"
                );
                assert!(length > 0);
                assert_eq!(
                    thread == calling,
                    at == 0,
                    "{count} items, {thread_count} threads"
                );
                ranges.push(at..at + length);
                at += length;
            }
            let split: Vec<_> = (0..parts).map(|index| part(count, parts, index)).collect();
            assert_eq!(ranges, split, "{count} items, {thread_count} threads");
        }
    }

    /// A row of balls that overlap their neighbours and rest on the ground, and the pairs they make.
    fn row(count: usize) -> (Vec<Collider>, Vec<(usize, usize)>) {
        let colliders: Vec<Collider> = (0..count)
            .map(|index| Collider {
                centre: Vec3::new(0.9 * index as f32, 0.5 - 0.001 * index as f32, 0.0),
                turn: Mat3::IDENTITY,
                form: Form::Ball { radius: 0.5 },
                drift: Vec3::ZERO,
                spin: 0.0,
            })
            .collect();
        let mut pairs = Vec::new();
        for index in 0..count {
            if index + 1 < count {
                pairs.push((index, index + 1));
            }
            pairs.push((index, GROUND));
        }
        (colliders, pairs)
    }

    /// A manifold's values as their bits, so that two are compared exactly.
    #[derive(Debug, PartialEq)]
    struct Bits {
        normal: [u32; 3],
        /// Each point's place, separation and id.
        points: Vec<([u32; 3], u32, u32)>,
    }

    fn bits(manifolds: &[Manifold]) -> Vec<Bits> {
        manifolds
            .iter()
            .map(|manifold| Bits {
                normal: manifold.normal.to_array().map(f32::to_bits),
                points: manifold.points[..manifold.count]
                    .iter()
                    .map(|point| {
                        (
                            point.point.to_array().map(f32::to_bits),
                            point.separation.to_bits(),
                            point.id,
                        )
                    })
                    .collect(),
            })
            .collect()
    }

    #[test]
    fn any_thread_count_gives_the_manifolds_one_thread_gives() {
        let (colliders, pairs) = row(40);
        let mut one = vec![Manifold::NONE; pairs.len()];
        collide(&colliders, &pairs, &mut one, 0.004, threads(1), None);
        assert!(one.iter().all(|manifold| manifold.count == 1));
        for count in [2, 3, 8, 79, 80, 1000] {
            let mut many = vec![Manifold::NONE; pairs.len()];
            collide(&colliders, &pairs, &mut many, 0.004, threads(count), None);
            assert_eq!(bits(&many), bits(&one), "{count} threads");
        }
    }

    #[test]
    fn a_thread_the_system_refuses_leaves_its_part_to_the_calling_thread() {
        let (colliders, pairs) = row(40);
        let mut one = vec![Manifold::NONE; pairs.len()];
        collide(&colliders, &pairs, &mut one, 0.004, threads(1), None);
        // No system starts a thread with a stack the size of the whole address space.
        let mut refused = vec![Manifold::NONE; pairs.len()];
        let count = collide(
            &colliders,
            &pairs,
            &mut refused,
            0.004,
            threads(4),
            Some(usize::MAX),
        );
        assert_eq!(
            count, 3,
            "the three threads beside the calling one are refused"
        );
        assert_eq!(bits(&refused), bits(&one));
        let mut started = vec![Manifold::NONE; pairs.len()];
        assert_eq!(
            collide(&colliders, &pairs, &mut started, 0.004, threads(4), None),
            0
        );
    }
}
