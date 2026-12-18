//! Playback: Play, Pause, Step and Reset over one run, and the frames drawn while it plays.
//!
//! Its design is in `docs/design/editor.md`.

use std::time::Duration;

use crate::authored::AuthoredState;
use crate::live::{LiveState, TIME_STEP};

/// The most steps one frame takes. A frame owed more drops the rest, so one long stall does not leave the
/// frames after it running behind.
pub const MAX_STEPS_PER_FRAME: u32 = 8;

/// One run and how it is being played: whether it has started, whether it is paused, and the time carried
/// between frames.
///
/// The run's state is its [`LiveState`], which no frame, pause or clock is part of: the state after a given
/// number of steps is the same however many frames were drawn on the way, and of whatever lengths.
///
/// ```
/// use std::time::Duration;
/// use o2_engine::{AuthoredState, Playback, TIME_STEP};
///
/// let authored = AuthoredState::tower_fall();
/// let mut playback = Playback::new(&authored);
/// playback.play(&authored);
/// assert_eq!(playback.frame(TIME_STEP * 2), 2);
/// playback.pause();
/// assert_eq!(playback.frame(Duration::from_secs(1)), 0);
/// playback.step(&authored);
/// assert_eq!(playback.live().step_count(), 3);
/// playback.reset(&authored);
/// assert_eq!(*playback.live(), authored.start());
/// ```
#[derive(Clone, Debug)]
pub struct Playback {
    live: LiveState,
    started: bool,
    paused: bool,
    /// Time drawn but not yet stepped: below one [`TIME_STEP`] after every frame.
    carried: Duration,
}

impl Playback {
    /// Playback with no run started, as the editor is before Play: paused, nothing carried.
    #[must_use]
    pub fn new(authored: &AuthoredState) -> Self {
        Self {
            live: authored.start(),
            started: false,
            paused: true,
            carried: Duration::ZERO,
        }
    }

    /// Whether a run exists: false until Play or Step, and again after Reset.
    #[must_use]
    pub const fn is_started(&self) -> bool {
        self.started
    }

    /// Whether frames leave the run as it is.
    #[must_use]
    pub const fn is_paused(&self) -> bool {
        self.paused
    }

    /// The run's state.
    #[must_use]
    pub const fn live(&self) -> &LiveState {
        &self.live
    }

    /// Play: makes the run from `authored` as it is now if none has started, then unpauses.
    ///
    /// While a run exists, `authored` is not read: an edit shows only after [`Playback::reset`].
    pub fn play(&mut self, authored: &AuthoredState) {
        self.start_if_not(authored);
        self.paused = false;
    }

    /// Pause: frames leave the run as it is until the next Play.
    pub const fn pause(&mut self) {
        self.paused = true;
    }

    /// One frame, `elapsed` after the last: takes a step for each whole [`TIME_STEP`] of time carried, at
    /// most [`MAX_STEPS_PER_FRAME`], and returns how many it took.
    ///
    /// Paused or with no run started, it takes none and drops `elapsed`, so Play does not catch up on the
    /// time spent paused. A frame owed more than the cap drops the whole steps past it and keeps the part of
    /// a step left over. The caller measures `elapsed`; the engine never reads the clock.
    pub fn frame(&mut self, elapsed: Duration) -> u32 {
        if !self.started || self.paused {
            return 0;
        }
        // Each Duration is below 2^94 ns, so the sum fits a u128 and the part-step remainder is exact.
        let owed = self.carried.as_nanos() + elapsed.as_nanos();
        let whole_steps = owed / TIME_STEP.as_nanos();
        let taken = u32::try_from(whole_steps).map_or(MAX_STEPS_PER_FRAME, |whole_steps| {
            whole_steps.min(MAX_STEPS_PER_FRAME)
        });
        for _ in 0..taken {
            self.live.step();
        }
        self.carried = Duration::from_nanos_u128(owed % TIME_STEP.as_nanos());
        taken
    }

    /// Step: makes the run as [`Playback::play`] does if none has started, pauses it, drops the time carried,
    /// and advances it exactly one step.
    pub fn step(&mut self, authored: &AuthoredState) {
        self.start_if_not(authored);
        self.paused = true;
        self.carried = Duration::ZERO;
        self.live.step();
    }

    /// Reset: throws the run away. The next Play or Step makes it again from the authored state as it is
    /// then, at step 0 with every scripted input pending once; until then [`Playback::live`] holds the start
    /// made from `authored`.
    pub fn reset(&mut self, authored: &AuthoredState) {
        self.live.reset(authored);
        self.started = false;
        self.paused = true;
        self.carried = Duration::ZERO;
    }

    fn start_if_not(&mut self, authored: &AuthoredState) {
        if !self.started {
            self.live.reset(authored);
            self.started = true;
        }
    }
}
