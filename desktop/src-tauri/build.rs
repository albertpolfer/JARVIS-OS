fn main() {
    // Solo estas órdenes, y solo la ventana flotante (capabilities/flota.json) puede usarlas.
    let m = tauri_build::AppManifest::new().commands(&["talla", "arrastra", "abre", "foco"]);
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(m)).expect("configuración de Tauri");
}
