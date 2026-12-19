# Mejoras

## 19/12/2026 · Voz inteligible y menos tokens

**Causa de la voz ininteligible (medida).** La primera frase de cada respuesta se sintetizaba con 2 pasos para salir antes (`live.py`). Se midió con la voz sintetizada devuelta al oído FastConformer (8 frases típicas, voz 8, velocidad 1,0):

| Pasos | Fallos de palabra (frases largas) | Frases cortas | Tiempo de síntesis / duración |
|---|---|---|---|
| 2 | 24 % | 29 % | 0,11 |
| 3 | 11 % | 21 % | 0,14 |
| 4 | 5 % | 12 % | 0,16 |
| 8 | 4 % | – | 0,27 |

Con 2 pasos, a velocidad 1,1, llegó al 26–32 % en dos voces. Las frases cortas empeoran en todos los casos, y el primer trozo se cortaba en la primera coma pasados 12 caracteres («Vale, Albert,»).

**Cambios**
- `live.py`: todas las frases con 4 pasos; el primer trozo solo se corta en una coma pasados 24 caracteres.
- `mind.py`: personalidad de mayordomo con buen rollo; reconstruye frases mal dictadas y confirma con pregunta cerrada; menos contexto inicial (memoria 40→20 notas de 200 caracteres, reglas del vault 6000→4000, historial 12→8 mensajes de 600).
- `tests/test_voz.py`: protege el corte de frases.

**Medida de tokens:** no hay medida antes/después; solo se ha recortado el tamaño del contexto inicial. Falta medirlo con Claude real.

**Sin probar:** no se ha probado en Windows ni con micrófono ni altavoz reales (esta sesión corrió en Linux; el servicio entero solo arranca en Windows). Las pruebas de `backend/tests` no se pudieron ejecutar. Piper es_ES (davefx, sharvard, carlfm) no se pudo probar con sherpa-onnx 2.0.4: no genera sin frontend de fonemas.

**Sigue mal / siguiente:** voz más natural (probar otro modelo en español de España), medir tokens por turno, probar el eco con altavoces.

## 19/12/2026 · Voz online natural (Edge TTS) con reserva local

Pedido por Albert: probar una voz más natural. Medida (8 frases, devueltas al oído en español): Edge Álvaro 2,6 % de palabras falladas y 0,87 s hasta el primer sonido; Elvira 3,4 % y 0,48 s; local (4 pasos) 5 % y unos 0,3 s.

- `voice.py`: voces `edge-alvaro` (por defecto) y `edge-elvira`, vía `edge-tts` (gratis, sin clave). Si no hay internet o falla, habla la voz local `supertonic-8`. Las voces locales siguen en la lista.
- **Privacidad:** con una voz online, el texto de cada respuesta sale del PC hacia Microsoft. Elegir una voz «(local)» en Ajustes lo evita.
- Velocidad por defecto 1,0. `tests/test_voz.py` cubre la elección y la reserva (4 pruebas pasadas en Linux, sin Windows).
- **No se tocó** `gate.py`, `door.py` ni ningún permiso.
- Sin probar: Windows, altavoz real, latencia desde casa, MP3 en la ventana de Tauri (usa `decodeAudioData`, que lo admite).
