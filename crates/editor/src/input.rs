//! The viewport's input state: whether it has the keyboard, the W, A, S and D keys held, and the right
//! button's hold on the mouse; and what the editor's Win32 focus check last saw, with a Tab hand-over
//! still waiting for Win32 to show it. It touches no window, so its rules are tested without one: it tells
//! the `Panels` it is given of each change of the keyboard, again where they missed it, and asks them to
//! take it on Tab, and returns where to show the cursor again when a capture ends, which the viewport does
//! to the window. Design: `docs/design/editor.md`.

use std::time::Duration;

use winit::dpi::PhysicalPosition;
use winit::keyboard::KeyCode;

use crate::viewport::{Behind, Panels};

/// The W, A, S and D keys held down.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) struct Held {
    pub(crate) up: bool,
    pub(crate) left: bool,
    pub(crate) down: bool,
    pub(crate) right: bool,
}

/// A key event as the viewport's window gave it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct Stroke {
    pub(crate) key: KeyCode,
    /// Whether it went down; `false` where it came up.
    pub(crate) pressed: bool,
    /// Whether it is an auto-repeat of a key held down.
    pub(crate) repeat: bool,
    /// Whether winit made it up rather than the keyboard sending it: on Windows, a press for each key
    /// already down when the window gains the keyboard, and a release for each when it loses it.
    pub(crate) synthetic: bool,
}

/// What the viewport must do after a key.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) enum KeyAction {
    Nothing,
    /// A capture ended: show the cursor again at this position in the viewport.
    Release(PhysicalPosition<f64>),
    /// Tab, and the panels accepted the keyboard: the hand-over is pending until Win32 shows the loss, which
    /// `FocusPoll::handed_over` is told of. Where a capture ended with it, show the cursor again here.
    HandedOver(Option<PhysicalPosition<f64>>),
}

/// The viewport's input state.
#[derive(Debug, Default)]
pub(crate) struct Input {
    keyboard: bool,
    held: Held,
    /// While the right button holds the mouse: where the cursor was when it went down, to put it back there.
    capture: Option<PhysicalPosition<f64>>,
    /// Whether the panels missed the last keyboard notice sent them.
    focus_behind: Behind,
}

impl Input {
    /// Whether the viewport has the keyboard.
    pub(crate) fn has_keyboard(&self) -> bool {
        self.keyboard
    }

    /// Whether the right button holds the mouse.
    pub(crate) fn capturing(&self) -> bool {
        self.capture.is_some()
    }

    /// The keys held.
    pub(crate) fn held(&self) -> Held {
        self.held
    }

    /// Notes whether the viewport has the keyboard: the one writer of that flag, which tells `panels` once for
    /// each change. Without the keyboard every key is let go and a capture ends; gaining it clears nothing,
    /// and nothing is held then only because the loss before it let every key go and `key` ignores keys
    /// while the keyboard is away. Gives where to show the cursor again where a capture ended.
    pub(crate) fn set_keyboard(
        &mut self,
        keyboard: bool,
        panels: &mut dyn Panels,
    ) -> Option<PhysicalPosition<f64>> {
        if self.keyboard != keyboard {
            self.keyboard = keyboard;
            self.send_focus(panels);
        }
        if keyboard {
            return None;
        }
        self.held = Held::default();
        self.capture.take()
    }

    /// Tells `panels` whether the viewport has the keyboard, and notes whether they heard.
    pub(crate) fn send_focus(&mut self, panels: &mut dyn Panels) {
        let sent = panels.viewport_focus(self.keyboard);
        self.focus_behind.sent("viewport's keyboard state", sent);
    }

    /// Tells `panels` again whether the viewport has the keyboard, where they missed the last notice of it.
    pub(crate) fn catch_up(&mut self, panels: &mut dyn Panels) {
        if self.focus_behind.is_behind() {
            self.send_focus(panels);
        }
    }

    /// A key went down or up. Keys count only while the viewport has the keyboard. Then a press counts only
    /// where the viewport saw the key go down: a repeat or a synthetic press is of a key that may have gone
    /// down while the panels had the keyboard, so it neither hands the keyboard back nor starts movement. A
    /// release counts, repeat or synthetic or not, since it only lets a key go. Escape ends a capture, and
    /// W, A, S and D are held while down. Tab, where `panels` can take the keyboard, lets it go at once,
    /// through `set_keyboard` and its one notice, then asks the panels to take it, so nothing stays held
    /// while the hand-over is under way; where the asking fails, the viewport takes the keyboard back the
    /// same way, since Win32 still gives it the keys. Where the panels cannot take the keyboard, as in the
    /// standalone run, Tab does nothing.
    pub(crate) fn key(&mut self, stroke: Stroke, panels: &mut dyn Panels) -> KeyAction {
        let Stroke {
            key,
            pressed,
            repeat,
            synthetic,
        } = stroke;
        if !self.keyboard || (pressed && (repeat || synthetic)) {
            return KeyAction::Nothing;
        }
        match key {
            KeyCode::KeyW => self.held.up = pressed,
            KeyCode::KeyA => self.held.left = pressed,
            KeyCode::KeyS => self.held.down = pressed,
            KeyCode::KeyD => self.held.right = pressed,
            KeyCode::Escape if pressed => {
                return self
                    .end_capture()
                    .map_or(KeyAction::Nothing, KeyAction::Release);
            }
            KeyCode::Tab if pressed && panels.takes_keyboard() => {
                let restore = self.set_keyboard(false, panels);
                if panels.take_keyboard() {
                    return KeyAction::HandedOver(restore);
                }
                self.set_keyboard(true, panels);
                return restore.map_or(KeyAction::Nothing, KeyAction::Release);
            }
            _ => {}
        }
        KeyAction::Nothing
    }

    /// The right button holds the mouse, which was at `cursor`; `false` where it already did.
    pub(crate) fn begin_capture(&mut self, cursor: PhysicalPosition<f64>) -> bool {
        if self.capture.is_some() {
            return false;
        }
        self.capture = Some(cursor);
        true
    }

    /// Lets the mouse go; gives where to show the cursor again, or `None` where nothing held it.
    pub(crate) fn end_capture(&mut self) -> Option<PhysicalPosition<f64>> {
        self.capture.take()
    }

    /// Whether Win32 still gives the viewport's window the mouse. A capture rests on that hold, so where it
    /// is gone the capture ends, as at the right button's release; gives where to show the cursor again, or
    /// `None` where the capture goes on or there was none.
    pub(crate) fn mouse_held(&mut self, holds_mouse: bool) -> Option<PhysicalPosition<f64>> {
        if holds_mouse {
            return None;
        }
        self.end_capture()
    }
}

/// How long after a Tab hand-over the panels accepted Win32 may still name the viewport before the hand-over
/// is taken as failed and the viewport takes the keyboard back. The panels' acceptance only queues the focus
/// change for the main thread, and tauri-runtime-wry 2.13.0 only logs a failure of it there. A hand-over
/// that lands after the grace costs one more pair of focus notices, since the check then sees the loss; one
/// that never lands leaves the keys unheard for this long.
pub(crate) const HAND_OVER_GRACE: Duration = Duration::from_millis(500);

/// What the editor's Win32 focus check last knew of the keyboard, and a Tab hand-over not yet seen. Only a
/// change is acted on, so the checks between Tab and the panels taking the keyboard, while Win32 still names
/// the viewport, do not hand it back until `HAND_OVER_GRACE` has passed.
#[derive(Debug, Default)]
pub(crate) struct FocusPoll {
    /// The last check's answer, or `true` where the viewport took the keyboard itself since, whichever came
    /// later.
    last: bool,
    /// When the panels accepted a hand-over that no check has yet seen land, by the viewport's `Clock`.
    handed: Option<Duration>,
}

impl FocusPoll {
    /// Win32 said `has_keyboard` at this check, at `now` by the viewport's `Clock`: the change to note, or
    /// `None` where there is none. A change is an answer other than `last`, the last check's answer or the
    /// viewport's own taking of the keyboard, whichever came later; or, where a hand-over is pending and
    /// Win32 still names the viewport once `HAND_OVER_GRACE` has passed since it, `true`, so the viewport
    /// takes the keyboard back. Win32 not naming the viewport ends a pending hand-over.
    pub(crate) fn saw(&mut self, has_keyboard: bool, now: Duration) -> Option<bool> {
        if self.last != has_keyboard {
            self.last = has_keyboard;
            self.handed = None;
            return Some(has_keyboard);
        }
        let failed = has_keyboard
            && self
                .handed
                .is_some_and(|at| now.saturating_sub(at) >= HAND_OVER_GRACE);
        if failed || !has_keyboard {
            self.handed = None;
        }
        failed.then_some(true)
    }

    /// The viewport took the keyboard itself, so Win32 now names it: a later loss is a change, the next
    /// check, which agrees, is not, and a pending hand-over is over.
    pub(crate) fn took(&mut self) {
        self.last = true;
        self.handed = None;
    }

    /// The panels accepted the keyboard on Tab at `now`, by the viewport's `Clock`. It is pending until a
    /// check sees Win32 not naming the viewport, a check after `HAND_OVER_GRACE` takes it as failed, or the
    /// viewport takes the keyboard itself.
    pub(crate) fn handed_over(&mut self, now: Duration) {
        self.handed = Some(now);
    }
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    use winit::dpi::PhysicalPosition;
    use winit::keyboard::KeyCode;

    use super::{FocusPoll, HAND_OVER_GRACE, Held, Input, KeyAction, Stroke};
    use crate::scene::Outline;
    use crate::viewport::{Panels, Undelivered};

    /// Panels that keep each keyboard notice that reaches them and count each hand-over asked of them; with
    /// `none`, they stand for the standalone run's, which cannot take the keyboard, with `fails`, asking them
    /// fails, and the next `misses` keyboard notices do not reach them.
    #[derive(Default)]
    struct Recorded {
        focus: Vec<bool>,
        handed: usize,
        none: bool,
        fails: bool,
        misses: usize,
    }

    impl Panels for Recorded {
        fn scene(&mut self, _outline: &Outline) -> Result<(), Undelivered> {
            Ok(())
        }

        fn viewport_focus(&mut self, has_keyboard: bool) -> Result<(), Undelivered> {
            if self.misses > 0 {
                self.misses -= 1;
                return Err(Undelivered("missed".to_owned()));
            }
            self.focus.push(has_keyboard);
            Ok(())
        }

        fn takes_keyboard(&self) -> bool {
            !self.none
        }

        fn take_keyboard(&mut self) -> bool {
            self.handed += 1;
            !self.fails
        }
    }

    const AT: PhysicalPosition<f64> = PhysicalPosition::new(12.0, 34.0);

    /// A press the keyboard sent, not a repeat.
    fn down(key: KeyCode) -> Stroke {
        Stroke {
            key,
            pressed: true,
            repeat: false,
            synthetic: false,
        }
    }

    /// A release the keyboard sent.
    fn up(key: KeyCode) -> Stroke {
        Stroke {
            pressed: false,
            ..down(key)
        }
    }

    /// A press that repeats a key held down.
    fn repeat(key: KeyCode) -> Stroke {
        Stroke {
            repeat: true,
            ..down(key)
        }
    }

    /// A press winit makes up for a key already down when the window gains the keyboard.
    fn synthetic(key: KeyCode) -> Stroke {
        Stroke {
            synthetic: true,
            ..down(key)
        }
    }

    /// Milliseconds since the viewport's clock started.
    fn at(ms: u64) -> Duration {
        Duration::from_millis(ms)
    }

    /// The viewport's part in a key: a hand-over the panels accepted is told to the poll.
    fn key(
        input: &mut Input,
        poll: &mut FocusPoll,
        panels: &mut Recorded,
        stroke: Stroke,
        now: Duration,
    ) -> KeyAction {
        let action = input.key(stroke, panels);
        if let KeyAction::HandedOver(_) = action {
            poll.handed_over(now);
        }
        action
    }

    /// The viewport's part in a focus check: a change the poll gives is noted through the one writer.
    fn check(
        input: &mut Input,
        poll: &mut FocusPoll,
        panels: &mut Recorded,
        win32_names_viewport: bool,
        now: Duration,
    ) {
        if let Some(has) = poll.saw(win32_names_viewport, now) {
            input.set_keyboard(has, panels);
        }
    }

    /// The viewport has just taken the keyboard with a click, and the poll is told.
    fn clicked(input: &mut Input, poll: &mut FocusPoll, panels: &mut Recorded) {
        poll.took();
        input.set_keyboard(true, panels);
    }

    #[test]
    fn a_click_then_the_frame_check_that_agrees_sends_one_notice_and_a_loss_one() {
        let mut panels = Recorded::default();
        let mut input = Input::default();
        // The click that takes the keyboard, then the per-frame check, which agrees, twice.
        input.set_keyboard(true, &mut panels);
        input.set_keyboard(true, &mut panels);
        input.set_keyboard(true, &mut panels);
        assert_eq!(panels.focus, [true]);
        // The loss, seen by the per-frame check on two frames.
        input.set_keyboard(false, &mut panels);
        input.set_keyboard(false, &mut panels);
        assert_eq!(panels.focus, [true, false]);
    }

    #[test]
    fn losing_the_keyboard_lets_every_key_go_and_ends_a_capture() {
        let mut panels = Recorded::default();
        let mut input = Input::default();
        input.set_keyboard(true, &mut panels);
        for key in [KeyCode::KeyW, KeyCode::KeyA, KeyCode::KeyS, KeyCode::KeyD] {
            assert_eq!(input.key(down(key), &mut panels), KeyAction::Nothing);
        }
        assert!(input.begin_capture(AT));
        assert_eq!(
            input.held(),
            Held {
                up: true,
                left: true,
                down: true,
                right: true
            }
        );
        assert_eq!(input.set_keyboard(false, &mut panels), Some(AT));
        assert_eq!(input.held(), Held::default());
        assert!(!input.capturing());
    }

    #[test]
    fn keys_without_the_keyboard_never_reach_the_viewport() {
        let mut panels = Recorded::default();
        let mut input = Input::default();
        for key in [
            KeyCode::KeyW,
            KeyCode::KeyA,
            KeyCode::KeyS,
            KeyCode::KeyD,
            KeyCode::Tab,
            KeyCode::Escape,
        ] {
            assert_eq!(input.key(down(key), &mut panels), KeyAction::Nothing);
        }
        assert_eq!(input.held(), Held::default());
    }

    #[test]
    fn regaining_the_keyboard_holds_nothing_until_a_key_goes_down_again() {
        let mut panels = Recorded::default();
        let mut input = Input::default();
        input.set_keyboard(true, &mut panels);
        input.key(down(KeyCode::KeyW), &mut panels);
        input.set_keyboard(false, &mut panels);
        // The key comes up while the panels have the keyboard, so the viewport never sees it go up.
        input.key(up(KeyCode::KeyW), &mut panels);
        input.set_keyboard(true, &mut panels);
        assert_eq!(input.held(), Held::default());
        input.key(down(KeyCode::KeyD), &mut panels);
        assert_eq!(
            input.held(),
            Held {
                right: true,
                ..Held::default()
            }
        );
        input.key(up(KeyCode::KeyD), &mut panels);
        assert_eq!(input.held(), Held::default());
    }

    #[test]
    fn escape_ends_a_capture() {
        let mut panels = Recorded::default();
        let mut input = Input::default();
        input.set_keyboard(true, &mut panels);
        assert!(input.begin_capture(AT));
        assert!(!input.begin_capture(PhysicalPosition::new(0.0, 0.0)));
        assert_eq!(
            input.key(down(KeyCode::Escape), &mut panels),
            KeyAction::Release(AT)
        );
        assert!(!input.capturing());
        assert_eq!(
            input.key(down(KeyCode::Escape), &mut panels),
            KeyAction::Nothing
        );
        assert!(input.has_keyboard());
    }

    #[test]
    fn tab_lets_every_key_go_and_ends_a_capture_before_the_hand_over() {
        let mut panels = Recorded::default();
        let mut input = Input::default();
        input.set_keyboard(true, &mut panels);
        input.key(down(KeyCode::KeyW), &mut panels);
        assert!(input.begin_capture(AT));
        assert_eq!(
            input.key(down(KeyCode::Tab), &mut panels),
            KeyAction::HandedOver(Some(AT))
        );
        assert!(!input.has_keyboard());
        assert_eq!(input.held(), Held::default());
        assert!(!input.capturing());
        assert_eq!(panels.focus, [true, false]);
        assert_eq!(panels.handed, 1);
        // The per-frame check that then sees the loss sends nothing more.
        input.set_keyboard(false, &mut panels);
        assert_eq!(panels.focus, [true, false]);
        // W comes up in the panels; a click gives the viewport the keyboard back, and nothing is held.
        input.set_keyboard(true, &mut panels);
        assert_eq!(input.held(), Held::default());
    }

    #[test]
    fn tab_with_nothing_held_still_lets_the_keyboard_go_once() {
        let mut panels = Recorded::default();
        let mut input = Input::default();
        input.set_keyboard(true, &mut panels);
        assert_eq!(
            input.key(down(KeyCode::Tab), &mut panels),
            KeyAction::HandedOver(None)
        );
        assert_eq!(
            input.key(down(KeyCode::Tab), &mut panels),
            KeyAction::Nothing
        );
        assert_eq!(panels.focus, [true, false]);
    }

    #[test]
    fn without_panels_to_take_it_tab_keeps_the_keyboard_and_the_keys() {
        let mut panels = Recorded {
            none: true,
            ..Recorded::default()
        };
        let mut input = Input::default();
        input.set_keyboard(true, &mut panels);
        input.key(down(KeyCode::KeyW), &mut panels);
        assert!(input.begin_capture(AT));
        assert_eq!(
            input.key(down(KeyCode::Tab), &mut panels),
            KeyAction::Nothing
        );
        assert!(input.has_keyboard());
        assert!(input.capturing());
        assert!(input.held().up);
        assert_eq!(panels.focus, [true]);
        assert_eq!(panels.handed, 0);
    }

    #[test]
    fn where_the_hand_over_fails_the_viewport_takes_the_keyboard_back_with_nothing_held() {
        let mut panels = Recorded {
            fails: true,
            ..Recorded::default()
        };
        let mut input = Input::default();
        input.set_keyboard(true, &mut panels);
        input.key(down(KeyCode::KeyW), &mut panels);
        assert!(input.begin_capture(AT));
        assert_eq!(
            input.key(down(KeyCode::Tab), &mut panels),
            KeyAction::Release(AT)
        );
        assert_eq!(panels.handed, 1);
        assert!(input.has_keyboard());
        assert_eq!(input.held(), Held::default());
        assert!(!input.capturing());
        assert_eq!(panels.focus, [true, false, true]);
        // Keys count again at once, and so does the next Tab.
        input.key(down(KeyCode::KeyD), &mut panels);
        assert!(input.held().right);
        input.key(down(KeyCode::Tab), &mut panels);
        assert_eq!(panels.handed, 2);
    }

    #[test]
    fn the_poll_acts_only_on_a_change_in_what_win32_says() {
        let mut poll = FocusPoll::default();
        assert_eq!(poll.saw(false, Duration::ZERO), None);
        assert_eq!(poll.saw(true, Duration::ZERO), Some(true));
        assert_eq!(poll.saw(true, Duration::ZERO), None);
        assert_eq!(poll.saw(false, Duration::ZERO), Some(false));
    }

    #[test]
    fn after_the_viewport_takes_the_keyboard_the_poll_sees_a_loss_before_its_next_check() {
        let mut poll = FocusPoll::default();
        assert_eq!(poll.saw(false, Duration::ZERO), None);
        // A click takes the keyboard; it leaves again before the next check.
        poll.took();
        assert_eq!(poll.saw(false, Duration::ZERO), Some(false));
    }

    #[test]
    fn after_a_click_and_tab_before_the_next_check_the_poll_does_not_hand_the_keyboard_back() {
        let mut panels = Recorded::default();
        let mut input = Input::default();
        let mut poll = FocusPoll::default();
        poll.saw(false, at(0));
        clicked(&mut input, &mut poll, &mut panels);
        // Tab, before the next check.
        key(
            &mut input,
            &mut poll,
            &mut panels,
            down(KeyCode::Tab),
            at(0),
        );
        // Win32 still names the viewport until the panels take the keyboard: no change, nothing done.
        assert_eq!(poll.saw(true, at(0)), None);
        assert!(!input.has_keyboard());
        // Then the panels have it; the loss changes nothing more.
        check(&mut input, &mut poll, &mut panels, false, at(16));
        assert_eq!(panels.focus, [true, false]);
    }

    #[test]
    fn a_hand_over_win32_never_shows_gives_the_keyboard_back_once_its_grace_has_passed() {
        let mut panels = Recorded::default();
        let mut input = Input::default();
        let mut poll = FocusPoll::default();
        clicked(&mut input, &mut poll, &mut panels);
        key(
            &mut input,
            &mut poll,
            &mut panels,
            down(KeyCode::Tab),
            at(1000),
        );
        assert_eq!(panels.focus, [true, false]);
        // Win32 still names the viewport before the grace has passed: no change.
        let just_before = at(1000) + HAND_OVER_GRACE - at(1);
        for now in [at(1000), at(1016), just_before] {
            check(&mut input, &mut poll, &mut panels, true, now);
        }
        assert!(!input.has_keyboard());
        assert_eq!(panels.focus, [true, false]);
        // Once it has passed, the viewport takes the keyboard back, with one notice.
        let after = at(1000) + HAND_OVER_GRACE;
        check(&mut input, &mut poll, &mut panels, true, after);
        assert!(input.has_keyboard());
        assert_eq!(panels.focus, [true, false, true]);
        check(&mut input, &mut poll, &mut panels, true, after + at(16));
        assert_eq!(panels.focus, [true, false, true]);
        // Keys count again.
        input.key(down(KeyCode::KeyW), &mut panels);
        assert!(input.held().up);
        // A hand-over that lands late is seen as a loss.
        check(&mut input, &mut poll, &mut panels, false, after + at(32));
        assert_eq!(panels.focus, [true, false, true, false]);
    }

    #[test]
    fn a_loss_seen_inside_the_grace_ends_the_hand_over() {
        let mut panels = Recorded::default();
        let mut input = Input::default();
        let mut poll = FocusPoll::default();
        clicked(&mut input, &mut poll, &mut panels);
        key(
            &mut input,
            &mut poll,
            &mut panels,
            down(KeyCode::Tab),
            at(0),
        );
        check(&mut input, &mut poll, &mut panels, true, at(16));
        check(&mut input, &mut poll, &mut panels, false, at(32));
        assert_eq!(panels.focus, [true, false]);
        // No take-back once the grace has passed.
        check(
            &mut input,
            &mut poll,
            &mut panels,
            false,
            HAND_OVER_GRACE * 2,
        );
        assert!(!input.has_keyboard());
        assert_eq!(panels.focus, [true, false]);
    }

    #[test]
    fn a_click_inside_the_grace_ends_the_hand_over() {
        let mut panels = Recorded::default();
        let mut input = Input::default();
        let mut poll = FocusPoll::default();
        clicked(&mut input, &mut poll, &mut panels);
        key(
            &mut input,
            &mut poll,
            &mut panels,
            down(KeyCode::Tab),
            at(0),
        );
        check(&mut input, &mut poll, &mut panels, true, at(16));
        clicked(&mut input, &mut poll, &mut panels);
        assert_eq!(panels.focus, [true, false, true]);
        // Win32 names the viewport past the grace, as the click left it: nothing more.
        check(
            &mut input,
            &mut poll,
            &mut panels,
            true,
            HAND_OVER_GRACE * 2,
        );
        assert_eq!(panels.focus, [true, false, true]);
        assert_eq!(poll.saw(true, HAND_OVER_GRACE * 3), None);
    }

    #[test]
    fn a_repeat_or_synthetic_press_after_taking_the_keyboard_does_nothing() {
        for stroke in [repeat, synthetic] {
            let mut panels = Recorded::default();
            let mut input = Input::default();
            // Tab and W were pressed in the panels and are still down when a click takes the keyboard.
            input.set_keyboard(true, &mut panels);
            assert_eq!(
                input.key(stroke(KeyCode::Tab), &mut panels),
                KeyAction::Nothing
            );
            assert_eq!(
                input.key(stroke(KeyCode::KeyW), &mut panels),
                KeyAction::Nothing
            );
            assert!(input.has_keyboard());
            assert_eq!(input.held(), Held::default());
            assert_eq!(panels.focus, [true]);
            assert_eq!(panels.handed, 0);
            // Their releases change nothing; a fresh press then counts.
            input.key(up(KeyCode::KeyW), &mut panels);
            input.key(down(KeyCode::KeyW), &mut panels);
            assert!(input.held().up);
            assert_eq!(
                input.key(down(KeyCode::Tab), &mut panels),
                KeyAction::HandedOver(None)
            );
            assert_eq!(panels.handed, 1);
        }
    }

    #[test]
    fn a_key_held_in_the_viewport_stays_held_while_it_repeats() {
        let mut panels = Recorded::default();
        let mut input = Input::default();
        input.set_keyboard(true, &mut panels);
        input.key(down(KeyCode::KeyW), &mut panels);
        for _ in 0..3 {
            input.key(repeat(KeyCode::KeyW), &mut panels);
        }
        assert!(input.held().up);
        input.key(up(KeyCode::KeyW), &mut panels);
        assert_eq!(input.held(), Held::default());
    }

    #[test]
    fn a_capture_ends_where_the_window_no_longer_holds_the_mouse() {
        let mut panels = Recorded::default();
        let mut input = Input::default();
        input.set_keyboard(true, &mut panels);
        assert_eq!(input.mouse_held(false), None);
        assert!(input.begin_capture(AT));
        assert_eq!(input.mouse_held(true), None);
        assert!(input.capturing());
        assert_eq!(input.mouse_held(false), Some(AT));
        assert!(!input.capturing());
        assert_eq!(input.mouse_held(false), None);
        // The keyboard stays, and the next right press captures again.
        assert!(input.has_keyboard());
        assert!(input.begin_capture(AT));
    }

    #[test]
    fn a_keyboard_notice_the_panels_missed_is_sent_again_until_they_hear_it() {
        let mut panels = Recorded {
            misses: 2,
            ..Recorded::default()
        };
        let mut input = Input::default();
        input.set_keyboard(true, &mut panels);
        assert!(panels.focus.is_empty());
        // Each frame sends it again; the second gets through, and nothing more is sent after.
        input.catch_up(&mut panels);
        assert!(panels.focus.is_empty());
        input.catch_up(&mut panels);
        assert_eq!(panels.focus, [true]);
        input.catch_up(&mut panels);
        assert_eq!(panels.focus, [true]);
    }

    #[test]
    fn what_is_sent_again_is_the_keyboard_state_now() {
        let mut panels = Recorded {
            misses: 1,
            ..Recorded::default()
        };
        let mut input = Input::default();
        input.set_keyboard(true, &mut panels);
        input.set_keyboard(false, &mut panels);
        assert_eq!(panels.focus, [false]);
        input.catch_up(&mut panels);
        assert_eq!(panels.focus, [false]);
        // Missed again, then sent again as the state is by then.
        panels.misses = 1;
        input.set_keyboard(true, &mut panels);
        input.catch_up(&mut panels);
        assert_eq!(panels.focus, [false, true]);
    }

    #[test]
    fn a_capture_ends_once() {
        let mut input = Input::default();
        assert!(input.begin_capture(AT));
        assert_eq!(input.end_capture(), Some(AT));
        assert_eq!(input.end_capture(), None);
    }
}
