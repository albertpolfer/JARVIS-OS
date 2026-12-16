# Todas las comprobaciones de JARVIS: pruebas, interfaz. Sirve también en una copia de trabajo.
$ErrorActionPreference = 'Stop'
$here = Split-Path $PSScriptRoot
$py = "$here\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "$here\..\..\.venv\Scripts\python.exe" }
$env:PYTHONUTF8 = '1'
Push-Location "$here\backend"
try { & $py -m pytest -q -p no:cacheprovider; if ($LASTEXITCODE) { throw 'Las pruebas fallan.' } } finally { Pop-Location }
Push-Location "$here\frontend"
try { & npm.cmd run build; if ($LASTEXITCODE) { throw 'La interfaz no compila.' } } finally { Pop-Location }
Write-Host 'Todo bien.'
