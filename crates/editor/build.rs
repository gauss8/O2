//! Reads `tauri.conf.json` and links the Windows resource that holds the app's icon and manifest. Then works
//! out the editor's build version, by the engine's file, and writes the file `main.rs` includes. Design:
//! `docs/design/release.md`.

#[path = "../engine/src/build_version.rs"]
mod build_version;

fn main() -> std::io::Result<()> {
    tauri_build::build();
    build_version::emit(
        std::env::var_os,
        &["build.rs", "../engine/src/build_version.rs"],
        &mut std::io::stdout().lock(),
    )
}
