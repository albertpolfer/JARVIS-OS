"""Herramientas del asistente: recordar, trabajar en proyectos, aprender y mejorarse."""
import re
from pathlib import Path
from typing import Literal

from pydantic import Field

from .. import db, events, memory, recall
from . import SUPERVISED, Args, ToolError, here, table, tool


class NoArgs(Args):
    pass


@tool("mic.off", "Dejar de escuchar: cierra el micrófono de verdad y no vuelve hasta que Albert lo encienda. Úsala siempre que pida, como sea, que no lo escuches, que te desconectes o privacidad", NoArgs)
def mic_off(_a):
    from .. import live
    live.deafen()
    return {"text": "Micrófono apagado. Para volver, púlsalo en la ventana."}


HELP = (("Al momento", "«¿Cómo va el PC?», «recuérdame mañana a las 9 llamar a Gerard», «abre la calculadora», «sube el volumen»"),
        ("Pensar", "«Compárame estos dos presupuestos», «redáctame un correo para…», «explícame cómo funciona una bomba de calor»"),
        ("Ver", "«Enséñamelo en un gráfico», «dibújame cómo se conecta», «hazme una línea de tiempo»"),
        ("Trabajar por detrás", "«Investiga esto mientras hablamos», «¿qué estás haciendo?», «cancela esa tarea», «continúa»"),
        ("Recordar", "«Recuerda que…», «¿qué sabes de…?», «¿dónde lo dejamos?»"),
        ("Cómo te hablo", "«Habla más despacio», «más bajito», «no me molestes», «ten más iniciativa»"),
        ("Micrófono", "«Silencio» me calla; «deja de escuchar» lo apaga del todo. Vuelve con su botón, con Ctrl+Alt+J o si me escribes"))


@tool("help.show", "Enseñar qué se le puede pedir a JARVIS y con qué frases", NoArgs)
def show_help(_a):
    return {"text": "Pídeme lo que le pedirías a una persona. Contesto, dibujo, manejo el PC, trabajo por detrás y me acuerdo de lo importante. Te dejo unos ejemplos en pantalla.", "visual": table(["Para", "Prueba a decir"], HELP)}


class Q(Args):
    query: str = Field(min_length=2, max_length=300, description="Palabras clave: nombres, temas, siglas. Sin frases hechas")
    kind: Literal["nota", "chat"] | None = Field(None, description="nota = su vault de Obsidian; chat = conversaciones de Claude Code")
    project: str | None = Field(None, max_length=80)


@tool("recall.search", "Buscar en todo lo que Albert ha hablado con Claude, en sus notas y en la memoria de JARVIS. Para leer más, abre la ruta con Read o el chat con recall_read", Q, private=True)
def rsearch(a):
    mem = [{"tipo": "recuerdo", "titulo": m["title"], "fecha": m["updated"][:10], "texto": m["body"][:500]} for m in memory.search(a.query, limit=3)] if not a.kind else []
    r = [*mem, *recall.search(a.query, a.kind, a.project)]
    return {"text": "\n\n".join(" · ".join(f"{k}: {v}" for k, v in x.items() if v) for x in r) if r else "No aparece nada. Prueba con otras palabras."}


class Chats(Args):
    project: str | None = Field(None, max_length=80, description="Proyecto o tema")


@tool("recall.chats", "Últimos chats de Albert en Claude Code, con su proyecto y su id", Chats, private=True)
def rchats(a):
    return {"text": "\n".join(f"{c['fecha']} | {c['proyecto']} | {c['titulo']} | chat={c['chat']}" for c in recall.chats(a.project)) or "No hay chats."}


class Chat(Args):
    chat: str = Field(pattern=r"^[0-9a-f-]{36}$")
    last: int = Field(20, ge=1, le=80)


@tool("recall.read", "Leer los últimos mensajes de un chat de Claude Code", Chat, private=True)
def rread(a):
    title, ms = recall.read(a.chat, a.last)
    if not ms:
        raise ToolError("No encuentro ese chat.")
    return {"text": f"{title}\n\n" + "\n\n".join(f"{m['quien']} ({m['fecha']}): {m['texto']}" for m in ms)}


class Learn(Args):
    title: str = Field(min_length=2, max_length=80)
    body: str = Field(min_length=5, max_length=1000, description="El dato, la preferencia o la broma, en una frase completa")
    kind: Literal["personal", "preferencia", "project", "operativa", "broma"] = Field("personal", description="preferencia = cómo quiere las cosas; operativa = cómo se hace algo; broma = algo gracioso que retomar")


@tool("memory.learn", "Recordar para siempre un dato o una preferencia que Albert acaba de decir", Learn, describe=lambda a: f"Voy a recordar: {a.body[:200]}")
def learn(a):
    same = next((m for m in memory.search(a.title, limit=3) if m["title"].lower() == a.title.lower()), None)
    try:
        memory.update(same["id"], body=a.body) if same else memory.save(title=a.title, body=a.body, kind=a.kind, source="JARVIS", share=True, importance=4)
    except ValueError as e:
        raise ToolError(str(e)) from e
    return {"text": "Guardado."}


class Versions(Args):
    query: str = Field("", max_length=120, description="Recuerdo del que se quieren ver las versiones. Vacío = lo último cambiado o borrado")


@tool("memory.versions", "Ver cómo era un recuerdo antes o qué recuerdos se han borrado, con su número de versión", Versions, private=True)
def mversions(a):
    from ..router import norm
    v = [x for x in memory.versions(limit=200) if norm(a.query) in norm(x["data"]["title"] + " " + x["data"]["body"])][:12]
    return {"text": "\n".join(f"versión {x['id']} ({x['at'][:16].replace('T', ' ')}, {'borrado' if x['action'] == 'delete' else 'cambiado'}): {x['data']['title']}: {x['data']['body'][:200]}" for x in v) or "No hay versiones anteriores."}


class Version(Args):
    version: int = Field(ge=1)


@tool("memory.restore", "Devolver un recuerdo a una versión anterior, o recuperar uno borrado", Version)
def mrestore(a):
    m = memory.restore(a.version)
    if not m:
        raise ToolError("No existe esa versión.")
    return {"text": f"Recuperado: {m['title']}."}


class Done(Args):
    title: str = Field(min_length=2, max_length=200)


@tool("todo.done", "Marcar como hecha una tarea de Albert", Done)
def tdone(a):
    from ..router import norm
    with db.session() as s:
        r = s.query(db.Todo).filter(db.Todo.done.is_(False)).all()
        t = next((x for x in r if norm(x.title) == norm(a.title)), None) or next((x for x in r if norm(a.title) in norm(x.title)), None)
        if not t:
            raise ToolError("No encuentro esa tarea pendiente.")
        t.done, t.updated = True, db.now()
    events.emit("todo", t.dict())
    return {"text": f"Hecha: {t.title}."}


class Skill(Args):
    query: str = Field(min_length=2, max_length=200)


def skills():
    """Las habilidades de Albert: las suyas, las de sus extensiones y las de sus proyectos."""
    home, out = Path.home() / ".claude", {}
    files = [*home.glob("skills/*/SKILL.md"), *home.glob("plugins/synced/**/skills/*/SKILL.md"), *(Path.home() / "Desktop").glob("*/.claude/skills/*/SKILL.md")]
    for f in files:
        head = f.read_text("utf-8", "replace")[:3000]
        d = re.search(r"(?ms)^description:\s*(.+?)(?=^\w+:|^---)", head)
        out.setdefault(f.parent.name, (str(f), " ".join(d[1].strip(" >|\"'\n").split())[:400] if d else ""))
    return out


@tool("skill.find", "Buscar entre las habilidades de Albert (actas, RFC, propuestas, diseño, Azure, documentos…) la que dice cómo hacer una tarea. Devuelve la ruta: léela con Read y síguela", Skill)
def sfind(a):
    from ..router import norm
    ws = [w[:6] for w in recall.words(norm(a.query))]
    r = sorted(((sum(w in norm(n) for w in ws) * 2 + sum(w in norm(d) for w in ws), n, d, p) for n, (p, d) in skills().items()), reverse=True)
    r = [x for x in r if x[0]][:6]
    return {"text": "\n\n".join(f"{n}: {d}\nRuta: {p}" for _, n, d, p in r) or "Ninguna encaja."}


# --- Trabajos ---

ROLE = Literal["system", "developer", "research", "automation", "memory", "security"]


class Start(Args):
    goal: str = Field(min_length=8, max_length=8000, description="Encargo completo: qué, para qué, contexto, límites y cómo se sabrá que está bien")
    title: str = Field(min_length=3, max_length=70, description="Nombre corto")
    role: ROLE | None = Field(None, description="Especialista. Vacío = developer si hay proyecto, research si no")
    project: str | None = Field(None, max_length=200, description="Proyecto en el que trabajar (nombre aproximado). Vacío si no toca ninguno")
    chat: str | None = Field(None, pattern=r"^[0-9a-f-]{36}$", description="Id de un chat de Claude Code para continuarlo con su contexto")
    priority: int = Field(2, ge=1, le=3, description="3 urgente, 2 normal, 1 cuando se pueda")


def _parent():
    """La conversación desde la que se pide: ahí se contará el resultado."""
    d = here.get()
    if not d or not d.task_id:
        return None
    with db.session() as s:
        t = s.get(db.Task, d.task_id)
        return t.conversation_id if t and not s.get(db.Job, d.task_id) else None


def _state(ids):
    with db.session() as s:
        return [(t, s.get(db.Job, t.id)) for i in ids if (t := s.get(db.Task, i))]


@tool("work.start", "Poner a un especialista a trabajar en segundo plano: revisar el equipo, programar en un proyecto, continuar un chat, investigar a fondo, ordenar archivos, redactar documentos. Puede haber varios a la vez. Albert recibe el resultado al terminar", Start,
      describe=lambda a: f"Voy a poner en marcha «{a.title}»" + (f" en {a.project}" if a.project else ""))
async def start(a):
    from .. import work
    t = work.launch(a.goal, a.project, a.chat, title=a.title, role=a.role, priority=a.priority, parent=_parent())
    return {"text": f"{'En cola' if t['status'] == 'queued' and _state([t['id']])[0][0].status == 'queued' else 'En marcha'}: {a.title}" + (f", en {Path(work.job(t['id']).cwd).name}" if a.project or a.chat else "") + ". Se avisará al terminar.", "task": t["id"]}


class Item(Start):
    after: list[int] = Field(default_factory=list, max_length=8, description="Números (desde 1) de los encargos de esta lista que tienen que terminar antes. Vacío = a la vez que los demás")


class Plan(Args):
    tasks: list[Item] = Field(min_length=1, max_length=8)


@tool("work.plan", "Repartir de una vez varios encargos entre especialistas que trabajan a la vez. Úsalo cuando Albert pide varias cosas en una frase", Plan,
      describe=lambda a: "Voy a repartir: " + "; ".join(x.title for x in a.tasks))
async def wplan(a):
    from .. import crew
    ids = crew.plan(a.tasks, parent=_parent())
    return {"text": "\n".join(f"{crew.ROLES[j.role].name}: {t.title} — {'en cola' if t.status == 'queued' else 'en marcha'} [id {t.id}]" for t, j in _state(ids)) + "\nSe avisará de cada resultado y al acabar todos.",
            "visual": {"type": "steps", "title": "Encargos", "items": [{"label": t.title, "detail": crew.ROLES[j.role].name} for t, j in _state(ids)]}}


class Progress(Args):
    percent: int = Field(ge=0, le=99)
    doing: str = Field(min_length=3, max_length=160, description="Qué estás haciendo ahora, en pocas palabras y en castellano")


@tool("work.progress", "Decir por dónde va tu trabajo. Albert lo ve en pantalla", Progress)
def wprogress(a):
    from .. import crew
    d = here.get()
    if d and d.task_id:
        crew.report(d.task_id, a.percent, a.doing)
    return {"text": "Apuntado."}


STATES = {"completed": "terminado", "failed": "fallido", "cancelled": "parado", "awaiting_approval": "espera permiso", "queued": "en cola", "paused": "en pausa"}


@tool("work.list", "Trabajos en marcha, en cola, en pausa y terminados hace poco, con lo que está haciendo cada uno", private=True)
def wlist(a):
    from .. import crew
    with db.session() as s:
        rows = s.query(db.Task, db.Job).join(db.Job, db.Job.task_id == db.Task.id).order_by(db.Task.created.desc()).limit(14).all()
    out = [(t.title, crew.ROLES[j.role].name if j.role in crew.ROLES else "JARVIS", STATES.get(t.status, f"en marcha, {j.progress} %" if j.progress else "en marcha"), (t.result or j.step or "")[:600], t.id) for t, j in rows]
    live = [x for x in out if x[2] not in ("terminado", "fallido", "parado")]
    say = f"{len(live)} en marcha: " + "; ".join(f"{x[0]}, {x[2]}" for x in live[:4]) if live else f"Ahora mismo no hay nada en marcha. Lo último: {out[0][0]}, {out[0][2]}." if out else "No hay trabajos."
    return {"text": say + ("\n\n" + "\n\n".join(f"{n} ({p}) — {e}. {r} [id {i}]" for n, p, e, r, i in out) if out and here.get() else ""), "visual": table(["Trabajo", "Quién", "Estado"], [x[:3] for x in out[:8]]) if out else None}


class Which(Args):
    id: str | None = Field(None, pattern=r"^[0-9a-f]{16}$", description="Vacío = el último")


class Control(Args):
    action: Literal["stop", "pause", "resume", "priority"]
    id: str | None = Field(None, pattern=r"^(?:[0-9a-f]{16}|todos)$", description="Id del trabajo, «todos», o vacío para el último")
    priority: int = Field(3, ge=1, le=3, description="Solo para priority: 3 urgente, 2 normal, 1 cuando se pueda")


@tool("work.control", "Parar, pausar, seguir o cambiar la prioridad de un trabajo o de todos", Control)
async def wcontrol(a):
    from .. import crew
    rows = crew.prioritize(a.id, a.priority) if a.action == "priority" else {"stop": crew.stop, "pause": crew.pause, "resume": crew.resume}[a.action](a.id)
    if not rows:
        raise ToolError("No hay ningún trabajo en pausa." if a.action == "resume" else "No hay ningún trabajo en marcha.")
    verb = {"stop": "Parado", "pause": "En pausa", "resume": "Sigue", "priority": "Prioridad cambiada"}[a.action]
    return {"text": f"{verb}: {', '.join(t.title for t in rows)}."}


@tool("work.stop", "Parar un trabajo en marcha", Which)
async def wstop(a):
    from .. import crew
    rows = crew.stop(a.id)
    if not rows:
        raise ToolError("No hay ningún trabajo en marcha.")
    return {"text": f"He parado «{rows[0].title}»."}


@tool("work.undo", "Deshacer lo último que JARVIS ha cambiado: un trabajo en un proyecto o un archivo", Which)
async def wundo(a):
    from .. import work
    return {"text": await work.revert(a.id) or "No hay nada que deshacer."}


class Improve(Args):
    goal: str = Field(min_length=8, max_length=4000, description="Qué quiere notar distinto Albert, con sus ejemplos")
    title: str = Field(min_length=4, max_length=60, description="La mejora en pocas palabras, por ejemplo: decir la hora al instante")


@tool("self.improve", "Cambiar o mejorar al propio JARVIS: lo programa en una copia, lo prueba y, si Albert acepta, se actualiza solo", Improve, describe=lambda a: f"Voy a trabajar en mejorarme: {a.goal[:160]}")
async def improve(a):
    from .. import work
    work.launch(a.goal, kind="improve", title="Mejorarme: " + a.title)
    return {"text": "En marcha. Trabajo sobre una copia; cuando pase las pruebas, Albert decide si se instala."}


@tool("self.rollback", "Quitar la última mejora instalada y volver a la versión anterior de JARVIS", describe=lambda a: "Voy a quitar la última mejora y a reiniciarme", level=SUPERVISED)
def rollback(a):
    from .. import improve
    return {"text": improve.rollback()}
