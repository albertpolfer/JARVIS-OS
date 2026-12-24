"""API de JARVIS: REST, WebSocket y la propia interfaz web. Solo escucha en 127.0.0.1."""
import asyncio
import base64
import contextlib
import platform
import re
import socket
import threading
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from . import __version__, auth, checks, config, crew, db, digest, door, events, improve, live, meaning, memory, mind, notify, orchestrator, providers, psast, quien, recall, router, scheduler, sound, tools, usage, vault_sync, voice
from .agents import AGENTS
from .providers import claude, local
from .tools import desktop, files, system

tools.load()


async def _pulse():
    """Métricas en directo, solo mientras haya alguien mirando."""
    while True:
        await asyncio.sleep(3)
        if events.online():
            with contextlib.suppress(Exception):
                events.emit("metrics", await asyncio.to_thread(lambda: {**system.metrics(), "front": desktop.foreground()}), persist=False)


async def _tidy():
    while True:
        await asyncio.sleep(120)
        with contextlib.suppress(Exception):
            await mind.sweep()
        with contextlib.suppress(Exception):
            await digest.sweep()


def _index():
    """Deja lista la búsqueda en chats y notas, y la lista de programas, antes de la primera pregunta."""
    for f in (lambda: psast.parse("1"), recall.refresh, desktop.apps):
        with contextlib.suppress(Exception):
            f()


def _voice():
    voice.warm()
    voice.boot()


@asynccontextmanager
async def lifespan(app):
    if db.engine is None:
        db.init()
    loop = asyncio.get_running_loop()
    events.bind(loop)
    voice.migrate()
    threading.Thread(target=_voice, daemon=True, name="warm").start()
    orchestrator.bind()
    scheduler.start()
    orchestrator.recover()
    pulse = loop.create_task(_pulse())
    tidy = loop.create_task(_tidy())
    news = loop.create_task(improve.announce())
    threading.Thread(target=_index, daemon=True, name="recall").start()
    yield
    pulse.cancel()
    tidy.cancel()
    news.cancel()
    await mind.drop()
    psast.stop()
    await asyncio.to_thread(voice.stop_wake, False)
    await orchestrator.shutdown()
    scheduler.stop()


app = FastAPI(title="JARVIS OS", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
D = Depends(auth.require)
_jobs: set = set()
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; connect-src 'self' ipc: http://ipc.localhost; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


@app.middleware("http")
async def guard(request: Request, call_next):
    host = request.headers.get("host")
    if not auth.host_allowed(host):
        return JSONResponse({"detail": "Dirección no autorizada."}, 421)
    if request.method not in ("GET", "HEAD") and not auth.origin_ok(request.headers.get("origin"), host):
        return JSONResponse({"detail": "Origen no autorizado."}, 403)
    if int(request.headers.get("content-length") or 0) > 25_000_000:
        return JSONResponse({"detail": "Demasiado grande."}, 413)
    r: Response = await call_next(request)
    r.headers.update({"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
                      "Permissions-Policy": "microphone=(self), camera=(), geolocation=()"})
    if request.url.path.startswith("/api"):
        r.headers["Cache-Control"] = "no-store"
    return r


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


def row(model, id_):
    with db.session() as s:
        r = s.get(model, id_)
    if not r:
        raise HTTPException(404, "No existe.")
    return r


def patch(model, id_, values, event):
    with db.session() as s:
        r = s.get(model, id_)
        if not r:
            raise HTTPException(404, "No existe.")
        for k, v in values.items():
            setattr(r, k, v)
        if hasattr(r, "updated"):
            r.updated = db.now()
    events.emit(event, r.dict())
    return r.dict()


def insert(obj, event):
    with db.session() as s:
        s.add(obj)
        s.flush()
    events.emit(event, obj.dict())
    return obj.dict()


def remove(model, id_, event):
    with db.session() as s:
        n = s.query(model).filter(model.id == id_).delete()
    if not n:
        raise HTTPException(404, "No existe.")
    events.emit(event, {"id": id_})
    return {"ok": True}


# --- Acceso -----------------------------------------------------------------

@app.get("/api/health")
def health():
    return {"ok": True, "app": "jarvis", "version": __version__}


class Pair(In):
    code: str = Field(max_length=30)
    name: str = Field("Dispositivo", max_length=60)
    kind: Literal["desktop", "iphone", "web"] = "web"


@app.post("/api/pair")
def pair(b: Pair, request: Request, response: Response):
    token, d = auth.pair(b.code, b.name, b.kind)
    response.set_cookie(auth.COOKIE, token, max_age=365 * 86400, httponly=True, samesite="strict", path="/",
                        secure=not auth.is_local_host(request.headers.get("host")))
    events.emit("device", {"id": d["id"], "name": d["name"]})
    return {"id": d["id"], "name": d["name"]}


@app.post("/api/devices/code")
def device_code(_=D):
    c = auth.create_code()
    return {"code": f"{c[:5]}-{c[5:]}", "minutes": 10, "hosts": db.get_setting("hosts")}


def _device(d):
    return {"id": d.id, "name": d.name, "kind": d.kind, "created": d.created, "last_seen": d.last_seen, "online": d.id in events.online()}


@app.delete("/api/devices/{id_}")
def device_revoke(id_: str, _=D):
    with db.session() as s:
        d = s.get(db.Device, id_)
        if not d:
            raise HTTPException(404, "No existe.")
        d.revoked = True
        s.query(db.PushSub).filter(db.PushSub.device_id == id_).delete()
    events.emit("device.revoked", {"id": id_})
    return {"ok": True}


# --- Estado y sincronización --------------------------------------------------

def rows(s, model, order, limit=200, *where):
    return [r.dict() for r in s.scalars(select(model).where(*where).order_by(order).limit(limit))]


@app.get("/api/state")
async def state(d=D):
    """Foto completa para arrancar. Después el cliente solo aplica eventos."""
    with db.session() as s:
        out = {
            "seq": s.scalar(select(func.max(db.Event.seq))) or 0,
            "conversations": rows(s, db.Conversation, db.Conversation.updated.desc(), 100),
            "tasks": rows(s, db.Task, db.Task.created.desc(), 100),
            "jobs": [crew.show(j) for j in s.scalars(select(db.Job).join(db.Task, db.Task.id == db.Job.task_id).order_by(db.Task.created.desc()).limit(100))],
            "approvals": rows(s, db.Approval, db.Approval.created.desc(), 50, db.Approval.status == "pending"),
            "todos": rows(s, db.Todo, db.Todo.created.desc(), 300),
            "projects": rows(s, db.Project, db.Project.updated.desc()),
            "schedules": rows(s, db.Schedule, db.Schedule.created.desc(), 200, (db.Schedule.enabled.is_(True)) | (db.Schedule.cron.is_not(None))),
            "notifications": rows(s, db.Notification, db.Notification.created.desc(), 50),
            "devices": [_device(x) for x in s.scalars(select(db.Device).where(db.Device.revoked.is_(False)))],
        }
    out.update(me=d.id, node={"name": socket.gethostname(), "os": f"{platform.system()} {platform.release()}", "version": __version__},
               metrics=await asyncio.to_thread(system.metrics), claude=await providers.status(), voice=voice.status(), vault=vault_sync.last, agents=_agents(), settings=_settings())
    return out


def _agents():
    with db.session() as s:
        runs = dict(s.execute(select(db.Audit.agent, func.count()).group_by(db.Audit.agent)).all())
        last = dict(s.execute(select(db.Audit.agent, func.max(db.Audit.at)).group_by(db.Audit.agent)).all())
    return [{"id": a.id, "name": a.name, "role": a.role, "instructions": a.instructions, "tools": tools.catalog(a.tools), "runs": runs.get(a.id, 0), "last": last.get(a.id)} for a in AGENTS.values()]


@app.get("/api/agents/{id_}/history")
def agent_history(id_: str, _=D):
    with db.session() as s:
        return rows(s, db.Audit, db.Audit.id.desc(), 50, db.Audit.agent == id_)


@app.websocket("/ws")
async def ws(sock: WebSocket):
    host, origin = sock.headers.get("host"), sock.headers.get("origin")
    d = auth.device_for(sock.cookies.get(auth.COOKIE))
    await sock.accept()
    if not auth.host_allowed(host) or not origin or not auth.origin_ok(origin, host) or not d:
        await sock.close(4401)
        return
    q = events.subscribe(d.id)      # primero suscribirse y luego leer el diario: no se pierde nada entre medias
    try:
        hello = await asyncio.wait_for(sock.receive_json(), 10)
        past, ok, last = events.since(int(hello.get("since", 0)))
        await sock.send_json({"type": "hello", "data": {"resync": not ok, "seq": last}})
        sent = last if not ok else 0
        for e in past if ok else []:
            await sock.send_json(e)
            sent = e["seq"]

        async def push():
            while True:
                e = await q.get()
                if e["type"] == "device.revoked" and e["data"]["id"] == d.id:
                    await sock.close(4401)
                    return
                if e["seq"] is None or e["seq"] > sent:
                    await sock.send_json(e)

        async def pull():
            while True:
                if (await sock.receive_json()).get("type") == "ping":
                    await sock.send_json({"type": "pong", "data": {}})
        jobs = [asyncio.ensure_future(push()), asyncio.ensure_future(pull())]
        try:
            await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for j in jobs:
                j.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
    except (WebSocketDisconnect, asyncio.TimeoutError, ValueError, RuntimeError):
        pass
    finally:
        events.unsubscribe(q)
        with contextlib.suppress(RuntimeError, WebSocketDisconnect):
            await sock.close()


@app.websocket("/ws/voice")
async def ws_voice(sock: WebSocket):
    host, origin = sock.headers.get("host"), sock.headers.get("origin")
    d = auth.device_for(sock.cookies.get(auth.COOKIE))
    await sock.accept()
    if not auth.host_allowed(host) or not origin or not auth.origin_ok(origin, host) or not d:
        await sock.close(4401)
        return
    if not voice.status()["stt"] or not voice.status()["tts"]:
        await sock.send_json({"type": "end", "text": "Falta instalar la voz. Ejecuta scripts\\install-voice.ps1."})
        await sock.close()
        return
    with contextlib.suppress(WebSocketDisconnect, RuntimeError, ValueError):
        hi = await asyncio.wait_for(sock.receive_json(), 10)
        cid, text = hi.get("conversation_id"), hi.get("text")
        await live.Talk(sock, d, cid if isinstance(cid, str) else None, "attention" if hi.get("mode") == "attention" else "talk", text[:2000] if isinstance(text, str) else "", hi["rate"] if isinstance(hi.get("rate"), int) else 0).run()


@app.post("/mcp")
async def mcp(request: Request):
    """Solo para el Claude Code que JARVIS tiene abierto: clave de un solo uso por conversación y solo desde este PC."""
    if not auth.is_local_host(request.headers.get("host")) or request.headers.get("origin"):
        raise HTTPException(403, "No autorizado.")
    try:
        r = await door.serve(request.headers.get("authorization", "").removeprefix("Bearer ").strip(), await request.json())
    except (PermissionError, ValueError, TypeError) as e:
        raise HTTPException(401, "No autorizado.") from e
    return JSONResponse(r) if r is not None else Response(status_code=202)


# --- Conversación y encargos ----------------------------------------------------

@app.post("/api/wake", status_code=202)
async def wake_mind(conversation_id: str | None = None, _=D):
    """La ventana se ha abierto: que Claude esté listo cuando Albert empiece a hablar o a escribir."""
    if (await providers.pick())[1]["ready"]:
        job = asyncio.create_task(mind.prepare(conversation_id))
        job.add_done_callback(lambda j: j.cancelled() or j.exception())
        _jobs.add(job)
        job.add_done_callback(_jobs.discard)
    return {"ok": True}


class Ask(In):
    text: str = Field(min_length=1, max_length=12000)
    conversation_id: str | None = None
    client_id: str | None = Field(None, pattern=r"^[a-f0-9]{16}$")
    project_id: str | None = None


@app.post("/api/ask", status_code=202)
async def ask(b: Ask, d=D):
    if not b.text.strip():
        raise HTTPException(422, "Escribe algo.")
    if m := re.match(r"@(\w+)[\s,:]+(\S.*)", b.text.strip(), re.S):     # «@investigacion mira…» o «@research …»: directo a ese especialista
        who = router.norm(m[1])
        if role := next((k for k, r in crew.ROLES.items() if who in (k, router.norm(r.name))), None):
            with db.session() as s:
                if b.client_id and (t := s.get(db.Task, b.client_id)):
                    return t.dict()
            from . import work
            return work.launch(m[2], origin=d.name, conversation=b.conversation_id, role=role, id_=b.client_id)
    return orchestrator.submit(b.text.strip(), b.conversation_id, d.name, b.client_id, b.project_id)


APPS = {"chrome": "Google Chrome", "outlook": "Outlook", "teams": "Microsoft Teams", "spotify": "Spotify", "edge": "Microsoft Edge", "explorador": "Explorador de archivos"}


class OpenApp(BaseModel):
    app: Literal["chrome", "outlook", "teams", "spotify", "edge", "explorador"]


@app.post("/api/apps/open")
async def open_app(b: OpenApp, d=D):
    """Botones de aplicaciones rápidas: solo una lista corta y fija de programas."""
    try:
        return await asyncio.to_thread(desktop.popen, desktop.Open(target=APPS[b.app]))
    except tools.ToolError as e:
        raise HTTPException(422, str(e))


AGENDA = ("Mira, SOLO EN LECTURA, mi correo y mi calendario de Outlook y mis chats de Teams, con los conectores que tengas. No envíes, borres, muevas ni respondas nada. "
          "Responde ÚNICAMENTE con un JSON, sin texto antes ni después: "
          '{"sin_leer": número o null, "correos": [{"de": "...", "asunto": "..."}] (máximo 5, los más recientes sin leer), '
          '"reuniones_hoy": [{"hora": "HH:MM", "titulo": "..."}], "teams_sin_leer": número o null}. '
          "Si no puedes consultar algo, pon null en ese dato y no inventes nada.")


@app.post("/api/agenda/refresh", status_code=202)
async def agenda_refresh(d=D):
    """Lanza una consulta puntual a Outlook. Solo se hace cuando se pulsa Actualizar, para no gastar tokens."""
    from . import work
    try:
        return work.launch(AGENDA, origin=d.name, title="Resumen de Outlook")
    except tools.ToolError as e:
        raise HTTPException(422, str(e))


@app.get("/api/conversations/{id_}/messages")
def messages(id_: str, _=D):
    with db.session() as s:
        return rows(s, db.Message, db.Message.created, 1000, db.Message.conversation_id == id_)


@app.delete("/api/conversations/{id_}")
async def conversation_delete(id_: str, _=D):
    if not await orchestrator.forget(id_):
        raise HTTPException(404, "No existe.")
    return {"ok": True}


@app.get("/api/tasks/{id_}")
def task(id_: str, _=D):
    t = row(db.Task, id_).dict()
    with db.session() as s:
        t["logs"] = rows(s, db.TaskLog, db.TaskLog.id, 500, db.TaskLog.task_id == id_)
        t["approvals"] = rows(s, db.Approval, db.Approval.created, 50, db.Approval.task_id == id_)
    return t


@app.post("/api/tasks/{id_}/cancel")
async def task_cancel(id_: str, _=D):
    if not orchestrator.cancel(id_) and not crew.stop(id_):
        raise HTTPException(409, "Ese encargo ya ha terminado.")
    return {"ok": True}


@app.post("/api/tasks/{id_}/{action}")
async def task_control(id_: str, action: Literal["pause", "resume", "urgent", "normal"], _=D):
    rows_ = {"pause": lambda: crew.pause(id_), "resume": lambda: crew.resume(id_), "urgent": lambda: crew.prioritize(id_, 3), "normal": lambda: crew.prioritize(id_, 2)}[action]()
    if not rows_:
        raise HTTPException(409, "Ese encargo ya no se puede cambiar.")
    return {"ok": True}


class Decision(In):
    approve: bool
    remember: bool = False          # «no preguntes más por esto»


@app.post("/api/approvals/{id_}")
async def approval(id_: str, b: Decision, d=D):
    r = orchestrator.decide(id_, b.approve, d.name, b.remember)
    if not r:
        raise HTTPException(409, "Ese permiso ya no está pendiente.")
    return r


@app.get("/api/permissions")
def permissions(_=D):
    """Lo que Albert ya ha autorizado y sigue valiendo."""
    return [{"key": k, "forever": t >= door.FOREVER, "until": None if t >= door.FOREVER else t} for k, t in door.grants().items()]


class Key(In):
    key: str = Field(min_length=1, max_length=600)


@app.post("/api/permissions/revoke")
def permission_revoke(b: Key, _=D):
    if not door.revoke(b.key):
        raise HTTPException(404, "Ese permiso ya no estaba.")
    return {"ok": True}


# --- Tareas, proyectos, memoria, programación -------------------------------------

DATE = r"^\d{4}-\d\d-\d\d$"


class TodoIn(In):
    title: str = Field(min_length=1, max_length=200)
    due: str | None = Field(None, pattern=DATE)
    project_id: str | None = None
    done: bool = False


@app.post("/api/todos")
def todo_new(b: TodoIn, _=D):
    return insert(db.Todo(**b.model_dump()), "todo")


@app.put("/api/todos/{id_}")
def todo_put(id_: str, b: TodoIn, _=D):
    return patch(db.Todo, id_, b.model_dump(), "todo")


@app.delete("/api/todos/{id_}")
def todo_del(id_: str, _=D):
    return remove(db.Todo, id_, "todo.deleted")


class Milestone(In):
    title: str = Field(min_length=1, max_length=200)
    done: bool = False


class ProjectIn(In):
    name: str = Field(min_length=1, max_length=120)
    path: str | None = Field(None, max_length=500)
    status: Literal["active", "blocked", "paused", "closed"] = "active"
    next_step: str = Field("", max_length=1000)
    due: str | None = Field(None, pattern=DATE)
    notes: str = Field("", max_length=8000)
    milestones: list[Milestone] = Field(default_factory=list, max_length=50)
    decisions: list[str] = Field(default_factory=list, max_length=100)


@app.post("/api/projects")
def project_new(b: ProjectIn, _=D):
    return insert(db.Project(**b.model_dump()), "project")


@app.put("/api/projects/{id_}")
def project_put(id_: str, b: ProjectIn, _=D):
    return patch(db.Project, id_, b.model_dump(), "project")


@app.delete("/api/projects/{id_}")
def project_del(id_: str, _=D):
    return remove(db.Project, id_, "project.deleted")


async def _read(name, args, agent):
    try:
        return await tools.execute(name, args, agent=agent)
    except tools.ToolError as e:
        raise HTTPException(409, str(e)) from e


@app.get("/api/projects/{id_}/git")
async def project_git(id_: str, _=D):
    p = row(db.Project, id_)
    if not p.path:
        raise HTTPException(409, "Este proyecto no tiene carpeta.")
    return {"status": await _read("git.status", {"path": p.path}, "project"), "log": await _read("git.log", {"path": p.path}, "project")}


class MemoryIn(In):
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=8000)
    kind: Literal["personal", "project", "knowledge", "working", "preferencia", "broma", "operativa"] = "personal"
    importance: int = Field(3, ge=1, le=5)
    project_id: str | None = None
    status: Literal["proposed", "confirmed"] = "confirmed"
    share: bool = False


@app.get("/api/memory")
def memory_list(q: str = "", kind: str | None = None, project_id: str | None = None, _=D):
    return memory.search(q[:200], kind or None, project_id, limit=200, confirmed_only=False)


@app.get("/api/memory/map")
def memory_map(_=D):
    return meaning.chart()


@app.get("/api/memory/export")
def memory_export(_=D):
    return JSONResponse(memory.search(limit=100000, confirmed_only=False), headers={"Content-Disposition": "attachment; filename=memoria-jarvis.json"})


def _mem(fn, *a, **k):
    try:
        r = fn(*a, **k)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    if not r:
        raise HTTPException(404, "No existe.")
    return r


@app.get("/api/memory/versions")
def memory_versions(id: str | None = None, _=D):
    return memory.versions(id)


@app.post("/api/memory/versions/{version}/restore")
def memory_restore(version: int, _=D):
    return _mem(memory.restore, version)


@app.post("/api/memory")
def memory_new(b: MemoryIn, _=D):
    return _mem(memory.save, **b.model_dump(), source="Albert")


@app.put("/api/memory/{id_}")
def memory_put(id_: str, b: MemoryIn, _=D):
    return _mem(memory.update, id_, **b.model_dump())


@app.delete("/api/memory/{id_}")
def memory_del(id_: str, _=D):
    return {"ok": _mem(memory.delete, id_)}


class ScheduleIn(In):
    title: str = Field(min_length=1, max_length=200)
    kind: Literal["reminder", "prompt"] = "reminder"
    prompt: str = Field("", max_length=2000)
    cron: str | None = Field(None, max_length=60)
    run_at: str | None = Field(None, max_length=40)


@app.post("/api/schedules")
async def schedule_new(b: ScheduleIn, _=D):
    if b.kind == "prompt" and not b.prompt.strip():
        raise HTTPException(422, "Escribe qué tiene que hacer JARVIS.")
    try:
        return scheduler.create(**b.model_dump())
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.post("/api/schedules/{id_}/{action}")
async def schedule_toggle(id_: str, action: Literal["on", "off"], _=D):
    r = scheduler.set_enabled(id_, action == "on")
    if not r:
        raise HTTPException(404, "No existe.")
    return r


@app.delete("/api/schedules/{id_}")
async def schedule_del(id_: str, _=D):
    if not scheduler.delete(id_):
        raise HTTPException(404, "No existe.")
    return {"ok": True}


# --- Sistema, avisos, auditoría --------------------------------------------------

@app.get("/api/system")
async def system_view(_=D):
    top, services = await asyncio.gather(asyncio.to_thread(system.top, "memory", 12), asyncio.to_thread(system.service_list))
    return {"top": top, "services": services}


@app.get("/api/usage")
def usage_days(_=D):
    return usage.days()


@app.get("/api/checks")
async def checks_view(_=D):
    return await checks.report()


@app.get("/api/docker")
async def docker_view(_=D):
    from .tools import dev
    try:
        return {"ok": True, "items": [{"name": c["Names"], "image": c["Image"], "status": c["Status"], "running": c["State"] == "running"} for c in await dev.containers()]}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e), "items": []}


@app.get("/api/audit")
def audit(_=D):
    with db.session() as s:
        return rows(s, db.Audit, db.Audit.id.desc(), 200)


@app.post("/api/notifications/read")
def notifications_read(_=D):
    with db.session() as s:
        s.query(db.Notification).filter(db.Notification.read.is_(False)).update({"read": True})
    events.emit("notifications.read", {})
    return {"ok": True}


class Sub(In):
    endpoint: str = Field(max_length=1000)
    keys: dict[str, str]
    expirationTime: float | None = None


@app.get("/api/push/key")
def push_key(_=D):
    return {"key": notify.public_key()}


@app.post("/api/push")
def push_sub(b: Sub, d=D):
    if not notify.endpoint_ok(b.endpoint):
        raise HTTPException(422, "Servicio de avisos no reconocido.")
    with db.session() as s:
        s.merge(db.PushSub(endpoint=b.endpoint, device_id=d.id, info={"endpoint": b.endpoint, "keys": b.keys}))
    notify.send("Avisos activados", f"{d.name} recibirá los avisos de JARVIS.")
    return {"ok": True}


# --- Ajustes ---------------------------------------------------------------------

def _settings():
    s = {k: db.get_setting(k) for k in config.DEFAULTS}
    s["azure"] = db.get_setting("azure") or {}
    s["tools"] = [{"name": t.name, "description": t.description, "level": t.level} for t in tools.REGISTRY.values() if t.level != tools.AUTO]
    return s


class VoiceCfg(BaseModel):
    reply: bool = False
    voice: str = Field("supertonic-8", pattern=r"^[\w-]{3,60}$")
    model: Literal["haiku", "sonnet", "opus"] = "sonnet"
    speed: float = Field(1.0, ge=0.5, le=2)
    volume: float = Field(1.0, ge=0.3, le=1.6)
    input: int | None = None
    wake_threshold: float = Field(0.5, ge=0.1, le=0.95)
    standby: bool = True
    only_me: bool = False
    follow: int = Field(12, ge=5, le=60)
    talk: int = Field(180, ge=30, le=3600)


class GuardCfg(In):
    enabled: bool = True
    disk_free_pct: int = Field(10, ge=1, le=50)
    ram_pct: int = Field(92, ge=50, le=99)


class Proactive(In):
    level: Literal["silencio", "discreto", "normal", "iniciativa"] = "normal"
    from_: int = Field(23, ge=0, le=23, alias="from")
    to: int = Field(8, ge=0, le=23)
    aloud: bool = True


class Azure(In):
    tenant: str = Field("", pattern=r"^([0-9a-fA-F-]{36})?$")


class Persona(In):
    humor: int = Field(2, ge=0, le=2)
    title: str = Field("señor", max_length=20, pattern=r"^[\w .áéíóúñÁÉÍÓÚÑ-]*$")


class LocalCfg(In):
    url: str = Field("", max_length=200)
    model: str = Field("", max_length=200)


class SettingsIn(In):
    brain: Literal["auto", "claude", "local"] | None = None
    local: LocalCfg | None = None
    persona: Persona | None = None
    autonomy: Literal["prudente", "alta"] | None = None
    installs: Literal["preguntar", "proyectos", "todo"] | None = None
    parallel: int | None = Field(None, ge=1, le=6)
    learn: bool | None = None
    vault_memory: bool | None = None
    vault: str | None = Field(None, max_length=400)
    roots: list[str] | None = Field(None, max_length=30)
    hosts: list[str] | None = Field(None, max_length=5)
    apps: dict[str, str] | None = None
    auto_supervised: list[str] | None = None
    cloud_private: bool | None = None
    claude_enabled: bool | None = None
    claude_model: Literal["haiku", "sonnet", "opus"] | None = None
    retention_days: int | None = Field(None, ge=0, le=3650)
    voice: VoiceCfg | None = None
    guardian: GuardCfg | None = None
    proactive: Proactive | None = None
    azure: Azure | None = None
    reduced_glow: bool | None = None


@app.put("/api/settings")
async def settings_put(b: SettingsIn, _=D):
    v = b.model_dump(exclude_none=True, by_alias=True)
    try:
        if "roots" in v:
            v["roots"] = list(dict.fromkeys(str(files.check_root(r)) for r in v["roots"]))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    if any(not re.fullmatch(r"[a-z0-9-]+\.[a-z0-9-]+\.ts\.net", h) for h in v.get("hosts", [])):
        raise HTTPException(422, "La dirección debe ser como equipo.red.ts.net.")
    if any(n not in tools.REGISTRY or tools.REGISTRY[n].level != tools.SUPERVISED for n in v.get("auto_supervised", [])):
        raise HTTPException(422, "Esa acción siempre necesita permiso.")
    if v.get("local", {}).get("url") and not local.loopback(v["local"]["url"]):
        raise HTTPException(422, "El modelo local tiene que estar en este equipo (127.0.0.1).")
    if v.get("vault") and not (Path(v["vault"]).is_absolute() and Path(v["vault"]).is_dir()):
        raise HTTPException(422, "No encuentro esa carpeta de notas.")
    for k, x in v.items():
        db.set_setting(k, x)
    if v.keys() & {"brain", "local", "persona", "autonomy"}:
        local._status["at"] = 0
        mind.stale()
    if "parallel" in v:
        crew.pump()
    s = _settings()
    events.emit("settings", s)
    return s


@app.post("/api/claude/check")
async def claude_check(_=D):
    await asyncio.gather(claude.status(refresh=True), local.status(refresh=True))
    return await providers.status()


# --- Voz --------------------------------------------------------------------------

@app.get("/api/voice")
async def voice_info(_=D):
    return {**voice.status(), "devices": await asyncio.to_thread(voice.devices)}


class Takes(In):
    takes: list[str] = Field(min_length=3, max_length=5)      # PCM de 16 bits a 16 kHz, en base64


@app.post("/api/voice/who")
async def voice_who(b: Takes, _=D):
    """Aprende la voz de Albert. El audio se usa aquí y se tira: solo queda la huella, en este PC."""
    import numpy as np
    if not quien.ready():
        raise HTTPException(409, "Falta el modelo que distingue voces. Ejecuta scripts\\install-voice.ps1.")
    try:
        if any(len(t) > 900_000 for t in b.takes):
            raise ValueError("Frase demasiado larga.")
        alike = await asyncio.to_thread(quien.learn, [np.frombuffer(base64.b64decode(t, validate=True), "<i2") for t in b.takes])
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    db.set_setting("voice", {**db.get_setting("voice"), "only_me": True})
    events.emit("settings", _settings())
    voice.tell()
    return {"alike": alike}


@app.delete("/api/voice/who")
def voice_who_forget(_=D):
    quien.forget()
    events.emit("settings", _settings())
    voice.tell()
    return {"ok": True}


class Say(In):
    text: str = Field(min_length=1, max_length=6000)
    rate: int = Field(0, ge=0, le=96000)


@app.post("/api/voice/speak")
async def voice_out(b: Say, _=D):
    voice.reading.set()
    voice.reading = stop = threading.Event()
    if b.rate >= 8000 and (it := await asyncio.to_thread(voice.stream, b.text, b.rate, stop)):
        return StreamingResponse((sound.pcm(c) for c in it), media_type="application/octet-stream")
    try:
        return Response(await asyncio.to_thread(voice.speak, b.text), media_type="audio/wav")
    except voice.VoiceError as e:
        raise HTTPException(409, str(e)) from e


@app.post("/api/voice/wake/{action}")
async def voice_wake(action: Literal["on", "off"], _=D):
    try:
        if action == "on":
            await asyncio.to_thread(voice.start_wake)
        else:
            await asyncio.to_thread(voice.stop_wake)
    except voice.VoiceError as e:
        raise HTTPException(409, str(e)) from e
    return {"ok": True}


# --- Interfaz web --------------------------------------------------------------------

@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
def api_404(path: str):
    raise HTTPException(404, "No existe.")


@app.get("/{path:path}")
def web(path: str):
    if not config.WEB.is_dir():
        raise HTTPException(503, "Falta compilar la interfaz. Ejecuta scripts\\install.ps1.")
    f = (config.WEB / path).resolve()
    hit = path and f.is_file() and config.WEB.resolve() in f.parents
    fixed = hit and path.startswith("assets/")
    return FileResponse(f if hit else config.WEB / "index.html", headers={"Cache-Control": "public, max-age=31536000, immutable" if fixed else "no-cache"},
                        media_type="application/manifest+json" if path.endswith(".webmanifest") else None)
