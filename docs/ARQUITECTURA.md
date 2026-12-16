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
    V[Conversación de voz<br>Zipformer, Silero, Supertonic]
    S[Programador<br>y vigilancia]
  end
  C[Claude Code<br>con tu plan]
  W --> A
  N --> A
  I -- Tailscale Serve, HTTPS --> A
  A --> O --> R --> T --> B
  O -- un paso cada vez --> C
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

## Recorrido de una conversación de voz

1. El dispositivo envía el micrófono a `/ws/voice` en trozos de 80 ms, con cancelación de eco.
2. `voice.Ear` detecta la voz y transcribe mientras se habla. Con 0,4 s de silencio cierra la frase; si queda a medias, espera hasta 1,3 s.
3. `live.Talk` responde en local si puede. Si no, pregunta a una sesión de Claude Code que sigue abierta toda la charla (`--input-format stream-json`).
4. Cada frase se sintetiza y se envía en cuanto está completa, sin esperar al resto.
5. Si Albert habla encima, baja el volumen, se para el audio y se interrumpe a Claude, que recibe hasta dónde se le oyó.

Claude usa las herramientas del PC por `/mcp`. Esa puerta exige una clave nueva en cada conversación, rechaza navegadores y pasa por `tools.execute`.
En voz Claude tiene búsqueda web, pero no puede abrir direcciones arbitrarias: así un texto malicioso no puede sacar datos privados por una URL.

## Módulos

| Archivo en `backend/jarvis` | Qué hace |
|---|---|
| `main.py`, `auth.py` | API, sesión de cada dispositivo, cabeceras de seguridad |
| `orchestrator.py`, `agents.py`, `router.py` | Encargos, agentes e intenciones locales |
| `providers/claude.py` | Única conexión con Claude. Otro modelo se añade con `status()` y `ask()` |
| `tools/` | Herramientas. Una nueva es una función con `@tool` y un esquema Pydantic |
| `memory.py`, `db.py`, `events.py` | Memoria, datos y sincronización |
| `live.py`, `voice.py` | Conversación, oído, habla y «Hey Jarvis» |
| `scheduler.py`, `notify.py` | Programación y avisos |

Los agentes no son procesos: cada uno es un papel con instrucciones y una lista cerrada de herramientas.

## Seguridad

- El servicio solo escucha en `127.0.0.1`. Desde fuera se entra por Tailscale Serve, nunca por Funnel.
- Cada dispositivo se vincula con un código de un solo uso. La sesión va en una cookie HttpOnly y SameSite=Strict; en la base solo está su hash. Se revoca en Ajustes.
- Se comprueban `Host` y `Origin`, y la web lleva una CSP estricta.
- No hay ninguna herramienta que ejecute un comando libre. Las consultas de PowerShell y Azure son constantes; los programas se lanzan sin shell.
- El permiso queda atado al hash de los datos y, en los scripts, también al contenido del archivo.
- Las rutas se resuelven antes de comprobarlas, así que un enlace no permite salir de la carpeta.
- Claude se lanza con `--restricted`, sin servidores MCP, sin ajustes externos y sin saltarse permisos. Se eliminan las variables `ANTHROPIC_*` y `CLAUDE*`: una clave de API tendría prioridad sobre el plan y generaría cobros.
- Un trabajo de código puede leer y editar en su carpeta, pero no ejecutar comandos.
- La web cargada en la app de Windows no tiene ningún permiso nativo.

**Lo que no cubre:** quien tenga acceso a tu usuario de Windows puede leer `data\`, que no va cifrada (usa BitLocker). Un commit ejecuta los hooks del repositorio: autoriza solo carpetas de confianza.

## Desarrollo

```powershell
cd backend; ..\.venv\Scripts\python.exe -m pytest -q
```

`JARVIS_DATA` y `JARVIS_PORT` permiten usar otra carpeta de datos y otro puerto.
