# Estado

A 16/12/2026. Probado en un portátil con Windows 11 y 16 GB de RAM, no en el PC de casa.

## Funciona y está probado

- Instalación desde cero en una carpeta limpia, actualización, arranque, parada, copia, recuperación y comprobación de salud.
- Conversación con Claude usando el plan Pro, y respuestas locales sin Claude.
- Encargos con estados, registro, cancelación, tiempo máximo y recuperación tras un reinicio.
- Permisos, auditoría, carpetas autorizadas y bloqueo de archivos con claves.
- Los trabajos de código no pueden salir de su carpeta.
- Memoria, tareas, proyectos, recordatorios, avisos dentro de la app y sincronización entre dispositivos.
- Las siete pantallas en ordenador y en tamaño de iPhone, con Edge.
- Modo sin conexión: se ve lo último y los mensajes se envían solos al volver.
- Conversación de voz continua: transcripción en directo, respuesta en unos 2 segundos, interrupciones, permisos de palabra, búsqueda en internet, consultas al PC y encargos en segundo plano. Probada con voz sintética, Claude real y dentro de la app de Windows.
- App de Windows: arranca el servicio, se vincula sola y se queda en la bandeja.

## Funciona, pero falta probarlo del todo

- **Voz con un micrófono real:** falta probar tu voz, el ruido de la sala y el eco de los altavoces, también con «Hey Jarvis».
- **iPhone:** probado con Edge imitando un iPhone. Falta un iPhone real con Safari.
- **Avisos con la app cerrada:** programados, sin probar el envío a un dispositivo real.
- **Docker:** probado sin Docker en marcha. Falta con contenedores.
- **Límite de uso de Claude:** probado con un límite simulado.
- **PC de casa:** sin instalar todavía. La voz usa el procesador, no la GTX 1660 Ti.

## Espera algo tuyo

- **Acceso desde el iPhone:** tu cuenta de Tailscale. El script está escrito, pero no se ha podido ejecutar hasta el final.
- **Azure y Microsoft 365:** un tenant y una cuenta de solo lectura. Nunca se ha consultado un tenant real.

## No está hecho

- Correo y calendario dentro de JARVIS.
- «Hey Jarvis» y trabajo en segundo plano en el iPhone: iOS no lo permite en una app web.
- Cifrado de la base de datos.
- Instalador firmado. Windows puede avisar al abrir la app por primera vez.
- Varios PC a la vez: hay un solo PC principal.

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
