# Copia de la base de datos, la memoria y los archivos de trabajo. Guarda las 14 últimas.
param([string]$Destination = '')
. "$PSScriptRoot\common.ps1"
if ($Destination) { Invoke-Jarvis backup --dest $Destination } else { Invoke-Jarvis backup }
