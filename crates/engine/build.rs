//! Works out the engine's build version and hands it to the library, which includes the file this writes.
//! Design: `docs/design/release.md`.

#[path = "src/build_version.rs"]
mod build_version;

fn main() -> std::io::Result<()> {
    build_version::emit(
        std::env::var_os,
        &["build.rs", "src/build_version.rs"],
        &mut std::io::stdout().lock(),
    )
}
