//! One package version for every crate, a build that names its commit, and an engine that git does not
//! rebuild, shown in a scratch checkout: a copy of this checkout's build inputs under cargo's folder for test
//! files, made a git repository of its own, built there by cargo one package at a time into a target folder
//! of its own, and asked through the runner's `--version`. Each build's `compiler-artifact` messages say
//! which crates cargo compiled and which it found fresh; none is the editor's. One checkout and one target
//! folder serve every case, in order, in one test, so a run compiles the dependencies once. Design:
//! `docs/design/release.md`.

use std::error::Error;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, SystemTime};

type Outcome<T> = Result<T, Box<dyn Error>>;

/// The package version the scratch checkout is moved to.
const BUMPED: &str = "7.8.9";
/// The folders under `crates/` that are no build input: what npm, Vite, tauri-build and cargo write.
const NOT_COPIED: [&str; 4] = ["node_modules", "dist", "gen", "target"];
/// The workspace's packages, in name order: the order the lock lists them in, and the test sorts
/// `cargo metadata`'s into.
const MEMBERS: [&str; 7] = [
    "o2-build-info",
    "o2-editor",
    "o2-engine",
    "o2-gpu",
    "o2-platform",
    "o2-renderer",
    "o2-run",
];
/// How far before the test's start the copied files' modified times are set. Cargo finds a crate stale when
/// a source's modified time is after its last build began, so a clock stepped back after the copy makes every
/// later build compile the workspace's crates again; a step back of less than this leaves the copy older than
/// every later build. The step seen in a timing run was `STEP_SEEN` (the System log's Kernel-General event 1,
/// the Windows Time service); with the scratch target emptied each run, a larger margin costs nothing, so
/// this is about 14 times that step. A step larger than this still fails the test.
const MARGIN: Duration = Duration::from_secs(600);
/// The clock step back seen in a timing run: 43.552 s.
const STEP_SEEN: Duration = Duration::from_millis(43_552);

/// The wall clock, the time cargo stamps a build with and a file's modified time is read against.
#[expect(
    clippy::disallowed_methods,
    reason = "the test sets file times against the clock cargo judges them by; no simulation reads it"
)]
fn now() -> SystemTime {
    SystemTime::now()
}

/// Writes `bytes` to `to`, a file of the copy, sets its modified time to `at`, and adds it to `copied`.
fn write_copy(to: &Path, bytes: &[u8], at: SystemTime, copied: &mut Vec<PathBuf>) -> Outcome<()> {
    fs::write(to, bytes)?;
    set_modified(to, at)?;
    copied.push(to.to_path_buf());
    Ok(())
}

/// Sets the modified time of the file `path` to `at`.
fn set_modified(path: &Path, at: SystemTime) -> Outcome<()> {
    Ok(fs::OpenOptions::new()
        .write(true)
        .open(path)?
        .set_modified(at)?)
}

/// Copies the folder `from` to `to`, without the folders `NOT_COPIED` names, as `write_copy` writes a file.
fn copy_folder(from: &Path, to: &Path, at: SystemTime, copied: &mut Vec<PathBuf>) -> Outcome<()> {
    fs::create_dir_all(to)?;
    for entry in fs::read_dir(from)? {
        let entry = entry?;
        let name = entry.file_name();
        if !entry.file_type()?.is_dir() {
            write_copy(&to.join(&name), &fs::read(entry.path())?, at, copied)?;
        } else if !NOT_COPIED.iter().any(|skipped| name == *skipped) {
            copy_folder(&entry.path(), &to.join(&name), at, copied)?;
        }
    }
    Ok(())
}

/// One `compiler-artifact` message of a scratch build.
#[derive(Debug)]
struct Artifact {
    /// The name of the target's package.
    package: String,
    /// The target's kinds, as cargo names them: `lib`, `bin`, `custom-build` and the like.
    kinds: Vec<String>,
    /// Whether cargo found the target up to date, and so did not compile it.
    fresh: bool,
}

/// The package name in a package ID of cargo's messages, which ends in `#`, the name, `@` and the version.
fn package_name(id: &str) -> Outcome<String> {
    id.rsplit_once('#')
        .and_then(|(_, spec)| spec.split_once('@'))
        .map(|(name, _)| name.to_owned())
        .ok_or_else(|| format!("{id} ends in no #name@version").into())
}

/// A scratch build that passed: the artifacts cargo reported, in its order, and what it wrote to stderr.
struct Build {
    artifacts: Vec<Artifact>,
    stderr: String,
}

impl Build {
    /// Reads cargo's JSON messages, one a line in `stdout`, and keeps the `compiler-artifact` ones.
    fn read(stdout: &str, stderr: String) -> Outcome<Self> {
        let mut artifacts = Vec::new();
        for line in stdout.lines() {
            let message: serde_json::Value = serde_json::from_str(line)?;
            if message["reason"] != "compiler-artifact" {
                continue;
            }
            let id = message["package_id"]
                .as_str()
                .ok_or_else(|| format!("an artifact with no package ID: {line}"))?;
            let kinds = message["target"]["kind"]
                .as_array()
                .ok_or_else(|| format!("an artifact with no target kind: {line}"))?
                .iter()
                .map(|kind| kind.as_str().map(str::to_owned))
                .collect::<Option<Vec<String>>>()
                .ok_or_else(|| format!("a target kind that is no string: {line}"))?;
            let fresh = message["fresh"]
                .as_bool()
                .ok_or_else(|| format!("an artifact with no fresh: {line}"))?;
            artifacts.push(Artifact {
                package: package_name(id)?,
                kinds,
                fresh,
            });
        }
        if artifacts.is_empty() {
            return Err(format!("the build reported no artifact: {stderr}").into());
        }
        Ok(Self { artifacts, stderr })
    }

    /// Whether the build reported any artifact of `package`.
    fn has(&self, package: &str) -> bool {
        self.artifacts
            .iter()
            .any(|artifact| artifact.package == package)
    }

    /// Whether cargo found `package`'s library fresh. The build must have reported it once.
    fn library_fresh(&self, package: &str) -> Outcome<bool> {
        let mut libraries = self.artifacts.iter().filter(|artifact| {
            artifact.package == package && artifact.kinds.iter().any(|kind| kind == "lib")
        });
        match (libraries.next(), libraries.next()) {
            (Some(library), None) => Ok(library.fresh),
            _ => Err(format!(
                "the build did not report {package}'s library once: {:?}",
                self.artifacts
            )
            .into()),
        }
    }

    /// The warnings `package`'s build script gave. Cargo writes each on stderr, also with JSON messages on
    /// stdout, as `warning: `, the package, `@`, its version, `: ` and the script's text.
    fn warnings(&self, package: &str) -> Vec<&str> {
        let prefix = format!("warning: {package}@");
        self.stderr
            .lines()
            .filter_map(|line| line.strip_prefix(&prefix))
            .filter_map(|rest| rest.split_once(": ").map(|(_, text)| text))
            .collect()
    }
}

/// The scratch checkout and what lies around it, all in one folder under cargo's folder for test files.
struct Scratch {
    /// A repository of the test's own, with one commit. The scratch checkout lies in it, untracked.
    outer: PathBuf,
    /// The scratch checkout: the copy, and a repository of its own.
    root: PathBuf,
    /// Where the scratch checkout's git folder is moved to, to leave the copy with no repository of its own.
    aside: PathBuf,
    /// The folder the scratch checkout is built into, cargo's build directory as well as its target folder. It
    /// lies outside the checkout and starts empty each run:
    /// the copy's modified times are set back by `MARGIN`, so an artifact an earlier run left here, built less
    /// than `MARGIN` before, would look fresh for sources changed since.
    target: PathBuf,
    /// An empty file, which git reads in place of the user's and the system's configuration.
    no_config: PathBuf,
    /// The variables git takes a repository from, as `git rev-parse --local-env-vars` names them.
    repository_vars: Vec<String>,
    /// The modified time every copied file was given: `MARGIN` before the test started.
    copied_at: SystemTime,
    /// Every file of the copy.
    copied: Vec<PathBuf>,
}

impl Scratch {
    /// Makes the outer repository with its commit and, in it, the copy of this checkout's build inputs.
    fn new() -> Outcome<Self> {
        let copied_at = now()
            .checked_sub(MARGIN)
            .ok_or("the clock reads less than the margin")?;
        let base = Path::new(env!("CARGO_TARGET_TMPDIR")).join("scratch_checkout");
        let outer = base.join("outer");
        let aside = base.join("git_aside");
        let target = base.join("target");
        for left in [&outer, &aside, &target] {
            if left.exists() {
                fs::remove_dir_all(left)?;
            }
        }
        fs::create_dir_all(&outer)?;
        let no_config = base.join("no_config");
        fs::write(&no_config, "")?;
        // It prints names and reads no repository, so it is the one git call made before they are known.
        let named = Command::new("git")
            .args(["rev-parse", "--local-env-vars"])
            .current_dir(&base)
            .env("GIT_CEILING_DIRECTORIES", &base)
            .output()?;
        if !named.status.success() {
            return Err("git rev-parse --local-env-vars failed".into());
        }
        let mut scratch = Self {
            root: outer.join("o2"),
            outer,
            aside,
            target,
            no_config,
            repository_vars: String::from_utf8(named.stdout)?
                .lines()
                .map(str::to_owned)
                .collect(),
            copied_at,
            copied: Vec::new(),
        };
        assert!(
            scratch.repository_vars.iter().any(|name| name == "GIT_DIR"),
            "{:?}",
            scratch.repository_vars
        );

        scratch.git(
            &scratch.outer,
            &["init", "--quiet", "--initial-branch=main"],
        )?;
        scratch.git(
            &scratch.outer,
            &["commit", "--quiet", "--allow-empty", "-m", "outer"],
        )?;

        let source = Path::new(env!("CARGO_MANIFEST_DIR"))
            .ancestors()
            .nth(2)
            .ok_or("the runner's folder is not two folders under the root")?;
        fs::create_dir_all(&scratch.root)?;
        let mut copied = Vec::new();
        for file in ["Cargo.toml", "Cargo.lock", "rust-toolchain.toml"] {
            let bytes = fs::read(source.join(file))?;
            write_copy(&scratch.root.join(file), &bytes, copied_at, &mut copied)?;
        }
        for folder in [".cargo", "crates"] {
            let to = scratch.root.join(folder);
            copy_folder(&source.join(folder), &to, copied_at, &mut copied)?;
        }
        scratch.copied = copied;
        Ok(scratch)
    }

    /// Runs git in `folder`, the outer repository or the scratch checkout, and returns what it wrote to
    /// stdout, trimmed. Git reaches no repository but one in `folder` itself: the variables that name a
    /// repository are removed, it does not look above `folder`, and it reads no configuration of the
    /// user's or the system's. Every git command the test runs on a repository goes through here.
    fn git(&self, folder: &Path, args: &[&str]) -> Outcome<String> {
        assert!(
            folder == self.outer || folder == self.root,
            "{} is no folder of the test's",
            folder.display()
        );
        let above = folder.parent().ok_or("the folder has none above it")?;
        let mut command = Command::new("git");
        command
            .args(args)
            .current_dir(folder)
            .env("GIT_CEILING_DIRECTORIES", above)
            .env("GIT_CONFIG_GLOBAL", &self.no_config)
            .env("GIT_CONFIG_SYSTEM", &self.no_config)
            .env("GIT_CONFIG_NOSYSTEM", "1")
            .env("GIT_AUTHOR_NAME", "O2 scratch test")
            .env("GIT_AUTHOR_EMAIL", "scratch@o2.invalid")
            .env("GIT_AUTHOR_DATE", "2000-01-01T00:00:00Z")
            .env("GIT_COMMITTER_NAME", "O2 scratch test")
            .env("GIT_COMMITTER_EMAIL", "scratch@o2.invalid")
            .env("GIT_COMMITTER_DATE", "2000-01-01T00:00:00Z");
        for name in &self.repository_vars {
            command.env_remove(name);
        }
        let output = command.output()?;
        if !output.status.success() {
            return Err(format!(
                "git {args:?} in {}: {}",
                folder.display(),
                String::from_utf8_lossy(&output.stderr)
            )
            .into());
        }
        Ok(String::from_utf8(output.stdout)?.trim().to_owned())
    }

    /// The scratch checkout's checked-out commit, as its short hash.
    fn head(&self) -> Outcome<String> {
        self.git(&self.root, &["rev-parse", "--short=7", "HEAD"])
    }

    /// Commits what the scratch checkout's index holds, though it be no change, and returns the commit.
    fn commit(&self, message: &str) -> Outcome<String> {
        self.git(
            &self.root,
            &["commit", "--quiet", "--allow-empty", "-m", message],
        )?;
        self.head()
    }

    /// A cargo command in the scratch checkout, offline, into the scratch target folder, with incremental
    /// compilation off so that the compile cache serves the workspace's crates too. Git's repository
    /// variables are removed, and no ceiling is set: the build script's git looks as far up as it likes.
    fn cargo(&self, args: &[&str]) -> Command {
        let mut command = Command::new(env!("CARGO"));
        command
            .args(args)
            .arg("--offline")
            .current_dir(&self.root)
            .env("CARGO_TARGET_DIR", &self.target)
            // Cargo judges freshness by the fingerprints in its build directory, which a caller's
            // `CARGO_BUILD_BUILD_DIR` or config can put outside `target`; here it is `target`, emptied each run.
            .env("CARGO_BUILD_BUILD_DIR", &self.target)
            .env("CARGO_INCREMENTAL", "0")
            // `Build::warnings` reads stderr as plain text, which a caller's `CARGO_TERM_COLOR=always`
            // would break by wrapping each `warning` label in escape codes.
            .env("CARGO_TERM_COLOR", "never")
            // With a target named, cargo builds under a folder of that name, not where `reported` looks.
            .env_remove("CARGO_BUILD_TARGET")
            .env_remove("GIT_CEILING_DIRECTORIES");
        for name in &self.repository_vars {
            command.env_remove(name);
        }
        command
    }

    /// Builds `package` of the scratch checkout with `--locked`, after `set` has had its say on the cargo
    /// command's environment, and returns what cargo reported. No build compiles the editor.
    fn build_with(&self, package: &str, set: impl FnOnce(&mut Command)) -> Outcome<Build> {
        let mut command = self.cargo(&[
            "build",
            "--locked",
            "--package",
            package,
            "--message-format=json-render-diagnostics",
        ]);
        set(&mut command);
        let output = command.output()?;
        let stderr = String::from_utf8_lossy(&output.stderr).into_owned();
        if !output.status.success() {
            return Err(format!("the scratch build of {package} failed: {stderr}").into());
        }
        let build = Build::read(&String::from_utf8(output.stdout)?, stderr)?;
        assert!(!build.has("o2-editor"), "{:?}", build.artifacts);
        Ok(build)
    }

    /// Builds the scratch runner and returns what cargo reported.
    fn build(&self) -> Outcome<Build> {
        self.build_with("o2-run", |_| {})
    }

    /// What the scratch runner writes after its name when asked for its version.
    fn reported(&self) -> Outcome<String> {
        let binary = self
            .target
            .join("debug")
            .join(format!("o2-run{}", std::env::consts::EXE_SUFFIX));
        let output = Command::new(&binary)
            .arg("--version")
            .stdin(Stdio::null())
            .output()?;
        let stdout = String::from_utf8(output.stdout)?;
        let stderr = String::from_utf8_lossy(&output.stderr);
        if output.status.code() != Some(0) || !stderr.is_empty() {
            return Err(format!("o2-run --version ended with {}: {stderr}", output.status).into());
        }
        stdout
            .strip_prefix("o2-run ")
            .and_then(|rest| rest.strip_suffix('\n'))
            .map(str::to_owned)
            .ok_or_else(|| format!("o2-run --version wrote {stdout:?}").into())
    }

    /// Builds the scratch runner, checks that the engine's library was not compiled again, and returns the
    /// build version the runner reports.
    fn engine_fresh(&self) -> Outcome<String> {
        let build = self.build()?;
        assert!(build.library_fresh("o2-engine")?, "{:?}", build.artifacts);
        self.reported()
    }

    /// Writes `file` of the scratch checkout again with what it holds, so that it is newer than any build.
    fn rewrite(&self, file: &str) -> Outcome<()> {
        let path = self.root.join(file);
        Ok(fs::write(&path, fs::read(&path)?)?)
    }
}

/// The engine builds alone, before the copy has a repository of its own, and its build compiles neither
/// executable nor the build information.
fn the_engine_builds_alone(scratch: &Scratch) -> Outcome<()> {
    let build = scratch.build_with("o2-engine", |_| {})?;
    assert!(build.has("o2-engine"), "{:?}", build.artifacts);
    for other in ["o2-build-info", "o2-run", "o2-editor"] {
        assert!(!build.has(other), "{other}: {:?}", build.artifacts);
    }
    Ok(())
}

/// A repository with no commit yet builds, as a development build of an unknown commit, with one warning;
/// after its first commit the build names that commit, and after a second commit that changes no file, the
/// second. Neither commit compiles the engine again, and each compiles the build information again.
fn first_and_second_commit(scratch: &Scratch, base: &str) -> Outcome<()> {
    scratch.git(&scratch.root, &["init", "--quiet", "--initial-branch=main"])?;
    scratch.git(&scratch.root, &["add", "--all"])?;
    let unborn = scratch.build()?;
    assert_eq!(scratch.reported()?, format!("{base}-dev+unknown"));
    let warnings = unborn.warnings("o2-build-info");
    assert_eq!(warnings.len(), 1, "{}", unborn.stderr);
    assert!(
        warnings[0].contains("git rev-parse --short=7 HEAD failed"),
        "{}",
        unborn.stderr
    );

    let first = scratch.commit("first")?;
    assert!(first.len() >= 7, "{first}");
    after_a_commit(scratch, &format!("{base}-dev+{first}"))?;

    let second = scratch.commit("second")?;
    assert_ne!(second, first);
    after_a_commit(scratch, &format!("{base}-dev+{second}"))
}

/// Builds the scratch runner after a commit, and checks that the build information was compiled again and
/// the engine was not, and that the runner reports `expected`.
fn after_a_commit(scratch: &Scratch, expected: &str) -> Outcome<()> {
    let build = scratch.build()?;
    assert!(build.library_fresh("o2-engine")?, "{:?}", build.artifacts);
    assert!(
        !build.library_fresh("o2-build-info")?,
        "{:?}",
        build.artifacts
    );
    assert_eq!(scratch.reported()?, expected);
    Ok(())
}

/// A `GIT_DIR` in the build's environment that names another repository does not move the answer, nor
/// compile the engine again.
fn another_repository_in_the_environment(scratch: &Scratch, base: &str) -> Outcome<()> {
    let outer_commit = scratch.git(&scratch.outer, &["rev-parse", "--short=7", "HEAD"])?;
    let third = scratch.commit("third")?;
    assert_ne!(third, outer_commit);
    let build = scratch.build_with("o2-run", |cargo| {
        cargo.env("GIT_DIR", scratch.outer.join(".git"));
    })?;
    assert!(build.library_fresh("o2-engine")?, "{:?}", build.artifacts);
    assert_eq!(scratch.reported()?, format!("{base}-dev+{third}"));
    Ok(())
}

/// A clock stepped back after the copy by less than `MARGIN`, seen from the files' side: every copied file
/// `STEP_SEEN` newer, and still before now. The copy still lies before every build, so the engine is not
/// compiled again and the runner reports what it did.
fn a_clock_step_back_within_the_margin(scratch: &Scratch) -> Outcome<()> {
    let before = scratch.reported()?;
    let moved = scratch.copied_at + STEP_SEEN;
    assert!(moved <= now(), "{moved:?} is after now");
    for file in &scratch.copied {
        set_modified(file, moved)?;
    }
    assert_eq!(scratch.engine_fresh()?, before);
    Ok(())
}

/// With the refs packed, so that the branch has no file of its own, a commit still moves the answer.
fn packed_refs(scratch: &Scratch, base: &str) -> Outcome<()> {
    let packed = scratch.head()?;
    scratch.git(&scratch.root, &["pack-refs", "--all"])?;
    assert!(!scratch.root.join(".git/refs/heads/main").exists());
    assert!(scratch.root.join(".git/packed-refs").exists());
    assert_eq!(scratch.engine_fresh()?, format!("{base}-dev+{packed}"));

    let fourth = scratch.commit("fourth")?;
    assert_ne!(fourth, packed);
    assert_eq!(scratch.engine_fresh()?, format!("{base}-dev+{fourth}"));
    Ok(())
}

/// The package version in the root manifest is the one hand edit: cargo refuses a locked build until
/// it has refreshed the lock, which changes in the members' versions alone, and then cargo and the runner
/// give the bumped version. The engine, whose package version it is too, is compiled again. Returns the
/// commit that holds the bump.
fn the_package_version_alone_moves_every_member(scratch: &Scratch, base: &str) -> Outcome<String> {
    let manifest_path = scratch.root.join("Cargo.toml");
    let manifest = fs::read_to_string(&manifest_path)?;
    let written = format!("version = \"{base}\"\n");
    assert_eq!(manifest.matches(&written).count(), 1, "{manifest}");
    fs::write(
        &manifest_path,
        manifest.replace(&written, &format!("version = \"{BUMPED}\"\n")),
    )?;

    let refused = scratch
        .cargo(&["build", "--locked", "--package", "o2-run"])
        .output()?;
    let said = String::from_utf8_lossy(&refused.stderr);
    assert!(!refused.status.success(), "{said}");
    assert!(said.contains("--locked"), "{said}");

    let lock_path = scratch.root.join("Cargo.lock");
    let before = fs::read_to_string(&lock_path)?;
    let update = scratch.cargo(&["update", "--workspace"]).output()?;
    assert!(
        update.status.success(),
        "{}",
        String::from_utf8_lossy(&update.stderr)
    );
    let after = fs::read_to_string(&lock_path)?;
    let (before, after): (Vec<&str>, Vec<&str>) =
        (before.lines().collect(), after.lines().collect());
    assert_eq!(before.len(), after.len());
    let changed: Vec<[&str; 3]> = (1..before.len())
        .filter(|line| before[*line] != after[*line])
        .map(|line| [after[line - 1], before[line], after[line]])
        .collect();
    let (old, new) = (
        format!("version = \"{base}\""),
        format!("version = \"{BUMPED}\""),
    );
    let names = MEMBERS.map(|member| format!("name = \"{member}\""));
    let expected: Vec<[&str; 3]> = names
        .iter()
        .map(|name| [name.as_str(), old.as_str(), new.as_str()])
        .collect();
    assert_eq!(changed, expected);

    let metadata = scratch
        .cargo(&["metadata", "--locked", "--no-deps", "--format-version", "1"])
        .output()?;
    assert!(
        metadata.status.success(),
        "{}",
        String::from_utf8_lossy(&metadata.stderr)
    );
    let metadata: serde_json::Value = serde_json::from_slice(&metadata.stdout)?;
    let mut versions: Vec<(&str, &str)> = metadata["packages"]
        .as_array()
        .ok_or("cargo metadata gave no packages")?
        .iter()
        .filter_map(|package| Some((package["name"].as_str()?, package["version"].as_str()?)))
        .collect();
    versions.sort_unstable();
    assert_eq!(versions, MEMBERS.map(|member| (member, BUMPED)));

    scratch.git(&scratch.root, &["add", "Cargo.toml", "Cargo.lock"])?;
    let bump = scratch.commit("bump")?;
    let build = scratch.build()?;
    assert!(!build.library_fresh("o2-engine")?, "{:?}", build.artifacts);
    assert_eq!(scratch.reported()?, format!("{BUMPED}-dev+{bump}"));
    Ok(bump)
}

/// With nothing changed, a second build compiles nothing.
fn nothing_changed_nothing_rebuilt(scratch: &Scratch) -> Outcome<()> {
    let build = scratch.build()?;
    assert!(
        build.artifacts.iter().all(|artifact| artifact.fresh),
        "{:?}",
        build.artifacts
    );
    Ok(())
}

/// Tags that are not `v` and the package version on the checked-out commit leave a development build; that
/// tag there, lightweight or annotated, makes a release build; and taking it away makes a development build
/// again, with no source file touched. No tag compiles the engine again.
fn only_the_matching_tag_makes_a_release(scratch: &Scratch, bump: &str) -> Outcome<()> {
    let development = format!("{BUMPED}-dev+{bump}");
    let release = format!("v{BUMPED}");
    let release = release.as_str();
    let tag = |args: &[&str]| scratch.git(&scratch.root, &[&["tag"], args].concat());
    // The repository's own config reaches the build script's git: with it, `git tag` lists several tags
    // on one line, and a tag's name must still be read whole.
    scratch.git(&scratch.root, &["config", "column.ui", "always"])?;

    // Another version's tag, the number with no `v`, the number with more after it, and the matching tag
    // on the commit before the one checked out.
    for mismatched in ["v7.9.0", BUMPED, "v7.8.9-rc1"] {
        tag(&[mismatched])?;
    }
    tag(&[release, "HEAD~1"])?;
    assert_eq!(scratch.engine_fresh()?, development);

    tag(&["--delete", release])?;
    tag(&[release])?;
    assert_eq!(scratch.engine_fresh()?, BUMPED);

    tag(&["--delete", release])?;
    assert_eq!(scratch.engine_fresh()?, development);

    tag(&["--annotate", "-m", "release", release])?;
    assert_eq!(
        scratch.git(&scratch.root, &["cat-file", "-t", release])?,
        "tag"
    );
    assert_eq!(scratch.engine_fresh()?, BUMPED);
    tag(&["--delete", release])?;
    Ok(())
}

/// With its git folder moved aside, the copy lies untracked in the outer repository, which git finds
/// above it: the build passes and reports an unknown commit, not the outer repository's. Put back, and the
/// build script run again, it reports its own commit. Neither compiles the engine again.
fn no_repository_of_its_own(scratch: &Scratch, bump: &str) -> Outcome<()> {
    fs::rename(scratch.root.join(".git"), &scratch.aside)?;
    let build = scratch.build()?;
    assert!(build.library_fresh("o2-engine")?, "{:?}", build.artifacts);
    assert_eq!(scratch.reported()?, format!("{BUMPED}-dev+unknown"));
    let warnings = build.warnings("o2-build-info");
    assert_eq!(warnings.len(), 1, "{}", build.stderr);
    assert!(
        warnings[0].contains("git ls-files --error-unmatch Cargo.toml failed"),
        "{}",
        build.stderr
    );

    fs::rename(&scratch.aside, scratch.root.join(".git"))?;
    // Cargo runs a build script again for a path the script named. With the git folder aside it named
    // the outer repository's, which did not change when the folder came back, so nothing ran it again:
    // its own file, written again, stands for whatever runs it next.
    scratch.rewrite("crates/build-info/build.rs")?;
    assert_eq!(scratch.engine_fresh()?, format!("{BUMPED}-dev+{bump}"));
    Ok(())
}

#[test]
fn a_scratch_checkout_reports_its_package_version_and_its_commit() -> Outcome<()> {
    let base = o2_engine::version();
    assert_ne!(base, BUMPED);
    let scratch = Scratch::new()?;
    the_engine_builds_alone(&scratch)?;
    first_and_second_commit(&scratch, base)?;
    another_repository_in_the_environment(&scratch, base)?;
    a_clock_step_back_within_the_margin(&scratch)?;
    packed_refs(&scratch, base)?;
    let bump = the_package_version_alone_moves_every_member(&scratch, base)?;
    nothing_changed_nothing_rebuilt(&scratch)?;
    only_the_matching_tag_makes_a_release(&scratch, &bump)?;
    no_repository_of_its_own(&scratch, &bump)
}
