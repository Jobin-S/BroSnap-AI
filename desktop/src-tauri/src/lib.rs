use serde::Serialize;
use std::{
    path::PathBuf,
    sync::{Arc, Mutex},
};
use tauri::{AppHandle, Manager, RunEvent, State};
use tauri_plugin_shell::{
    process::{CommandChild, CommandEvent},
    ShellExt,
};

#[derive(Clone, Serialize)]
struct BackendConnection {
    base_url: String,
    token: String,
}

#[derive(Default)]
struct BackendRuntime {
    child: Option<CommandChild>,
    connection: Option<BackendConnection>,
    error: Option<String>,
}

#[derive(Clone, Default)]
struct BackendState(Arc<Mutex<BackendRuntime>>);

fn runtime_data_dir() -> Result<PathBuf, String> {
    std::env::var_os("LOCALAPPDATA")
        .map(PathBuf::from)
        .map(|path| path.join("BroSnap"))
        .ok_or_else(|| "Windows LOCALAPPDATA is unavailable".to_string())
}

fn model_download_url() -> &'static str {
    option_env!("BROSNAP_MODEL_DOWNLOAD_URL").unwrap_or(
        "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip",
    )
}

fn model_download_sha256() -> Option<&'static str> {
    option_env!("BROSNAP_MODEL_DOWNLOAD_SHA256").filter(|value| !value.is_empty())
}

fn stop_backend(state: &BackendState) {
    if let Ok(mut runtime) = state.0.lock() {
        if let Some(child) = runtime.child.as_mut() {
            let _ = child.write(b"shutdown\n");
        }
        runtime.connection = None;
    }
}

fn spawn_backend(app: &AppHandle) -> Result<(), String> {
    let state = app.state::<BackendState>().inner().clone();
    stop_backend(&state);
    let data_dir = runtime_data_dir()?;
    std::fs::create_dir_all(&data_dir).map_err(|error| error.to_string())?;
    let resource_models = app
        .path()
        .resource_dir()
        .map_err(|error| error.to_string())?
        .join("models");
    let token = uuid::Uuid::new_v4().to_string();
    let data_arg = data_dir.to_string_lossy().to_string();
    let models_arg = resource_models.to_string_lossy().to_string();
    let command = app
        .shell()
        .sidecar("brosnap-backend")
        .map_err(|error| error.to_string())?
        .args([
            "--data-dir",
            &data_arg,
            "--bundled-model-dir",
            &models_arg,
            "--port",
            "0",
        ])
        .env("BROSNAP_API_TOKEN", &token)
        .env("BROSNAP_MODEL_DOWNLOAD_URL", model_download_url());
    let command = if let Some(sha256) = model_download_sha256() {
        command.env("BROSNAP_MODEL_DOWNLOAD_SHA256", sha256)
    } else {
        command
    };
    let (mut events, child) = command.spawn().map_err(|error| error.to_string())?;
    {
        let mut runtime = state
            .0
            .lock()
            .map_err(|_| "Backend state lock failed".to_string())?;
        runtime.child = Some(child);
        runtime.connection = None;
        runtime.error = None;
    }

    tauri::async_runtime::spawn(async move {
        while let Some(event) = events.recv().await {
            match event {
                CommandEvent::Stdout(bytes) => {
                    let output = String::from_utf8_lossy(&bytes);
                    for line in output.lines() {
                        if let Some(payload) = line.strip_prefix("BROSNAP_READY ") {
                            if let Ok(value) = serde_json::from_str::<serde_json::Value>(payload) {
                                if let Some(port) = value.get("port").and_then(|item| item.as_u64())
                                {
                                    if let Ok(mut runtime) = state.0.lock() {
                                        runtime.connection = Some(BackendConnection {
                                            base_url: format!("http://127.0.0.1:{port}"),
                                            token: token.clone(),
                                        });
                                    }
                                }
                            }
                        }
                    }
                }
                CommandEvent::Error(message) => {
                    if let Ok(mut runtime) = state.0.lock() {
                        runtime.error = Some(message);
                    }
                }
                CommandEvent::Terminated(payload) => {
                    if let Ok(mut runtime) = state.0.lock() {
                        runtime.child = None;
                        if runtime.connection.is_none() {
                            runtime.error =
                                Some(format!("Backend exited before startup: {:?}", payload.code));
                        }
                    }
                }
                _ => {}
            }
        }
    });
    Ok(())
}

#[tauri::command]
fn backend_connection(state: State<'_, BackendState>) -> Result<BackendConnection, String> {
    let runtime = state
        .0
        .lock()
        .map_err(|_| "Backend state lock failed".to_string())?;
    runtime.connection.clone().ok_or_else(|| {
        runtime
            .error
            .clone()
            .unwrap_or_else(|| "Backend is starting".to_string())
    })
}

#[tauri::command]
fn restart_backend(app: AppHandle) -> Result<(), String> {
    spawn_backend(&app)
}

pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .manage(BackendState::default())
        .invoke_handler(tauri::generate_handler![
            backend_connection,
            restart_backend
        ])
        .setup(|app| {
            spawn_backend(app.handle()).map_err(std::io::Error::other)?;
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build BroSnap desktop application");
    app.run(|handle, event| {
        if matches!(event, RunEvent::ExitRequested { .. } | RunEvent::Exit) {
            stop_backend(handle.state::<BackendState>().inner());
        }
    });
}
