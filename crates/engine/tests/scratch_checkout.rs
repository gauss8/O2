//! One package version for the engine and the editor, and a build that names its commit, shown in a scratch
//! checkout: a copy of this checkout's build inputs under cargo's folder for test files, made a git
//! repository of its own, built there by cargo into a target folder of its own, and asked through its own
//! binaries' `--version`. One checkout and one target folder serve every case, in order, in one test, so
//! the dependencies are compiled once. Design: `docs/design/release.md`.

use std::error::Error;
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread;
use std::time::Duration;

type Outcome<T> = Result<T, Box<dyn Error>>;

/// The package version the scratch checkout is moved to.
const BUMPED: &str = "7.8.9";
/// The folders under `crates/` that are no build input: what npm, Vite, tauri-build and cargo write.
const NOT_COPIED: [&str; 4] = ["node_modules", "dist", "gen", "target"];
/// How long the test sleeps between two looks at whether a scratch binary has ended.
const POLL: Duration = Duration::from_millis(50);
/// How many looks it takes before it stops the binary: five seconds of them.
const POLLS: u32 = 100;

/// Copies the folder `from` to `to`, without the folders `NOT_COPIED` names. Each file is written anew, so
/// every copy is newer than what an earlier run left in the scratch target folder.
fn copy_folder(from: &Path, to: &Path) -> Outcome<()> {
    fs::create_dir_all(to)?;
    for entry in fs::read_dir(from)? {
        let entry = entry?;
        let name = entry.file_name();
        if !entry.file_type()?.is_dir() {
            fs::write(to.join(&name), fs::read(entry.path())?)?;
        } else if !NOT_COPIED.iter().any(|skipped| name == *skipped) {
            copy_folder(&entry.path(), &to.join(&name))?;
        }
    }
    Ok(())
}

/// Which of the scratch checkout's crates a build makes.
#[derive(Clone, Copy)]
enum Crates {
    Engine,
    Both,
}

/// The scratch checkout and what lies around it, all in one folder under cargo's folder for test files.
struct Scratch {
    /// A repository of the test's own, with one commit. The scratch checkout lies in it, untracked.
    outer: PathBuf,
    /// The scratch checkout: the copy, and a repository of its own.
    root: PathBuf,
    /// Where the scratch checkout's git folder is moved to, to leave the copy with no repository of its own.
    aside: PathBuf,
    /// The folder the scratch checkout is built into. It lies outside the checkout, and a run leaves it
    /// for the next, so only the first run compiles the dependencies.
    target: PathBuf,
    /// An empty file, which git reads in place of the user's and the system's configuration.
    no_config: PathBuf,
    /// The variables git takes a repository from, as `git rev-parse --local-env-vars` names them.
    repository_vars: Vec<String>,
}

impl Scratch {
    /// Makes the outer repository with its commit and, in it, the copy of this checkout's build inputs.
    fn new() -> Outcome<Self> {
        let base = Path::new(env!("CARGO_TARGET_TMPDIR")).join("scratch_checkout");
        let outer = base.join("outer");
        let aside = base.join("git_aside");
        for left in [&outer, &aside] {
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
        let scratch = Self {
            root: outer.join("o2"),
            outer,
            aside,
            target: base.join("target"),
            no_config,
            repository_vars: String::from_utf8(named.stdout)?
                .lines()
                .map(str::to_owned)
                .collect(),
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
            .ok_or("the engine's folder is not two folders under the root")?;
        fs::create_dir_all(&scratch.root)?;
        for file in ["Cargo.toml", "Cargo.lock", "rust-toolchain.toml"] {
            fs::write(scratch.root.join(file), fs::read(source.join(file))?)?;
        }
        for folder in [".cargo", "crates"] {
            copy_folder(&source.join(folder), &scratch.root.join(folder))?;
        }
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
            .env("CARGO_INCREMENTAL", "0")
            // With a target named, cargo builds under a folder of that name, not where `reported` looks.
            .env_remove("CARGO_BUILD_TARGET")
            .env_remove("GIT_CEILING_DIRECTORIES");
        for name in &self.repository_vars {
            command.env_remove(name);
        }
        command
    }

    /// Builds `crates` of the scratch checkout with `--locked`, after `set` has had its say on the cargo
    /// command's environment, and returns what cargo wrote to stderr.
    fn build_with(&self, crates: Crates, set: impl FnOnce(&mut Command)) -> Outcome<String> {
        let mut command = match crates {
            Crates::Engine => self.cargo(&["build", "--locked", "--package", "o2-engine"]),
            Crates::Both => self.cargo(&["build", "--locked"]),
        };
        set(&mut command);
        let output = command.output()?;
        let stderr = String::from_utf8_lossy(&output.stderr).into_owned();
        if !output.status.success() {
            return Err(format!("the scratch build failed: {stderr}").into());
        }
        Ok(stderr)
    }

    /// What the scratch checkout's `program` writes after its name when asked for its version. `--version`
    /// is the only argument a scratch binary is given: with any other, the editor opens a window.
    fn reported(&self, program: &str) -> Outcome<String> {
        let binary = self
            .target
            .join("debug")
            .join(format!("{program}{}", std::env::consts::EXE_SUFFIX));
        let mut child = Command::new(&binary)
            .arg("--version")
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()?;
        let mut ended = None;
        for _ in 0..POLLS {
            ended = child.try_wait()?;
            if ended.is_some() {
                break;
            }
            thread::sleep(POLL);
        }
        let Some(status) = ended else {
            child.kill()?;
            child.wait()?;
            return Err(
                format!("{program} --version had not ended after {:?}", POLL * POLLS).into(),
            );
        };
        let mut stdout = String::new();
        if let Some(mut pipe) = child.stdout.take() {
            pipe.read_to_string(&mut stdout)?;
        }
        let mut stderr = String::new();
        if let Some(mut pipe) = child.stderr.take() {
            pipe.read_to_string(&mut stderr)?;
        }
        if status.code() != Some(0) || !stderr.is_empty() {
            return Err(format!("{program} --version ended with {status}: {stderr}").into());
        }
        stdout
            .strip_prefix(program)
            .and_then(|rest| rest.strip_prefix(' '))
            .and_then(|rest| rest.strip_suffix('\n'))
            .map(str::to_owned)
            .ok_or_else(|| format!("{program} --version wrote {stdout:?}").into())
    }

    /// Builds the scratch engine and returns the build version its runner reports.
    fn engine(&self) -> Outcome<String> {
        self.build_with(Crates::Engine, |_| {})?;
        self.reported("o2-run")
    }

    /// Builds the scratch engine and editor and returns the build version both report, which is one.
    fn both(&self) -> Outcome<String> {
        self.build_with(Crates::Both, |_| {})?;
        let engine = self.reported("o2-run")?;
        assert_eq!(self.reported("o2-editor")?, engine);
        Ok(engine)
    }

    /// Writes `file` of the scratch checkout again with what it holds, so that it is newer than any build.
    fn rewrite(&self, file: &str) -> Outcome<()> {
        let path = self.root.join(file);
        Ok(fs::write(&path, fs::read(&path)?)?)
    }
}

/// A repository with no commit yet builds, as a development build of an unknown commit; after
/// its first commit the build names that commit, and after a second commit that changes no file, the second.
fn first_and_second_commit(scratch: &Scratch, base: &str) -> Outcome<()> {
    scratch.git(&scratch.root, &["init", "--quiet", "--initial-branch=main"])?;
    scratch.git(&scratch.root, &["add", "--all"])?;
    let unborn = scratch.build_with(Crates::Engine, |_| {})?;
    assert_eq!(scratch.reported("o2-run")?, format!("{base}-dev+unknown"));
    assert!(
        unborn.contains("git rev-parse --short=7 HEAD failed"),
        "{unborn}"
    );

    let first = scratch.commit("first")?;
    assert!(first.len() >= 7, "{first}");
    assert_eq!(scratch.engine()?, format!("{base}-dev+{first}"));

    let second = scratch.commit("second")?;
    assert_ne!(second, first);
    assert_eq!(scratch.engine()?, format!("{base}-dev+{second}"));
    Ok(())
}

/// A `GIT_DIR` in the build's environment that names another repository does not move the answer.
fn another_repository_in_the_environment(scratch: &Scratch, base: &str) -> Outcome<()> {
    let outer_commit = scratch.git(&scratch.outer, &["rev-parse", "--short=7", "HEAD"])?;
    let third = scratch.commit("third")?;
    assert_ne!(third, outer_commit);
    scratch.build_with(Crates::Engine, |cargo| {
        cargo.env("GIT_DIR", scratch.outer.join(".git"));
    })?;
    assert_eq!(scratch.reported("o2-run")?, format!("{base}-dev+{third}"));
    Ok(())
}

/// With the refs packed, so that the branch has no file of its own, a commit still moves the answer.
fn packed_refs(scratch: &Scratch, base: &str) -> Outcome<()> {
    let packed = scratch.head()?;
    scratch.git(&scratch.root, &["pack-refs", "--all"])?;
    assert!(!scratch.root.join(".git/refs/heads/main").exists());
    assert!(scratch.root.join(".git/packed-refs").exists());
    assert_eq!(scratch.engine()?, format!("{base}-dev+{packed}"));

    let fourth = scratch.commit("fourth")?;
    assert_ne!(fourth, packed);
    assert_eq!(scratch.engine()?, format!("{base}-dev+{fourth}"));
    Ok(())
}

/// The package version in the root manifest is the one hand edit: cargo refuses a locked build until
/// it has refreshed the lock, which changes in the workspace's crates' versions alone, and then cargo, the
/// engine and the editor all give the bumped version. Returns the commit that holds the bump.
fn the_package_version_alone_moves_both(scratch: &Scratch, base: &str) -> Outcome<String> {
    let manifest_path = scratch.root.join("Cargo.toml");
    let manifest = fs::read_to_string(&manifest_path)?;
    let written = format!("version = \"{base}\"\n");
    assert_eq!(manifest.matches(&written).count(), 1, "{manifest}");
    fs::write(
        &manifest_path,
        manifest.replace(&written, &format!("version = \"{BUMPED}\"\n")),
    )?;

    let refused = scratch
        .cargo(&["build", "--locked", "--package", "o2-engine"])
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
    assert_eq!(
        changed,
        [
            ["name = \"o2-editor\"", old.as_str(), new.as_str()],
            ["name = \"o2-engine\"", old.as_str(), new.as_str()],
            ["name = \"o2-gpu\"", old.as_str(), new.as_str()],
            ["name = \"o2-platform\"", old.as_str(), new.as_str()],
            ["name = \"o2-renderer\"", old.as_str(), new.as_str()]
        ]
    );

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
    assert_eq!(
        versions,
        [
            ("o2-editor", BUMPED),
            ("o2-engine", BUMPED),
            ("o2-gpu", BUMPED),
            ("o2-platform", BUMPED),
            ("o2-renderer", BUMPED)
        ]
    );

    scratch.git(&scratch.root, &["add", "Cargo.toml", "Cargo.lock"])?;
    let bump = scratch.commit("bump")?;
    assert_eq!(scratch.both()?, format!("{BUMPED}-dev+{bump}"));
    Ok(bump)
}

/// With nothing changed, a second build compiles neither crate again.
fn nothing_changed_nothing_rebuilt(scratch: &Scratch) -> Outcome<()> {
    let said = scratch.build_with(Crates::Both, |_| {})?;
    assert!(!said.contains("Compiling"), "{said}");
    assert!(said.contains("Finished"), "{said}");
    Ok(())
}

/// Tags that are not `v` and the package version on the checked-out
/// commit leave a development build; that tag there, lightweight or annotated, makes a release build; and
/// taking it away makes a development build again, with no source file touched.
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
    assert_eq!(scratch.both()?, development);

    tag(&["--delete", release])?;
    tag(&[release])?;
    assert_eq!(scratch.both()?, BUMPED);

    tag(&["--delete", release])?;
    assert_eq!(scratch.engine()?, development);

    tag(&["--annotate", "-m", "release", release])?;
    assert_eq!(
        scratch.git(&scratch.root, &["cat-file", "-t", release])?,
        "tag"
    );
    assert_eq!(scratch.both()?, BUMPED);
    tag(&["--delete", release])?;
    Ok(())
}

/// With its git folder moved aside, the copy lies untracked in the outer repository, which git finds
/// above it: the build passes and reports an unknown commit, not the outer repository's. Put back, and the
/// build script run again, it reports its own commit.
fn no_repository_of_its_own(scratch: &Scratch, bump: &str) -> Outcome<()> {
    fs::rename(scratch.root.join(".git"), &scratch.aside)?;
    let said = scratch.build_with(Crates::Engine, |_| {})?;
    assert_eq!(scratch.reported("o2-run")?, format!("{BUMPED}-dev+unknown"));
    assert!(
        said.contains("git ls-files --error-unmatch Cargo.toml failed"),
        "{said}"
    );

    fs::rename(&scratch.aside, scratch.root.join(".git"))?;
    // Cargo runs a build script again for a path the script named. With the git folder aside it named
    // the outer repository's, which did not change when the folder came back, so nothing ran it again:
    // its own file, written again, stands for whatever runs it next.
    scratch.rewrite("crates/engine/build.rs")?;
    assert_eq!(scratch.engine()?, format!("{BUMPED}-dev+{bump}"));
    Ok(())
}

#[test]
fn a_scratch_checkout_reports_its_package_version_and_its_commit() -> Outcome<()> {
    let base = o2_engine::version();
    assert_ne!(base, BUMPED);
    let scratch = Scratch::new()?;
    first_and_second_commit(&scratch, base)?;
    another_repository_in_the_environment(&scratch, base)?;
    packed_refs(&scratch, base)?;
    let bump = the_package_version_alone_moves_both(&scratch, base)?;
    nothing_changed_nothing_rebuilt(&scratch)?;
    only_the_matching_tag_makes_a_release(&scratch, &bump)?;
    no_repository_of_its_own(&scratch, &bump)
}
