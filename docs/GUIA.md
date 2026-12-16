# Guía de uso

## Instalar en el PC de casa

Necesitas Windows 11, unos 12 GB libres y conexión. No hace falta ser administrador, salvo que Windows lo pida al instalar Git, Node o Python.

1. Copia la carpeta del proyecto a `F:\JARVIS-OS`, sin `.venv`, `.tools`, `node_modules`, `app` ni `data`. Con Git es más limpio: `git clone`.
2. Abre PowerShell en esa carpeta y ejecuta:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

3. Si al final lo pide, inicia sesión en Claude con el comando que muestra. Se abre el navegador.
4. Arranca:

```powershell
.\scripts\start.ps1
```

Opciones de `install.ps1`: `-NoVoice`, `-NoDesktop` y `-Startup` (arrancar con Windows).

## El día a día

| Quiero | Orden |
|---|---|
| Arrancar | `scripts\start.ps1` |
| Parar | `scripts\stop.ps1` |
| Reiniciar | `stop.ps1` y luego `start.ps1` |
| Actualizar (hace copia antes) | `scripts\update.ps1` |
| Copia de seguridad | `scripts\backup.ps1 -Destination D:\Copias` |
| Recuperar una copia | `scripts\restore.ps1 -File ruta.zip` |
| Comprobar que todo va bien | `scripts\health-check.ps1` |
| Arrancar con Windows, o dejar de hacerlo | `scripts\startup.ps1 -On` / `-Off` |
| Vincular un dispositivo | `scripts\pair.ps1`, o Ajustes > Vincular otro dispositivo |

Cerrar la ventana la deja en la bandeja del sistema. Para salir del todo: clic derecho en el icono > Salir.

## Qué puedes pedirle

Esto se resuelve en el PC, al momento y sin gastar tu plan:

- «¿Cómo va el PC?», «¿qué programas consumen más memoria?», «errores recientes»
- «Recuérdame mañana a las 9 llamar a Gerard», «apunta una tarea: revisar el contrato»
- «Recuerda que…», «¿qué sabes de…?», «busca el archivo presupuesto»
- «¿Cuánto es 12 por 12?», «abre calculadora»

Lo demás lo razona Claude: comparar, redactar, investigar con fuentes, trabajar en un proyecto.
Para hablar con un agente concreto: `@research`, `@developer`, `@systems`, `@personal`, `@project`, `@guardian`, `@analyst`.

## Permisos

- **Sin preguntar:** leer, buscar, calcular, apuntar tareas y recordatorios.
- **Pregunta:** escribir archivos, commits, scripts, abrir programas, trabajos de código. Puedes dar permiso permanente a cada una en Ajustes.
- **Pregunta siempre:** borrar, subir a un remoto, tocar servicios de Windows.
- **Datos privados:** pregunta antes de enviar a Claude el contenido de un archivo o de tu memoria.

El permiso vale una vez, para ese contenido exacto, y caduca a los 30 minutos.
JARVIS solo ve las carpetas que añadas en Ajustes > Carpetas autorizadas, y nunca archivos que parezcan guardar claves.

## Conversar

Pulsa **Conversar** (o Ctrl+Espacio) y habla con normalidad. No hay que pulsar nada más: JARVIS sabe cuándo terminas una frase.

- **Interrúmpele** cuando quieras. Baja la voz en cuanto empiezas y se calla al entenderte. «Para» o «espera» lo callan sin más.
- **Internet y tu PC:** pregúntale por el tiempo, noticias, un archivo, qué gasta memoria… Busca él y te lo cuenta.
- **Permisos de palabra:** si pregunta «¿Lo hago?», contesta «sí, adelante» o «no». Lo más delicado se confirma solo en la pantalla.
- **Tus archivos:** la primera vez de cada conversación te pide permiso para que Claude los lea. Antes, añade tus carpetas en Ajustes.
- **Trabajos largos:** «encarga una comparativa de…». Sigue en segundo plano mientras habláis y te avisa al acabar.
- **Para terminar:** «adiós, Jarvis», el botón, o 90 segundos de silencio. Entonces se cierra el micrófono.

**«Hey Jarvis»:** actívalo en Ajustes > Voz y deja abierto el micrófono del PC. Abre la conversación aunque la ventana esté en la bandeja. Se apaga al reiniciar.

En Ajustes > Voz hay diez voces, cinco de hombre y cinco de mujer, y la velocidad.
Tu voz se procesa en el PC y no se guarda; a Claude solo le llega el texto. Conversar gasta tu plan igual que escribir.

## iPhone

Necesitas Tailscale: una red privada entre tus dispositivos, gratis para uso personal. JARVIS no se publica en Internet.

1. En el PC, instala Tailscale e inicia sesión:

```powershell
winget install Tailscale.Tailscale
```

2. Instala **Tailscale** desde la App Store y entra con la misma cuenta.
3. En el PC, con JARVIS en marcha:

```powershell
.\scripts\remote-access.ps1
```

   Si Tailscale pide activar HTTPS, abre el enlace que muestra, acéptalo y repite.
4. En el iPhone abre **Safari** y entra en la dirección `https://…ts.net` que ha salido.
5. Pulsa **Compartir > Añadir a pantalla de inicio**.
6. Abre JARVIS desde el icono nuevo y escribe el código de vinculación. Hazlo ahí y no en Safari: iOS no comparte la sesión entre los dos.
7. Para recibir avisos: Ajustes > Recibir avisos en este dispositivo (iOS 16.4 o posterior).

Para desactivar el acceso: `scripts\remote-access.ps1 -Off`.

**Límites del iPhone:** «Hey Jarvis» no funciona en el móvil y la app no trabaja en segundo plano; los avisos sí llegan.
Con el PC apagado ves lo último y lo que escribas espera, pero JARVIS no contesta.

## Azure y Microsoft 365

Opcional y solo de lectura. Usa una sesión propia, separada de la tuya de `az`.

1. Instala Azure CLI: `winget install Microsoft.AzureCLI`
2. Escribe el identificador del tenant en Ajustes.
3. Inicia sesión con una cuenta que **solo tenga permisos de lectura** (Reader en Azure, Global Reader en Entra):

```powershell
$env:AZURE_CONFIG_DIR = "F:\JARVIS-OS\data\azure"; az login --tenant ID_DEL_TENANT
```

No uses cuentas de administrador de clientes. Las consultas disponibles son una lista cerrada; JARVIS no puede cambiar nada en Azure.

## Tus datos

Todo está en `data\`: `jarvis.db`, `memory\` (tu memoria en Markdown) y `workspace\`.
Al borrar una conversación desaparece también de los encargos y avisos, pero sigue en las copias de seguridad que ya existieran.
En Ajustes puedes elegir cuántos días se conservan.
