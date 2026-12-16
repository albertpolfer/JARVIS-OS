# Compila la aplicación de Windows con el compilador del propio proyecto (.tools), sin tocar el sistema.
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot
$t = "$Root\.tools"
if (-not (Test-Path "$t\cargo\bin\cargo.exe")) { & "$PSScriptRoot\install-rust.ps1" }
$env:RUSTUP_HOME = "$t\rustup"; $env:CARGO_HOME = "$t\cargo"; $env:CARGO_TARGET_DIR = "$t\target"
$env:Path = "$t\cargo\bin;$t\mingw64\bin;$env:Path"
cargo build --release --manifest-path "$Root\desktop\src-tauri\Cargo.toml" --features tauri/custom-protocol
if ($LASTEXITCODE) { throw 'La compilación ha fallado.' }
New-Item -ItemType Directory -Force "$Root\app" | Out-Null
Copy-Item "$t\target\release\jarvis-desktop.exe" "$Root\app\JARVIS.exe" -Force
Get-ChildItem "$t\target\release" -Filter WebView2Loader.dll -Recurse | Select-Object -First 1 | Copy-Item -Destination "$Root\app" -Force
Write-Host "Aplicación lista: $Root\app\JARVIS.exe"
