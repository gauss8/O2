//! The headless runner, asked for its version: it writes one line, its name and the build version
//! `o2_build_info` gives. Where stdout refuses the line, it ends with a failure and does not panic.

use std::fs::File;
use std::io;
use std::path::Path;
use std::process::{Command, Output, Stdio};

/// Runs the built runner with `args` and with `stdout` as its stdout, and returns how it ended, with what it
/// wrote to stdout where that is not given and what it wrote to stderr.
fn o2_run(args: &[&str], stdout: Stdio) -> io::Result<Output> {
    Command::new(env!("CARGO_BIN_EXE_o2-run"))
        .args(args)
        .stdin(Stdio::null())
        .stdout(stdout)
        .stderr(Stdio::piped())
        .output()
}

#[test]
fn the_headless_command_reports_the_build_version() {
    let output = o2_run(&["--version"], Stdio::piped()).unwrap();
    assert_eq!(output.status.code(), Some(0));
    assert_eq!(String::from_utf8(output.stderr).unwrap(), "");
    let shared = o2_build_info::build_version();
    assert_eq!(
        String::from_utf8(output.stdout).unwrap(),
        format!("o2-run {shared}\n")
    );
    assert!(shared.starts_with(o2_engine::version()), "{shared}");
}

#[test]
fn the_help_names_the_version() {
    let output = o2_run(&["--help"], Stdio::piped()).unwrap();
    assert_eq!(output.status.code(), Some(0));
    assert!(
        String::from_utf8(output.stdout)
            .unwrap()
            .contains("o2-run --version")
    );
}

#[test]
fn a_version_line_that_stdout_refuses_is_a_failure_and_no_panic() {
    // A file opened to read refuses a write.
    let manifest = Path::new(env!("CARGO_MANIFEST_DIR")).join("Cargo.toml");
    let before = std::fs::read(&manifest).unwrap();
    let refusing = File::open(&manifest).unwrap();
    let output = o2_run(&["--version"], Stdio::from(refusing)).unwrap();
    let stderr = String::from_utf8(output.stderr).unwrap();
    assert_eq!(output.status.code(), Some(1), "{stderr}");
    assert!(
        stderr.starts_with("o2-run: cannot write to stdout: "),
        "{stderr}"
    );
    assert_eq!(stderr.lines().count(), 1, "{stderr}");
    assert_eq!(std::fs::read(&manifest).unwrap(), before);
}
