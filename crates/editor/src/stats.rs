//! Frame statistics, the clock they are measured by, and the editor's console output.
//!
//! Three kinds of sample: the interval between the starts of two drawn frames, the CPU work of a drawn frame
//! from acquire to present returning, and the GPU time between the two timestamps of a frame two frames back,
//! read when its slot comes round again (and, at shutdown, for each slot still unread). A frame that draws
//! nothing gives none, and the first interval comes with the second drawn frame. Once a second a line gives
//! each kind's p50, p99 and max, with the count of stalls; at exit a line gives the same over the whole run.
//! The buffers are sized once, so a frame allocates nothing. Design: `docs/design/editor.md`.

use std::fmt;
use std::time::{Duration, Instant};

use crate::scene::Extent;

/// The most frames one line covers. A window that fills before its second is up is printed early.
const WINDOW_FRAMES: usize = 16_384;
/// How long one line covers.
const WINDOW: Duration = Duration::from_secs(1);
/// The width of one bucket of the run summary's histogram. Its p50 and p99 are each the smaller of a
/// bucket's upper edge and the max, or the max where the rank falls past the last bucket.
const BUCKET: Duration = Duration::from_micros(10);
/// The histogram's buckets. They hold samples under `BUCKETS * BUCKET`, 100 ms; a sample of that or more is
/// counted with the others past the last bucket.
const BUCKETS: usize = 10_000;
/// A frame interval is a stall when it is over twice the window's p50 and over this.
const STALL_FLOOR: Duration = Duration::from_millis(4);

/// Writes one line to stdout.
#[expect(
    clippy::print_stdout,
    reason = "the editor reports its measurements on the console, through this one function"
)]
pub(crate) fn say(line: fmt::Arguments<'_>) {
    println!("{line}");
}

/// Writes one line to stderr.
#[expect(
    clippy::print_stderr,
    reason = "the editor reports its failures on the console, through this one function"
)]
pub(crate) fn complain(line: fmt::Arguments<'_>) {
    eprintln!("{line}");
}

/// The one clock the viewport reads: time since the clock was started.
pub(crate) struct Clock {
    origin: Instant,
}

impl Clock {
    /// A clock that reads zero now.
    #[expect(
        clippy::disallowed_methods,
        reason = "the frame statistics measure wall time; the scene never reads it"
    )]
    pub(crate) fn start() -> Self {
        Self {
            origin: Instant::now(),
        }
    }

    /// The time since the clock was started.
    #[expect(
        clippy::disallowed_methods,
        reason = "the frame statistics measure wall time; the scene never reads it"
    )]
    pub(crate) fn now(&self) -> Duration {
        self.origin.elapsed()
    }
}

/// p50, p99 and max of a set of samples.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Spread {
    p50: Duration,
    p99: Duration,
    max: Duration,
}

/// The sample at percentile `percent` of `sorted`, by nearest rank. `sorted` is not empty.
fn nearest_rank(sorted: &[Duration], percent: u32) -> Duration {
    let rank = (sorted.len() * percent as usize).div_ceil(100).max(1);
    sorted[rank - 1]
}

/// The spread of `samples`, which it sorts; `None` for no samples.
fn spread(samples: &mut [Duration]) -> Option<Spread> {
    samples.sort_unstable();
    let max = *samples.last()?;
    Some(Spread {
        p50: nearest_rank(samples, 50),
        p99: nearest_rank(samples, 99),
        max,
    })
}

/// How many of `intervals` are stalls against the window's p50.
fn stalls(intervals: &[Duration], p50: Duration) -> usize {
    intervals
        .iter()
        .filter(|&&interval| interval > p50 * 2 && interval > STALL_FLOOR)
        .count()
}

/// Every sample of one kind over the run: those under `BUCKETS * BUCKET` counted in buckets of `BUCKET`, the
/// rest counted together, and the longest kept exactly.
struct Histogram {
    counts: Vec<u64>,
    over: u64,
    total: u64,
    max: Duration,
}

impl Histogram {
    fn new() -> Self {
        Self {
            counts: vec![0; BUCKETS],
            over: 0,
            total: 0,
            max: Duration::ZERO,
        }
    }

    fn add(&mut self, sample: Duration) {
        let bucket = (sample.as_nanos() / BUCKET.as_nanos()) as usize;
        match self.counts.get_mut(bucket) {
            Some(count) => *count += 1,
            None => self.over += 1,
        }
        self.total += 1;
        self.max = self.max.max(sample);
    }

    /// Percentile `percent` by nearest rank, as the upper edge of the bucket that holds it, but never above
    /// the max; the max itself where the rank falls past the last bucket.
    fn percentile(&self, percent: u64) -> Duration {
        let rank = (self.total * percent).div_ceil(100).max(1);
        let mut seen = 0;
        for (bucket, &count) in self.counts.iter().enumerate() {
            seen += count;
            if seen >= rank {
                return (BUCKET * (bucket as u32 + 1)).min(self.max);
            }
        }
        self.max
    }

    fn spread(&self) -> Option<Spread> {
        (self.total > 0).then(|| Spread {
            p50: self.percentile(50),
            p99: self.percentile(99),
            max: self.max,
        })
    }
}

/// One kind of sample: this window's, and the run's.
struct Series {
    window: Vec<Duration>,
    run: Histogram,
}

impl Series {
    fn new() -> Self {
        Self {
            window: Vec::with_capacity(WINDOW_FRAMES),
            run: Histogram::new(),
        }
    }

    fn add(&mut self, sample: Duration) {
        if self.window.len() < WINDOW_FRAMES {
            self.window.push(sample);
        }
        self.run.add(sample);
    }

    fn full(&self) -> bool {
        self.window.len() >= WINDOW_FRAMES
    }
}

/// What one drawn frame gave the statistics.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Sample {
    /// Acquire to present returning.
    pub(crate) cpu: Duration,
    /// A GPU time read since the last sample: an earlier frame's.
    pub(crate) gpu: Option<Duration>,
    /// How many times the swapchain was made anew since the last sample.
    pub(crate) recreates: u32,
    /// The surface's size.
    pub(crate) extent: Extent,
    /// The present mode in use.
    pub(crate) present: &'static str,
}

/// The viewport's frame statistics.
pub(crate) struct Stats {
    interval: Series,
    cpu: Series,
    gpu: Series,
    last_start: Option<Duration>,
    window_start: Duration,
    /// Frames drawn in this window: one for each sample recorded.
    window_frames: u64,
    window_recreates: u64,
    run_recreates: u64,
    run_stalls: u64,
    run_frames: u64,
    extent: Extent,
    present: &'static str,
}

impl Stats {
    /// Statistics whose first window starts at `now`.
    pub(crate) fn new(now: Duration) -> Self {
        Self {
            interval: Series::new(),
            cpu: Series::new(),
            gpu: Series::new(),
            last_start: None,
            window_start: now,
            window_frames: 0,
            window_recreates: 0,
            run_recreates: 0,
            run_stalls: 0,
            run_frames: 0,
            extent: Extent {
                width: 0,
                height: 0,
            },
            present: "none",
        }
    }

    /// Notes that a frame that draws started at `now`.
    pub(crate) fn frame_started(&mut self, now: Duration) {
        if let Some(last) = self.last_start {
            self.interval.add(now.saturating_sub(last));
        }
        self.last_start = Some(now);
    }

    /// Notes that the loop stopped drawing, so the next drawn frame starts no interval.
    pub(crate) fn pause(&mut self) {
        self.last_start = None;
    }

    /// Takes a GPU time read with no frame drawn, as at shutdown.
    pub(crate) fn add_gpu(&mut self, gpu: Duration) {
        self.gpu.add(gpu);
    }

    /// Takes what the frame's draw gave.
    pub(crate) fn record(&mut self, sample: Sample) {
        self.cpu.add(sample.cpu);
        if let Some(gpu) = sample.gpu {
            self.gpu.add(gpu);
        }
        self.window_frames += 1;
        self.run_frames += 1;
        self.window_recreates += u64::from(sample.recreates);
        self.run_recreates += u64::from(sample.recreates);
        self.extent = sample.extent;
        self.present = sample.present;
    }

    /// Prints the window's line and starts the next window, if its second is up at `now` or it is full.
    pub(crate) fn report_if_due(&mut self, now: Duration) {
        let due = now.saturating_sub(self.window_start) >= WINDOW;
        if !(due || self.interval.full() || self.cpu.full() || self.gpu.full()) {
            return;
        }
        let frames = self.window_frames;
        let (interval, stall_count) = self.window_stalls();
        say(format_args!(
            "frames {frames} in {:.2}s | interval {} | cpu {} | gpu {} | stalls {stall_count} | recreates {} | viewport {}x{} | present {}",
            now.saturating_sub(self.window_start).as_secs_f64(),
            Shown(interval),
            Shown(spread(&mut self.cpu.window)),
            Shown(spread(&mut self.gpu.window)),
            self.window_recreates,
            self.extent.width,
            self.extent.height,
            self.present,
        ));
        self.interval.window.clear();
        self.cpu.window.clear();
        self.gpu.window.clear();
        self.window_frames = 0;
        self.window_recreates = 0;
        self.window_start = now;
    }

    /// The open window's interval spread and its stalls, which it adds to the run's.
    fn window_stalls(&mut self) -> (Option<Spread>, usize) {
        let interval = spread(&mut self.interval.window);
        let stall_count = interval.map_or(0, |s| stalls(&self.interval.window, s.p50));
        self.run_stalls += stall_count as u64;
        (interval, stall_count)
    }

    /// Prints the run's line, with the stalls of the window still open folded in.
    pub(crate) fn summarize(&mut self) {
        self.window_stalls();
        self.interval.window.clear();
        say(format_args!(
            "run: frames {} | interval {} | cpu {} | gpu {} | stalls {} | recreates {} (p50 and p99 to 10 us)",
            self.run_frames,
            Shown(self.interval.run.spread()),
            Shown(self.cpu.run.spread()),
            Shown(self.gpu.run.spread()),
            self.run_stalls,
            self.run_recreates,
        ));
    }
}

/// A spread as the console shows it, in milliseconds.
struct Shown(Option<Spread>);

impl fmt::Display for Shown {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let ms = |d: Duration| d.as_secs_f64() * 1_000.0;
        match self.0 {
            Some(s) => write!(
                f,
                "p50 {:.3} p99 {:.3} max {:.3} ms",
                ms(s.p50),
                ms(s.p99),
                ms(s.max)
            ),
            None => f.write_str("none"),
        }
    }
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    use super::{
        BUCKET, Histogram, Sample, Series, Shown, Spread, Stats, WINDOW_FRAMES, spread, stalls,
    };
    use crate::scene::Extent;

    fn ms(n: u64) -> Duration {
        Duration::from_millis(n)
    }

    #[test]
    fn percentiles_are_by_nearest_rank() {
        let mut samples: Vec<Duration> = (1..=100).rev().map(ms).collect();
        let s = spread(&mut samples).unwrap();
        assert_eq!(
            s,
            Spread {
                p50: ms(50),
                p99: ms(99),
                max: ms(100)
            }
        );

        let mut four = vec![ms(4), ms(1), ms(3), ms(2)];
        let s = spread(&mut four).unwrap();
        assert_eq!(
            s,
            Spread {
                p50: ms(2),
                p99: ms(4),
                max: ms(4)
            }
        );
    }

    #[test]
    fn one_sample_is_every_percentile() {
        let s = spread(&mut [ms(7)]).unwrap();
        assert_eq!(
            s,
            Spread {
                p50: ms(7),
                p99: ms(7),
                max: ms(7)
            }
        );
    }

    #[test]
    fn no_samples_have_no_spread() {
        assert_eq!(spread(&mut []), None);
        assert_eq!(Histogram::new().spread(), None);
    }

    #[test]
    fn a_stall_is_over_twice_the_p50_and_over_four_ms() {
        let p50 = ms(1);
        // 3 ms is over twice the p50 but under the floor; 5 ms is over both.
        assert_eq!(stalls(&[ms(1), ms(3), ms(5), ms(1)], p50), 1);
        // At a p50 of 10 ms, 15 ms is over the floor but not twice the p50.
        assert_eq!(stalls(&[ms(15), ms(21)], ms(10)), 1);
    }

    #[test]
    fn the_run_histogram_places_samples_to_its_bucket() {
        let mut run = Histogram::new();
        for n in 1..=100 {
            run.add(ms(n));
        }
        let s = run.spread().unwrap();
        assert_eq!(s.p50, ms(50) + BUCKET);
        assert_eq!(s.p99, ms(99) + BUCKET);
        assert_eq!(s.max, ms(100));
    }

    #[test]
    fn the_run_histogram_gives_the_max_past_its_last_bucket() {
        let mut run = Histogram::new();
        run.add(ms(250));
        run.add(ms(300));
        let s = run.spread().unwrap();
        assert_eq!(
            s,
            Spread {
                p50: ms(300),
                p99: ms(300),
                max: ms(300)
            }
        );
    }

    #[test]
    fn a_window_holds_no_more_than_its_capacity() {
        let mut series = Series::new();
        let capacity = series.window.capacity();
        for _ in 0..WINDOW_FRAMES + 10 {
            series.add(ms(1));
        }
        assert!(series.full());
        assert_eq!(series.window.len(), WINDOW_FRAMES);
        assert_eq!(series.window.capacity(), capacity);
        assert_eq!(series.run.total, WINDOW_FRAMES as u64 + 10);
    }

    #[test]
    fn the_summary_counts_the_stalls_of_the_window_still_open() {
        let mut stats = Stats::new(ms(0));
        for start in [0, 10, 20, 70] {
            stats.frame_started(ms(start));
        }
        stats.summarize();
        assert_eq!(stats.run_stalls, 1);
        stats.summarize();
        assert_eq!(stats.run_stalls, 1);
    }

    #[test]
    fn a_pause_starts_no_interval() {
        let mut stats = Stats::new(ms(0));
        stats.frame_started(ms(0));
        stats.pause();
        stats.frame_started(ms(500));
        assert!(stats.interval.window.is_empty());
    }

    fn drawn(recreates: u32) -> Sample {
        Sample {
            cpu: ms(1),
            gpu: None,
            recreates,
            extent: Extent {
                width: 8,
                height: 8,
            },
            present: "fifo",
        }
    }

    #[test]
    fn frames_are_counted_by_what_was_drawn_not_by_intervals() {
        let mut stats = Stats::new(ms(0));
        stats.frame_started(ms(0));
        stats.record(drawn(0));
        stats.pause();
        stats.frame_started(ms(500));
        stats.record(drawn(0));
        assert_eq!(stats.interval.window.len(), 0);
        assert_eq!(stats.window_frames, 2);
        assert_eq!(stats.run_frames, 2);
        stats.report_if_due(ms(1_000));
        assert_eq!(stats.window_frames, 0);
    }

    #[test]
    fn every_recreate_is_counted() {
        let mut stats = Stats::new(ms(0));
        stats.record(drawn(3));
        stats.record(drawn(1));
        assert_eq!(stats.window_recreates, 4);
        assert_eq!(stats.run_recreates, 4);
    }

    #[test]
    fn a_spread_shows_in_milliseconds() {
        let s = Spread {
            p50: Duration::from_micros(1_500),
            p99: ms(3),
            max: ms(12),
        };
        assert_eq!(
            Shown(Some(s)).to_string(),
            "p50 1.500 p99 3.000 max 12.000 ms"
        );
        assert_eq!(Shown(None).to_string(), "none");
    }
}
