"""Registro de herramientas. `execute` es el único camino para ejecutar una."""
import asyncio
import hashlib
import inspect
import json
import re
import time
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, ValidationError

from .. import db, events

here: ContextVar = ContextVar("door", default=None)     # la puerta por la que ha llegado la petición
AUTO, SUPERVISED, ALWAYS = "auto", "supervised", "always"


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolError(Exception):
    pass


class NeedsApproval(Exception):
    def __init__(self, tool, args, reason, fingerprint):
        super().__init__(reason)
        # `data` y no `args`: Exception.args está reservado y lo convertiría en tupla.
        self.tool, self.data, self.reason, self.fingerprint = tool, args, reason, fingerprint


@dataclass
class Tool:
    name: str
    description: str
    args: type[Args]
    fn: Callable
    level: str = AUTO
    private: bool = False           # el resultado contiene datos personales
    execution: str = "local"
    describe: Callable | None = None        # frase clara para pedir permiso
    fingerprint: Callable | None = None     # ata el permiso al contenido exacto
    calm: Callable | None = None            # con autonomía alta: ¿estos datos en concreto son inocuos?


REGISTRY: dict[str, Tool] = {}


def tool(name, description, args=Args, **kw):
    def deco(fn):
        REGISTRY[name] = Tool(name, description, args, fn, **kw)
        return fn
    return deco


def args_hash(t: Tool, a: Args) -> str:
    extra = t.fingerprint(a) if t.fingerprint else ""
    raw = json.dumps([t.name, a.model_dump(mode="json"), extra], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def policy(t: Tool, cloud: bool, a=None) -> str | None:
    """None = permitido. Texto = motivo por el que hay que preguntar."""
    if t.level == ALWAYS:
        return "Esta acción siempre necesita tu permiso."
    if t.level == SUPERVISED and t.name not in db.get_setting("auto_supervised") and not (t.calm and a is not None and db.get_setting("autonomy") != "prudente" and t.calm(a)):
        return "Esta acción cambia algo en el equipo."
    if cloud and t.private and not db.get_setting("cloud_private"):
        return "El resultado contiene datos privados y se enviaría a Claude."
    return None


def audit(task_id, agent, name, args, outcome, detail="", ms=0):
    short = {k: (v[:300] + "…" if isinstance(v, str) and len(v) > 300 else v) for k, v in (args or {}).items()}
    with db.session() as s:
        s.add(db.Audit(task_id=task_id, agent=agent, tool=name, args=short, outcome=outcome, detail=str(detail)[:500], ms=ms))


async def execute(name: str, raw: dict, *, agent="core", allowed=None, task_id=None, cloud=False, approval_id=None) -> dict[str, Any]:
    t = REGISTRY.get(name)
    if not t or (allowed is not None and name not in allowed):
        audit(task_id, agent, name, raw, "denied", "Herramienta no disponible para este agente")
        raise ToolError(f"La herramienta «{name}» no está disponible para este agente.")
    try:
        a = t.args.model_validate(raw or {})
    except ValidationError as e:
        msg = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
        audit(task_id, agent, name, raw, "denied", msg)
        raise ToolError(f"Datos no válidos para {name}: {msg}") from e
    reason = policy(t, cloud, a)
    if reason:
        h = args_hash(t, a)
        ok = False
        if approval_id:
            with db.session() as s:     # se consume una sola vez y solo para estos datos exactos
                ok = s.query(db.Approval).filter(
                    db.Approval.id == approval_id, db.Approval.task_id == task_id, db.Approval.tool == name,
                    db.Approval.status == "approved", db.Approval.args_hash == h).update({"status": "used"}) == 1
        if not ok:
            text = t.describe(a) if t.describe else t.description + "."
            raise NeedsApproval(t, a, f"{text} {reason}", h)
    t0 = time.perf_counter()

    def ms():
        return int((time.perf_counter() - t0) * 1000)

    dump = a.model_dump(mode="json")
    try:
        r = await t.fn(a) if inspect.iscoroutinefunction(t.fn) else await asyncio.to_thread(t.fn, a)
    except asyncio.CancelledError:
        audit(task_id, agent, name, dump, "error", "Cancelada", ms())
        raise
    except Exception as e:
        audit(task_id, agent, name, dump, "error", e, ms())
        raise ToolError(str(e) or type(e).__name__) from e
    audit(task_id, agent, name, dump, "ok", "", ms())
    events.emit("tool", {"task_id": task_id, "agent": agent, "tool": name, "text": re.split(r"[.:;(]", t.description)[0].strip(), "ms": ms()})
    r = r if isinstance(r, dict) else {"text": str(r)}
    r["private"] = t.private
    return r


def catalog(names):
    out = []
    for n in names:
        if t := REGISTRY.get(n):
            sch = t.args.model_json_schema()
            out.append({"name": t.name, "description": t.description, "level": t.level, "private": t.private,
                        "execution": t.execution, "args": sch.get("properties", {}), "required": sch.get("required", [])})
    return out


def table(cols, rows, title=""):
    return {"type": "table", "title": title, "columns": list(cols), "rows": [[str(c) for c in r] for r in rows]}


def bars(items, unit="", maximum=None, title=""):
    return {"type": "bars", "title": title, "unit": unit, "max": maximum, "items": [{"label": str(k), "value": v} for k, v in items]}


def load():
    from . import assist, browser, cloud, desktop, dev, files, personal, system  # noqa: F401
