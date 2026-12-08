#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::process::Command;

fn main() {
    // Spawn local Python FastAPI backend on 127.0.0.1:8765 when running standalone desktop binary
    let _backend = Command::new("uv")
        .args(["run", "speaker-sim", "serve", "--host", "127.0.0.1", "--port", "8765"])
        .spawn();

    tauri::Builder::default()
        .run(tauri::generate_context!())
        .expect("error while running Speaker Analyzer Tauri application");
}
