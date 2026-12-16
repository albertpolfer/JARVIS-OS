# Voz local: faster-whisper, Piper y openWakeWord. Unos 1,2 GB entre librerías y modelos.
param([ValidateSet('tiny', 'base', 'small', 'medium')]$Stt = 'small', $Voice = 'es_ES-davefx-medium')
. "$PSScriptRoot\common.ps1"
Invoke-Checked 'Librerías de voz' { & $Py -m pip install -q --disable-pip-version-check -r "$Root\backend\requirements-voice.txt" }
Write-Host '- Modelos de voz'
Invoke-Jarvis voice-models --stt $Stt --voice $Voice
