//! The built editor, asked for its version: it writes one line, its name and its build version, and ends
//! without opening a window. Where stdout refuses the line, it ends with a failure and does not panic.

use std::fs::File;
use std::io::{self, Read};
use std::path::Path;
use std::process::{Command, Stdio};
use std::thread;
use std::time::Duration;

/// How long the test sleeps between two looks at whether the editor has ended.
const POLL: Duration = Duration::from_millis(50);
/// How many looks it takes before it stops the editor: five seconds of them.
const POLLS: u32 = 100;

/// Runs the built editor with `--version` and with `stdout` as its stdout, and stops it if it has not ended
/// after `POLLS` looks. Returns its exit code, what it wrote to stdout where that is a pipe, and what it
/// wrote to stderr. `--version` is the only argument a test may give: with any other, the binary opens a
/// window.
fn ask_version(stdout: Stdio) -> io::Result<(Option<i32>, String, String)> {
    let mut editor = Command::new(env!("CARGO_BIN_EXE_o2-editor"))
        .arg("--version")
        .stdin(Stdio::null())
        .stdout(stdout)
        .stderr(Stdio::piped())
        .spawn()?;
    let mut ended = None;
    for _ in 0..POLLS {
        ended = editor.try_wait()?;
        if ended.is_some() {
            break;
        }
        thread::sleep(POLL);
    }
    let Some(status) = ended else {
        editor.kill()?;
        editor.wait()?;
        return Err(io::Error::other(format!(
            "o2-editor --version had not ended after {:?}",
            POLL * POLLS
        )));
    };
    let mut written = String::new();
    if let Some(mut pipe) = editor.stdout.take() {
        pipe.read_to_string(&mut written)?;
    }
    let mut complaint = String::new();
    if let Some(mut pipe) = editor.stderr.take() {
        pipe.read_to_string(&mut complaint)?;
    }
    Ok((status.code(), written, complaint))
}

/// Whether `text` is a build version of the package version `base`: `base` alone, or `base`, `-dev+` and
/// then a commit's short hash or `unknown`.
fn is_build_version(text: &str, base: &str) -> bool {
    let Some(rest) = text.strip_prefix(base) else {
        return false;
    };
    rest.is_empty()
        || rest.strip_prefix("-dev+").is_some_and(|commit| {
            commit == "unknown"
                || (commit.len() >= 7 && commit.chars().all(|digit| digit.is_ascii_hexdigit()))
        })
}

#[test]
fn a_build_version_is_the_package_version_alone_or_with_a_commit() {
    for good in [
        "7.8.9",
        "7.8.9-dev+edcf04e",
        "7.8.9-dev+0123456789ab",
        "7.8.9-dev+unknown",
    ] {
        assert!(is_build_version(good, "7.8.9"), "{good}");
    }
    for bad in [
        "7.8.8",
        "7.8.9-dev",
        "7.8.9-dev+",
        "7.8.9-dev+edcf04",
        "7.8.9-dev+edcf04g",
        "7.8.9+edcf04e",
        "7.8.9-dev+unknown ",
        "v7.8.9",
    ] {
        assert!(!is_build_version(bad, "7.8.9"), "{bad}");
    }
}

#[test]
fn the_editor_asked_for_its_version_writes_it_and_ends() {
    let (code, stdout, stderr) = ask_version(Stdio::piped()).unwrap();
    assert_eq!(code, Some(0), "{stderr}");
    assert_eq!(stderr, "");
    let version = stdout
        .strip_prefix("o2-editor ")
        .and_then(|rest| rest.strip_suffix('\n'))
        .unwrap_or_else(|| panic!("{stdout:?} is not one line that starts with the editor's name"));
    assert!(
        is_build_version(version, env!("CARGO_PKG_VERSION")),
        "{version}"
    );
}

#[test]
fn a_version_line_that_stdout_refuses_is_a_failure_and_no_panic() {
    // A file opened to read refuses a write.
    let manifest = Path::new(env!("CARGO_MANIFEST_DIR")).join("Cargo.toml");
    let before = std::fs::read(&manifest).unwrap();
    let refusing = File::open(&manifest).unwrap();
    let (code, _, stderr) = ask_version(Stdio::from(refusing)).unwrap();
    assert_eq!(code, Some(1), "{stderr}");
    assert!(
        stderr.starts_with("o2-editor: cannot write to stdout: "),
        "{stderr}"
    );
    assert_eq!(stderr.lines().count(), 1, "{stderr}");
    assert_eq!(std::fs::read(&manifest).unwrap(), before);
}
