//! Native Tauri application host for OMNORA Desktop.
//!
//! The Python package remains the source of truth for project analysis and
//! persistence. Native commands will be added only behind narrow, reviewed
//! interfaces as the desktop integration develops.

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .run(tauri::generate_context!())
        .expect("failed to run OMNORA Desktop");
}
