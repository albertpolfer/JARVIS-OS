# Cierra la ventana y el servicio de esta carpeta, y nada más.
. "$PSScriptRoot\common.ps1"
Get-Process JARVIS -ErrorAction SilentlyContinue | Where-Object Path -eq "$Root\app\JARVIS.exe" | Stop-Process -Force
$p = Get-JarvisProcess
if (-not $p) { Write-Host 'El servicio ya estaba parado.'; return }
# El python del entorno virtual es un lanzador: se cierra también su proceso padre si es el nuestro.
$up = Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)"
taskkill.exe /F /T /PID $p.ProcessId | Out-Null
if ($up -and $up.CommandLine -match '-m jarvis serve') { Stop-Process -Id $up.ProcessId -Force -ErrorAction SilentlyContinue }
Remove-Item "$Data\jarvis.pid" -ErrorAction SilentlyContinue
Write-Host 'JARVIS parado. Lo guardado está a salvo.'
