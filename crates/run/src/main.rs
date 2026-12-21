//! `o2-run`: a scene run headless, with no window, through the same stepping a window or the editor plays.
//!
//! Its design is in `docs/design/editor.md`. Its usage is the text `o2-run --help` writes, `HELP` below.
//! It writes a scene's authored state to edit, runs an authored state for a number of steps, writing the
//! state at the steps asked for as one JSON line each, and times an authored state's steps:
//!
//! ```text
//! cargo run -p o2-run -- tower > local/scene.json
//! cargo run -p o2-run -- run local/scene.json --steps 120 --report 0,60,120
//! cargo run -p o2-run --release -- time local/scene.json --steps 600 --threads 8
//! ```

use std::collections::BTreeSet;
use std::ffi::OsString;
use std::fmt;
use std::io::{self, Read, Write};
use std::num::NonZeroUsize;
use std::process::ExitCode;
use std::time::{Duration, Instant};

use o2_engine::{AuthoredState, LiveState, LoadError, MAX_THREADS, SaveError, SceneError};
use serde::Serialize;

const HELP: &str = r#"o2-run: run an O2 scene headless, with no window.

Usage:
  o2-run tower-fall
      Writes Tower fall's authored state to stdout as the text of its file: a start to edit.
  o2-run tower [--courses N] [--per-course N]
      Writes a round brick tower and the ball thrown at its base at step 120: N courses (40) of N
      bricks (8, at least 4).
  o2-run chain [--count N]
      Writes N chains (1), 2 m apart, each of 20 links carrying a load 1000 times a link's mass,
      which is pushed at step 60.
  o2-run stack [--count N]
      Writes N stacks (1), 2 m apart, each a heavy block on four light ones.
      Each of the three writes its scene to stdout as tower-fall does. A scene holds at most
      1048576 objects. Its file's "substeps" is the count the engine's tests run the scene at; edit
      it to run or time the scene at another, from 1 to 256.
  o2-run run FILE --steps N --report LIST [--threads T]
      Loads the authored state FILE holds (- reads stdin), runs it for N steps of 1/60 s, and writes
      one JSON line for each step K in LIST: the state after K steps, before step K's inputs apply.
      LIST is steps from 0 to N separated by commas, reported in ascending order, once each. A line is
      {"step":K,"bodies":[{"id":0,"name":"ball","position":[x,y,z],"rotation":[x,y,z,w],
      "velocity":[x,y,z],"angular_velocity":[x,y,z]},...]}
      with the bodies in the file's order; a value that is not finite is written as null.
  o2-run time FILE --steps N [--threads T]
      Loads FILE as run does, runs it for N steps, 1 or more, and writes one JSON line:
      {"bodies":B,"substeps":S,"threads":T,"steps":N,"median_ms":M,"p99_ms":P,"max_ms":X,
      "max_contacts":C}
      M, P and X are the median, the 99th percentile and the largest of the N steps' times, in
      milliseconds of wall time, each the time of one step; C is the most contact points a step had.
      Time a release build: cargo run -p o2-run --release.
  o2-run --help
      Writes this text.
  o2-run --version
      Writes one line, o2-run and its build version: the version alone for a release build, and for
      any other the version, -dev+ and the commit's short hash, or unknown where the build could not
      learn the commit.

T is the threads a step's collision is split among, from 1 to 256, and 1 where it is not given. The
states a run reports are the same for every T.

On a bad argument, a file that cannot be read or loaded, or a report step past N, it writes a line on
stderr and nothing on stdout, and exits with 2. When it cannot write its output, it exits with 1.

From the repository's root:
  cargo run -p o2-run -- tower-fall > local/scene.json
  cargo run -p o2-run -- run local/scene.json --steps 120 --report 0,60,120
  cargo run -p o2-run -- tower-fall | cargo run -p o2-run -- run - --steps 120 --report 0,60,120
  cargo run -p o2-run -- tower --per-course 16 > local/tower.json
  cargo run -p o2-run --release -- time local/tower.json --steps 600 --threads 8
"#;

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(failure) => {
            // The exit code reports the failure even when stderr cannot take the line.
            writeln!(io::stderr().lock(), "o2-run: {failure}").ok();
            failure.code()
        }
    }
}

fn run() -> Result<(), Failure> {
    let args = std::env::args_os()
        .skip(1)
        .map(OsString::into_string)
        .collect::<Result<Vec<String>, OsString>>()
        .map_err(|arg| Failure::Usage(format!("the argument {arg:?} is not UTF-8")))?;
    match parse(&args)? {
        Command::Help => write_lines(&[HELP.trim_end()]),
        Command::Version => write_lines(&[format!("o2-run {}", o2_build_info::build_version())]),
        Command::TowerFall => write_scene(Ok(AuthoredState::tower_fall())),
        Command::Tower {
            courses,
            per_course,
        } => write_scene(AuthoredState::brick_tower(courses, per_course)),
        Command::Chain { count } => write_scene(AuthoredState::loaded_chains(count)),
        Command::Stack { count } => write_scene(AuthoredState::heavy_stacks(count)),
        Command::Run {
            file,
            steps,
            report,
            threads,
        } => {
            let lines = run_scene(&load(file)?, steps, &report, threads)?;
            write_lines(&lines)
        }
        Command::Time {
            file,
            steps,
            threads,
        } => {
            let line = time_scene(&load(file)?, steps, threads)?;
            write_lines(&[line])
        }
    }
}

enum Command {
    Help,
    Version,
    TowerFall,
    Tower {
        courses: u32,
        per_course: u32,
    },
    Chain {
        count: u32,
    },
    Stack {
        count: u32,
    },
    Run {
        file: String,
        steps: u64,
        report: BTreeSet<u64>,
        threads: NonZeroUsize,
    },
    Time {
        file: String,
        /// One or more.
        steps: u64,
        threads: NonZeroUsize,
    },
}

/// The courses and the bricks of a course `o2-run tower` builds where neither is given.
const TOWER: (u32, u32) = (40, 8);

fn parse(args: &[String]) -> Result<Command, Failure> {
    match args {
        [] => Err(Failure::Usage("no command given".to_owned())),
        [first, ..] if first == "--help" || first == "-h" => Ok(Command::Help),
        [flag] if flag == "--version" => Ok(Command::Version),
        [flag, ..] if flag == "--version" => {
            Err(Failure::Usage("--version takes no arguments".to_owned()))
        }
        [command] if command == "tower-fall" => Ok(Command::TowerFall),
        [command, ..] if command == "tower-fall" => {
            Err(Failure::Usage("tower-fall takes no arguments".to_owned()))
        }
        [command, options @ ..] if command == "tower" => {
            let [courses, per_course] = values(options, ["--courses", "--per-course"])?;
            Ok(Command::Tower {
                courses: courses.map_or(Ok(TOWER.0), parse_count)?,
                per_course: per_course.map_or(Ok(TOWER.1), parse_count)?,
            })
        }
        [command, options @ ..] if command == "chain" => {
            let [count] = values(options, ["--count"])?;
            Ok(Command::Chain {
                count: count.map_or(Ok(1), parse_count)?,
            })
        }
        [command, options @ ..] if command == "stack" => {
            let [count] = values(options, ["--count"])?;
            Ok(Command::Stack {
                count: count.map_or(Ok(1), parse_count)?,
            })
        }
        [command] if command == "run" || command == "time" => {
            Err(Failure::Usage(format!("{command} needs a FILE")))
        }
        [command, file, options @ ..] if command == "run" => parse_run(file, options),
        [command, file, options @ ..] if command == "time" => parse_time(file, options),
        [command, ..] => Err(Failure::Usage(format!("unknown command {command:?}"))),
    }
}

/// The value `options` give each of `names`, in the names' order: `options` is each option followed by its
/// value, in any order, each at most once.
fn values<'a, const N: usize>(
    options: &'a [String],
    names: [&str; N],
) -> Result<[Option<&'a str>; N], Failure> {
    let mut found = [None; N];
    let mut rest = options.iter();
    while let Some(option) = rest.next() {
        let slot = names
            .iter()
            .position(|name| name == option)
            .ok_or_else(|| Failure::Usage(format!("unknown option {option:?}")))?;
        if found[slot].is_some() {
            return Err(Failure::Usage(format!("{option} is given twice")));
        }
        let value = rest
            .next()
            .ok_or_else(|| Failure::Usage(format!("{option} needs a value")))?;
        found[slot] = Some(value.as_str());
    }
    Ok(found)
}

fn parse_run(file: &str, options: &[String]) -> Result<Command, Failure> {
    let [steps, report, threads] = values(options, ["--steps", "--report", "--threads"])?;
    let steps = parse_step(steps.ok_or_else(|| Failure::Usage("run needs --steps N".to_owned()))?)?;
    let report = report
        .ok_or_else(|| Failure::Usage("run needs --report LIST".to_owned()))?
        .split(',')
        .map(parse_step)
        .collect::<Result<BTreeSet<u64>, Failure>>()?;
    if let Some(past) = report.last().filter(|last| **last > steps) {
        return Err(Failure::Usage(format!(
            "report step {past} is past the run's {steps} steps"
        )));
    }
    Ok(Command::Run {
        file: file.to_owned(),
        steps,
        report,
        threads: threads.map_or(Ok(NonZeroUsize::MIN), parse_threads)?,
    })
}

fn parse_time(file: &str, options: &[String]) -> Result<Command, Failure> {
    let [steps, threads] = values(options, ["--steps", "--threads"])?;
    let steps =
        parse_step(steps.ok_or_else(|| Failure::Usage("time needs --steps N".to_owned()))?)?;
    if steps == 0 {
        return Err(Failure::Usage(
            "time needs 1 step or more: there is no step to time".to_owned(),
        ));
    }
    Ok(Command::Time {
        file: file.to_owned(),
        steps,
        threads: threads.map_or(Ok(NonZeroUsize::MIN), parse_threads)?,
    })
}

fn parse_count(text: &str) -> Result<u32, Failure> {
    text.parse().map_err(|error| {
        Failure::Usage(format!(
            "{text:?} is not a count, a whole number from 0: {error}"
        ))
    })
}

fn parse_threads(text: &str) -> Result<NonZeroUsize, Failure> {
    text.parse::<NonZeroUsize>()
        .ok()
        .filter(|threads| threads.get() <= MAX_THREADS)
        .ok_or_else(|| {
            Failure::Usage(format!(
                "{text:?} is not a thread count, a whole number from 1 to {MAX_THREADS}"
            ))
        })
}

fn parse_step(text: &str) -> Result<u64, Failure> {
    text.parse().map_err(|error| {
        Failure::Usage(format!(
            "{text:?} is not a step count, a whole number from 0: {error}"
        ))
    })
}

/// The text of `file`, or of stdin when it is `-`.
fn read(file: &str) -> Result<String, Failure> {
    let read = if file == "-" {
        let mut text = String::new();
        io::stdin().lock().read_to_string(&mut text).map(|_| text)
    } else {
        std::fs::read_to_string(file)
    };
    read.map_err(|error| Failure::Read {
        file: file.to_owned(),
        error,
    })
}

/// The authored state `file` holds.
fn load(file: String) -> Result<AuthoredState, Failure> {
    let text = read(&file)?;
    AuthoredState::load(&text).map_err(|error| Failure::Load { file, error })
}

/// Writes a scene's authored state to stdout as the text of its file, or fails with why it was not built.
fn write_scene(scene: Result<AuthoredState, SceneError>) -> Result<(), Failure> {
    let text = scene
        .map_err(Failure::Scene)?
        .save()
        .map_err(Failure::Save)?;
    write_lines(&[&text])
}

/// Runs `authored` for `steps` steps and returns a report line for each step of `report`, in ascending
/// order. parse_run has checked that no step of `report` is past `steps`.
fn run_scene(
    authored: &AuthoredState,
    steps: u64,
    report: &BTreeSet<u64>,
    threads: NonZeroUsize,
) -> Result<Vec<String>, Failure> {
    let mut live = authored.start();
    live.set_threads(threads);
    let mut lines = Vec::with_capacity(report.len());
    for at in report {
        while live.step_count() < *at {
            live.step();
        }
        lines.push(report_line(authored, &live)?);
    }
    while live.step_count() < steps {
        live.step();
    }
    Ok(lines)
}

/// What `o2-run time` writes of a run.
#[derive(Serialize)]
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

/// Takes one step of `live` and returns the wall time it took.
#[expect(
    clippy::disallowed_methods,
    reason = "o2-run time measures how long a step takes, here alone; the engine it steps reads no clock"
)]
fn timed_step(live: &mut LiveState) -> Duration {
    let start = Instant::now();
    live.step();
    start.elapsed()
}

/// The time at `rank` of `sorted`, counted from 1, in milliseconds. `sorted` is in ascending order and holds
/// a time at that rank.
fn milliseconds_at(sorted: &[Duration], rank: usize) -> f64 {
    sorted
        .get(rank.saturating_sub(1))
        .map_or(0.0, |time| time.as_secs_f64() * 1000.0)
}

/// Runs `authored` for `steps` steps, 1 or more, timing each, and returns the line that reports them. The
/// median and the 99th percentile are the times at ranks half and 99 hundredths of `steps`, rounded up.
fn time_scene(
    authored: &AuthoredState,
    steps: u64,
    threads: NonZeroUsize,
) -> Result<String, Failure> {
    let mut live = authored.start();
    live.set_threads(threads);
    let mut times = Vec::new();
    let mut max_contacts = 0;
    while live.step_count() < steps {
        times.push(timed_step(&mut live));
        max_contacts = max_contacts.max(live.contact_count());
    }
    times.sort_unstable();
    serde_json::to_string(&Timing {
        bodies: live.bodies().len(),
        substeps: live.substeps(),
        threads: threads.get(),
        steps,
        median_ms: milliseconds_at(&times, times.len().div_ceil(2)),
        p99_ms: milliseconds_at(&times, (times.len() * 99).div_ceil(100)),
        max_ms: milliseconds_at(&times, times.len()),
        max_contacts,
    })
    .map_err(Failure::Encode)
}

#[derive(Serialize)]
struct Report<'a> {
    step: u64,
    bodies: Vec<ReportBody<'a>>,
}

#[derive(Serialize)]
struct ReportBody<'a> {
    id: u32,
    name: &'a str,
    position: [f32; 3],
    rotation: [f32; 4],
    velocity: [f32; 3],
    angular_velocity: [f32; 3],
}

/// One report line: `live`'s state, each body named as in `authored`, which `live` was started from, so its
/// bodies are `authored`'s objects in the same order.
fn report_line(authored: &AuthoredState, live: &LiveState) -> Result<String, Failure> {
    let bodies = live
        .bodies()
        .iter()
        .zip(authored.objects())
        .map(|((id, body), (_, object))| ReportBody {
            id: id.0,
            name: &object.name,
            position: body.position.0.to_array(),
            rotation: body.rotation.0.to_array(),
            velocity: body.velocity.0.to_array(),
            angular_velocity: body.angular_velocity.0.to_array(),
        })
        .collect();
    serde_json::to_string(&Report {
        step: live.step_count(),
        bodies,
    })
    .map_err(Failure::Encode)
}

/// Writes each line to stdout, through one lock.
fn write_lines<S: AsRef<str>>(lines: &[S]) -> Result<(), Failure> {
    let mut out = io::stdout().lock();
    for line in lines {
        writeln!(out, "{}", line.as_ref()).map_err(Failure::Write)?;
    }
    out.flush().map_err(Failure::Write)
}

/// Why `o2-run` stopped.
enum Failure {
    /// An argument it cannot take.
    Usage(String),
    /// A file it cannot read.
    Read { file: String, error: io::Error },
    /// A file whose text is not an authored state, or not a valid one.
    Load { file: String, error: LoadError },
    /// A scene of a size that cannot be built.
    Scene(SceneError),
    /// A scene's state could not be written as text.
    Save(SaveError),
    /// A report line could not be written as JSON.
    Encode(serde_json::Error),
    /// Stdout refused the output.
    Write(io::Error),
}

impl Failure {
    /// 2 for what the caller gave, 1 for output the program could not make or write.
    fn code(&self) -> ExitCode {
        match self {
            Self::Usage(_) | Self::Read { .. } | Self::Load { .. } | Self::Scene(_) => {
                ExitCode::from(2)
            }
            Self::Save(_) | Self::Encode(_) | Self::Write(_) => ExitCode::from(1),
        }
    }
}

impl fmt::Display for Failure {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Usage(message) => write!(f, "{message}; see o2-run --help"),
            Self::Read { file, error } => write!(f, "cannot read {file}: {error}"),
            Self::Load { file, error } => write!(f, "cannot load {file}: {error}"),
            Self::Scene(error) => write!(f, "{error}; see o2-run --help"),
            Self::Save(error) => write!(f, "{error}"),
            Self::Encode(error) => write!(f, "a report line could not be written as JSON: {error}"),
            Self::Write(error) => write!(f, "cannot write to stdout: {error}"),
        }
    }
}

#[cfg(test)]
mod tests {
    use std::collections::BTreeSet;

    use std::time::Duration;

    use super::{Command, Failure, milliseconds_at, parse, parse_run};

    fn run_options(steps: &str, report: &str) -> Vec<String> {
        ["--steps", steps, "--report", report]
            .map(str::to_owned)
            .to_vec()
    }

    #[test]
    fn version_is_asked_for_alone() {
        assert!(matches!(
            parse(&["--version".to_owned()]),
            Ok(Command::Version)
        ));
        for line in [
            "--version tower-fall",
            "--version --help",
            "tower-fall --version",
        ] {
            let args: Vec<String> = line.split(' ').map(str::to_owned).collect();
            assert!(matches!(parse(&args), Err(Failure::Usage(_))), "{line}");
        }
    }

    #[test]
    fn a_report_step_may_be_the_last_step_and_none_past_it() {
        let max = u64::MAX.to_string();
        let Ok(Command::Run { steps, report, .. }) =
            parse_run("-", &run_options(&max, &format!("{max},0")))
        else {
            panic!("--steps {max} --report {max},0 is refused");
        };
        assert_eq!(steps, u64::MAX);
        assert_eq!(report, BTreeSet::from([0, u64::MAX]));
        assert!(matches!(
            parse_run("-", &run_options("5", "5,0")),
            Ok(Command::Run { steps: 5, .. })
        ));
        assert!(matches!(
            parse_run("-", &run_options("5", "0,6")),
            Err(Failure::Usage(_))
        ));
    }

    fn words(line: &str) -> Vec<String> {
        line.split(' ').map(str::to_owned).collect()
    }

    #[test]
    fn a_scene_takes_its_sizes_in_any_order_and_its_own_where_none_is_given() {
        assert!(matches!(
            parse(&words("tower")),
            Ok(Command::Tower {
                courses: 40,
                per_course: 8
            })
        ));
        assert!(matches!(
            parse(&words("tower --per-course 16 --courses 3")),
            Ok(Command::Tower {
                courses: 3,
                per_course: 16
            })
        ));
        assert!(matches!(
            parse(&words("chain")),
            Ok(Command::Chain { count: 1 })
        ));
        assert!(matches!(
            parse(&words("chain --count 100")),
            Ok(Command::Chain { count: 100 })
        ));
        assert!(matches!(
            parse(&words("stack --count 7")),
            Ok(Command::Stack { count: 7 })
        ));
        for line in [
            "tower --courses",
            "tower --courses 3 --courses 4",
            "tower --count 3",
            "tower 3",
            "chain --count -1",
            "chain --count 4294967296",
            "stack --count x",
            "stack --per-course 8",
        ] {
            assert!(
                matches!(parse(&words(line)), Err(Failure::Usage(_))),
                "{line}"
            );
        }
    }

    #[test]
    fn threads_are_from_1_to_256_and_1_where_not_given() {
        let threads_of = |line: &str| match parse(&words(line)) {
            Ok(Command::Run { threads, .. } | Command::Time { threads, .. }) => Some(threads.get()),
            _ => None,
        };
        assert_eq!(threads_of("run - --steps 5 --report 0"), Some(1));
        assert_eq!(
            threads_of("run - --threads 8 --steps 5 --report 0"),
            Some(8)
        );
        assert_eq!(threads_of("time - --steps 5"), Some(1));
        assert_eq!(threads_of("time - --steps 5 --threads 256"), Some(256));
        for line in [
            "run - --steps 5 --report 0 --threads 0",
            "run - --steps 5 --report 0 --threads 257",
            "time - --steps 5 --threads 0",
            "time - --steps 5 --threads 257",
            "time - --steps 5 --threads two",
            "time - --steps 5 --threads",
        ] {
            assert!(
                matches!(parse(&words(line)), Err(Failure::Usage(_))),
                "{line}"
            );
        }
    }

    #[test]
    fn time_needs_a_step_to_time() {
        assert!(matches!(
            parse(&words("time - --steps 1")),
            Ok(Command::Time { steps: 1, .. })
        ));
        for line in [
            "time - --steps 0",
            "time -",
            "time",
            "time - --steps 5 --report 0",
        ] {
            assert!(
                matches!(parse(&words(line)), Err(Failure::Usage(_))),
                "{line}"
            );
        }
    }

    #[test]
    fn the_median_and_the_99th_percentile_are_the_times_at_their_ranks() {
        let times: Vec<Duration> = (1..=200).map(Duration::from_millis).collect();
        let at = |rank: usize| milliseconds_at(&times, rank).round() as u64;
        assert_eq!(at(times.len().div_ceil(2)), 100);
        assert_eq!(at((times.len() * 99).div_ceil(100)), 198);
        assert_eq!(at(times.len()), 200);
        let one = [Duration::from_millis(7)];
        for rank in [
            one.len().div_ceil(2),
            (one.len() * 99).div_ceil(100),
            one.len(),
        ] {
            assert_eq!(milliseconds_at(&one, rank).round() as u64, 7);
        }
    }
}
