# Recupera una copia. Los datos actuales no se borran: se apartan en una carpeta con la fecha.
param([Parameter(Mandatory)][string]$File)
. "$PSScriptRoot\common.ps1"
$File = (Resolve-Path $File).Path
if (Test-Jarvis) { throw 'Para JARVIS antes: scripts\stop.ps1' }
$tmp = "$Data\restore-tmp"; $old = "$Data\antes-de-restaurar-$(Get-Date -f yyyyMMdd-HHmmss)"
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
Expand-Archive $File $tmp
if (-not (Test-Path "$tmp\jarvis.db")) { Remove-Item $tmp -Recurse -Force; throw 'Ese archivo no es una copia de JARVIS.' }
New-Item -ItemType Directory $old | Out-Null
foreach ($n in 'jarvis.db', 'jarvis.db-wal', 'jarvis.db-shm', 'memory', 'workspace', 'scripts') {
    if (Test-Path "$Data\$n") { Move-Item "$Data\$n" $old }
    if (Test-Path "$tmp\$n") { Move-Item "$tmp\$n" $Data }
}
Remove-Item $tmp -Recurse -Force
Write-Host "Copia recuperada. Lo anterior está en $old"
