<# Instala JARVIS en esta carpeta, sin permisos de administrador.
   .\install.ps1                 instalación completa con voz y aplicación de Windows
   .\install.ps1 -NoVoice        sin voz (ahorra unos 800 MB)
   .\install.ps1 -NoDesktop      sin compilar la aplicación
   .\install.ps1 -Startup        arranca con Windows #>
param([switch]$NoVoice, [switch]$NoDesktop, [switch]$Startup)
. "$PSScriptRoot\common.ps1"
Write-Host "Instalando JARVIS en $Root"
if (Test-Jarvis) { throw 'JARVIS está en marcha. Ejecuta antes scripts\stop.ps1.' }

function Need($Cmd, $Id, $Name) {
    if (Get-Command $Cmd -ErrorAction SilentlyContinue) { return }
    Write-Host "- Instalo $Name con winget"
    winget install --id $Id -e --accept-source-agreements --accept-package-agreements
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
    if (-not (Get-Command $Cmd -ErrorAction SilentlyContinue)) { throw "Instala $Name, abre otra ventana y repite." }
}
if (-not (Test-Native { git --version })) { & "$PSScriptRoot\install-git.ps1"; $env:Path = "$Root\.tools\git\cmd;$env:Path" }
Need node OpenJS.NodeJS.LTS Node.js
if (-not (Test-Path $Py)) {
    Need py Python.Python.3.12 'Python 3.12'
    $v = foreach ($x in '3.12', '3.13') { if (Test-Native { & py "-$x" -c 'print(1)' }) { $x; break } }
    if (-not $v) { winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements; $v = '3.12' }
    Invoke-Checked 'Creo el entorno de Python' { & py "-$v" -m venv "$Root\.venv" }
}
Invoke-Checked 'Dependencias del servicio' { & $Py -m pip install -q --disable-pip-version-check -c "$Root\backend\constraints.txt" -r "$Root\backend\requirements.txt" -r "$Root\backend\requirements-dev.txt" }
Push-Location "$Root\frontend"
try {
    Invoke-Checked 'Dependencias de la interfaz' { & npm.cmd ci --no-fund --no-audit --loglevel=error }
    Invoke-Checked 'Compilo la interfaz' { & npm.cmd run build --silent }
} finally { Pop-Location }
if (-not (Test-Path "$Root\.tools\claude\node_modules\@anthropic-ai\claude-code")) {
    New-Item -ItemType Directory -Force "$Root\.tools\claude" | Out-Null
    Invoke-Checked 'Claude Code oficial, solo para este proyecto' { & npm.cmd install --prefix "$Root\.tools\claude" '@anthropic-ai/claude-code' --no-fund --no-audit --loglevel=error }
}
if (-not $NoVoice) { & "$PSScriptRoot\install-voice.ps1" }
if (-not $NoDesktop) { & "$PSScriptRoot\build-desktop.ps1" }
if ($Startup) { & "$PSScriptRoot\startup.ps1" -On }
Write-Host "`nListo. Abre JARVIS con scripts\start.ps1"
$claude = "$Root\.tools\claude\node_modules\@anthropic-ai\claude-code\bin\claude.exe"
if (-not (Test-Native { & $claude auth status })) { Write-Host "Falta un paso tuyo: inicia sesión en Claude con`n  & `"$claude`" auth login" }
