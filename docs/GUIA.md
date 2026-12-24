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
- «¿Qué puedes hacer?» te enseña ejemplos de todo

Lo demás lo razona Claude: comparar, redactar, investigar con fuentes, trabajar en un proyecto.

## Hablarle

| Di | Qué pasa |
|---|---|
| «Jarvis» | Te atiende: una pregunta, y unos segundos por si sigues |
| «Jarvis, escúchame» | Abre una conversación. Hablas sin repetir su nombre |
| «Jarvis, silencio» | Se calla al momento. Lo que estuviera haciendo sigue |
| «Jarvis, deja de escuchar» | Cierra el micrófono de verdad. También vale «quiero que dejes de escucharme» o «desconéctate» |
| «¿Qué estás haciendo?», «cancela esa tarea», «sigue en segundo plano» | Contesta al momento, aunque esté ocupado |
| «Continúa», «¿por dónde íbamos?» | Retoma lo que dejó a medias |
| «Habla más bajo», «más despacio» | Cambia su voz, no el volumen de Windows |
| «No me molestes», «ten más iniciativa» | Cambia cuánto habla sin que le preguntes |

**Para volver a encenderlo** no vale la voz, porque ya no oye nada: pulsa el micrófono (en la ventana o en la barra del panel), usa Ctrl+Alt+J o escríbele.

El botón del micrófono enseña lo mismo en tres estados: **apagado** (tachado, rojo), **a la espera** de su nombre y **en conversación**.
A la espera, el audio se analiza en el PC y no se guarda ni sale. Si lo apagas, sigue apagado al reiniciar.

- **Interrúmpele** cuando quieras: baja la voz en cuanto empiezas y se calla al entenderte.
- **Pídele otra cosa mientras trabaja:** contesta a lo nuevo y te cuenta lo anterior cuando lo tenga.
- **Permisos de palabra:** si pregunta «¿Lo hago?», contesta «sí, adelante» o «no». Lo más delicado se confirma solo en la pantalla.
- **Voces:** hay nueve naturales que funcionan en el PC, sin cuenta ni coste. Si una falla, habla la de reserva.
- **Hacer caso solo a tu voz** (Ajustes > Voz, apagado de serie): lees tres frases y desde entonces ignora otras voces. Filtra bastante, pero no es una cerradura: las órdenes muy cortas pasan siempre, una voz parecida puede pasar, y nunca sirve para dar permisos. La huella se queda en el PC y se borra ahí mismo.
- **Verlo en vez de oírlo:** pídele una comparación, una evolución o cómo se conecta algo y lo dibuja: gráfico, esquema, línea de tiempo o pasos animados. Se queda a la vista aunque apagues el micrófono, hasta que lo quites o pasen tres minutos; en la conversación queda guardado.
- En Ajustes > Voz eliges voz, velocidad, micrófono, cuánto te atiende tras «Jarvis» y cuánto silencio aguanta una conversación.

## La ventana flotante

La cara muestra lo que pasa de verdad: escucha, piensa, trabaja, habla (mueve la boca con el audio que suena), se alegra, duda o avisa.

- **Mover:** arrastra la cara. **Tamaño:** arrastra una esquina. Recuerda las dos cosas.
- Al pasar el ratón salen los botones: consumo del equipo, siempre encima, centro de control y versión pequeña (esfera).
- Los paneles aparecen cuando hacen falta: permisos, trabajos, respuesta larga, avisos.
- Los clics en la parte transparente pasan a lo que haya detrás.
- Atajos: Ctrl+Alt+J para hablar, Ctrl+Alt+K para escribir.

## Varias cosas a la vez

«Jarvis, revisa mi ordenador, investiga cómo mejorar mi proyecto y organiza las descargas» se reparte entre especialistas (Sistema, Desarrollo, Investigación, Automatización, Memoria y Seguridad) que trabajan a la vez mientras seguís hablando.

- «¿Cómo van los trabajos?», «pausa la investigación», «sigue con ella», «cancela lo de Descargas», «primero el ordenador».
- En **Centro** ves la cola, el avance y lo programado.
- Van tres a la vez; se cambia en Ajustes > Autonomía. Si falta memoria en el PC, los nuevos esperan.

## Cuánto habla por su cuenta

En Ajustes > Trato:

| Nivel | Qué dice sin que le preguntes |
|---|---|
| Silencio | Solo tus recordatorios y los permisos que necesite |
| Discreto | Además, si algo va mal |
| Normal | Además, el parte de la mañana, los encargos terminados y los fallos que se repiten |
| Con iniciativa | Además, mira tu agenda de Outlook cada mañana para avisarte antes de las reuniones, el cierre del día, lo que quedó a medias, un descanso, y se ofrece a hacer solo lo que le pides a menudo |

De 23 a 8 no interrumpe; las horas se cambian ahí. Cada aviso se da una vez. Solo gasta plan mirar la agenda: una consulta por la mañana, de lunes a viernes, y nada más que con el último nivel.

## Permisos

En Ajustes > Autonomía eliges cuánto hace sin preguntar. Viene en **alta**:

- **Lo hace y lo apunta:** mirar, órdenes habituales, archivos, programas, procesos y dependencias de proyectos.
- **Pregunta:** borrados grandes, seguridad y administrador, enviar o publicar, sistemas de clientes, instalar programas (configurable).
- **Nunca:** leer credenciales o debilitar la seguridad de Windows.

Al dar un permiso puedes marcar que lo recuerde. Los recordados están en Ajustes y se retiran ahí.
«Deshaz lo último» recupera archivos movidos, cambiados o enviados a la papelera por él. No deshace un correo enviado, un programa instalado ni un ajuste de Windows.

## Memoria y MegaMind

- Recuerda lo que le dices, y al acabar cada conversación guarda un resumen y lo que conviene recordar: gustos, datos, proyectos y bromas vuestras. Se apaga en Ajustes > Carácter.
- **Memoria** se ve como un mapa de estrellas: cuanto más cerca dos recuerdos, más se parecen. Hay también vista de lista. Ahí ves, corriges o borras cada recuerdo y vuelves a versiones anteriores. **Recuperar** devuelve lo borrado.
- Cada día se guarda sola una copia de seguridad en `data\backups`.
- Todo vive en el PC. Una copia legible va a MegaMind, carpeta `12 - Memoria JARVIS`, que se sincroniza con GitHub. Lo que parezca una clave no se copia.

### Volver a la versión anterior

Ensayado el 24/12/2026 con la 2.1.0, en unos 35 segundos. Desde PowerShell, en `F:\JARVIS-OS`:

```powershell
.\scripts\stop.ps1
.\.tools\git\cmd\git.exe checkout b765162
.\.venv\Scripts\python.exe -m pip install -r data\vuelta-2.1.0\paquetes-b765162.txt
.\scripts\install.ps1 -NoVoice -NoDesktop
Copy-Item data\vuelta-2.1.0\JARVIS-b765162.exe app\JARVIS.exe -Force
.\scripts\start.ps1
```

Eso conserva tus datos de ahora, aunque el ensayo se hizo devolviéndolos también a los de la copia. Para eso, antes de arrancar: `.\scripts\restore.ps1 -File data\vuelta-2.1.0\jarvis-20261224-163133.zip`. Los que haya se apartan en `data\antes-de-restaurar-…`, no se borran.

Para subir otra vez: `stop.ps1`, `git checkout main`, `update.ps1` y `start.ps1`.

## Carácter y cerebro

- Ajustes > Carácter: cuánto te vacila y cómo te llama.
- Ajustes > Cerebro: Claude con tu plan o un modelo de este PC (LM Studio u Ollama). En «Automático» pasa al del PC si Claude no está disponible. Necesitas tener uno descargado y cargado; el carácter y los permisos son los mismos.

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

**Límites del iPhone:** llamarle por su nombre no funciona en el móvil y la app no trabaja en segundo plano; los avisos sí llegan.
Con el PC apagado te lo dice arriba, ves lo último y lo que escribas espera a que vuelva, pero JARVIS no contesta ni puede tocar el PC.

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
