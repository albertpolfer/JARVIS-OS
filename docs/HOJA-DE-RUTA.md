# Hoja de ruta de JARVIS (histórica: lo pendiente al día está en ESTADO.md)

Escrita el 17/12/2026 tras revisar proyectos parecidos. Sirve para que cualquier sesión (o JARVIS al mejorarse) retome sin repetir la búsqueda.

## Qué se revisó y qué se decidió

| Proyecto | Licencia | Decisión |
|---|---|---|
| isair/jarvis (asistente local, Ollama + Whisper) | Sin licencia de software: gratis solo para uso personal | No se usa su código. Ideas: redactar datos sensibles antes del modelo (ya hecho en `recall.clean`), transcripción rodante de lo hablado cerca, modelo rápido aparte para enrutar |
| Dodaios (agentes de código, Apache-2.0) | Apache-2.0 | No se instala: ejecuta agentes con acceso completo. Idea aprovechada: no dar por buena una tarea si, tras pasar las pruebas, se vuelve a editar código, y vigilar pruebas debilitadas (`improve.py` ya lo hace) |
| Windows-MCP (CursorTouch, MIT) | MIT | No se instala. Haría lo mismo que `tools/desktop.py` pero saltándose `gate.py`: perderíamos permisos, auditoría y marcha atrás |
| Plugins de la tienda (memoria, Desktop Commander, etc.) | Varias | No encajan: son servicios externos o ejecutores sin nuestros permisos, y la memoria ya vive en el PC |

Criterio: se reutilizan ideas y datos; no se enchufa nada que ejecute órdenes sin pasar por `gate.py`.

## Hecho
Un solo cerebro con memoria, chats, correo y proyectos; permisos por análisis de PowerShell; trabajos con copia y deshacer; automejora con pruebas, instalación y vuelta atrás; ventana flotante; oído en español; voz más rápida.

## Pendiente, por orden
1. Ronda real con Claude (consume plan): agenda, Teams, borrador de Gmail, nota en Obsidian, escribir en el Bloc de notas, banco (debe negarse). Guion: `p4.py` del scratchpad de la sesión del 16/12.
2. Micrófono y altavoz reales; el eco con altavoces sigue sin probarse.
3. Pruebas de `danger()` y `find_app` en `tools/desktop.py`.
4. Si pregunto la hora mientras espera un permiso, se cancela ese permiso (ya anotado por la automejora).
5. Evaluar un modelo pequeño aparte para enrutar frases sencillas sin Claude.
6. Tailscale, iPhone, PC de casa (`scripts/install.ps1`), Azure en solo lectura: los hace Albert.
