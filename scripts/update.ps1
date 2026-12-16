# Actualiza JARVIS: copia de seguridad, código, dependencias e interfaz. Vuelve a arrancar si estaba en marcha.
. "$PSScriptRoot\common.ps1"
$was = Test-Jarvis
& "$PSScriptRoot\backup.ps1"
if ($was) { & "$PSScriptRoot\stop.ps1" }
if (git -C $Root remote) { Invoke-Checked 'Descargo cambios' { git -C $Root pull --ff-only } } else { Write-Host '- Sin remoto de Git: uso el código que hay' }
$voice = Test-Path "$Root\.venv\Lib\site-packages\faster_whisper"
& "$PSScriptRoot\install.ps1" -NoVoice:(-not $voice) -NoDesktop:(-not (Test-Path "$Root\app\JARVIS.exe"))
Invoke-Checked 'Actualizo Claude Code' { & npm.cmd update --prefix "$Root\.tools\claude" --no-fund --no-audit --loglevel=error }
if ($was) { & "$PSScriptRoot\start.ps1" }
