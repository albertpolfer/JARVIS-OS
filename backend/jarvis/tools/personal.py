import ast
import operator
from datetime import datetime
from typing import Literal

from pydantic import Field

from .. import db, events, memory
from . import SUPERVISED, Args, ToolError, table, tool


class MemQ(Args):
    query: str = Field("", max_length=200)


@tool("memory.search", "Buscar en la memoria personal", MemQ, private=True)
def msearch(a):
    r = memory.search(a.query, limit=8)
    if not r:
        return {"text": "No tengo nada guardado sobre eso."}
    return {"text": r[0]["body"] if len(r) == 1 else f"He encontrado {len(r)} recuerdos. El más cercano: {r[0]['body']}",
            "visual": table(["Recuerdo", "Detalle"], [(m["title"], m["body"][:300]) for m in r]) if len(r) > 1 else None}


class MemSave(Args):
    title: str = Field(min_length=2, max_length=120)
    body: str = Field(min_length=2, max_length=8000)
    kind: Literal["personal", "project", "knowledge", "working"] = "personal"
    importance: int = Field(3, ge=1, le=5)


@tool("memory.propose", "Proponer un recuerdo; Albert lo confirma en Memoria", MemSave)
def mpropose(a):
    memory.save(**a.model_dump(), source="JARVIS", status="proposed")
    return {"text": f"Te propongo recordar «{a.title}». Confírmalo en Memoria."}


class TodoNew(Args):
    title: str = Field(min_length=2, max_length=200)
    due: str | None = Field(None, pattern=r"^\d{4}-\d\d-\d\d$")


@tool("todo.create", "Apuntar una tarea pendiente para Albert", TodoNew)
def tnew(a):
    with db.session() as s:
        t = db.Todo(**a.model_dump())
        s.add(t)
        s.flush()
    events.emit("todo", t.dict())
    return {"text": f"Apuntado: {a.title}" + (f", para el {datetime.fromisoformat(a.due):%d/%m}" if a.due else "") + "."}


@tool("todo.list", "Tareas pendientes de Albert", private=True)
def tlist(a):
    with db.session() as s:
        r = s.query(db.Todo).filter(db.Todo.done.is_(False)).order_by(db.Todo.due.is_(None), db.Todo.due).all()
    return {"text": f"Tienes {len(r)} tareas pendientes." if r else "No tienes tareas pendientes.",
            "visual": table(["Tarea", "Fecha"], [(t.title, t.due or "") for t in r]) if r else None}


@tool("project.list", "Proyectos, siguiente paso y fecha límite", private=True)
def plist(a):
    with db.session() as s:
        r = s.query(db.Project).filter(db.Project.status != "closed").order_by(db.Project.due.is_(None), db.Project.due).all()
    return {"text": f"{len(r)} proyectos abiertos." if r else "Aún no hay proyectos.",
            "visual": table(["Proyecto", "Siguiente paso", "Fecha"], [(p.name, p.next_step, p.due or "") for p in r]) if r else None}


class Remind(Args):
    title: str = Field(min_length=2, max_length=200)
    run_at: str | None = Field(None, description="Fecha y hora local ISO, p. ej. 2027-01-31T09:00")
    cron: str | None = Field(None, description="Cron de 5 campos en hora local; días de la semana con nombre: mon-fri")


@tool("reminder.create", "Crear un recordatorio puntual (run_at) o periódico (cron)", Remind)
def remind(a):
    from .. import scheduler
    s = scheduler.create(title=a.title, kind="reminder", run_at=a.run_at, cron=a.cron)
    return {"text": f"Te lo recordaré: {a.title} ({scheduler.human(s)})."}


class Sched(Remind):
    prompt: str = Field(min_length=3, max_length=2000)


@tool("schedule.create", "Programar un encargo para que JARVIS lo ejecute solo", Sched, level=SUPERVISED,
      describe=lambda a: f"Voy a programar «{a.title}»: {a.prompt} ({a.cron or a.run_at}).")
def sched(a):
    from .. import scheduler
    s = scheduler.create(title=a.title, kind="prompt", prompt=a.prompt, run_at=a.run_at, cron=a.cron)
    return {"text": f"Programado: {a.title} ({scheduler.human(s)})."}


OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
       ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}


def calc(expr):
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return n.value
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            x, y = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and (abs(y) > 200 or abs(x) > 1e6):
                raise ToolError("Ese cálculo es demasiado grande.")
            return OPS[type(n.op)](x, y)
        raise ToolError("Solo sé calcular operaciones con números.")
    try:
        return ev(ast.parse(expr.strip(), mode="eval"))
    except (SyntaxError, ZeroDivisionError, OverflowError, ValueError) as e:
        raise ToolError("No puedo resolver esa operación.") from e


def es_num(v):
    if isinstance(v, complex):
        raise ToolError("El resultado no es un número real.")
    s = f"{round(v, 8):,}" if abs(v) < 1e15 else f"{v:.6g}"
    s = s[:-2] if s.endswith(".0") else s
    return s.translate(str.maketrans(",.", ".,"))


class Calc(Args):
    expression: str = Field(min_length=1, max_length=200)


@tool("calc", "Calcular una operación aritmética", Calc)
def calc_tool(a):
    return {"text": f"{a.expression.strip()} = {es_num(calc(a.expression))}"}


@tool("memory.save", "Guardar un recuerdo dictado por Albert. Solo lo usa el enrutador local, ningún agente", MemSave)
def msave(a):
    memory.save(**a.model_dump(), source="Albert", status="confirmed")
    return {"text": "Guardado en la memoria."}
