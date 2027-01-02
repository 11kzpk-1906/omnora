//! Native host and managed Python sidecar bridge for OMNORA Desktop.

use std::env;
use std::ffi::OsString;
use std::io::{BufRead, BufReader, Read, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::mpsc::{self, Receiver, RecvTimeoutError};
use std::sync::{Arc, Mutex};
use std::thread::{self, JoinHandle};
use std::time::Duration;

use serde_json::{json, Value};
use tauri::{Manager, RunEvent, State};

const MAX_REQUEST_BYTES: usize = 64 * 1024;
const MAX_RESPONSE_BYTES: usize = 1024 * 1024;
const RESPONSE_TIMEOUT: Duration = Duration::from_secs(60);
const ALLOWED_METHODS: [&str; 6] = [
    "health",
    "dashboard",
    "list_projects",
    "inspect_project",
    "register_project",
    "initialize_storage",
];

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

struct PythonProcess {
    child: Child,
    stdin: ChildStdin,
    lines: Receiver<Result<String, String>>,
    reader: JoinHandle<()>,
}

#[derive(Default)]
struct PythonBridge {
    process: Option<PythonProcess>,
    next_id: u64,
}

enum AttemptError {
    /// The sidecar answered with a structured application error; it is healthy.
    Protocol(String),
    /// The sidecar could not be reached or broke protocol; it was stopped.
    Transport(String),
}

fn spawn_reader(stdout: ChildStdout) -> (Receiver<Result<String, String>>, JoinHandle<()>) {
    let (sender, receiver) = mpsc::channel();
    let reader = thread::Builder::new()
        .name("omnora-python-bridge".into())
        .spawn(move || {
            let mut reader = BufReader::new(stdout);
            loop {
                let mut line = Vec::new();
                let read_result = {
                    let mut limited = (&mut reader).take((MAX_RESPONSE_BYTES + 2) as u64);
                    limited.read_until(b'\n', &mut line)
                };

                let read_count = match read_result {
                    Ok(0) => {
                        let _ = sender.send(Err("Python bridge closed its output.".into()));
                        break;
                    }
                    Ok(count) => count,
                    Err(error) => {
                        let _ = sender.send(Err(format!(
                            "Could not read from the Python bridge: {error}"
                        )));
                        break;
                    }
                };

                if read_count > MAX_RESPONSE_BYTES + 1 {
                    let _ =
                        sender.send(Err("Python bridge returned an oversized response.".into()));
                    break;
                }

                if line.last() == Some(&b'\n') {
                    line.pop();
                }
                if line.last() == Some(&b'\r') {
                    line.pop();
                }

                match String::from_utf8(line) {
                    Ok(line) => {
                        if sender.send(Ok(line)).is_err() {
                            break;
                        }
                    }
                    Err(_) => {
                        let _ = sender.send(Err(
                            "Python bridge returned an invalid UTF-8 response.".into(),
                        ));
                        break;
                    }
                }
            }
        })
        .expect("failed to spawn the Python bridge reader thread");
    (receiver, reader)
}

fn find_local_venv_python() -> Option<PathBuf> {
    let start = env::current_dir().ok()?;
    for directory in start.ancestors().take(4) {
        let candidate = if cfg!(windows) {
            directory.join(".venv").join("Scripts").join("python.exe")
        } else {
            directory.join(".venv").join("bin").join("python")
        };
        if candidate.is_file() {
            return Some(candidate);
        }
    }
    None
}

fn python_candidates() -> Vec<OsString> {
    if let Some(explicit) = env::var_os("OMNORA_PYTHON").filter(|value| !value.is_empty()) {
        return vec![explicit];
    }

    let mut candidates = Vec::new();
    if let Some(venv_python) = find_local_venv_python() {
        candidates.push(venv_python.into_os_string());
    }
    if cfg!(windows) {
        candidates.push(OsString::from("python"));
    } else {
        candidates.push(OsString::from("python3"));
        candidates.push(OsString::from("python"));
    }
    candidates
}

impl PythonBridge {
    fn stop(&mut self) {
        if let Some(mut process) = self.process.take() {
            let _ = process.child.kill();
            let _ = process.child.wait();
            drop(process.stdin);
            let _ = process.reader.join();
        }
    }

    fn start(&mut self) -> Result<(), String> {
        match self
            .process
            .as_mut()
            .map(|process| process.child.try_wait())
        {
            Some(Ok(None)) => return Ok(()),
            Some(Ok(Some(_))) | Some(Err(_)) => self.stop(),
            None => {}
        }

        let mut last_error: Option<String> = None;
        let mut spawned = None;
        for program in python_candidates() {
            let mut command = Command::new(&program);
            command
                .args(["-u", "-m", "omnora.desktop_bridge"])
                .env("PYTHONIOENCODING", "utf-8")
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .stderr(Stdio::inherit());
            #[cfg(windows)]
            {
                use std::os::windows::process::CommandExt;
                command.creation_flags(CREATE_NO_WINDOW);
            }
            match command.spawn() {
                Ok(child) => {
                    spawned = Some(child);
                    break;
                }
                Err(error) => {
                    last_error = Some(format!("{}: {error}", program.to_string_lossy()));
                }
            }
        }

        let mut child = spawned.ok_or_else(|| {
            format!(
                concat!(
                    "Could not start the OMNORA Python bridge. ",
                    "Install OMNORA in the active Python environment or set ",
                    "OMNORA_PYTHON. ({})"
                ),
                last_error.unwrap_or_else(|| "no Python executable was found".into())
            )
        })?;

        let stdin = match child.stdin.take() {
            Some(stdin) => stdin,
            None => {
                let _ = child.kill();
                let _ = child.wait();
                return Err("Could not open Python bridge stdin.".into());
            }
        };
        let stdout = match child.stdout.take() {
            Some(stdout) => stdout,
            None => {
                let _ = child.kill();
                let _ = child.wait();
                return Err("Could not open Python bridge stdout.".into());
            }
        };

        let (lines, reader) = spawn_reader(stdout);
        self.process = Some(PythonProcess {
            child,
            stdin,
            lines,
            reader,
        });
        Ok(())
    }

    fn attempt(&mut self, encoded: &[u8], request_id: u64) -> Result<Value, AttemptError> {
        self.start().map_err(AttemptError::Transport)?;

        let write_failed = {
            let process = self
                .process
                .as_mut()
                .ok_or_else(|| AttemptError::Transport("Python bridge is not running.".into()))?;
            process.stdin.write_all(encoded).is_err()
                || process.stdin.write_all(b"\n").is_err()
                || process.stdin.flush().is_err()
        };

        if write_failed {
            self.stop();
            return Err(AttemptError::Transport(
                "Could not send a request to the Python bridge.".into(),
            ));
        }

        let received = match self.process.as_mut() {
            Some(process) => process.lines.recv_timeout(RESPONSE_TIMEOUT),
            None => {
                return Err(AttemptError::Transport(
                    "Python bridge is not running.".into(),
                ))
            }
        };

        let line = match received {
            Ok(Ok(line)) => line,
            Ok(Err(message)) => {
                self.stop();
                return Err(AttemptError::Transport(message));
            }
            Err(RecvTimeoutError::Timeout) => {
                self.stop();
                return Err(AttemptError::Transport(
                    "The Python bridge did not respond in time.".into(),
                ));
            }
            Err(RecvTimeoutError::Disconnected) => {
                self.stop();
                return Err(AttemptError::Transport(
                    "The Python bridge stopped unexpectedly.".into(),
                ));
            }
        };

        let response: Value = match serde_json::from_str(&line) {
            Ok(value) => value,
            Err(_) => {
                self.stop();
                return Err(AttemptError::Transport(
                    "Python bridge returned invalid JSON.".into(),
                ));
            }
        };

        if response.get("id").and_then(Value::as_u64) != Some(request_id) {
            self.stop();
            return Err(AttemptError::Transport(
                "Python bridge response ID did not match the request.".into(),
            ));
        }

        if response.get("ok").and_then(Value::as_bool) != Some(true) {
            let message = response
                .pointer("/error/message")
                .and_then(Value::as_str)
                .unwrap_or("The Python bridge operation failed.")
                .to_string();
            return Err(AttemptError::Protocol(message));
        }

        match response.get("result").cloned() {
            Some(result) => Ok(result),
            None => {
                self.stop();
                Err(AttemptError::Transport(
                    "Bridge response did not contain a result.".into(),
                ))
            }
        }
    }

    fn call(&mut self, method: &str, params: Value) -> Result<Value, String> {
        if !ALLOWED_METHODS.contains(&method) {
            return Err("Unsupported OMNORA bridge operation.".into());
        }
        if !params.is_object() {
            return Err("Bridge parameters must be a JSON object.".into());
        }

        self.next_id = self.next_id.wrapping_add(1);
        let request_id = self.next_id;
        let encoded = serde_json::to_vec(&json!({
            "id": request_id,
            "method": method,
            "params": params
        }))
        .map_err(|_| "Could not encode bridge request.".to_string())?;

        if encoded.len() > MAX_REQUEST_BYTES {
            return Err("Bridge request exceeds the size limit.".into());
        }

        // Read-only calls may retry once if the sidecar crashed mid-transport.
        // Registration is never retried automatically to avoid duplicate writes;
        // the next call starts a fresh sidecar.
        let read_only = matches!(
            method,
            "health" | "dashboard" | "list_projects" | "inspect_project"
        );
        let attempts = if read_only { 2 } else { 1 };
        let mut last_error = None;

        for attempt in 0..attempts {
            match self.attempt(&encoded, request_id) {
                Ok(result) => return Ok(result),
                Err(AttemptError::Protocol(message)) => return Err(message),
                Err(AttemptError::Transport(message)) => {
                    last_error = Some(message);
                    if attempt + 1 < attempts {
                        self.stop();
                    }
                }
            }
        }

        Err(last_error.unwrap_or_else(|| "The Python bridge operation failed.".into()))
    }
}

impl Drop for PythonBridge {
    fn drop(&mut self) {
        self.stop();
    }
}

#[tauri::command]
async fn omnora_bridge_call(
    method: String,
    params: Option<Value>,
    bridge: State<'_, Arc<Mutex<PythonBridge>>>,
) -> Result<Value, String> {
    let bridge = Arc::clone(bridge.inner());
    tauri::async_runtime::spawn_blocking(move || {
        let mut bridge = bridge
            .lock()
            .map_err(|_| "OMNORA bridge state is unavailable.".to_string())?;

        bridge.call(&method, params.unwrap_or_else(|| json!({})))
    })
    .await
    .map_err(|_| "The OMNORA Python bridge task failed.".to_string())?
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .manage(Arc::new(Mutex::new(PythonBridge::default())))
        .invoke_handler(tauri::generate_handler![omnora_bridge_call])
        .build(tauri::generate_context!())
        .expect("failed to run OMNORA Desktop");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            if let Some(bridge) = handle.try_state::<Arc<Mutex<PythonBridge>>>() {
                if let Ok(mut bridge) = bridge.lock() {
                    bridge.stop();
                }
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bridge_health_round_trip_and_recovers_after_sidecar_crash() {
        let mut bridge = PythonBridge::default();

        let health = bridge.call("health", json!({})).expect("health call");
        assert_eq!(health["status"], "healthy");
        assert_eq!(health["application"], "OMNORA");

        let process = bridge.process.as_mut().expect("bridge process");
        let _ = process.child.kill();

        let recovered = bridge
            .call("health", json!({}))
            .expect("health call after crash");
        assert_eq!(recovered["status"], "healthy");

        bridge.stop();
        assert!(bridge.process.is_none());
    }

    #[test]
    fn bridge_rejects_unknown_operations_and_non_object_params() {
        let mut bridge = PythonBridge::default();

        assert_eq!(
            bridge
                .call("run_shell", json!({}))
                .expect_err("unknown operation"),
            "Unsupported OMNORA bridge operation."
        );
        assert_eq!(
            bridge
                .call("health", json!([]))
                .expect_err("invalid params"),
            "Bridge parameters must be a JSON object."
        );
        assert!(bridge.process.is_none());
    }

    #[test]
    fn bridge_keeps_sidecar_alive_after_registration_validation_error() {
        let mut bridge = PythonBridge::default();

        let error = bridge
            .call("register_project", json!({}))
            .expect_err("missing path");
        assert!(error.contains("project path"), "{error}");

        let health = bridge
            .call("health", json!({}))
            .expect("sidecar stays alive");
        assert_eq!(health["status"], "healthy");
    }

    #[test]
    fn bridge_allows_initialize_and_inspection_operations_with_validation() {
        let mut bridge = PythonBridge::default();

        let error = bridge
            .call("initialize_storage", json!({"path": "unexpected"}))
            .expect_err("unsupported initialize parameters");
        assert!(error.contains("unsupported parameters"), "{error}");

        let error = bridge
            .call("inspect_project", json!({}))
            .expect_err("missing inspection path");
        assert!(error.contains("project path"), "{error}");

        let health = bridge
            .call("health", json!({}))
            .expect("sidecar stays alive");
        assert_eq!(health["status"], "healthy");
    }
}
