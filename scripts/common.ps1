# Funciones compartidas. Todo queda dentro de la carpeta del proyecto.
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot
$Py = "$Root\.venv\Scripts\python.exe"
$Port = if ($env:JARVIS_PORT) { [int]$env:JARVIS_PORT } else { 8787 }
$Data = if ($env:JARVIS_DATA) { $env:JARVIS_DATA } else { "$Root\data" }
$env:PYTHONUTF8 = '1'
if (Test-Path "$Root\.tools\git\cmd\git.exe") { $env:Path = "$Root\.tools\git\cmd;$env:Path" }      # Git propio, si el del sistema falla

function Invoke-Checked([string]$What, [scriptblock]$Do) {
    Write-Host "- $What"
    & $Do
    if ($LASTEXITCODE) { throw "Ha fallado: $What (código $LASTEXITCODE)" }
}
function Test-Native([scriptblock]$Do) {
    # PowerShell 5 convierte en error cualquier texto de aviso de un programa: aquí solo cuenta su código de salida.
    $ErrorActionPreference = 'Continue'
    & $Do *> $null
    $LASTEXITCODE -eq 0
}
function Invoke-Jarvis {
    Push-Location "$Root\backend"
    try { & $Py -m jarvis @args; if ($LASTEXITCODE) { throw "JARVIS ha devuelto un error ($LASTEXITCODE)." } } finally { Pop-Location }
}
function Test-Jarvis {
    # Con «localhost», Windows prueba antes IPv6 y pierde 2 s: el servicio solo escucha en 127.0.0.1.
    try { (Invoke-RestMethod "http://127.0.0.1:$Port/api/health" -TimeoutSec 3).app -eq 'jarvis' } catch { $false }
}
function Get-JarvisProcess {
    # Solo devuelve el proceso si de verdad es el servicio de esta carpeta.
    $f = "$Data\jarvis.pid"
    if (-not (Test-Path $f)) { return }
    $p = Get-CimInstance Win32_Process -Filter "ProcessId=$([int](Get-Content $f))"
    if ($p -and $p.CommandLine -match '-m jarvis serve') { $p }
}
