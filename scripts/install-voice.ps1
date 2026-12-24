# Voz local: oído en directo, voz de JARVIS y «Hey Jarvis». Unos 1,5 GB, con huellas comprobadas.
. "$PSScriptRoot\common.ps1"
Invoke-Checked 'Librerías de voz' { & $Py -m pip install -q --disable-pip-version-check -c "$Root\backend\constraints.txt" -r "$Root\backend\requirements-voice.txt" }
# Para la memoria por significado. Sin sus dependencias: solo hacen falta para descargar modelos por su cuenta, y aquí no se usa.
Invoke-Checked 'Librería de texto' { & $Py -m pip install -q --disable-pip-version-check --no-deps -c "$Root\backend\constraints.txt" tokenizers }
Write-Host '- Modelos de voz y de memoria'
Invoke-Jarvis voice-models
