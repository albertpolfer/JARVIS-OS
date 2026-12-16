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
