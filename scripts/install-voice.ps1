# Voz local: oído en directo, voz de JARVIS y «Hey Jarvis». Unos 300 MB, con huellas comprobadas.
. "$PSScriptRoot\common.ps1"
Invoke-Checked 'Librerías de voz' { & $Py -m pip install -q --disable-pip-version-check -c "$Root\backend\constraints.txt" -r "$Root\backend\requirements-voice.txt" }
Write-Host '- Modelos de voz'
Invoke-Jarvis voice-models
