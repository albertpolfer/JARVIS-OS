<# Acceso desde el iPhone con Tailscale Serve: HTTPS y solo para los dispositivos de tu red privada.
   Nunca usa Funnel, que lo publicaría en Internet. -Off lo desactiva. #>
param([switch]$Off)
. "$PSScriptRoot\common.ps1"
$ts = (Get-Command tailscale -ErrorAction SilentlyContinue).Source
if (-not $ts -and (Test-Path "$env:ProgramFiles\Tailscale\tailscale.exe")) { $ts = "$env:ProgramFiles\Tailscale\tailscale.exe" }
if (-not $ts) { Write-Host "Falta Tailscale. Instálalo, inicia sesión con tu cuenta y repite:`n  winget install Tailscale.Tailscale"; exit 1 }
if ($Off) { & $ts serve --https=443 off; Write-Host 'Acceso remoto desactivado.'; return }
$st = & $ts status --json | ConvertFrom-Json
if ($st.BackendState -ne 'Running') { Write-Host 'Abre Tailscale e inicia sesión. Después repite este script.'; exit 1 }
$dns = $st.Self.DNSName.TrimEnd('.')
if (-not (Test-Jarvis)) { throw 'Arranca JARVIS antes: scripts\start.ps1' }
Invoke-Jarvis allow-host $dns
& $ts serve --bg --https=443 "http://127.0.0.1:$Port"
if ($LASTEXITCODE) { Write-Host 'Si Tailscale pide activar HTTPS, abre el enlace que muestra, acéptalo y repite.'; exit 1 }
& $ts serve status
Write-Host "`nEn el iPhone, con Tailscale activado, abre https://$dns y usa este código:"
Invoke-Jarvis pair
