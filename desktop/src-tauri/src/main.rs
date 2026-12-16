// Aplicación de Windows: arranca el servicio local si hace falta, vincula la ventana y vive en la bandeja.
// Toda la lógica está en el servicio; aquí solo hay ventana, bandeja y ciclo de vida.
#![windows_subsystem = "windows"]

use std::{
    io::{Read, Write},
    net::{SocketAddr, TcpStream},
    os::windows::process::CommandExt,
    path::{Path, PathBuf},
    process::{Child, Command},
    sync::Mutex,
    time::{Duration, Instant},
};
use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    AppHandle, Manager, WebviewUrl, WebviewWindowBuilder, WindowEvent,
};

const NO_WINDOW: u32 = 0x0800_0000;

/// El mismo puerto que usan el servicio y los scripts.
fn port() -> u16 {
    std::env::var("JARVIS_PORT").ok().and_then(|p| p.parse().ok()).unwrap_or(8787)
}

/// El servicio, solo si lo ha arrancado esta ventana.
struct Server(Mutex<Option<Child>>);

fn healthy() -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], port()));
    let Ok(mut s) = TcpStream::connect_timeout(&addr, Duration::from_millis(400)) else { return false };
    let _ = s.set_read_timeout(Some(Duration::from_secs(2)));
    let req = format!("GET /api/health HTTP/1.1\r\nHost: localhost:{}\r\nConnection: close\r\n\r\n", port());
    let mut out = String::new();
    s.write_all(req.as_bytes()).is_ok() && s.read_to_string(&mut out).is_ok() && out.contains("\"app\":\"jarvis\"")
}

/// La carpeta de JARVIS: JARVIS_HOME o la primera carpeta superior que contenga el servicio.
fn home() -> Option<PathBuf> {
    let ok = |p: &Path| p.join("backend/jarvis/__main__.py").is_file() && p.join(".venv/Scripts/python.exe").is_file();
    if let Some(p) = std::env::var_os("JARVIS_HOME").map(PathBuf::from).filter(|p| ok(p)) {
        return Some(p);
    }
    let exe = std::env::current_exe().ok()?;
    exe.ancestors().find(|p| ok(p)).map(Path::to_path_buf)
}

fn python(home: &Path) -> Command {
    let mut c = Command::new(home.join(".venv/Scripts/python.exe"));
    c.args(["-m", "jarvis"]).current_dir(home.join("backend")).env("PYTHONUTF8", "1").creation_flags(NO_WINDOW);
    c
}

fn boot(app: &AppHandle) -> Result<String, String> {
    let home = home().ok_or("No encuentro la carpeta de JARVIS. Ejecuta scripts\\install.ps1.")?;
    if !healthy() {
        let child = python(&home).arg("serve").spawn().map_err(|e| format!("No he podido arrancar el servicio: {e}"))?;
        *app.state::<Server>().0.lock().unwrap() = Some(child);
        let t = Instant::now();
        while !healthy() {
            if t.elapsed() > Duration::from_secs(60) {
                return Err("El servicio no responde. Ejecuta scripts\\health-check.ps1.".into());
            }
            std::thread::sleep(Duration::from_millis(300));
        }
    }
    let base = format!("http://localhost:{}/", port());
    let mark = app.path().app_local_data_dir().map_err(|e| e.to_string())?.join("vinculada");
    if mark.exists() {
        return Ok(base);
    }
    // Primer arranque: código de un solo uso creado en este mismo equipo.
    let out = python(&home).args(["pair", "--json"]).output().map_err(|e| e.to_string())?;
    let code: serde_json::Value = serde_json::from_slice(&out.stdout).map_err(|_| "No he podido vincular la ventana.")?;
    if let Some(d) = mark.parent() {
        let _ = std::fs::create_dir_all(d);
    }
    let _ = std::fs::write(&mark, "");
    Ok(format!("{base}#vincular={}", code["code"].as_str().unwrap_or_default()))
}

fn show(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
    }
}

fn quit(app: &AppHandle) {
    if let Some(mut c) = app.state::<Server>().0.lock().unwrap().take() {
        // El python del entorno virtual lanza otro proceso: hay que cerrar el árbol que arrancamos nosotros.
        let _ = Command::new("taskkill").args(["/F", "/T", "/PID", &c.id().to_string()]).creation_flags(NO_WINDOW).status();
        let _ = c.wait();
    }
    app.exit(0);
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| show(app)))
        .manage(Server(Mutex::new(None)))
        .setup(|app| {
            let w = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("JARVIS")
                .inner_size(1360.0, 860.0)
                .min_inner_size(380.0, 560.0)
                .background_color(tauri::window::Color(3, 9, 18, 255))
                .user_agent("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36 JarvisDesktop/1.0")
                // «Hey Jarvis» abre la conversación sin un clic previo: el audio tiene que poder sonar.
                .additional_browser_args("--autoplay-policy=no-user-gesture-required --disable-features=msWebOOUI,msPdfOOUI")
                // La ventana solo navega dentro de JARVIS; los enlaces externos se abren en el navegador.
                .on_navigation(|u| u.scheme() == "tauri" || matches!(u.host_str(), Some("tauri.localhost")) || (u.host_str() == Some("localhost") && u.port() == Some(port())))
                .on_new_window(|u, _| {
                    if matches!(u.scheme(), "https" | "http") {
                        let _ = Command::new("rundll32").args(["url.dll,FileProtocolHandler", u.as_str()]).spawn();
                    }
                    tauri::webview::NewWindowResponse::Deny
                })
                .build()?;
            let h = app.handle().clone();
            std::thread::spawn(move || match boot(&h) {
                Ok(u) => {
                    let _ = w.navigate(u.parse().expect("dirección fija"));
                }
                Err(e) => {
                    let _ = w.eval(format!("document.getElementById('m').textContent={}", serde_json::json!(e)));
                }
            });
            let open = MenuItem::with_id(app, "open", "Abrir JARVIS", true, None::<&str>)?;
            let exit = MenuItem::with_id(app, "quit", "Salir", true, None::<&str>)?;
            TrayIconBuilder::new()
                .icon(app.default_window_icon().expect("icono incluido").clone())
                .tooltip("JARVIS")
                .menu(&Menu::with_items(app, &[&open, &exit])?)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, e| if e.id() == "quit" { quit(app) } else { show(app) })
                .on_tray_icon_event(|t, e| {
                    if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = e {
                        show(t.app_handle())
                    }
                })
                .build(app)?;
            Ok(())
        })
        .on_window_event(|w, e| {
            if let WindowEvent::CloseRequested { api, .. } = e {
                api.prevent_close(); // cerrar la ventana la lleva a la bandeja; para salir, menú de la bandeja
                let _ = w.hide();
            }
        })
        .run(tauri::generate_context!())
        .expect("no se ha podido abrir JARVIS");
}
