"""Herramientas del asistente: recordar, trabajar en proyectos, aprender y mejorarse."""
import re
from pathlib import Path
from typing import Literal

from pydantic import Field

from .. import db, events, memory, recall
from . import SUPERVISED, Args, ToolError, table, tool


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
    body: str = Field(min_length=5, max_length=1000, description="El dato o la preferencia, en una frase completa")


@tool("memory.learn", "Recordar para siempre un dato o una preferencia que Albert acaba de decir", Learn, describe=lambda a: f"Voy a recordar: {a.body[:200]}")
def learn(a):
    same = next((m for m in memory.search(a.title, limit=3) if m["title"].lower() == a.title.lower()), None)
    try:
        memory.update(same["id"], body=a.body) if same else memory.save(title=a.title, body=a.body, source="JARVIS", share=True, importance=4)
    except ValueError as e:
        raise ToolError(str(e)) from e
    return {"text": "Guardado."}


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

class Start(Args):
    goal: str = Field(min_length=8, max_length=8000, description="Encargo completo: qué, para qué, contexto, límites y cómo se sabrá que está bien")
    title: str = Field(min_length=3, max_length=70, description="Nombre corto")
    project: str | None = Field(None, max_length=200, description="Proyecto en el que trabajar (nombre aproximado). Vacío si no toca ninguno")
    chat: str | None = Field(None, pattern=r"^[0-9a-f-]{36}$", description="Id de un chat de Claude Code para continuarlo con su contexto")


@tool("work.start", "Poner a otro Claude a trabajar en segundo plano: programar en un proyecto, continuar un chat, investigar a fondo, redactar documentos. Puede haber varios a la vez. Albert recibe el resultado al terminar", Start,
      describe=lambda a: f"Voy a poner en marcha «{a.title}»" + (f" en {a.project}" if a.project else ""))
async def start(a):
    from .. import work
    t = work.launch(a.goal, a.project, a.chat, title=a.title)
    return {"text": f"En marcha: {a.title}" + (f", en {Path(work.job(t['id']).cwd).name}" if a.project or a.chat else "") + ". Se avisará al terminar.", "task": t["id"]}


@tool("work.list", "Trabajos en marcha y terminados hace poco, con lo último que han hecho", private=True)
def wlist(a):
    with db.session() as s:
        rows = s.query(db.Task, db.Job).join(db.Job, db.Job.task_id == db.Task.id).order_by(db.Task.created.desc()).limit(12).all()
        out = []
        for t, j in rows:
            last = s.query(db.TaskLog).filter(db.TaskLog.task_id == t.id).order_by(db.TaskLog.id.desc()).first()
            out.append((t.title, Path(j.cwd).name, {"completed": "terminado", "failed": "fallido", "cancelled": "parado", "awaiting_approval": "espera permiso"}.get(t.status, "en marcha"), (t.result or (last.text if last else ""))[:600], t.id))
    return {"text": "\n\n".join(f"{n} ({p}) — {e}. {r} [id {i}]" for n, p, e, r, i in out) or "No hay trabajos.", "visual": table(["Trabajo", "Dónde", "Estado"], [x[:3] for x in out[:6]]) if out else None}


class Which(Args):
    id: str | None = Field(None, pattern=r"^[0-9a-f]{16}$", description="Vacío = el último")


@tool("work.stop", "Parar un trabajo en marcha", Which)
async def wstop(a):
    from .. import orchestrator
    with db.session() as s:
        q = s.query(db.Task).join(db.Job, db.Job.task_id == db.Task.id).filter(db.Task.status.in_(orchestrator.ACTIVE))
        t = (q.filter(db.Task.id == a.id) if a.id else q.order_by(db.Task.created.desc())).first()
    if not t or not orchestrator.cancel(t.id):
        raise ToolError("No hay ningún trabajo en marcha.")
    return {"text": f"He parado «{t.title}»."}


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
