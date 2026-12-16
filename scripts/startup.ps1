# Arranque con Windows para tu usuario, con un acceso directo en Inicio. -On lo activa y -Off lo quita.
param([switch]$On, [switch]$Off)
. "$PSScriptRoot\common.ps1"
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'JARVIS.lnk'
if ($On) {
    $s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
    $s.TargetPath = 'powershell.exe'
    $s.Arguments = "-NoProfile -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File `"$PSScriptRoot\start.ps1`" -Service"
    $s.WorkingDirectory = $Root
    $s.Save()
} elseif ($Off -and (Test-Path $lnk)) { Remove-Item $lnk }
Write-Host "Arranque con Windows: $(if (Test-Path $lnk) { 'activado' } else { 'desactivado' })"
