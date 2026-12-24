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

## 19/12/2026 · Navegador propio y menos preguntas

Pedido por Albert: que sepa manejar el navegador y las aplicaciones, y que no pregunte por cualquier cosa.

**Navegador** (`tools/browser.py`): `browser_go`, `browser_read`, `browser_click`, `browser_type`, `browser_close`. Edge con un perfil aparte (`data/browser`, sin tus sesiones ni contraseñas). Devuelve el texto de la página y una lista numerada de lo que se puede pulsar.
- Mirar es libre; pulsar y escribir preguntan, salvo que se pongan en `auto_supervised`.
- Solo https público: no abre archivos, `localhost` ni la red de casa. Nunca escribe en campos de contraseña.
- Si en el turno se ha leído algo de fuera (correo, web), abrir una web nueva se confirma.
- Probado en Linux con Chromium sin interfaz y una página local: abrir, escribir, bloquear contraseña, pulsar un enlace. `tests/test_navegador.py` (17 pruebas del navegador y la voz, pasadas en Linux).
- Aplicaciones: ya existían `pc_open`, `pc_window`, `screen_see` y `screen_act`; no se han cambiado.

**Menos preguntas** (toca `gate.py` y `door.py`, que son zona protegida; Albert lo pidió expresamente):
- Más webs de documentación de confianza (Python, Node, React, Tauri, FastAPI, Microsoft, Playwright…). La consulta larga o desconocida sigue preguntando; comprobado con `gate.judge`.
- El «sí» a escribir en una carpeta se recuerda 30 días (máximo 50), no solo durante la conversación. Solo carpetas (`escribir:`), nunca lo que exige confirmación en pantalla.
- Siguen igual: borrar, instalar, enviar, credenciales, órdenes delicadas, sistemas de clientes.

**Sin probar:** Edge real en Windows (`channel="msedge"`), la ventana del navegador en pantalla, el dictado de nombres de botones, y las pruebas de `backend/tests` completas (solo corren en Windows).

## 19/12/2026 · JARVIS — Neural Interface (rediseño visual)

Copia de seguridad: rama `backup/pre-neural-interface` y etiqueta local `pre-neural-interface` (la etiqueta no se pudo subir; estado anterior intacto). Rama de trabajo: `ui/neural-interface`. Backend, integraciones y vistas anteriores sin cambios.

- **Núcleo** (`NeuralCore.tsx`, canvas 2D, sin dependencias nuevas): estados reposo, escucha, pensando, hablando, ejecutando y atención. Al escuchar y al hablar dibuja el **espectro real** del micrófono o del altavoz (48 bandas, `voice.ts` → `level.spectrum`), no una animación aleatoria. Pensando: anillos que convergen y divergen. Ejecutando: arcos giratorios. Atención: pulso ámbar. Paralaje sutil con el ratón. En reposo dibuja 10–20 imágenes por segundo y se pausa con la pestaña oculta.
- **Actividad en directo** (`Activity.tsx`, `store.feed`): cada línea viene de un evento real del backend (paso del encargo, etiqueta de herramienta de Claude, herramienta propia, permiso pendiente, fin). No se inventan pasos.
- **Mission Control** (`Mission.tsx`, pestaña «Misión»): Command Center, Actividad, Automation Center (permisos, encargos, programado), Communications (avisos y consultas de correo/Teams reales), Browser Control (acciones reales del navegador), System Control, Memory. Aparecen cuando son relevantes, se pueden mover, plegar y fijar, y se recuerda la disposición.
- **Ventana flotante:** esfera con el núcleo, tarjeta de cristal, actividad del encargo en curso y modo concentración (oculta los globos; los permisos siguen apareciendo).
- **Tema** (`neural.css`): titanio oscuro, cristal translúcido, cian con acentos violeta.
- La esfera de 24 h con CPU/RAM/disco (`Core.tsx`) se conserva en la pantalla de vinculación.

**Comprobado** con Chromium sin interfaz contra un backend de pruebas con audio sintetizado real: reposo, escucha, pensando, habla (las barras cambian entre fotogramas con el audio), ejecución con pasos reales, permiso pendiente, apertura y movimiento de módulos, persistencia, 1440×900, 1280×800, 1024×640 y móvil 390×844; las vistas Centro y Sistemas siguen funcionando; sin errores de consola.

**No comprobado:** Windows ni la ventana de Tauri reales; consumo de CPU/GPU medido; micrófono real; Browser Control con el navegador de verdad (solo lista acciones, no hay vista previa ni pestañas: el backend no las expone); Communications no tiene bandeja de correo propia, solo avisos y consultas; el modo «Mission Control» es una vista de la app, no una ventana flotante aparte.

## 19/12/2026 · Memoria (megamind) sincronizada con GitHub

`vault_sync.py`: cada 10 minutos y a los 20 segundos de arrancar, si el vault (`Desktop\MegaMind` o el ajuste `vault`) es un repositorio de Git con remoto: guarda lo que haya cambiado en un commit («Notas de JARVIS: n archivos»), trae lo nuevo con `pull --rebase --autostash` y sube lo pendiente.
- Nunca fuerza nada. Si hay un conflicto, deshace el intento, no toca tus notas y avisa (una vez cada 6 horas).
- No sube archivos que parezcan credenciales (las mismas reglas del portero); se quedan en el PC.
- Se apaga poniendo `vault_sync` a `false` en los ajustes.
- Probado en Linux con repositorios locales (`tests/test_vault.py`: subir, no subir `.env`, traer, conflicto sin pérdida, carpeta sin Git). Sin probar: tus credenciales de GitHub en Windows, que Git no pida contraseña en segundo plano (si pide, falla y avisa).

## Escritorio: JARVIS expandido en widgets flotantes

Nueva vista `#escritorio` (`frontend/src/Escritorio.tsx`). Widgets arrastrables (la posición se guarda en el dispositivo; «Recolocar» la restablece): Centro de control (encargos reales), Microsoft 365, reloj, Sistema (anillos con CPU/RAM/disco reales), Aplicaciones rápidas y Actividad reciente (pasos reales del backend), con el núcleo de voz en el centro y la barra de petición abajo.

- **Outlook/Teams**: solo se consulta al pulsar Actualizar (`POST /api/agenda/refresh`, un encargo en segundo plano, solo lectura). Se guarda la última respuesta; si no es un JSON válido o falta un dato, se muestra «—» o nada. Desde la 2.1, con el nivel «Con iniciativa» también se consulta sola una vez por la mañana, de lunes a viernes.
- **Aplicaciones rápidas**: `POST /api/apps/open` con una lista cerrada (Chrome, Outlook, Teams, Spotify, Archivos, Edge) que usa la herramienta `pc.open` existente.
- No se incluyen tiempo ni reproductor de música: el backend no tiene esos datos y no se simulan.
- Verificado en Chromium contra un backend simulado (escritorio y móvil, sin errores de consola). Sin probar en Windows ni con Outlook real.

## Rostro binario, interfaz sin bordes y voz local

- **Rostro de JARVIS** (`frontend/src/NeuralCore.tsx`, datos en `faceData.ts`): cabeza humanoide hecha de ceros y unos, a partir del mapa de brillo de la imagen de referencia. Canvas 2D con atlas de glifos (sin 3D ni shaders: ligero para una GTX 1660 Ti). Capas: caracteres del rostro, acentos violeta, resplandor, ojos, partículas de bits, halo y plataforma holográfica.
- **Estados**: reposo (respira, dígitos lentos), escuchando (ojos más vivos, partículas convergen, ondas del micrófono), pensando (dígitos rápidos, anillos girando, barrido y distorsiones cortas), hablando (brillo y vibración por el espectro real del audio, ojos pulsan, la mandíbula se abre con la energía de la voz), ejecutando (más velocidad, arcos giratorios) y atención (tono ámbar, pulso, ojos más brillantes). Sin visemas no hay sincronía labial real: la boca es una animación abstracta.
- **Icono flotante**: ahora es un medallón con placa oscura y aro cian con borde oscuro, visible sobre fondos claros y oscuros.
- **Interfaz**: «Inicio» pasa a ser el escritorio de widgets sin borde (solo líneas finas y esquinas) repartidos alrededor del rostro, con micrófono y permisos pendientes. El chat anterior es la sección «Chat».
- **Voz**: vuelve a la local (`supertonic-8`) por defecto; una migración única cambia las voces online guardadas. La voz online sigue disponible en Ajustes.
- Copia de seguridad previa: rama `backup/pre-binary-face`.
- Sin probar en Windows/Tauri ni con audio real en el PC de Albert.
