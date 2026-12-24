# Git propio de JARVIS, dentro de .tools y sin administrador. Solo hace falta si el de Windows no está o está dañado.
. "$PSScriptRoot\common.ps1"
[Net.ServicePointManager]::SecurityProtocol = 'Tls12'
$ProgressPreference = 'SilentlyContinue'
$t = "$Root\.tools"
$rel = Invoke-RestMethod 'https://api.github.com/repos/git-for-windows/git/releases/latest' -Headers @{ 'User-Agent' = 'jarvis-setup' }
$a = $rel.assets | Where-Object { $_.name -match '^MinGit-[\d.]+-64-bit\.zip$' } | Select-Object -First 1
if (-not $a -or $a.digest -notmatch '^sha256:([0-9a-f]{64})$') { throw 'No encuentro Git portátil con huella publicada.' }
$want = $Matches[1]
New-Item -ItemType Directory -Force "$t\dl" | Out-Null
$zip = "$t\dl\$($a.name)"
Write-Host "- Descargo $($a.name)"
Invoke-WebRequest $a.browser_download_url -OutFile $zip -UseBasicParsing
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $want) { Remove-Item $zip; throw 'La huella de Git no coincide. No lo instalo.' }
$new = "$t\git-nuevo"
if (Test-Path $new) { Remove-Item $new -Recurse -Force }
Expand-Archive $zip $new
if (Test-Path "$t\git") { Remove-Item "$t\git" -Recurse -Force }
Move-Item $new "$t\git"
Remove-Item $zip
Write-Host "- Git propio listo: $(& "$t\git\cmd\git.exe" --version)"
