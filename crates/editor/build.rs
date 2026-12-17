//! Reads `tauri.conf.json` and links the Windows resource that holds the app's icon and manifest.

fn main() {
    tauri_build::build();
}
