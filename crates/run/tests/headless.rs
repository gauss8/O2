//! The headless runner reports the states the engine steps: Tower fall, written by `o2-run tower-fall`,
//! edited, and run by `o2-run run -`, matches the edited state stepped in process, bit for bit, at every step
//! reported. What it cannot run it refuses, with nothing on stdout.

use std::io::{self, Write};
use std::process::{Command, Output, Stdio};

use o2_engine::{Action, AuthoredState, Input, LiveState, Vec3, WorldMetresPerSecond};
use serde::Deserialize;

/// The steps the run is played for.
const STEPS: u64 = 120;
/// The steps it is asked to report: out of order, and one of them twice.
const REPORT: &str = "120,0,31,30,1,29,9,11,10,30";
/// The steps of the lines it writes, in their order.
const REPORTED: [u64; 9] = [0, 1, 9, 10, 11, 29, 30, 31, 120];
/// The step the edit gives the ball a velocity at.
const PUSH_AT: u64 = 30;
/// The velocity it gives.
const PUSH: WorldMetresPerSecond = WorldMetresPerSecond(Vec3::new(2.0, 3.0, -1.0));

/// Runs the headless command with `args`, giving it `stdin`.
fn o2_run(args: &[&str], stdin: &str) -> io::Result<Output> {
    let mut child = Command::new(env!("CARGO_BIN_EXE_o2-run"))
        .args(args)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;
    if let Some(mut input) = child.stdin.take() {
        match input.write_all(stdin.as_bytes()) {
            // o2-run refuses a bad argument before it reads stdin, so it may have exited and closed it.
            Err(error) if error.kind() == io::ErrorKind::BrokenPipe => {}
            written => written?,
        }
    }
    child.wait_with_output()
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ReportLine {
    step: u64,
    bodies: Vec<ReportBody>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ReportBody {
    id: u32,
    name: String,
    position: [f32; 3],
    rotation: [f32; 4],
    velocity: [f32; 3],
}

fn bits<const N: usize>(values: [f32; N]) -> [u32; N] {
    values.map(f32::to_bits)
}

/// `authored` run in process by `LiveState::step` alone: its state at each step from 0 to `last`.
fn stepped(authored: &AuthoredState, last: u64) -> Vec<LiveState> {
    let mut run = authored.start();
    let mut states = vec![run.clone()];
    for _ in 0..last {
        run.step();
        states.push(run.clone());
    }
    states
}

#[test]
fn the_headless_command_reports_the_replay_state() {
    let tower_fall = o2_run(&["tower-fall"], "").unwrap();
    assert_eq!(tower_fall.status.code(), Some(0));
    let text = String::from_utf8(tower_fall.stdout).unwrap();
    let mut authored = AuthoredState::load(&text).unwrap();
    assert_eq!(authored, AuthoredState::tower_fall());
    // The ball moved, and given a velocity at a later step: a runner that ran Tower fall whatever it
    // loaded reports other states.
    let (ball, mut body) = authored
        .objects()
        .iter()
        .find(|(_, body)| body.name == "ball")
        .map(|(id, body)| (*id, body.clone()))
        .unwrap();
    body.position.0.z += 1.0;
    authored.set_body(ball, body).unwrap();
    authored
        .add_input(Input {
            step: PUSH_AT,
            target: ball,
            action: Action::SetVelocity(PUSH),
        })
        .unwrap();
    assert_ne!(authored, AuthoredState::tower_fall());

    let states = stepped(&authored, STEPS);
    let output = o2_run(
        &[
            "run",
            "-",
            "--steps",
            &STEPS.to_string(),
            "--report",
            REPORT,
        ],
        &authored.save().unwrap(),
    )
    .unwrap();
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let lines: Vec<ReportLine> = String::from_utf8(output.stdout)
        .unwrap()
        .lines()
        .map(|line| serde_json::from_str(line).unwrap())
        .collect();
    assert_eq!(
        lines.iter().map(|line| line.step).collect::<Vec<_>>(),
        REPORTED
    );
    for line in &lines {
        let live = &states[usize::try_from(line.step).unwrap()];
        assert_eq!(line.bodies.len(), live.bodies().len());
        for (reported, (id, body)) in line.bodies.iter().zip(live.bodies()) {
            let what = format!("step {}, object {id}", line.step);
            assert_eq!(reported.id, id.0, "{what}");
            assert_eq!(reported.name, authored.body(*id).unwrap().name, "{what}");
            assert_eq!(
                bits(reported.position),
                bits(body.position.0.to_array()),
                "{what}"
            );
            assert_eq!(
                bits(reported.rotation),
                bits(body.rotation.0.to_array()),
                "{what}"
            );
            assert_eq!(
                bits(reported.velocity),
                bits(body.velocity.0.to_array()),
                "{what}"
            );
        }
    }
}

#[test]
fn the_headless_command_refuses_with_nothing_on_stdout() {
    let saved = AuthoredState::tower_fall().save().unwrap();
    for (args, stdin) in [
        (
            vec!["run", "-", "--steps", "120", "--report", "0,121"],
            saved.as_str(),
        ),
        (vec!["run", "-", "--steps", "120", "--report", "0"], "{}"),
        (
            vec!["run", "-", "--steps", "x", "--report", "0"],
            saved.as_str(),
        ),
        (vec!["run", "-", "--report", "0"], saved.as_str()),
        (vec!["walk"], ""),
    ] {
        let output = o2_run(&args, stdin).unwrap();
        assert_eq!(output.status.code(), Some(2), "{args:?}");
        assert!(output.stdout.is_empty(), "{args:?}");
        assert!(!output.stderr.is_empty(), "{args:?}");
    }
}
