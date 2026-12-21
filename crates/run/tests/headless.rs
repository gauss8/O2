//! The headless runner reports the states the engine steps: Tower fall, written by `o2-run tower-fall`,
//! edited, and run by `o2-run run -`, matches the edited state stepped in process, bit for bit, at every step
//! reported, whatever the thread count. It writes each scene the engine builds, and times a run. What it
//! cannot run it refuses, with nothing on stdout.

use std::error::Error;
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
    angular_velocity: [f32; 3],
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

/// The report lines `stdout` holds.
fn report_lines(stdout: Vec<u8>) -> Result<Vec<ReportLine>, Box<dyn Error>> {
    let text = String::from_utf8(stdout)?;
    Ok(text
        .lines()
        .map(serde_json::from_str)
        .collect::<Result<Vec<ReportLine>, serde_json::Error>>()?)
}

/// Checks that each of `lines` reports, bit for bit, the state of `states` at its step: `authored` stepped in
/// process.
fn assert_reports(lines: &[ReportLine], states: &[LiveState], authored: &AuthoredState) {
    for line in lines {
        let live = &states[usize::try_from(line.step).unwrap_or(usize::MAX)];
        assert_eq!(live.step_count(), line.step);
        assert_eq!(line.bodies.len(), live.bodies().len());
        for (reported, (id, body)) in line.bodies.iter().zip(live.bodies()) {
            let what = format!("step {}, object {id}", line.step);
            assert_eq!(reported.id, id.0, "{what}");
            let name = authored.body(*id).map(|body| body.name.as_str());
            assert_eq!(Some(reported.name.as_str()), name, "{what}");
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
            assert_eq!(
                bits(reported.angular_velocity),
                bits(body.angular_velocity.0.to_array()),
                "{what}"
            );
        }
    }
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
    let lines = report_lines(output.stdout).unwrap();
    assert_eq!(
        lines.iter().map(|line| line.step).collect::<Vec<_>>(),
        REPORTED
    );
    assert_reports(&lines, &states, &authored);
    // The run has turned a brick, so the lines hold an angular velocity that is not zero.
    let last = lines.last().unwrap();
    assert!(
        last.bodies
            .iter()
            .any(|body| body.angular_velocity != [0.0; 3]),
        "no body of the last line spins"
    );
}

/// The state `o2-run` writes for `args`.
fn written(args: &[&str]) -> Result<AuthoredState, Box<dyn Error>> {
    let output = o2_run(args, "")?;
    assert_eq!(
        output.status.code(),
        Some(0),
        "{args:?}: {}",
        String::from_utf8_lossy(&output.stderr)
    );
    Ok(AuthoredState::load(&String::from_utf8(output.stdout)?)?)
}

#[test]
fn the_headless_command_writes_each_scene_at_the_size_asked_for() {
    for (args, scene) in [
        (vec!["tower"], AuthoredState::brick_tower(40, 8)),
        (
            vec!["tower", "--per-course", "5", "--courses", "3"],
            AuthoredState::brick_tower(3, 5),
        ),
        (vec!["chain"], AuthoredState::loaded_chains(1)),
        (
            vec!["chain", "--count", "3"],
            AuthoredState::loaded_chains(3),
        ),
        (vec!["stack"], AuthoredState::heavy_stacks(1)),
        (
            vec!["stack", "--count", "4"],
            AuthoredState::heavy_stacks(4),
        ),
    ] {
        assert_eq!(written(&args).unwrap(), scene.unwrap(), "{args:?}");
    }
}

/// A tower small enough to run in a test, whose ball is thrown at step 10 and strikes it by step 40.
fn small_tower() -> Result<AuthoredState, Box<dyn Error>> {
    let mut scene = written(&["tower", "--courses", "4", "--per-course", "6"])?;
    let ball = scene.objects()[0].0;
    scene.add_input(Input {
        step: 10,
        target: ball,
        action: Action::SetVelocity(WorldMetresPerSecond(Vec3::new(15.0, 0.0, 0.0))),
    })?;
    Ok(scene)
}

#[test]
fn the_thread_count_changes_no_line_the_headless_command_writes() {
    let authored = small_tower().unwrap();
    let saved = authored.save().unwrap();
    let states = stepped(&authored, 60);
    let run = |threads: Option<&str>| {
        let mut args = vec!["run", "-", "--steps", "60", "--report", "0,1,30,45,60"];
        if let Some(threads) = threads {
            args.extend(["--threads", threads]);
        }
        let output = o2_run(&args, &saved).unwrap();
        assert_eq!(
            output.status.code(),
            Some(0),
            "{}",
            String::from_utf8_lossy(&output.stderr)
        );
        output.stdout
    };
    let one = run(None);
    let lines = report_lines(one.clone()).unwrap();
    assert_eq!(lines.len(), 5);
    assert_reports(&lines, &states, &authored);
    // The ball has struck: a brick of the bottom course is no longer where it started.
    let brick = authored.objects()[1].0;
    let moved =
        states[60].body(brick).unwrap().position.0 - authored.body(brick).unwrap().position.0;
    assert!(
        states[60].bodies().iter().any(|(id, body)| {
            *id != authored.objects()[0].0
                && body
                    .position
                    .0
                    .distance(authored.body(*id).unwrap().position.0)
                    > 0.1
        }),
        "no brick has moved; the first moved {moved}"
    );
    for threads in ["1", "4", "256"] {
        assert!(
            run(Some(threads)) == one,
            "{threads} threads write other lines"
        );
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Timing {
    bodies: usize,
    substeps: u32,
    threads: usize,
    steps: u64,
    median_ms: f64,
    p99_ms: f64,
    max_ms: f64,
    max_contacts: usize,
}

#[test]
fn the_headless_command_times_a_run() {
    let authored = small_tower().unwrap();
    let saved = authored.save().unwrap();
    let most_contacts = stepped(&authored, 40)
        .iter()
        .map(LiveState::contact_count)
        .max()
        .unwrap();
    assert!(most_contacts > 0);
    for (threads, args) in [
        (1, vec!["time", "-", "--steps", "40"]),
        (3, vec!["time", "-", "--threads", "3", "--steps", "40"]),
    ] {
        let output = o2_run(&args, &saved).unwrap();
        assert_eq!(
            output.status.code(),
            Some(0),
            "{}",
            String::from_utf8_lossy(&output.stderr)
        );
        let text = String::from_utf8(output.stdout).unwrap();
        assert_eq!(text.lines().count(), 1, "{text}");
        let timing: Timing = serde_json::from_str(&text).unwrap();
        assert_eq!(timing.bodies, 25);
        assert_eq!(timing.substeps, authored.substeps());
        assert_eq!(timing.threads, threads);
        assert_eq!(timing.steps, 40);
        assert_eq!(timing.max_contacts, most_contacts);
        assert!(timing.median_ms > 0.0, "{text}");
        assert!(
            timing.median_ms <= timing.p99_ms && timing.p99_ms <= timing.max_ms,
            "{text}"
        );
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
        (
            vec![
                "run",
                "-",
                "--steps",
                "5",
                "--report",
                "0",
                "--threads",
                "0",
            ],
            saved.as_str(),
        ),
        (
            vec![
                "run",
                "-",
                "--steps",
                "5",
                "--report",
                "0",
                "--threads",
                "257",
            ],
            saved.as_str(),
        ),
        (vec!["time", "-", "--steps", "0"], saved.as_str()),
        (vec!["time", "-"], saved.as_str()),
        (
            vec!["time", "-", "--steps", "5", "--threads", "0"],
            saved.as_str(),
        ),
        (
            vec!["time", "-", "--steps", "5", "--threads", "257"],
            saved.as_str(),
        ),
        (vec!["time", "-", "--steps", "5"], "{}"),
        // A file in format 1, which this build no longer reads.
        (
            vec!["run", "-", "--steps", "5", "--report", "0"],
            r#"{"format":1,"next_id":0,"objects":[],"script":[]}"#,
        ),
        (vec!["tower", "--per-course", "3"], ""),
        (vec!["tower", "--courses", "0"], ""),
        (
            vec!["tower", "--courses", "2000", "--per-course", "2000"],
            "",
        ),
        (vec!["chain", "--count", "0"], ""),
        (vec!["stack", "--count", "4294967295"], ""),
        (vec!["stack", "--size", "2"], ""),
        (vec!["walk"], ""),
    ] {
        let output = o2_run(&args, stdin).unwrap();
        assert_eq!(output.status.code(), Some(2), "{args:?}");
        assert!(output.stdout.is_empty(), "{args:?}");
        assert!(!output.stderr.is_empty(), "{args:?}");
    }
}
