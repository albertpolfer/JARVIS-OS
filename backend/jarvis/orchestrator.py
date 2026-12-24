"""Motor central: recibe, entiende, reúne contexto, elige agente, pide permiso, ejecuta, registra y responde."""
import asyncio
import contextlib
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from . import db, events, initiative, memory, notify, router
from .providers import SWITCH, ProviderError, pick
from .tools import REGISTRY, NeedsApproval, ToolError, execute

APPROVAL_SECONDS = 1800
ACTIVE = ("pending", "queued", "planning", "running", "awaiting_approval")
_running: dict[str, asyncio.Task] = {}
_waiting: dict[str, asyncio.Event] = {}
_slots: asyncio.Semaphore | None = None
_closing = False


def bind():
    global _slots, _closing
    _slots, _closing = asyncio.Semaphore(8), False


def _set(task_id, **f):
    with db.session() as s:
        t = s.get(db.Task, task_id)
        for k, v in f.items():
            setattr(t, k, v)
    events.emit("task", t.dict())
    return t


def log(task_id, text, agent="core"):
    with db.session() as s:
        r = db.TaskLog(task_id=task_id, text=text[:2000], agent=agent)
        s.add(r)
        s.flush()
    events.emit("task.log", r.dict())


def add_message(conversation_id, role, text, data=None, private=False, task_id=None):
    with db.session() as s:
        c = s.get(db.Conversation, conversation_id)
        if not c:
            return None
        m = db.Message(conversation_id=conversation_id, role=role, text=text, data=data, private=private, task_id=task_id)
        s.add(m)
        c.updated = db.now()
        if role == "user" and c.title == "Conversación nueva":
            c.title = short(text, 60)
        s.flush()
    events.emit("message", m.dict())
    events.emit("conversation", c.dict())
    return m.dict()


def short(text, n=90):
    text = " ".join(text.split())
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + "…"


def submit(text, conversation_id=None, origin="", client_id=None, project_id=None, title=None, run=True):
    """Crea el encargo y responde enseguida. `client_id` evita duplicados si el móvil reintenta."""
    with db.session() as s:
        if client_id and (t := s.get(db.Task, client_id)):
            return t.dict()
        c = s.get(db.Conversation, conversation_id) if conversation_id else None
        if not c:
            c = db.Conversation(title=title or "Conversación nueva")
            s.add(c)
            s.flush()
        t = db.Task(id=client_id or db.new_id(), title=short(title or text), prompt=text, origin=origin, conversation_id=c.id, project_id=project_id)
        s.add(t)
        s.flush()
    events.emit("task", t.dict())
    add_message(c.id, "user", text, task_id=t.id)
    if run:
        start(t.id)
    return t.dict()


def start(task_id):
    job = asyncio.get_running_loop().create_task(_run(task_id))
    _running[task_id] = job
    job.add_done_callback(lambda _: _running.pop(task_id, None))


async def _run(task_id):
    with db.session() as s:
        t = s.get(db.Task, task_id)
    reply, t0, job = None, time.time(), kind(task_id)
    try:
        async with contextlib.nullcontext() if job else _slots:     # los trabajos tienen su propia cola (crew.py)
            t = _set(task_id, status="planning", started=db.now())
            async with asyncio.timeout(t.timeout) as scope:
                reply = await _work(t, scope)
        _finish(t, "completed", reply["text"], reply.get("visual"), reply.get("private", False))
    except asyncio.CancelledError:
        _expire(task_id)
        if job == "work" and _closing:      # JARVIS se apaga: al volver, crew lo retoma
            return
        if crew.halted(task_id):
            _set(task_id, status="paused")
            return log(task_id, "En pausa. Lo hecho hasta aquí se queda.")
        _finish(t, "cancelled", "Encargo cancelado.")
    except TimeoutError:
        _expire(task_id)
        _finish(t, "failed", f"He parado el encargo porque superaba {t.timeout // 60} minutos.", error="timeout")
    except (ToolError, ProviderError) as e:
        _finish(t, "failed", str(e), error=str(e))
    except Exception as e:  # noqa: BLE001 - un fallo inesperado no puede dejar el encargo colgado
        _finish(t, "failed", "Algo ha fallado dentro de JARVIS. El detalle está en el encargo.", error=f"{type(e).__name__}: {e}")
    if time.time() - t0 > 20:
        with db.session() as s:
            t = s.get(db.Task, task_id)
        if t and t.status in ("completed", "failed") and t.title != initiative.MAIL:
            notify.send("Encargo terminado" if t.status == "completed" else "Un encargo ha fallado", t.title, "info" if t.status == "completed" else "warning")
    if job:
        crew.after(task_id)         # al final: el aviso de «todo listo» va detrás del de este encargo


def _finish(t, status, text, visual=None, private=False, error=None):
    t = _set(t.id, status=status, result=text, error=error, finished=db.now())
    log(t.id, {"completed": "Terminado.", "failed": "Ha fallado: " + (error or ""), "cancelled": "Cancelado."}[status], t.agent)
    if private and t.conversation_id:     # la pregunta también queda fuera del contexto de Claude
        with db.session() as s:
            s.query(db.Message).filter(db.Message.task_id == t.id).update({"private": True})
    if t.conversation_id:
        add_message(t.conversation_id, "assistant", text, visual, private, t.id)


def kind(task_id):
    """Qué clase de trabajo en segundo plano es, o None si es conversación."""
    with db.session() as s:
        return j.kind if (j := s.get(db.Job, task_id)) else None


def exists(task_id):
    with db.session() as s:
        return s.get(db.Task, task_id) is not None


def finish_voice(t, status, text, visual, private):
    """Cierra un turno de voz. Si se interrumpió antes de oírse nada, no deja un mensaje vacío."""
    if text:
        return _finish(t, status, text, visual, private)
    _set(t.id, status=status, finished=db.now())


async def _work(t, scope):
    from . import work
    if work.job(t.id):
        return await work.run(t, scope)
    hit = router.match(t.prompt)
    if hit and "reply" in hit:
        _set(t.id, status="running")
        return {"text": hit["reply"]}
    if hit:
        tool = REGISTRY[hit["tool"]]
        _set(t.id, agent=hit["agent"], execution=tool.execution)
        log(t.id, f"Entendido en local. Uso {hit['tool']}.", hit["agent"])
        return await _call(t, scope, hit["agent"], hit["tool"], hit["args"]) or {"text": "De acuerdo, no lo hago."}
    maker, st = await pick()
    if not st["ready"]:
        return _offline(t, t.prompt, st["text"])
    try:
        return await _reason(t, scope, t.prompt, maker)
    except ProviderError as e:
        log(t.id, f"{maker.name} no disponible: {e}")
        if e.kind not in SWITCH:
            raise
        other, st = await pick()
        if other is maker or not st["ready"]:
            return _offline(t, t.prompt, str(e))
        log(t.id, f"Sigo con {other.name}.")
        return await _reason(t, scope, t.prompt, other)


def _offline(t, prompt, why):
    """Sin Claude, JARVIS sigue respondiendo con lo que tiene en el equipo."""
    _set(t.id, status="running", execution="local")
    mem = memory.search(prompt, limit=5)
    if mem:
        return {"text": f"{why} Esto es lo que tengo en la memoria sobre eso.", "private": True,
                "visual": {"type": "table", "columns": ["Recuerdo", "Detalle"], "rows": [[m["title"], m["body"][:300]] for m in mem]}}
    return {"text": f"{why} Mientras tanto puedo ver el estado del PC, buscar archivos, llevar tus tareas y recordatorios, usar la memoria y calcular."}


class _Text:
    """Un encargo por escrito: la respuesta se va viendo en pantalla según llega."""

    def __init__(self, t):
        self.t, self.data = t, None

    async def visual(self, data):
        self.data = data

    async def asked(self, text, approval): ...
    async def answered(self): ...


async def _reason(t, scope, prompt, maker):
    from . import mind
    _set(t.id, status="running", execution=maker.execution)
    hear, parts, at = _Text(t), [""], 0.0

    def draft(doing=None):
        events.emit("draft", {"task_id": t.id, "conversation_id": t.conversation_id, "text": "\n\n".join(x.strip() for x in parts if x.strip()), "doing": doing}, persist=False)
    async with mind.on(t.conversation_id) as head:
        async for kind, v in head.think(t.id, prompt, hear, scope=scope):
            if kind == "text":
                parts[-1] += v
                if time.time() - at > 0.08:
                    at = time.time()
                    draft()
            elif kind == "gesture" and v != "nada":
                events.emit("gesture", {"name": v, "conversation_id": t.conversation_id}, persist=False)
            elif kind == "tool" and (name := mind.label(v)):
                log(t.id, name)
                parts.append("")
                draft(name)
        if (main := mind.minds.get(t.conversation_id)) and main is not head:      # ha contestado en paralelo: la principal tiene que saberlo
            main.notes.append(f"Mientras trabajabas, Albert: {prompt[:300]} / JARVIS: {' '.join(parts).strip()[:600]}")
    return {"text": "\n\n".join(x.strip() for x in parts if x.strip()) or "Hecho.", "visual": hear.data}


async def _call(t, scope, agent, name, args):
    """Ejecuta una herramienta. None = Albert ha dicho que no."""
    _set(t.id, status="running")
    try:
        return await execute(name, args, agent=agent, task_id=t.id)
    except NeedsApproval as n:
        ap = await ask_permission(t, scope, agent, n)
    if not ap:
        return None
    return await execute(name, args, agent=agent, task_id=t.id, approval_id=ap)


async def ask_permission(t, scope, agent, n, opened=None, key=None):
    with db.session() as s:
        a = db.Approval(task_id=t.id, tool=n.tool.name, args=n.data.model_dump(mode="json"), args_hash=n.fingerprint, reason=n.reason, level=n.tool.level, key=key)
        s.add(a)
        s.flush()
    ev = _waiting[a.id] = asyncio.Event()
    left = scope.when() - asyncio.get_running_loop().time()
    scope.reschedule(None)      # esperar a Albert no consume el tiempo del encargo
    _set(t.id, status="awaiting_approval")
    log(t.id, "Espero permiso: " + n.reason, agent)
    events.emit("approval", a.dict())
    if opened:
        opened(a.dict())
    notify.send("JARVIS necesita tu permiso", n.reason, "approval")
    try:
        await asyncio.wait_for(ev.wait(), APPROVAL_SECONDS)
    except asyncio.TimeoutError:
        _expire(t.id)
        raise ToolError("El permiso ha caducado sin respuesta.") from None
    finally:
        _waiting.pop(a.id, None)
    with db.session() as s:
        ok = s.get(db.Approval, a.id).status == "approved"
        if s.get(db.Task, t.id).status != "awaiting_approval":      # el encargo se paró mientras preguntaba
            return None
    scope.reschedule(asyncio.get_running_loop().time() + left)
    log(t.id, "Permiso concedido." if ok else "Permiso denegado.", agent)
    _set(t.id, status="running")
    return a.id if ok else None


async def local(t, scope, hit, hear):
    """Lo que se entiende sin Claude, en una conversación de voz."""
    try:
        return await execute(hit["tool"], hit["args"], agent=hit["agent"], task_id=t.id)
    except NeedsApproval as n:
        need = n
    text, loop = need.tool.describe(need.data) if need.tool.describe else need.tool.description, asyncio.get_running_loop()
    need.reason = text + (" Confírmalo en la pantalla." if need.tool.level == "always" else " ¿Lo hago?")
    ap = await ask_permission(t, scope, hit["agent"], need, lambda a: loop.create_task(hear.asked(need.reason, a)))
    await hear.answered()
    return await execute(hit["tool"], hit["args"], agent=hit["agent"], task_id=t.id, approval_id=ap) if ap else None


def waiting():
    with db.session() as s:
        return [a.dict() for a in s.scalars(select(db.Approval).where(db.Approval.status == "pending"))]


def decide(approval_id, approve, who, remember=False):
    cut = (datetime.now(timezone.utc) - timedelta(seconds=APPROVAL_SECONDS)).isoformat(timespec="milliseconds")
    with db.session() as s:
        n = s.query(db.Approval).filter(db.Approval.id == approval_id, db.Approval.status == "pending", db.Approval.created > cut).update(
            {"status": "approved" if approve else "rejected", "decided": db.now(), "decided_by": who})
        a = s.get(db.Approval, approval_id)
        if a:
            s.refresh(a)
    if not n:
        return None
    events.emit("approval", a.dict())
    if approve and remember and a.key:
        from . import door
        door.trust(a.key, forever=True)
    if approval_id in _waiting:
        _waiting[approval_id].set()
    return a.dict()


def _expire(task_id):
    with db.session() as s:
        rows = s.scalars(select(db.Approval).where(db.Approval.task_id == task_id, db.Approval.status == "pending")).all()
        for a in rows:
            a.status = "expired"
    for a in rows:
        events.emit("approval", a.dict())
        if a.id in _waiting:
            _waiting[a.id].set()


def cancel(task_id):
    job = _running.get(task_id)
    if not job:
        return False
    job.cancel()
    return True


def working():
    """Trabajos en segundo plano que siguen vivos: título y por dónde van."""
    with db.session() as s:
        rows = s.query(db.Task, db.Job).join(db.Job, db.Job.task_id == db.Task.id).filter(db.Task.status.in_(("running", "planning", "queued", "awaiting_approval", "paused"))).order_by(db.Task.created.desc()).limit(8).all()
        return [{"id": t.id, "title": t.title, "step": j.step or "", "status": t.status} for t, j in rows]


def unheard(task_id):
    """Borra lo que se oyó y no iba con JARVIS: una tele u otra persona no se quedan guardadas."""
    with db.session() as s:
        t = s.get(db.Task, task_id)
        if not t:
            return
        cid = t.conversation_id
        s.query(db.Message).filter(db.Message.task_id == task_id).delete()
        s.query(db.TaskLog).filter(db.TaskLog.task_id == task_id).delete()
        s.delete(t)
    events.emit("task.deleted", {"id": task_id, "conversation_id": cid}, persist=False)


async def forget(conversation_id):
    """Para lo que esté en marcha en la conversación y la borra del todo."""
    with db.session() as s:
        ids = [i for (i,) in s.query(db.Task.id).filter(db.Task.conversation_id == conversation_id)]
    jobs = [_running[i] for i in ids if i in _running]
    for j in jobs:
        j.cancel()
    await asyncio.gather(*jobs, return_exceptions=True)
    from . import mind
    await mind.drop(conversation_id)
    return await asyncio.to_thread(memory.forget_conversations, [conversation_id])


def recover():
    """Tras un reinicio: lo que no llegó a empezar se lanza; lo que quedó a medias se marca como fallido, sin repetirlo."""
    with db.session() as s:
        rows = [(t.id, t.status) for t in s.scalars(select(db.Task).where(db.Task.status.in_(ACTIVE)))]
    for id_, st in rows:
        _expire(id_)
        with db.session() as s:
            t = s.get(db.Task, id_)
        if crew.recover(t):
            continue
        if st == "pending":
            start(id_)
        else:
            with db.session() as s:
                t = s.get(db.Task, id_)
            _finish(t, "failed", "JARVIS se reinició a mitad de este encargo. No lo repito solo por si ya había cambiado algo.", error="Reinicio")
    crew.pump()


async def shutdown():
    global _closing
    _closing = True
    jobs = list(_running.values())
    for j in jobs:
        j.cancel()
    await asyncio.gather(*jobs, return_exceptions=True)


from . import crew  # noqa: E402 - crew necesita este módulo ya cargado
