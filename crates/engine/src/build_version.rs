//! The build version: what a build reports of itself, worked out while its crate is built.
//!
//! A release build is one from a checkout whose checked-out commit carries the tag `v` followed by the
//! package version, and it reports the package version alone. Every other build is a development build, and
//! reports the package version, `-dev+` and the checked-out commit's short hash, or `unknown` where the build
//! cannot learn the commit. This file asks git and holds that rule. It is compiled three ways and written
//! once: by the engine's build script and by the editor's, each for its own crate, and by the engine's
//! library under test alone, where its tests run. Design: `docs/design/release.md`.

use std::ffi::OsString;
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::process::Command;

/// The generated file's name under a crate's `OUT_DIR`. It holds the build version as one string literal.
const GENERATED: &str = "build_version.rs";

/// The build version of a checkout: `package_version` is its package version, `commit` the short hash of
/// its checked-out commit, or `None` where the build could not learn it, and `tags_at_head` the tags on
/// that commit. With no commit known it is a development build whatever the tags.
pub(crate) fn build_version(
    package_version: &str,
    commit: Option<&str>,
    tags_at_head: &[&str],
) -> String {
    let Some(commit) = commit else {
        return format!("{package_version}-dev+unknown");
    };
    let release_tag = format!("v{package_version}");
    if tags_at_head.contains(&release_tag.as_str()) {
        package_version.to_owned()
    } else {
        format!("{package_version}-dev+{commit}")
    }
}

/// Works out the build version of the crate a build script runs for, and hands it to that crate: it writes
/// the generated file under the crate's `OUT_DIR`, and writes to `cargo` the lines that name what the script
/// is to run again for, with one warning where the commit is unknown. `var` reads a variable cargo sets for
/// a build script, and `sources` are the script's own files, from the crate's folder.
///
/// # Errors
///
/// When cargo's `CARGO_MANIFEST_DIR`, `CARGO_PKG_VERSION` or `OUT_DIR` is missing or not UTF-8, when `cargo`
/// refuses a line, and when the generated file cannot be written. Git missing, failing or finding no
/// repository of this source is not an error: the commit is then unknown.
pub(crate) fn emit(
    var: impl Fn(&'static str) -> Option<OsString>,
    sources: &[&str],
    cargo: &mut impl Write,
) -> io::Result<()> {
    let text = |name: &'static str| {
        var(name)
            .and_then(|value| value.into_string().ok())
            .ok_or_else(|| {
                io::Error::other(format!("cargo set no {name}, or one that is not UTF-8"))
            })
    };
    let manifest_dir = PathBuf::from(text("CARGO_MANIFEST_DIR")?);
    let package_version = text("CARGO_PKG_VERSION")?;
    let out_dir = PathBuf::from(text("OUT_DIR")?);

    let mut watched = Vec::new();
    let head = head(&manifest_dir, &mut watched);
    let version = match &head {
        Ok((commit, tags)) => {
            let tags: Vec<&str> = tags.iter().map(String::as_str).collect();
            build_version(&package_version, Some(commit), &tags)
        }
        Err(_) => build_version(&package_version, None, &[]),
    };
    for source in sources {
        writeln!(cargo, "cargo::rerun-if-changed={source}")?;
    }
    for path in &watched {
        writeln!(cargo, "cargo::rerun-if-changed={}", path.display())?;
    }
    if let Err(why) = &head {
        writeln!(
            cargo,
            "cargo::warning=the build version is {version}: {why}"
        )?;
    }
    std::fs::write(out_dir.join(GENERATED), format!("{version:?}\n"))
}

/// The short hash of the commit checked out where `manifest_dir` lies, the folder of a crate's `Cargo.toml`,
/// and the tags on that commit; or, in one line, why the build cannot learn them. Once git has named a
/// repository, `watched` holds the paths under its git folder whose change can change the answer, whether
/// or not the repository gives a commit.
fn head(manifest_dir: &Path, watched: &mut Vec<PathBuf>) -> Result<(String, Vec<String>), String> {
    // A hook's or a caller's GIT_DIR and its kin would point git at another repository.
    let cleared = git(manifest_dir, &[], &["rev-parse", "--local-env-vars"])?;
    let git = |args: &[&str]| git(manifest_dir, &cleared, args);

    let folders = git(&[
        "rev-parse",
        "--path-format=absolute",
        "--git-dir",
        "--git-common-dir",
    ])?;
    let [git_dir, common_dir] = folders.as_slice() else {
        return Err(format!(
            "git named its folders as {folders:?}, not as two lines"
        ));
    };
    // It fails where HEAD names a commit and no branch, and then there is no ref to watch for it.
    let head_ref = git(&["symbolic-ref", "--quiet", "HEAD"])
        .ok()
        .and_then(|lines| lines.into_iter().next());
    *watched = watched_paths(
        Path::new(git_dir),
        Path::new(common_dir),
        head_ref.as_deref(),
    );

    // A repository that does not track the manifest is not this source's: a copy of the source can lie
    // in another repository's ignored folder.
    git(&["ls-files", "--error-unmatch", "Cargo.toml"])?;
    let commit = git(&["rev-parse", "--short=7", "HEAD"])?
        .into_iter()
        .next()
        .ok_or("git rev-parse --short=7 HEAD wrote nothing")?;
    // Not `git tag`, which a column setting in the user's config makes list several tags on one line.
    let tags = git(&[
        "for-each-ref",
        "--points-at=HEAD",
        "--format=%(refname:lstrip=2)",
        "refs/tags",
    ])?;
    Ok((commit, tags))
}

/// Runs git in `folder` with `args`, without the environment variables `cleared`, and returns the lines it
/// wrote to stdout; or, in one line, why there is no answer.
fn git(folder: &Path, cleared: &[String], args: &[&str]) -> Result<Vec<String>, String> {
    let mut command = Command::new("git");
    command.args(args).current_dir(folder);
    for name in cleared {
        command.env_remove(name);
    }
    let output = command
        .output()
        .map_err(|error| format!("git could not be run: {error}"))?;
    if output.status.success() {
        String::from_utf8(output.stdout)
            .map(|text| lines(&text))
            .map_err(|error| {
                format!(
                    "git {} wrote text that is not UTF-8: {error}",
                    args.join(" ")
                )
            })
    } else {
        let said = String::from_utf8_lossy(&output.stderr);
        Err(format!(
            "git {} failed: {}",
            args.join(" "),
            said.lines().next().unwrap_or_default().trim()
        ))
    }
}

/// The lines of what git wrote to stdout, each without its line end and otherwise whole: a tag's or a
/// branch's name may end in white space that is no line end, such as U+00A0.
fn lines(stdout: &str) -> Vec<String> {
    stdout.lines().map(str::to_owned).collect()
}

/// The paths whose change can move the checked-out commit or the tags on it, in a repository whose refs are
/// loose files and `packed-refs`: `HEAD` in `git_dir`, this checkout's git folder, and, in `common_dir`, the
/// folder the checkouts of one repository share, the ref `head_ref` that `HEAD` names, `packed-refs`, and
/// the tags' folder. Only what exists is named, since cargo runs a build script on every build while a path
/// it named is missing; in a missing ref's or folder's place goes the nearest folder above it that exists,
/// which changes when the missing one is made.
fn watched_paths(git_dir: &Path, common_dir: &Path, head_ref: Option<&str>) -> Vec<PathBuf> {
    let mut paths: Vec<PathBuf> = [git_dir.join("HEAD"), common_dir.join("packed-refs")]
        .into_iter()
        .filter(|path| path.exists())
        .collect();
    for name in head_ref.into_iter().chain(["refs/tags"]) {
        let nearest = common_dir
            .join(name)
            .ancestors()
            .take_while(|path| *path != common_dir)
            .find(|path| path.exists())
            .map(Path::to_path_buf);
        if let Some(path) = nearest.filter(|path| !paths.contains(path)) {
            paths.push(path);
        }
    }
    paths
}

#[cfg(test)]
mod tests {
    use std::collections::BTreeMap;
    use std::ffi::OsString;
    use std::fs;
    use std::path::{Path, PathBuf};

    use super::{GENERATED, build_version, emit, lines, watched_paths};

    /// A folder of this test's own, empty, under the engine's `OUT_DIR`.
    fn scratch(name: &str) -> PathBuf {
        let folder = Path::new(env!("OUT_DIR"))
            .join("build_version_tests")
            .join(name);
        if folder.exists() {
            fs::remove_dir_all(&folder).unwrap();
        }
        fs::create_dir_all(&folder).unwrap();
        folder
    }

    /// Makes each of `files` under `folder`, empty, with the folders above it.
    fn touch(folder: &Path, files: &[&str]) {
        for file in files {
            let path = folder.join(file);
            fs::create_dir_all(path.parent().unwrap()).unwrap();
            fs::write(path, "").unwrap();
        }
    }

    #[test]
    fn only_the_matching_tag_with_a_known_commit_is_a_release() {
        let commit = Some("edcf04e");
        assert_eq!(build_version("7.8.9", commit, &["v7.8.9"]), "7.8.9");
        assert_eq!(
            build_version("7.8.9", commit, &["nightly", "v7.8.9", "v7.9.0"]),
            "7.8.9"
        );
        // No tag on the checked-out commit: the matching tag on another commit is not among them.
        assert_eq!(build_version("7.8.9", commit, &[]), "7.8.9-dev+edcf04e");
        for tag in [
            "v7.9.0",
            "7.8.9",
            "v7.8.9-rc1",
            "v7.8.90",
            "v7.8",
            "V7.8.9",
            "xv7.8.9",
            " v7.8.9",
        ] {
            assert_eq!(
                build_version("7.8.9", commit, &[tag]),
                "7.8.9-dev+edcf04e",
                "{tag}"
            );
        }
        assert_eq!(
            build_version("0.1.0", Some("0123456789"), &["v0.0.0"]),
            "0.1.0-dev+0123456789"
        );
    }

    #[test]
    fn a_commit_the_build_cannot_learn_is_unknown_whatever_the_tags() {
        assert_eq!(build_version("7.8.9", None, &[]), "7.8.9-dev+unknown");
        assert_eq!(
            build_version("7.8.9", None, &["v7.8.9"]),
            "7.8.9-dev+unknown"
        );
    }

    #[test]
    fn a_line_of_gits_keeps_all_but_its_line_end() {
        assert_eq!(lines(""), [""; 0]);
        assert_eq!(lines("edcf04e\n"), ["edcf04e"]);
        assert_eq!(lines("nightly\nv7.8.9\n"), ["nightly", "v7.8.9"]);
        assert_eq!(lines("one\r\ntwo\r\n"), ["one", "two"]);
        // U+00A0 is white space and a legal character of a tag's name: `v7.8.9` with it is another tag.
        assert_eq!(lines("v7.8.9\u{a0}\n"), ["v7.8.9\u{a0}"]);
        assert_eq!(
            lines("\u{a0}nightly\nv7.8.9\u{a0}\n"),
            ["\u{a0}nightly", "v7.8.9\u{a0}"]
        );
        for tags in ["v7.8.9\u{a0}\n", "nightly\nv7.8.9\u{a0}\n"] {
            let tags = lines(tags);
            let tags: Vec<&str> = tags.iter().map(String::as_str).collect();
            assert_eq!(
                build_version("7.8.9", Some("edcf04e"), &tags),
                "7.8.9-dev+edcf04e",
                "{tags:?}"
            );
        }
    }

    #[test]
    fn a_loose_ref_is_watched_with_head_the_tags_and_the_packed_refs() {
        let git_dir = scratch("loose");
        touch(&git_dir, &["HEAD", "refs/heads/main", "refs/tags/v1"]);
        assert_eq!(
            watched_paths(&git_dir, &git_dir, Some("refs/heads/main")),
            [
                git_dir.join("HEAD"),
                git_dir.join("refs/heads/main"),
                git_dir.join("refs/tags"),
            ]
        );
        touch(&git_dir, &["packed-refs"]);
        assert_eq!(
            watched_paths(&git_dir, &git_dir, Some("refs/heads/main")),
            [
                git_dir.join("HEAD"),
                git_dir.join("packed-refs"),
                git_dir.join("refs/heads/main"),
                git_dir.join("refs/tags"),
            ]
        );
    }

    #[test]
    fn a_ref_with_no_loose_file_is_watched_by_the_nearest_folder_above_it() {
        let git_dir = scratch("packed");
        touch(&git_dir, &["HEAD", "packed-refs"]);
        fs::create_dir_all(git_dir.join("refs/heads")).unwrap();
        fs::create_dir_all(git_dir.join("refs/tags")).unwrap();
        for head_ref in ["refs/heads/main", "refs/heads/feature/one"] {
            assert_eq!(
                watched_paths(&git_dir, &git_dir, Some(head_ref)),
                [
                    git_dir.join("HEAD"),
                    git_dir.join("packed-refs"),
                    git_dir.join("refs/heads"),
                    git_dir.join("refs/tags"),
                ],
                "{head_ref}"
            );
        }

        // With no folder for the tags or the branches, the one above both stands for each, once.
        let bare = scratch("no_ref_folders");
        touch(&bare, &["HEAD"]);
        fs::create_dir_all(bare.join("refs")).unwrap();
        assert_eq!(
            watched_paths(&bare, &bare, Some("refs/heads/main")),
            [bare.join("HEAD"), bare.join("refs")]
        );

        // The git folder itself is never named: every git command changes something under it.
        let empty = scratch("no_refs");
        touch(&empty, &["HEAD"]);
        assert_eq!(
            watched_paths(&empty, &empty, Some("refs/heads/main")),
            [empty.join("HEAD")]
        );
    }

    #[test]
    fn a_detached_head_watches_no_branch() {
        let git_dir = scratch("detached");
        touch(&git_dir, &["HEAD", "refs/heads/main", "refs/tags/v1"]);
        assert_eq!(
            watched_paths(&git_dir, &git_dir, None),
            [git_dir.join("HEAD"), git_dir.join("refs/tags")]
        );
    }

    #[test]
    fn a_linked_worktree_watches_its_own_head_and_the_shared_refs() {
        let common_dir = scratch("worktree");
        let git_dir = common_dir.join("worktrees/one");
        touch(
            &common_dir,
            &[
                "HEAD",
                "packed-refs",
                "refs/heads/main",
                "refs/heads/one",
                "worktrees/one/HEAD",
            ],
        );
        fs::create_dir_all(common_dir.join("refs/tags")).unwrap();
        assert_eq!(
            watched_paths(&git_dir, &common_dir, Some("refs/heads/one")),
            [
                git_dir.join("HEAD"),
                common_dir.join("packed-refs"),
                common_dir.join("refs/heads/one"),
                common_dir.join("refs/tags"),
            ]
        );
    }

    /// The variables cargo sets for the engine's build script, with `out_dir` as its `OUT_DIR`.
    fn engine_vars(out_dir: &Path) -> BTreeMap<&'static str, OsString> {
        BTreeMap::from([
            ("CARGO_MANIFEST_DIR", env!("CARGO_MANIFEST_DIR").into()),
            ("CARGO_PKG_VERSION", env!("CARGO_PKG_VERSION").into()),
            ("OUT_DIR", out_dir.into()),
        ])
    }

    #[test]
    fn this_checkout_gives_the_build_version_the_library_was_built_with() {
        let out_dir = scratch("emit");
        let vars = engine_vars(&out_dir);
        let mut cargo = Vec::new();
        emit(
            |name| vars.get(name).cloned(),
            &["build.rs", "src/build_version.rs"],
            &mut cargo,
        )
        .unwrap();

        assert_eq!(
            fs::read_to_string(out_dir.join(GENERATED)).unwrap(),
            format!("{:?}\n", crate::build_version())
        );
        let cargo = String::from_utf8(cargo).unwrap();
        let mut lines = cargo.lines();
        assert_eq!(lines.next(), Some("cargo::rerun-if-changed=build.rs"));
        assert_eq!(
            lines.next(),
            Some("cargo::rerun-if-changed=src/build_version.rs")
        );
        let mut warnings = 0;
        for line in lines {
            if let Some(path) = line.strip_prefix("cargo::rerun-if-changed=") {
                assert!(Path::new(path).is_absolute(), "{line}");
                assert!(Path::new(path).exists(), "{line}");
            } else {
                assert!(line.starts_with("cargo::warning="), "{line}");
                warnings += 1;
            }
        }
        let unknown = crate::build_version().ends_with("-dev+unknown");
        assert_eq!(warnings, usize::from(unknown), "{cargo}");
    }

    #[test]
    fn a_variable_cargo_did_not_set_is_an_error_and_nothing_is_written() {
        for missing in ["CARGO_MANIFEST_DIR", "CARGO_PKG_VERSION", "OUT_DIR"] {
            let out_dir = scratch(&format!("emit_without_{missing}"));
            let mut vars = engine_vars(&out_dir);
            vars.remove(missing);
            let mut cargo = Vec::new();
            let error =
                emit(|name| vars.get(name).cloned(), &["build.rs"], &mut cargo).unwrap_err();
            assert!(error.to_string().contains(missing), "{error}");
            assert!(cargo.is_empty(), "{missing}");
            assert_eq!(fs::read_dir(&out_dir).unwrap().count(), 0, "{missing}");
        }
    }
}
