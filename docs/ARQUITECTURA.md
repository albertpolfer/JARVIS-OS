# Arquitectura

```mermaid
flowchart LR
  subgraph D[Dispositivos]
    W[App de Windows<br>Tauri 2]
    N[Navegador]
    I[iPhone<br>PWA]
  end
  subgraph PC[PC, solo 127.0.0.1:8787]
    A[FastAPI<br>REST + WebSocket]
    O[Orquestador]
    R[Intenciones locales]
    T[Herramientas<br>permiso + auditoría]
    B[(SQLite + FTS5<br>Markdown)]
    V[Conversación de voz<br>FastConformer, Silero, Pocket TTS]
    S[Programador<br>y vigilancia]
  end
  C[Claude Code<br>con tu plan]
  W --> A
  N --> A
  I -- Tailscale Serve, HTTPS --> A
  A --> O --> R --> T --> B
  O -- sesión por conversación --> C
  O -. si Claude no está .-> L[LM Studio u Ollama<br>en este PC]
  O --> T
  V --> O
  V -- sesión abierta --> C
  C -- /mcp --> V
  S --> O
```

## Recorrido de un mensaje

1. La interfaz envía `POST /api/ask` con un identificador propio. Si se repite, no se duplica.
2. `router.py` busca una intención local. Si la reconoce, usa la herramienta sin llamar a Claude.
3. Si no, `orchestrator.py` pregunta a Claude. Claude devuelve un JSON: responder, o usar **una** herramienta. No ejecuta nada.
4. `tools.execute` es la única puerta: comprueba que el agente puede usar la herramienta, valida los datos, aplica el permiso, ejecuta y audita.
5. Cada cambio se guarda en un diario numerado y sale por `/ws`. Un dispositivo que vuelve pide solo lo que le falta.

Estados de un encargo: `pending`, `planning`, `running`, `awaiting_approval`, `completed`, `failed`, `cancelled`.
Máximo: 8 pasos, 15 minutos (sin contar la espera de permiso) y 3 encargos a la vez. Tras un reinicio, lo que quedó a medias se marca como fallido; no se repite.

## La conversación (voz y texto)

`mind.py` mantiene una sesión del modelo por conversación, la misma para voz y texto. `persona.py` define el carácter y se envía igual a cualquier modelo.

1. **Espera:** `voice.py` abre el micrófono del PC y busca «Jarvis» con dos oídos: el detector de palabra y la transcripción. Entiende también las órdenes de silencio y de dejar de escuchar.
2. **Estados del micrófono:** `off`, `standby`, `active`. En `off` el flujo de audio está cerrado, no ignorado, y el estado se guarda.
3. **Conversación:** `/ws/voice` recibe trozos de 80 ms. `live.py` separa `Talk` (la charla) de `Turn` (cada petición): una petición nueva no espera a la anterior, que se termina por detrás.
4. **Habla:** la voz (Pocket TTS) suena mientras se genera, a trozos; `decir.py` escribe cifras, siglas y nombres como se leen y `sound.py` deja cada frase al mismo volumen. Va con el gesto que le toca. La boca se mueve con el audio que suena.

Eventos que mueven la cara: `mode`, `mic`, `say`, `job`, `gesture`. No hay estados inventados por la interfaz.

## Trabajos en paralelo

`crew.py` decide quién empieza (prioridad, dependencias, carpeta libre, memoria del PC). `work.py` ejecuta cada trabajo con su propia sesión y su lista de herramientas. Cola, plan y avance están en la base de datos. Tras un reinicio, lo que estaba en cola sigue en cola.

## Módulos

| Archivo en `backend/jarvis` | Qué hace |
|---|---|
| `main.py`, `auth.py` | API, sesión de cada dispositivo, cabeceras de seguridad |
| `router.py`, `mind.py`, `persona.py` | Respuestas locales, sesión con el modelo y carácter |
| `live.py`, `voice.py` | Conversación, oído, habla y micrófono |
| `decir.py`, `sound.py` | Cómo se lee un texto en voz alta y tratamiento del audio |
| `quien.py` | De quién es la voz (opcional). Filtra; no autoriza nada |
| `initiative.py` | Cuándo habla sin que le pregunten |
| `visual.py` | Gráficos y esquemas que acompañan una respuesta |
| `checks.py` | Estado de cada pieza, para Sistemas |
| `crew.py`, `work.py`, `orchestrator.py` | Especialistas, cola, trabajos y encargos |
| `gate.py`, `psast.py`, `door.py` | Qué va sin preguntar, qué se pregunta y qué nunca |
| `undo.py` | Copias previas y marcha atrás |
| `memory.py`, `meaning.py`, `digest.py` | Recuerdos con versiones, búsqueda por significado y resumen al acabar |
| `vault_sync.py` | Copia a MegaMind y sincronización con GitHub |
| `providers/claude.py`, `providers/local.py` | Los modelos. Otro se añade con el mismo contrato |
| `scheduler.py`, `notify.py` | Programación y avisos |

| Carpeta de `frontend/src` | Qué hace |
|---|---|
| `face/` | Rostro de partículas en WebGL2: `rig.ts` los músculos, `live.ts` el estado, `Face.tsx` el dibujo |
| `Escritorio.tsx`, `Anillo.tsx`, `Fondo.tsx`, `Constelacion.tsx` | Inicio, el aro del día y del equipo, el fondo y el mapa de la memoria |
| `Presence.tsx`, `Float.tsx` | Ventana flotante y esfera |
| `store.ts`, `voice.ts`, `mood.ts` | Datos en vivo, audio y ánimo |

`desktop/src-tauri` es la ventana nativa: sin marco, transparente, y deja pasar los clics fuera de las zonas activas.

**iPhone:** la misma web, por Tailscale, contra el mismo servicio. Una app nativa usaría la misma API (`/api`, `/ws`, `/ws/voice`) y la misma vinculación.

## Seguridad

- El servicio solo escucha en `127.0.0.1`. Desde fuera se entra por Tailscale Serve, nunca por Funnel.
- Cada dispositivo se vincula con un código de un solo uso. La sesión va en una cookie HttpOnly y SameSite=Strict; en la base solo está su hash. Se revoca en Ajustes.
- Se comprueban `Host` y `Origin`, y la web lleva una CSP estricta.
- No hay ninguna herramienta que ejecute un comando libre. Las consultas de PowerShell y Azure son constantes; los programas se lanzan sin shell.
- El permiso queda atado al hash de los datos y, en los scripts, también al contenido del archivo.
- Las rutas se resuelven antes de comprobarlas, así que un enlace no permite salir de la carpeta.
- Claude se lanza con `--restricted`, sin servidores MCP, sin ajustes externos y sin saltarse permisos. Se eliminan las variables `ANTHROPIC_*` y `CLAUDE*`: una clave de API tendría prioridad sobre el plan y generaría cobros.
- Un trabajo de código puede leer y editar en su carpeta, pero no ejecutar comandos.
- La web cargada en la app de Windows solo puede mover, medir y fijar su propia ventana.

- Lo que llega de webs, correos o archivos se marca como ajeno durante toda la conversación: desde ahí, aprender algo, abrir webs nuevas o actuar fuera pregunta siempre. Ninguna herramienta cambia ajustes ni permisos.

**Lo que no cubre:** quien tenga acceso a tu usuario de Windows puede leer `data\`, que no va cifrada (usa BitLocker). Un commit ejecuta los hooks del repositorio: autoriza solo carpetas de confianza.

## Modelos y licencias

| Pieza | Origen | Licencia |
|---|---|---|
| Voz natural | Pocket TTS, de Kyutai | CC BY 4.0; voces CC0 o CC BY 4.0 (VCTK y otras, en `voice.py`) |
| Quién habla | 3D-Speaker CAM++, publicado por k2-fsa | Según su autor, Apache 2.0 |

Se descargan con `python -m jarvis voice-models`, sin cuenta. No van en el repositorio.

## Desarrollo

```powershell
cd backend; ..\.venv\Scripts\python.exe -m pytest -q
```

`JARVIS_DATA` y `JARVIS_PORT` permiten usar otra carpeta de datos y otro puerto.
