use std::env;
use std::fs::{self, OpenOptions};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde_json::{json, Value};
use tauri::{
    menu::{Menu, MenuItem, PredefinedMenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    AppHandle, Manager, RunEvent, State, WebviewUrl, WebviewWindowBuilder,
};
use tauri_plugin_autostart::{MacosLauncher, ManagerExt};
use tauri_plugin_deep_link::DeepLinkExt;
use tauri_plugin_notification::NotificationExt;

const DEFAULT_GATEWAY_URL: &str = "http://127.0.0.1:8787";

#[derive(Default)]
struct ManagedGateway {
    child: Option<Child>,
    started_at: Option<Instant>,
}

struct DesktopState {
    managed: Mutex<ManagedGateway>,
    url: String,
}

impl DesktopState {
    fn new() -> Self {
        Self {
            managed: Mutex::new(ManagedGateway::default()),
            url: env::var("OPS_GATEWAY_URL").unwrap_or_else(|_| DEFAULT_GATEWAY_URL.to_string()),
        }
    }
}

#[tauri::command]
fn gateway_status(state: State<'_, DesktopState>) -> Result<Value, String> {
    status_impl(&state)
}

#[tauri::command]
fn gateway_snapshot(state: State<'_, DesktopState>) -> Result<Value, String> {
    let health = fetch_json(&state.url, "/healthz");
    let status = fetch_json(&state.url, "/v1/ops/status");
    let decisions = fetch_json(&state.url, "/v1/ops/decisions?limit=5");
    let managed = managed_uptime(&state).0;
    Ok(json!({
        "url": state.url,
        "managed": managed,
        "uptime_seconds": managed_uptime(&state).1,
        "health": health,
        "status": status,
        "decisions": decisions,
        "mode": status.as_ref().and_then(|value| value.get("mode")).cloned(),
    }))
}

#[tauri::command]
fn gateway_start(app: AppHandle, state: State<'_, DesktopState>) -> Result<Value, String> {
    start_gateway(&app, &state)
}

#[tauri::command]
fn gateway_stop(state: State<'_, DesktopState>) -> Result<Value, String> {
    stop_gateway(&state)
}

#[tauri::command]
fn open_studio(app: AppHandle) -> Result<(), String> {
    open_studio_window(&app, "/app/")
}

#[tauri::command]
fn autostart_status(app: AppHandle) -> Result<bool, String> {
    app.autolaunch()
        .is_enabled()
        .map_err(|error| format!("could not read autostart setting: {error}"))
}

#[tauri::command]
fn set_autostart(app: AppHandle, enabled: bool) -> Result<bool, String> {
    let manager = app.autolaunch();
    let result = if enabled {
        manager.enable()
    } else {
        manager.disable()
    };
    result
        .map(|_| enabled)
        .map_err(|error| format!("could not update autostart setting: {error}"))
}

fn status_impl(state: &DesktopState) -> Result<Value, String> {
    let health = fetch_json(&state.url, "/healthz");
    let (managed, uptime) = managed_uptime(state);
    Ok(json!({
        "url": state.url,
        "managed": managed,
        "uptime_seconds": uptime,
        "healthy": health.is_some(),
        "health": health,
    }))
}

fn start_gateway(app: &AppHandle, state: &DesktopState) -> Result<Value, String> {
    {
        let mut guard = state.managed.lock().map_err(|_| "gateway lock poisoned")?;
        if let Some(child) = guard.child.as_mut() {
            if child
                .try_wait()
                .map_err(|error| error.to_string())?
                .is_some()
            {
                guard.child = None;
                guard.started_at = None;
            }
        }
    }
    if fetch_json(&state.url, "/healthz").is_some() {
        return status_impl(state);
    }
    let binary = resolve_ops_binary(app);
    let mut command = Command::new(&binary);
    command.arg("serve");
    if let Ok(config) = env::var("OPS_DESKTOP_CONFIG") {
        command.arg("--config").arg(config);
    }
    if let Some(port) = port_from_url(&state.url) {
        command.arg("--port").arg(port.to_string());
    }
    let log_path = app
        .path()
        .app_log_dir()
        .map_err(|error| format!("could not resolve log directory: {error}"))?
        .join("gateway.log");
    if let Some(parent) = log_path.parent() {
        fs::create_dir_all(parent).map_err(|error| format!("could not create log dir: {error}"))?;
    }
    let log = OpenOptions::new()
        .create(true)
        .append(true)
        .open(&log_path)
        .map_err(|error| format!("could not open gateway log: {error}"))?;
    let stderr = log
        .try_clone()
        .map_err(|error| format!("could not clone gateway log: {error}"))?;
    command
        .stdin(Stdio::null())
        .stdout(Stdio::from(log))
        .stderr(Stdio::from(stderr));
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    let child = command.spawn().map_err(|error| {
        format!(
            "could not launch {}: {error}. Install the ops CLI or set OPS_BIN.",
            binary.display()
        )
    })?;
    {
        let mut guard = state.managed.lock().map_err(|_| "gateway lock poisoned")?;
        guard.child = Some(child);
        guard.started_at = Some(Instant::now());
    }
    for _ in 0..100 {
        if fetch_json(&state.url, "/healthz").is_some() {
            return status_impl(state);
        }
        {
            let mut guard = state.managed.lock().map_err(|_| "gateway lock poisoned")?;
            if let Some(child) = guard.child.as_mut() {
                if child
                    .try_wait()
                    .map_err(|error| error.to_string())?
                    .is_some()
                {
                    guard.child = None;
                    guard.started_at = None;
                    return Err(format!(
                        "gateway exited during startup; see {}",
                        log_path.display()
                    ));
                }
            }
        }
        std::thread::sleep(Duration::from_millis(200));
    }
    let _ = stop_gateway(state);
    Err(format!(
        "gateway did not become healthy; see {}",
        log_path.display()
    ))
}

fn stop_gateway(state: &DesktopState) -> Result<Value, String> {
    let mut guard = state.managed.lock().map_err(|_| "gateway lock poisoned")?;
    let Some(mut child) = guard.child.take() else {
        return Err("the gateway is not managed by the desktop app".to_string());
    };
    child
        .kill()
        .map_err(|error| format!("could not stop gateway: {error}"))?;
    let _ = child.wait();
    guard.started_at = None;
    drop(guard);
    status_impl(state)
}

fn managed_uptime(state: &DesktopState) -> (bool, Option<u64>) {
    let Ok(mut guard) = state.managed.lock() else {
        return (false, None);
    };
    if let Some(child) = guard.child.as_mut() {
        match child.try_wait() {
            Ok(None) => {
                return (
                    true,
                    guard.started_at.map(|started| started.elapsed().as_secs()),
                );
            }
            _ => {
                guard.child = None;
                guard.started_at = None;
            }
        }
    }
    (false, None)
}

fn fetch_json(base: &str, path: &str) -> Option<Value> {
    let url = format!("{}{}", base.trim_end_matches('/'), path);
    let response = ureq::get(&url)
        .timeout(Duration::from_secs(3))
        .call()
        .ok()?;
    response.into_json::<Value>().ok()
}

fn resolve_ops_binary(app: &AppHandle) -> PathBuf {
    if let Ok(value) = env::var("OPS_BIN") {
        if !value.trim().is_empty() {
            return PathBuf::from(value);
        }
    }
    if let Ok(resources) = app.path().resource_dir() {
        for candidate in [
            resources.join("ops"),
            resources.join("binaries").join("ops"),
        ] {
            if candidate.exists() {
                return candidate;
            }
        }
    }
    PathBuf::from("ops")
}

fn port_from_url(url: &str) -> Option<u16> {
    let authority = url.split("://").nth(1)?.split('/').next()?;
    let port = authority.rsplit_once(':')?.1;
    port.parse::<u16>().ok()
}

fn show_main(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.unminimize();
        let _ = window.show();
        let _ = window.set_focus();
    }
}

fn open_studio_window(app: &AppHandle, path: &str) -> Result<(), String> {
    if let Some(window) = app.get_webview_window("studio") {
        let _ = window.show();
        let _ = window.set_focus();
        return Ok(());
    }
    let state = app.state::<DesktopState>();
    let url = format!(
        "{}{}",
        state.url.trim_end_matches('/'),
        if path.starts_with('/') {
            path.to_string()
        } else {
            format!("/{path}")
        }
    );
    let parsed = url
        .parse()
        .map_err(|error| format!("invalid Studio URL: {error}"))?;
    WebviewWindowBuilder::new(app, "studio", WebviewUrl::External(parsed))
        .title("Ops Studio")
        .inner_size(1180.0, 820.0)
        .build()
        .map(|_| ())
        .map_err(|error| format!("could not open Studio: {error}"))
}

fn handle_deep_link(app: &AppHandle, value: &str) {
    let lower = value.to_ascii_lowercase();
    if lower.contains("settings") {
        let _ = open_studio_window(app, "/app/#/settings");
    } else if lower.contains("studio") {
        let _ = open_studio_window(app, "/app/");
    } else {
        show_main(app);
    }
}

fn setup_tray(app: &AppHandle) -> tauri::Result<()> {
    let status = MenuItem::with_id(
        app,
        "status",
        "Status: open dashboard for live state",
        false,
        None::<&str>,
    )?;
    let pause = MenuItem::with_id(app, "pause", "Pause gateway", true, None::<&str>)?;
    let resume = MenuItem::with_id(app, "resume", "Resume gateway", true, None::<&str>)?;
    let dashboard = MenuItem::with_id(app, "dashboard", "Open Dashboard", true, None::<&str>)?;
    let mode = MenuItem::with_id(app, "mode", "Switch mode…", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit Ops", true, None::<&str>)?;
    let separator = PredefinedMenuItem::separator(app)?;
    let menu = Menu::with_items(
        app,
        &[
            &status, &pause, &resume, &dashboard, &mode, &separator, &quit,
        ],
    )?;
    TrayIconBuilder::new()
        .icon(
            app.default_window_icon()
                .expect("application icon is required")
                .clone(),
        )
        .tooltip("Ops")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| match event.id.as_ref() {
            "pause" => {
                let state = app.state::<DesktopState>();
                let _ = stop_gateway(&state);
            }
            "resume" => {
                let state = app.state::<DesktopState>();
                let _ = start_gateway(app, &state);
            }
            "dashboard" => show_main(app),
            "mode" => {
                let _ = open_studio_window(app, "/app/#/settings");
            }
            "quit" => {
                let state = app.state::<DesktopState>();
                let _ = stop_gateway(&state);
                app.exit(0);
            }
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                show_main(tray.app_handle());
            }
        })
        .build(app)?;
    Ok(())
}

fn start_notifier(app: AppHandle) {
    std::thread::spawn(move || {
        let url = env::var("OPS_GATEWAY_URL").unwrap_or_else(|_| DEFAULT_GATEWAY_URL.to_string());
        let mut last_decision = String::new();
        let mut last_limit = String::new();
        let mut primed = false;
        loop {
            let status = fetch_json(&url, "/v1/ops/status");
            let decisions = fetch_json(&url, "/v1/ops/decisions?limit=1");
            if let Some(payload) = decisions.as_ref() {
                if let Some(entry) = payload
                    .get("decisions")
                    .and_then(Value::as_array)
                    .and_then(|items| items.first())
                {
                    let request_id = entry
                        .get("request_id")
                        .and_then(Value::as_str)
                        .unwrap_or_default()
                        .to_string();
                    let switches = entry
                        .get("switches")
                        .and_then(Value::as_array)
                        .map(|items| !items.is_empty())
                        .unwrap_or(false);
                    if primed && switches && request_id != last_decision {
                        let model = entry
                            .get("selected")
                            .and_then(|selected| selected.get("model"))
                            .and_then(Value::as_str)
                            .unwrap_or("another model");
                        notify(
                            app.app_handle(),
                            "Ops switched models",
                            &format!("Now using {model}."),
                        );
                    }
                    last_decision = request_id;
                }
            }
            if let Some(payload) = status.as_ref() {
                let quota = payload
                    .get("quota")
                    .and_then(Value::as_array)
                    .cloned()
                    .unwrap_or_default();
                let blocked = quota
                    .iter()
                    .find(|row| row.get("available").and_then(Value::as_bool) == Some(false));
                if let Some(row) = blocked {
                    let scope = format!(
                        "{}/{}",
                        row.get("provider")
                            .and_then(Value::as_str)
                            .unwrap_or("provider"),
                        row.get("model").and_then(Value::as_str).unwrap_or("model")
                    );
                    if primed && scope != last_limit {
                        notify(
                            app.app_handle(),
                            "Ops limit near",
                            &format!("{scope} is currently blocked. Ops will route around it."),
                        );
                    }
                    last_limit = scope;
                } else {
                    last_limit.clear();
                }
            }
            primed = true;
            std::thread::sleep(Duration::from_secs(20));
        }
    });
}

fn notify(app: &AppHandle, title: &str, body: &str) {
    let _ = app.notification().builder().title(title).body(body).show();
}

fn hide_on_close(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let handle = window.clone();
        window.on_window_event(move |event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = handle.hide();
            }
        });
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, argv, _cwd| {
            if let Some(link) = argv.iter().find(|item| item.starts_with("ops://")) {
                handle_deep_link(app, link);
            } else {
                show_main(app);
            }
        }))
        .plugin(tauri_plugin_deep_link::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_autostart::init(
            MacosLauncher::LaunchAgent,
            None,
        ))
        .invoke_handler(tauri::generate_handler![
            gateway_status,
            gateway_snapshot,
            gateway_start,
            gateway_stop,
            open_studio,
            autostart_status,
            set_autostart
        ])
        .setup(|app| {
            app.manage(DesktopState::new());
            setup_tray(app.handle())?;
            hide_on_close(app.handle());
            #[cfg(any(target_os = "linux", windows))]
            {
                let _ = app.deep_link().register_all();
            }
            let deep_link_handle = app.handle().clone();
            app.deep_link().on_open_url(move |event| {
                for url in event.urls() {
                    handle_deep_link(&deep_link_handle, url.as_str());
                }
            });
            let notifier_handle = app.handle().clone();
            start_notifier(notifier_handle);
            let state = app.state::<DesktopState>();
            let _ = start_gateway(app.handle(), &state);
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building Ops desktop");
    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            if let Some(state) = app_handle.try_state::<DesktopState>() {
                let _ = stop_gateway(&state);
            }
        }
    });
}
