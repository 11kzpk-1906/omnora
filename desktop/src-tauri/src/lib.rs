//! Native host and managed Python sidecar bridge for OMNORA Desktop.

use std::io::{BufRead, BufReader, Write};
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::Mutex;

use tauri::State;

const MAX_REQUEST_BYTES: usize = 64 * 1024;
const MAX_RESPONSE_BYTES: usize = 1024 * 1024;

struct PythonProcess {
    child: Child,
    stdin: ChildStdin,
    stdout: BufReader<ChildStdout>,
}

#[derive(Default)]
struct PythonBridge {
    process: Option<PythonProcess>,
    next_id: u64,
}

impl PythonBridge {
    fn stop(&mut self) {
        if let Some(mut process) = self.process.take() {
            let _ = process.child.kill();
            let _ = process.child.wait();
        }
    }

    fn start(&mut self) -> Result<(), String> {
        let process_status = self
            .process
            .as_mut()
            .map(|process| process.child.try_wait());

        match process_status {
            Some(Ok(None)) => return Ok(()),
            Some(Ok(Some(_))) | Some(Err(_)) => self.stop(),
            None => {}
        }

        let python =
            std::env::var_os("OMNORA_PYTHON").unwrap_or_else(|| "python".into());
        let mut child = Command::new(python)
            .args(["-u", "-m", "omnora.desktop_bridge"])
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit())
            .spawn()
            .map_err(|error| {
                format!(
                    concat!(
                        "Could not start the OMNORA Python bridge. ",
                        "Install OMNORA in the active Python environment or set ",
                        "OMNORA_PYTHON. ({})"
                    ),
                    error
                )
            })?;

        let stdin = child
            .stdin
            .take()
            .ok_or_else(|| "Could not open Python bridge stdin.".to_string())?;
        let stdout = child
            .stdout
            .take()
            .ok_or_else(|| "Could not open Python bridge stdout.".to_string())?;

        self.process = Some(PythonProcess {
            child,
            stdin,
            stdout: BufReader::new(stdout),
        });
        Ok(())
    }

    fn call(
        &mut self,
        method: &str,
        params: serde_json::Value,
    ) -> Result<serde_json::Value, String> {
        if !matches!(
            method,
            "health" | "dashboard" | "list_projects" | "inspect_project"
        ) {
            return Err("Unsupported OMNORA bridge operation.".into());
        }
        if !params.is_object() {
            return Err("Bridge parameters must be a JSON object.".into());
        }

        self.next_id = self.next_id.wrapping_add(1);
        let request_id = self.next_id;
        let encoded = serde_json::to_vec(&serde_json::json!({
            "id": request_id,
            "method": method,
            "params": params
        }))
        .map_err(|_| "Could not encode bridge request.")?;

        if encoded.len() > MAX_REQUEST_BYTES {
            return Err("Bridge request exceeds the size limit.".into());
        }

        self.start()?;
        let write_failed = {
            let process = self
                .process
                .as_mut()
                .ok_or_else(|| "Python bridge is not running.".to_string())?;
            process.stdin.write_all(&encoded).is_err()
                || process.stdin.write_all(b"\n").is_err()
                || process.stdin.flush().is_err()
        };

        if write_failed {
            self.stop();
            return Err("Could not send a request to the Python bridge.".into());
        }

        let mut line = String::new();
        let read_failed = {
            let process = self
                .process
                .as_mut()
                .ok_or_else(|| "Python bridge is not running.".to_string())?;
            process.stdout.read_line(&mut line).is_err()
        };

        if read_failed || line.is_empty() || line.len() > MAX_RESPONSE_BYTES {
            self.stop();
            return Err("Python bridge returned an invalid or oversized response.".into());
        }

        let response: serde_json::Value = match serde_json::from_str(&line) {
            Ok(value) => value,
            Err(_) => {
                self.stop();
                return Err("Python bridge returned invalid JSON.".into());
            }
        };

        if response.get("id").and_then(serde_json::Value::as_u64) != Some(request_id) {
            self.stop();
            return Err("Python bridge response ID did not match the request.".into());
        }

        if response.get("ok").and_then(serde_json::Value::as_bool) != Some(true) {
            return Err(response
                .pointer("/error/message")
                .and_then(serde_json::Value::as_str)
                .unwrap_or("The Python bridge operation failed.")
                .to_string());
        }

        response
            .get("result")
            .cloned()
            .ok_or_else(|| "Bridge response did not contain a result.".into())
    }
}

impl Drop for PythonBridge {
    fn drop(&mut self) {
        self.stop();
    }
}

#[tauri::command]
fn omnora_bridge_call(
    method: String,
    params: Option<serde_json::Value>,
    bridge: State<'_, Mutex<PythonBridge>>,
) -> Result<serde_json::Value, String> {
    let mut bridge = bridge
        .lock()
        .map_err(|_| "OMNORA bridge state is unavailable.".to_string())?;

    bridge.call(&method, params.unwrap_or_else(|| serde_json::json!({})))
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .manage(Mutex::new(PythonBridge::default()))
        .invoke_handler(tauri::generate_handler![omnora_bridge_call])
        .run(tauri::generate_context!())
        .expect("failed to run OMNORA Desktop");
}
