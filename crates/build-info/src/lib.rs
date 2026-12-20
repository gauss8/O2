//! The build version O2's executables report. Only this crate's build script asks git, so a commit or a tag
//! rebuilds this crate and the executables that report it, and no other crate's code. Design:
//! `docs/design/release.md`.

#[cfg(test)]
mod build_version;

/// The build version: what this build reports of itself. For a release build, one from a checkout whose
/// checked-out commit carries the tag `v` followed by the package version, it is the package version alone.
/// For every other build it is the package version, then `-dev+`, then the checked-out commit's short hash,
/// or `unknown` where the build could not learn the commit. The package version is the workspace's, which
/// every member of it takes.
#[must_use]
pub fn build_version() -> &'static str {
    include!(concat!(env!("OUT_DIR"), "/build_version.rs"))
}

#[cfg(test)]
mod tests {
    use super::build_version;

    #[test]
    fn build_version_is_the_version_alone_or_with_a_commit() {
        let version = env!("CARGO_PKG_VERSION");
        let Some(rest) = build_version().strip_prefix(version) else {
            panic!("{} does not start with {version}", build_version());
        };
        if !rest.is_empty() {
            let Some(commit) = rest.strip_prefix("-dev+") else {
                panic!(
                    "{} is neither a release nor a development form",
                    build_version()
                );
            };
            let hash = commit.len() >= 7 && commit.chars().all(|digit| digit.is_ascii_hexdigit());
            assert!(hash || commit == "unknown", "{}", build_version());
        }
    }
}
