// Aplicación de Windows: arranca el servicio local si hace falta y deja a JARVIS flotando sobre las demás ventanas.
// La flotante está siempre; el centro de control (la ventana grande) solo se crea si se pide. La lógica está en el servicio.
#![windows_subsystem = "windows"]

use std::{
    io::{Read, Write},
    net::{SocketAddr, TcpStream},
    os::windows::process::CommandExt,
    path::{Path, PathBuf},
    process::{Child, Command},
    sync::{
        atomic::{AtomicBool, Ordering},
        Mutex,
    },
    time::{Duration, Instant},
};
use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    webview::NewWindowResponse,
    AppHandle, Manager, PhysicalPosition, PhysicalSize, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent,
};
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};

const NO_WINDOW: u32 = 0x0800_0000;
const ORB: f64 = 84.0; // lado de la ventana recogida, en píxeles lógicos
const AGENT: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36 JarvisDesktop/2.0";
// «Hey Jarvis» abre la conversación sin un clic previo: el audio tiene que poder sonar.
const ARGS: &str = "--autoplay-policy=no-user-gesture-required --disable-features=msWebOOUI,msPdfOOUI";

/// El mismo puerto que usan el servicio y los scripts.
fn port() -> u16 {
    std::env::var("JARVIS_PORT").ok().and_then(|p| p.parse().ok()).unwrap_or(8787)
}

/// El servicio, solo si lo ha arrancado esta ventana.
struct Server(Mutex<Option<Child>>);

/// Dónde está la esfera (su centro), para que no se mueva al abrir y cerrar el panel.
struct Orb {
    at: Mutex<Option<(f64, f64)>>,
    dragging: AtomicBool,
}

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
    let base = format!("http://localhost:{}/?flota", port());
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

fn orb_file(app: &AppHandle) -> Option<PathBuf> {
    Some(app.path().app_local_data_dir().ok()?.join("flota.json"))
}

/// Coloca la flotante con `w`×`h` píxeles lógicos sin mover la esfera y sin salirse de la pantalla.
/// Devuelve en qué esquina queda la esfera: "abajo derecha", "arriba izquierda"…
fn place(win: &WebviewWindow, w: f64, h: f64) -> tauri::Result<String> {
    let app = win.app_handle();
    let orb = app.state::<Orb>();
    let mut at = orb.at.lock().unwrap();
    let screens = win.available_monitors()?;
    let inside = |p: &(f64, f64)| screens.iter().find(|m| {
        let a = m.work_area();
        p.0 >= a.position.x as f64 && p.1 >= a.position.y as f64 && p.0 <= a.position.x as f64 + a.size.width as f64 && p.1 <= a.position.y as f64 + a.size.height as f64
    });
    // Si la pantalla donde estaba ya no existe, vuelve a la principal.
    let found = at.as_ref().and_then(inside).cloned();
    let known = found.is_some();
    let Some(m) = found.or(win.primary_monitor()?).or(screens.first().cloned()) else { return Ok("abajo derecha".into()) };
    let (a, k) = (m.work_area(), m.scale_factor());
    let (x0, y0, x1, y1) = (a.position.x as f64, a.position.y as f64, a.position.x as f64 + a.size.width as f64, a.position.y as f64 + a.size.height as f64);
    let half = ORB * k / 2.0;
    let mut c = if known { at.unwrap() } else { (x1 - half - 18.0 * k, y1 - half - 18.0 * k) };
    c = (c.0.clamp(x0 + half, x1 - half), c.1.clamp(y0 + half, y1 - half));
    *at = Some(c);
    let (pw, ph) = ((w * k).min(x1 - x0), (h * k).min(y1 - y0));
    let (right, down) = (c.0 > (x0 + x1) / 2.0, c.1 > (y0 + y1) / 2.0);
    let x = if right { c.0 + half - pw } else { c.0 - half }.clamp(x0, x1 - pw);
    let y = if down { c.1 + half - ph } else { c.1 - half }.clamp(y0, y1 - ph);
    win.set_size(PhysicalSize::new(pw.round() as u32, ph.round() as u32))?;
    win.set_position(PhysicalPosition::new(x.round() as i32, y.round() as i32))?;
    Ok(format!("{} {}", if down { "abajo" } else { "arriba" }, if right { "derecha" } else { "izquierda" }))
}

#[tauri::command]
async fn talla(window: WebviewWindow, w: f64, h: f64) -> Result<String, String> {
    if !(w.is_finite() && h.is_finite()) {
        return Err("medida".into());
    }
    place(&window, w.clamp(ORB, 520.0), h.clamp(ORB, 900.0)).map_err(|e| e.to_string())
}

#[tauri::command]
async fn arrastra(window: WebviewWindow) -> Result<(), String> {
    window.state::<Orb>().dragging.store(true, Ordering::Relaxed);
    window.start_dragging().map_err(|e| e.to_string())
}

/// Solo con el panel abierto se queda con el teclado: pulsar la esfera no te saca de lo que escribes.
#[tauri::command]
async fn foco(window: WebviewWindow, on: bool) -> Result<(), String> {
    window.set_focusable(on).map_err(|e| e.to_string())?;
    if on { window.set_focus().map_err(|e| e.to_string()) } else { Ok(()) }
}

#[tauri::command]
async fn abre(app: AppHandle, ir: Option<String>) {
    let ir = ir.filter(|s| s.len() < 20 && s.chars().all(|c| c.is_ascii_lowercase()));
    show(&app, ir)
}

/// La ventana solo navega dentro de JARVIS; los enlaces externos se abren en el navegador.
fn window<'a>(app: &'a AppHandle, label: &str, url: WebviewUrl) -> WebviewWindowBuilder<'a, tauri::Wry, AppHandle> {
    WebviewWindowBuilder::new(app, label, url)
        .title("JARVIS")
        .user_agent(AGENT)
        .additional_browser_args(ARGS)
        .on_navigation(|u| u.scheme() == "tauri" || matches!(u.host_str(), Some("tauri.localhost")) || (u.host_str() == Some("localhost") && u.port() == Some(port())))
        .on_new_window(|u, _| {
            if matches!(u.scheme(), "https" | "http") {
                let _ = Command::new("rundll32").args(["url.dll,FileProtocolHandler", u.as_str()]).spawn();
            }
            NewWindowResponse::Deny
        })
}

/// El centro de control. Se crea la primera vez que hace falta: mientras tanto no gasta memoria.
fn show(app: &AppHandle, ir: Option<String>) {
    let app = app.clone();
    std::thread::spawn(move || {
        let w = match app.get_webview_window("main") {
            Some(w) => {
                if let Some(v) = ir {
                    let _ = w.eval(format!("location.hash={}", serde_json::json!(v)));
                }
                w
            }
            None => {
                let u = format!("http://localhost:{}/#{}", port(), ir.unwrap_or_else(|| "inicio".into()));
                match window(&app, "main", WebviewUrl::External(u.parse().expect("dirección fija")))
                    .inner_size(1360.0, 860.0)
                    .min_inner_size(380.0, 560.0)
                    .background_color(tauri::window::Color(3, 9, 18, 255))
                    .build()
                {
                    Ok(w) => w,
                    Err(_) => return,
                }
            }
        };
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
    });
}

/// Le dice a la flotante que hable, escriba o se asome.
fn tell(app: &AppHandle, what: &str) {
    if let Some(w) = app.get_webview_window("flota") {
        let _ = w.show();
        let _ = w.eval(format!("window.jarvis&&window.jarvis({})", serde_json::json!(what)));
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
    let talk = Shortcut::new(Some(Modifiers::CONTROL | Modifiers::ALT), Code::KeyJ);
    let write = Shortcut::new(Some(Modifiers::CONTROL | Modifiers::ALT), Code::KeyK);
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, args, _| {
            // «Hey Jarvis» también pasa por aquí: basta con que la flotante esté a la vista.
            if args.iter().any(|a| a == "--centro") { show(app, None) } else { tell(app, "asoma") }
        }))
        .plugin(tauri_plugin_global_shortcut::Builder::new().with_handler(move |app, s, e| {
            if e.state() == ShortcutState::Pressed {
                tell(app, if *s == talk { "habla" } else { "escribe" })
            }
        }).build())
        .manage(Server(Mutex::new(None)))
        .manage(Orb { at: Mutex::new(None), dragging: AtomicBool::new(false) })
        .invoke_handler(tauri::generate_handler![talla, arrastra, abre, foco])
        .setup(move |app| {
            let h = app.handle().clone();
            *app.state::<Orb>().at.lock().unwrap() = orb_file(&h).and_then(|f| std::fs::read(f).ok()).and_then(|b| serde_json::from_slice(&b).ok());
            let w = window(&h, "flota", WebviewUrl::App("index.html".into()))
                .inner_size(ORB, ORB)
                .decorations(false)
                .transparent(true)
                .shadow(false)
                .always_on_top(true)
                .skip_taskbar(true)
                .resizable(false)
                .maximizable(false)
                .focused(false)
                .focusable(false)
                .visible(false)
                .build()?;
            place(&w, ORB, ORB)?;
            w.show()?;
            for s in [talk, write] {
                let _ = app.global_shortcut().register(s); // si otro programa ya usa el atajo, se sigue sin él
            }
            std::thread::spawn(move || match boot(&h) {
                Ok(u) => {
                    let _ = w.navigate(u.parse().expect("dirección fija"));
                }
                Err(e) => {
                    let _ = place(&w, 380.0, 200.0);
                    let _ = w.eval(format!("document.body.className='mal';document.getElementById('m').textContent={}", serde_json::json!(e)));
                }
            });
            let item = |id: &str, t: &str| MenuItem::with_id(app, id, t, true, None::<&str>);
            let (a, b, c, d) = (item("habla", "Hablar\tCtrl+Alt+J")?, item("escribe", "Escribir\tCtrl+Alt+K")?, item("centro", "Centro de control")?, item("quit", "Salir")?);
            TrayIconBuilder::new()
                .icon(app.default_window_icon().expect("icono incluido").clone())
                .tooltip("JARVIS")
                .menu(&Menu::with_items(app, &[&a, &b, &c, &d])?)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, e| match e.id().as_ref() {
                    "quit" => quit(app),
                    "centro" => show(app, None),
                    x => tell(app, x),
                })
                .on_tray_icon_event(|t, e| {
                    if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = e {
                        tell(t.app_handle(), "escribe")
                    }
                })
                .build(app)?;
            Ok(())
        })
        .on_window_event(|w, e| match e {
            WindowEvent::CloseRequested { api, .. } => {
                api.prevent_close(); // cerrar solo esconde; para salir, menú de la bandeja
                if w.label() == "main" {
                    let _ = w.hide();
                }
            }
            // Solo cuenta lo que mueve Albert: al abrir el panel, la ventana también se mueve.
            WindowEvent::Moved(p) if w.label() == "flota" => {
                let o = w.state::<Orb>();
                if o.dragging.load(Ordering::Relaxed) {
                    let (Ok(s), Ok(k)) = (w.outer_size(), w.scale_factor()) else { return };
                    if (s.width as f64) < ORB * k + 4.0 {
                        *o.at.lock().unwrap() = Some((p.x as f64 + s.width as f64 / 2.0, p.y as f64 + s.height as f64 / 2.0));
                    }
                }
            }
            _ => {}
        })
        .build(tauri::generate_context!())
        .expect("no se ha podido abrir JARVIS")
        .run(|app, e| {
            if let tauri::RunEvent::Exit = e {
                if let (Some(f), Some(c)) = (orb_file(app), *app.state::<Orb>().at.lock().unwrap()) {
                    let _ = std::fs::write(f, serde_json::json!([c.0, c.1]).to_string());
                }
            }
        });
}
