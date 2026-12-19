//! `o2-run`: a scene run headless, with no window, through the same stepping a window or the editor plays.
//!
//! Its design is in `docs/design/editor.md`. Its usage is the text `o2-run --help` writes, `HELP` below.
//! It writes Tower fall's authored state to edit, and runs an authored state for a number of steps,
//! writing the state at the steps asked for as one JSON line each:
//!
//! ```text
//! cargo run -p o2-engine --bin o2-run -- tower-fall > local/scene.json
//! cargo run -p o2-engine --bin o2-run -- run local/scene.json --steps 120 --report 0,60,120
//! ```

use std::collections::BTreeSet;
use std::ffi::OsString;
use std::fmt;
use std::io::{self, Read, Write};
use std::process::ExitCode;

use o2_engine::{AuthoredState, LiveState, LoadError, SaveError};
use serde::Serialize;

const HELP: &str = r#"o2-run: run an O2 scene headless, with no window.

Usage:
  o2-run tower-fall
      Writes Tower fall's authored state to stdout as the text of its file: a start to edit.
  o2-run run FILE --steps N --report LIST
      Loads the authored state FILE holds (- reads stdin), runs it for N steps of 1/60 s, and writes
      one JSON line for each step K in LIST: the state after K steps, before step K's inputs apply.
      LIST is steps from 0 to N separated by commas, reported in ascending order, once each. A line is
      {"step":K,"bodies":[{"id":0,"name":"ball","position":[x,y,z],"rotation":[x,y,z,w],"velocity":[x,y,z]},...]}
      with the bodies in the file's order; a value that is not finite is written as null.
  o2-run --help
      Writes this text.
  o2-run --version
      Writes one line, o2-run and its build version: the version alone for a release build, and for
      any other the version, -dev+ and the commit's short hash, or unknown where the build could not
      learn the commit.

On a bad argument, a file that cannot be read or loaded, or a report step past N, it writes a line on
stderr and nothing on stdout, and exits with 2. When it cannot write its output, it exits with 1.

From the repository's root:
  cargo run -p o2-engine --bin o2-run -- tower-fall > local/scene.json
  cargo run -p o2-engine --bin o2-run -- run local/scene.json --steps 120 --report 0,60,120
  cargo run -p o2-engine --bin o2-run -- tower-fall | cargo run -p o2-engine --bin o2-run -- run - --steps 120 --report 0,60,120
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
        Command::Version => write_lines(&[format!("o2-run {}", o2_engine::build_version())]),
        Command::TowerFall => {
            let text = AuthoredState::tower_fall().save().map_err(Failure::Save)?;
            write_lines(&[&text])
        }
        Command::Run {
            file,
            steps,
            report,
        } => {
            let text = read(&file)?;
            let authored =
                AuthoredState::load(&text).map_err(|error| Failure::Load { file, error })?;
            let lines = run_scene(&authored, steps, &report)?;
            write_lines(&lines)
        }
    }
}

enum Command {
    Help,
    Version,
    TowerFall,
    Run {
        file: String,
        steps: u64,
        report: BTreeSet<u64>,
    },
}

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
        [command] if command == "run" => Err(Failure::Usage("run needs a FILE".to_owned())),
        [command, file, options @ ..] if command == "run" => parse_run(file, options),
        [command, ..] => Err(Failure::Usage(format!("unknown command {command:?}"))),
    }
}

fn parse_run(file: &str, options: &[String]) -> Result<Command, Failure> {
    let mut steps = None;
    let mut report = None;
    let mut rest = options.iter();
    while let Some(option) = rest.next() {
        let slot = match option.as_str() {
            "--steps" => &mut steps,
            "--report" => &mut report,
            _ => return Err(Failure::Usage(format!("unknown option {option:?}"))),
        };
        if slot.is_some() {
            return Err(Failure::Usage(format!("{option} is given twice")));
        }
        *slot = Some(
            rest.next()
                .ok_or_else(|| Failure::Usage(format!("{option} needs a value")))?,
        );
    }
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

/// Runs `authored` for `steps` steps and returns a report line for each step of `report`, in ascending
/// order. parse_run has checked that no step of `report` is past `steps`.
fn run_scene(
    authored: &AuthoredState,
    steps: u64,
    report: &BTreeSet<u64>,
) -> Result<Vec<String>, Failure> {
    let mut live = authored.start();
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
    /// Tower fall's state could not be written as text.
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
            Self::Usage(_) | Self::Read { .. } | Self::Load { .. } => ExitCode::from(2),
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
            Self::Save(error) => write!(f, "{error}"),
            Self::Encode(error) => write!(f, "a report line could not be written as JSON: {error}"),
            Self::Write(error) => write!(f, "cannot write to stdout: {error}"),
        }
    }
}

#[cfg(test)]
mod tests {
    use std::collections::BTreeSet;

    use super::{Command, Failure, parse, parse_run};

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
}
