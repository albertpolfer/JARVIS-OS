"""El equipo de JARVIS: especialistas que trabajan a la vez, cada uno con su sesión, mientras la conversación sigue.

Aquí se decide quién empieza y cuándo (cola, prioridad, dependencias, carpeta libre y memoria del PC). Lo que hace cada uno está en work.py.
Los encargos de conversación no pasan por esta cola: hablar con JARVIS nunca espera a que acabe un trabajo.
"""
import asyncio
from dataclasses import dataclass

import psutil
from sqlalchemy import select

from . import db, events, notify, orchestrator
from .tools import ToolError

CLAUDE = "Read,Glob,Grep,Write,Edit,PowerShell,WebSearch,WebFetch,ToolSearch,Task"
RUNNING = ("pending", "planning", "running", "awaiting_approval")
FULL = 93               # con más memoria ocupada que esto, no se empieza nada nuevo


@dataclass(frozen=True)
class Role:
    name: str
    role: str
    brief: str
    tools: str = CLAUDE
    hide: tuple[str, ...] = ()
    look: bool = False      # solo mira: lo que cambiaría algo se deniega sin preguntar


ROLES = {
    "system": Role("Sistema", "el equipo: diagnóstico, rendimiento, programas, servicios, limpieza",
                   "Eres el especialista en el sistema. Mira primero (procesos, discos, arranque, eventos, servicios, temperaturas si las hay), quédate con lo que de verdad importa y distingue síntoma de causa. Arregla lo que sea seguro y reversible; lo demás, propónlo con su efecto."),
    "developer": Role("Desarrollo", "programar y arreglar proyectos, Git, Docker, Python, Node",
                      "Eres el especialista en código. Entiende el proyecto antes de tocar, cambia lo mínimo, prueba de verdad y deja el árbol limpio."),
    "research": Role("Investigación", "buscar en internet, comparar, contrastar y resumir",
                     "Eres el especialista en investigar. Contrasta cada dato importante en más de una fuente fiable y reciente, separa hechos de opiniones, di de cuándo es cada cosa y qué no has podido confirmar. Termina con una recomendación clara y los enlaces que la sostienen. No cambias nada en el PC salvo el documento que te pidan.",
                     "Read,Glob,Grep,Write,WebSearch,WebFetch,ToolSearch,Task", ("screen.act", "files.batch", "pc.window")),
    "automation": Role("Automatización", "ordenar archivos, tareas repetitivas, webs que hay que manejar, programar cosas",
                       "Eres el especialista en automatizar. Antes de mover nada, mira qué hay y decide un orden sencillo que Albert entendería sin explicación. Mueve, renombra y manda a la papelera con files_batch, de una vez y con sentido; no borres nada que no sea claramente basura y di qué has dejado sin tocar."),
    "memory": Role("Memoria", "encontrar y ordenar lo que Albert ha hablado, apuntado o decidido",
                   "Eres el especialista en la memoria. Busca en las notas, los chats y los recuerdos con palabras distintas, contrasta fechas y di qué es reciente y qué puede estar pasado. Si te piden guardar, sigue las normas del vault.",
                   "Read,Glob,Grep,Write,Edit,ToolSearch", ("screen.act",)),
    "security": Role("Seguridad", "revisar antivirus, cortafuegos, accesos, permisos y riesgos; solo mira",
                     "Eres el especialista en seguridad. Solo miras: no cambias nada. Revisa antivirus, cortafuegos, actualizaciones, arranque, puertos, cuentas y programas sospechosos. Ordena lo que encuentres por gravedad real, sin alarmismo, y di el arreglo exacto de cada cosa.",
                     "Read,Glob,Grep,PowerShell,WebSearch,ToolSearch,Task", ("screen.act", "files.batch", "memory.learn", "pc.window"), look=True),
}
_halt: dict[str, str] = {}      # encargos que se están parando a propósito: «paused»
_again = False


def _row(s, id_):
    return s.get(db.Job, id_), s.get(db.Task, id_)


def show(j):
    return {k: v for k, v in j.dict().items() if k in ("task_id", "kind", "cwd", "project", "undone", "role", "priority", "plan", "needs", "progress", "step", "parent")}


def report(task_id, progress=None, step=None):
    """Por dónde va un trabajo. Lo dice él mismo o se deduce de lo que está usando."""
    with db.session() as s:
        j = s.get(db.Job, task_id)
        if not j:
            return
        if progress is not None:
            j.progress = max(j.progress, min(99, int(progress)))
        if step:
            j.step = step[:200]
    events.emit("job", show(j))


def pump():
    """Pone en marcha lo que toque. Se puede llamar cuando sea: si no hay sitio, no hace nada."""
    global _again
    limit = db.get_setting("parallel")
    with db.session() as s:
        live = s.execute(select(db.Job.cwd, db.Job.project).join(db.Task, db.Task.id == db.Job.task_id).where(db.Task.status.in_(RUNNING))).all()
        rows = s.execute(select(db.Job, db.Task).join(db.Task, db.Task.id == db.Job.task_id).where(db.Task.status == "queued").order_by(db.Job.priority.desc(), db.Task.created)).all()
        states = {i: (st, t) for i, st, t in s.execute(select(db.Task.id, db.Task.status, db.Task.title).where(db.Task.id.in_([n for j, _ in rows for n in j.needs or []])))}
    room, taken = limit - len(live), {c for c, p in live if p}
    for j, t in rows:
        need = [states.get(n) for n in j.needs or []]
        if bad := next((x for x in need if x and x[0] in ("failed", "cancelled")), None):
            orchestrator._finish(t, "cancelled", f"No lo he empezado: necesitaba «{bad[1]}» y no ha salido.")
            after(t.id)
            continue
        if any(x and x[0] != "completed" for x in need) or j.project and j.cwd in taken:
            continue
        # Lo urgente entra aunque esté todo ocupado, pero solo uno por encima del límite.
        if room < (0 if j.priority == 3 else 1):
            continue
        if live and psutil.virtual_memory().percent > FULL:
            if not _again:
                _again = True
                asyncio.get_running_loop().call_later(20, _retry)
            return
        room -= 1
        live.append((j.cwd, j.project))
        if j.project:
            taken.add(j.cwd)
        orchestrator._set(t.id, status="pending")
        orchestrator.start(t.id)


def _retry():
    global _again
    _again = False
    pump()


def after(task_id):
    """Al terminar un trabajo: se cuenta donde se pidió y empieza el siguiente."""
    with db.session() as s:
        j, t = _row(s, task_id)
        if not j or t.status not in ("completed", "failed", "cancelled"):
            return
        mates = s.execute(select(db.Task.status).join(db.Job, db.Job.task_id == db.Task.id).where(db.Job.plan == j.plan)).scalars().all() if j.plan else []
        if t.status == "completed":
            j.progress = 100
    events.emit("job", show(j))
    if j.parent and t.status != "cancelled":
        good, text = t.status == "completed", t.result or ""
        orchestrator.add_message(j.parent, "assistant", (f"**{t.title}** · {ROLES[j.role].name if j.role in ROLES else 'Trabajo'}\n\n" if good else f"**{t.title}** no ha salido bien.\n\n") + (text if len(text) < 2500 else text[:2500].rsplit("\n", 1)[0] + "\n\n…el resto, en el encargo."),
                                 {"type": "job", "task_id": t.id, "status": t.status}, False, t.id)
        from . import mind
        if m := mind.minds.get(j.parent):
            m.notes.append(f"Ha terminado {'bien' if good else 'mal'} el encargo «{t.title}». Albert ya ve el resultado en pantalla: {text[:1500]}")
    if mates and all(x in ("completed", "failed", "cancelled") for x in mates):
        ok = sum(x == "completed" for x in mates)
        notify.send(f"{'Todo listo' if ok == len(mates) else 'Encargos terminados'}: {ok} de {len(mates)}", "Han terminado los encargos que pediste juntos.", "info" if ok == len(mates) else "warning")
        events.emit("plan.done", {"plan": j.plan, "ok": ok, "total": len(mates), "parent": j.parent})
    pump()


def _pick(id_, states):
    with db.session() as s:
        q = select(db.Task).join(db.Job, db.Job.task_id == db.Task.id).where(db.Task.status.in_(states)).order_by(db.Task.created.desc())
        if id_ and id_ != "todos":
            q = q.where(db.Task.id == id_)
        rows = s.scalars(q).all()
    return rows if id_ == "todos" else rows[:1]


def stop(id_=None):
    rows = _pick(id_, (*RUNNING, "queued", "paused"))
    for t in rows:
        if not orchestrator.cancel(t.id):       # todavía no había empezado
            orchestrator._finish(t, "cancelled", "Encargo cancelado antes de empezar." if t.status == "queued" else "Encargo cancelado.")
            after(t.id)
    return rows


def pause(id_=None):
    """Lo deja a medias. La sesión se guarda: al seguir, continúa donde estaba."""
    rows = [t for t in _pick(id_, (*RUNNING, "queued")) if orchestrator.kind(t.id) == "work"]
    for t in rows:
        if t.id in orchestrator._running:
            _halt[t.id] = "paused"
            orchestrator.cancel(t.id)
        else:
            orchestrator._set(t.id, status="paused")
    return rows


def resume(id_=None):
    rows = _pick(id_, ("paused",))
    for t in rows:
        orchestrator._set(t.id, status="queued")
        orchestrator.log(t.id, "Sigo con ello.")
    pump()
    return rows


def prioritize(id_, priority):
    rows = _pick(id_, (*RUNNING, "queued", "paused"))
    for t in rows:
        with db.session() as s:
            j = s.get(db.Job, t.id)
            j.priority = priority
        events.emit("job", show(j))
    pump()
    return rows


def halted(task_id):
    """¿Lo ha parado Albert para seguir luego?"""
    return _halt.pop(task_id, None)


def recover(t):
    """Tras un reinicio. Un trabajo cortado sigue solo una vez, comprobando antes qué quedó hecho; a la segunda, se da por fallido."""
    with db.session() as s:
        j = s.get(db.Job, t.id)
        if not j or j.kind != "work":
            return False
        if t.status == "queued":
            return True
        if j.tries or not j.session and t.status != "pending":
            return False
        j.tries += 1
        s.get(db.Task, t.id).status = "queued"
    orchestrator.log(t.id, "JARVIS se ha reiniciado. Retomo el trabajo donde estaba.")
    return True


def plan(items, origin="JARVIS", parent=None):
    """Varios encargos pedidos de una vez. `after` son posiciones (desde 1) de los que tienen que acabar antes."""
    from . import work
    for i, x in enumerate(items):
        if any(n < 1 or n > len(items) or n == i + 1 for n in x.after):
            raise ToolError("«after» son los números de otros encargos de esta misma lista, empezando por 1.")
    seen: set = set()
    while len(seen) < len(items):       # ningún encargo puede esperarse a sí mismo
        ready = {i + 1 for i, x in enumerate(items) if i + 1 not in seen and set(x.after) <= seen}
        if not ready:
            raise ToolError("Los encargos se esperan unos a otros en círculo.")
        seen |= ready
    where = [work.place(x.project, x.chat) for x in items]      # si un proyecto no existe, no se empieza ninguno
    group, ids = db.new_id(), [db.new_id() for _ in items]
    for i, (x, w) in enumerate(zip(items, where)):
        work.launch(x.goal, chat=x.chat, origin=origin, title=x.title, role=x.role, priority=x.priority, plan=group, needs=[ids[n - 1] for n in x.after], parent=parent, id_=ids[i], where=w, go=False)
    pump()
    return ids
