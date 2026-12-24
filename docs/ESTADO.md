# Estado

Versión 2.0, a 24/12/2026. Instalada en el PC de casa: Windows 11, i5-12400F, 32 GB, GTX 1660 Ti.

## Probado en ese PC

- **Instalación** sobre la 1.x, con copia previa, y todas las pruebas automáticas.
- **Conversación con Claude real:** la hora, al instante; con Claude, la primera palabra entre 0,6 y 3 s (5,6 s la primera vez).
- **Voz con audio sintético:** empieza a contestar 1,5 s después de que acabes de hablar. «Silencio» lo calla en menos de 1 s y «deja de escuchar» deja el oído apagado.
- **Tres trabajos a la vez** hasta el final, con aviso conjunto, mientras seguía contestando. Pausar, seguir y cancelar.
- **Memoria:** recuerda un dato después de parar y arrancar.
- **Ventana:** sin marco, transparente, siempre encima o no, mover, cambiar de tamaño (por la API de Windows, no con el ratón), recordar su sitio, esfera y centro de control. En la esquina vacía que se comprobó, el clic pasa a lo de detrás.
- **Consumo en reposo:** servicio, de 730 a 1020 MB y 1-2 % de un núcleo; ventana, unos 120 MB y 11 % de un núcleo.

## Probado solo con pruebas automáticas o simulado

- La espera de «Jarvis» con un micrófono simulado, y que el audio se cierra de verdad.
- El filtro que impide subir claves o publicar en un repositorio público.
- El paso automático a un modelo local.
- Volver a vincular la ventana si pierde su sesión.

## Sin probar

- Tu voz por el micrófono real, el ruido de la sala y el eco de los altavoces.
- Arrastrar y estirar con el ratón, y los atajos Ctrl+Alt+J y Ctrl+Alt+K.
- La primera subida real de recuerdos a MegaMind. El acceso a GitHub sí funciona.
- Órdenes largas que manejen programas ajenos, correo o agenda con esta versión.
- iPhone real y Tailscale.

## Límites

- **Modelo local:** la conexión con LM Studio y Ollama está hecha, pero en ese PC no hay ningún modelo descargado. Sin uno, si Claude no está disponible solo quedan las respuestas locales.
- **Deshacer** cubre archivos. No deshace correos enviados, instalaciones ni ajustes de Windows.
- **Gasto:** cada trabajo en paralelo y cada resumen de conversación usan tu plan de Claude.
- **iPhone:** funciona como web por Tailscale. iOS no permite llamarlo por su nombre ni trabajar en segundo plano.
- La voz usa el procesador, no la gráfica.
- La base de datos no va cifrada y la aplicación no está firmada.

# Antes de la 2.0

## Versión 3 (17/12/2026)
- **Cerebro único** (`mind.py`): una sesión de Claude por conversación, igual para voz y texto, con acceso a Gmail, Microsoft 365 (lectura), Drive, chats de Claude Code, tus notas y la web.
- **Permisos** (`gate.py`, `psast.py`, `door.py`): PowerShell se analiza con el analizador del propio PowerShell; solo mirar pasa sin preguntar, y lo demás pregunta con una frase clara. Lo delicado se confirma solo en pantalla.
- **Trabajos y deshacer** (`work.py`, `undo.py`): cada encargo sobre un proyecto hace copia antes y se puede deshacer con «deshaz lo último».
- **Automejora** (`improve.py`, `docs/PROMPT-MEJORA.md`): trabaja en una copia, pasa pruebas, pide tu sí, se instala y vuelve atrás sola si no arranca. Probada de principio a fin y quitándola.
- **Ventana flotante**: esfera de 84 px siempre encima; clic para hablar, botón derecho para escribir, Ctrl+Alt+J y Ctrl+Alt+K. Al hablar no enseña transcripción.
- **Voz**: oído FastConformer en español (un tercio menos de fallos), respuesta en unos 1,7 s, se calla en menos de 1 s.
- **Consumo en reposo** (medido 17/12): unos 1,0 GB de RAM entre servicio y ventana, y unos 5 % de un núcleo; la esfera dibuja 4 imágenes por segundo cuando no pasa nada.
- **Sin probar**: micrófono y altavoz reales, eco con altavoces, agenda/Teams/borradores con Claude real, iPhone, Tailscale, PC de casa.
Ver `docs/HOJA-DE-RUTA.md` para lo que falta.
