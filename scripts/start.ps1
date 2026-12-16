# Arranca el servicio y abre JARVIS. -Service: solo el servicio, sin ventana.
param([switch]$Service)
. "$PSScriptRoot\common.ps1"
if (-not (Test-Path $Py)) { throw 'Falta instalar JARVIS. Ejecuta scripts\install.ps1.' }
if (-not (Test-Jarvis)) {
    New-Item -ItemType Directory -Force $Data | Out-Null
    Start-Process $Py '-m jarvis serve' -WorkingDirectory "$Root\backend" -WindowStyle Hidden -RedirectStandardError "$Data\jarvis.log" -RedirectStandardOutput "$Data\jarvis.out.log"
    for ($i = 0; $i -lt 60 -and -not (Test-Jarvis); $i++) { Start-Sleep 1 }
    if (-not (Test-Jarvis)) { throw "El servicio no responde. Mira $Data\jarvis.log" }
}
Write-Host "JARVIS en marcha: http://localhost:$Port"
if ($Service) { return }
if (Test-Path "$Root\app\JARVIS.exe") { Start-Process "$Root\app\JARVIS.exe"; return }
$code = (Invoke-Jarvis pair --json | ConvertFrom-Json).code
Start-Process "http://localhost:$Port/#vincular=$code"
