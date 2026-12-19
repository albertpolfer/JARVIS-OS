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
