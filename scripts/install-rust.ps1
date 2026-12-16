# Compilador de la aplicación, dentro de .tools y sin administrador. Comprueba las huellas publicadas.
. "$PSScriptRoot\common.ps1"
[Net.ServicePointManager]::SecurityProtocol = 'Tls12'
$ProgressPreference = 'SilentlyContinue'
$t = "$Root\.tools"; $dl = "$t\dl"
New-Item -ItemType Directory -Force $dl | Out-Null
function Get-Verified($Url, $File) {
    Invoke-WebRequest $Url -OutFile $File -UseBasicParsing
    Invoke-WebRequest "$Url.sha256" -OutFile "$File.sha256" -UseBasicParsing
    $want = ((Get-Content "$File.sha256" -Raw).Trim() -split '\s+')[0]
    if ((Get-FileHash $File -Algorithm SHA256).Hash -ne $want) { Remove-Item $File; throw "La huella de $Url no coincide." }
}
Write-Host '- Descargo Rust'
Get-Verified 'https://static.rust-lang.org/rustup/dist/x86_64-pc-windows-gnu/rustup-init.exe' "$dl\rustup-init.exe"
$env:RUSTUP_HOME = "$t\rustup"; $env:CARGO_HOME = "$t\cargo"
Invoke-Checked 'Instalo Rust' { & "$dl\rustup-init.exe" -y -q --no-modify-path --default-host x86_64-pc-windows-gnu --default-toolchain stable --profile minimal }
if (-not (Test-Path "$t\mingw64\bin\windres.exe")) {
    Write-Host '- Descargo el enlazador (unos 250 MB)'
    $v = '16.2.0posix-23.1.3-14.0.0-ucrt-r3'
    Get-Verified "https://github.com/brechtsanders/winlibs_mingw/releases/download/$v/winlibs-x86_64-posix-seh-gcc-16.2.0-mingw-w64ucrt-14.0.0-r3.zip" "$dl\mingw.zip"
    & "$env:SystemRoot\System32\tar.exe" -xf "$dl\mingw.zip" -C $t
    if ($LASTEXITCODE) { throw 'No he podido descomprimir el enlazador.' }
}
Remove-Item $dl -Recurse -Force
