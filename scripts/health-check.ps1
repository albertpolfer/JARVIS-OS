# Comprueba la instalación. Devuelve 1 si falla algo imprescindible.
. "$PSScriptRoot\common.ps1"
$bad = 0
function Line($Ok, $Name, $Fix, [switch]$Optional) {
    if ($Ok) { Write-Host "[ bien ] $Name" -ForegroundColor Green }
    elseif ($Optional) { Write-Host "[ falta ] $Name. $Fix" -ForegroundColor Yellow }
    else { Write-Host "[ error ] $Name. $Fix" -ForegroundColor Red; $script:bad = 1 }
}
Line (Test-Path $Py) 'Entorno de Python' 'Ejecuta install.ps1'
Line (Test-Path "$Root\frontend\dist\index.html") 'Interfaz compilada' 'Ejecuta install.ps1'
Line (Test-Jarvis) 'Servicio en marcha' 'Ejecuta start.ps1'
$net = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
Line (-not ($net | Where-Object { $_.LocalAddress -notin '127.0.0.1', '::1' })) 'Cerrado a la red local' 'Algo escucha hacia fuera en ese puerto'
if (Test-Path "$Data\jarvis.db") {
    $r = & $Py -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('PRAGMA integrity_check').fetchone()[0])" "$Data\jarvis.db"
    Line ($r -eq 'ok') 'Base de datos íntegra' 'Recupera una copia con restore.ps1'
}
$c = "$Root\.tools\claude\node_modules\@anthropic-ai\claude-code\bin\claude.exe"
if (Test-Path $c) { Line (Test-Native { & $c auth status }) 'Sesión de Claude' "Ejecuta: & `"$c`" auth login" -Optional } else { Line $false 'Claude Code' 'Ejecuta install.ps1' -Optional }
Line (Test-Path "$Data\models\supertonic\vocoder.int8.onnx") 'Voz local' 'Ejecuta install-voice.ps1' -Optional
Line (Test-Path "$Data\models\pocket\listo") 'Voz natural' 'Ejecuta install-voice.ps1; mientras, usa la de reserva' -Optional
Line (Test-Native { & $Py -c "from tokenizers import Tokenizer as T; assert hasattr(T, 'enable_truncation') and hasattr(T, 'enable_padding')" }) 'Memoria por significado' 'Ejecuta install-voice.ps1' -Optional
Line (Test-Path "$Root\app\JARVIS.exe") 'Aplicación de Windows' 'Ejecuta build-desktop.ps1' -Optional
$ts = "$env:ProgramFiles\Tailscale\tailscale.exe"
Line ((Test-Path $ts) -and ((cmd /c "`"$ts`" serve status 2>nul") -match "$Port")) 'Acceso desde el iPhone' 'Ejecuta remote-access.ps1' -Optional
$last = Get-ChildItem "$Data\backups\*.zip" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1
Line ($last -and $last.LastWriteTime -gt (Get-Date).AddDays(-7)) 'Copia de seguridad de esta semana' 'Ejecuta backup.ps1' -Optional
exit $bad
