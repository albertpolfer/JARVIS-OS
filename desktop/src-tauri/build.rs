fn main() {
    // Solo estas órdenes: la flotante usa las de capabilities/flota.json y el centro de control, solo «ventana».
    let m = tauri_build::AppManifest::new().commands(&["talla", "arrastra", "abre", "foco", "modo", "zonas", "encima", "estira", "ventana", "vincula"]);
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(m)).expect("configuración de Tauri");
}
