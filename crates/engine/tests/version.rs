//! The headless runner, asked for its version: it writes one line, its name and the engine's build version.

use std::process::{Command, Stdio};

#[test]
fn the_headless_command_reports_the_build_version() {
    let output = Command::new(env!("CARGO_BIN_EXE_o2-run"))
        .arg("--version")
        .stdin(Stdio::null())
        .output()
        .unwrap();
    assert_eq!(output.status.code(), Some(0));
    assert_eq!(String::from_utf8(output.stderr).unwrap(), "");
    assert_eq!(
        String::from_utf8(output.stdout).unwrap(),
        format!("o2-run {}\n", o2_engine::build_version())
    );
}

#[test]
fn the_help_names_the_version() {
    let output = Command::new(env!("CARGO_BIN_EXE_o2-run"))
        .arg("--help")
        .stdin(Stdio::null())
        .output()
        .unwrap();
    assert_eq!(output.status.code(), Some(0));
    assert!(
        String::from_utf8(output.stdout)
            .unwrap()
            .contains("o2-run --version")
    );
}
