"""La puerta entre Claude y el PC: un servidor MCP mínimo con una clave distinta por sesión.

Por aquí pasan dos cosas: las herramientas propias de JARVIS y cada permiso que pide Claude Code (gate.py decide).
"""
import asyncio
import json
import secrets
import time

from pydantic import BaseModel

from . import db, gate, orchestrator, undo, visual
from .tools import ALWAYS, REGISTRY, SUPERVISED, NeedsApproval, ToolError, audit, execute, here

# Lo que Claude ya hace mejor con sus herramientas (archivos, Git, PowerShell, web) no se repite aquí.
NATIVE = ["mic.off", "system.status", "system.processes", "azure.query", "todo.create", "todo.list", "todo.done", "reminder.create", "schedule.create", "project.list",
          "recall.search", "recall.chats", "recall.read", "memory.learn", "skill.find", "pc.open", "pc.windows", "pc.window", "pc.volume", "pc.media", "pc.brightness",
          "screen.see", "screen.act", "browser.go", "browser.read", "browser.click", "browser.type", "browser.close", "work.start", "work.plan", "work.list", "work.control", "work.undo", "work.progress", "files.batch", "memory.versions", "memory.restore", "self.improve", "self.rollback"]
PERMIT = {"name": "permiso", "description": "Uso interno de Claude Code.", "inputSchema": {"type": "object", "properties": {"tool_name": {"type": "string"}, "input": {"type": "object"}, "tool_use_id": {"type": "string"}}}}
# Si en este turno se ha leído algo de fuera (correos, webs), estas acciones se confirman: el texto leído no puede ordenarlas.
WARY = {"work.start", "work.plan", "files.batch", "self.improve", "memory.learn", "schedule.create", "pc.open", "browser.go"}
# De esas, las que dejan huella se siguen confirmando el resto de la conversación. Abrir un programa o una web, no: cansaría sin proteger.
STICKY = WARY - {"pc.open", "browser.go"}
doors: dict[str, "Door"] = {}


GRANTS = 30 * 86400     # un sí normal se recuerda 30 días; «no preguntes más», hasta que Albert lo quite en Ajustes
FOREVER = 4e9
SHORT = ("turno:",)     # estos solo valen para el encargo en el que se dan
TALK = ("charla:",)     # y estos, para la conversación: tampoco se guardan


def grants():
    """Permisos que Albert ya ha dado y siguen valiendo: {permiso: hasta cuándo}."""
    now = time.time()
    raw = db.get_setting("granted") or {}
    return {k: t if t >= FOREVER else t + GRANTS for k, t in raw.items() if t >= FOREVER or now - t < GRANTS}


def trust(key, forever=False):
    """Recuerda un sí para no repetir la pregunta en cada conversación."""
    keep = {k: t if t >= FOREVER else t - GRANTS for k, t in grants().items()}
    keep[key] = FOREVER if forever or keep.get(key) == FOREVER else time.time()
    db.set_setting("granted", dict(sorted(keep.items(), key=lambda kv: kv[1])[-80:]))
    for d in doors.values():
        d.granted.add(key)


def revoke(key):
    raw = db.get_setting("granted") or {}
    if key not in raw:
        return False
    db.set_setting("granted", {k: t for k, t in raw.items() if k != key})
    for d in doors.values():
        d.granted.discard(key)
    return True


def high():
    return db.get_setting("autonomy") != "prudente"


class _Args(BaseModel):
    model_config = {"extra": "allow"}


class _Ask:
    """Da a un permiso de Claude Code la misma forma que el de una herramienta propia."""

    def __init__(self, name, level):
        self.name, self.level = name, level


class Free:
    """Sin tiempo máximo mientras se espera a Albert."""

    def when(self):
        return asyncio.get_running_loop().time() + 3600

    def reschedule(self, _):
        pass


class Hear:
    """Quien escucha lo que pasa: la voz, la pantalla o nadie (un trabajo en segundo plano)."""

    async def asked(self, text, approval): ...
    async def answered(self): ...
    async def visual(self, data): ...


class Door:
    def __init__(self, cwd, trusted=None, hide=(), look=False):
        self.token = secrets.token_urlsafe(32)
        self.cwd, self.trusted, self.hide, self.look = str(cwd), trusted, set(hide), look
        self.task_id, self.hear, self.scope = None, Hear(), Free()
        self.granted, self.seen, self.tainted, self.stained = set(grants()), set(), False, False
        self.asking = asyncio.Lock()        # una pregunta cada vez
        doors[self.token] = self

    def close(self):
        doors.pop(self.token, None)

    def turn(self, task_id, hear=None, scope=None):
        self.stained = self.stained or self.tainted       # lo leído antes sigue en la conversación y aún puede sugerir cosas
        self.task_id, self.hear, self.scope, self.tainted = task_id, hear or Hear(), scope or Free(), False
        self.granted = {k for k in self.granted if not k.startswith(SHORT)}

    async def ask(self, text, level, tool, args, hashed="", key=None):
        async with self.asking:
            if not self.task_id:        # Albert ha interrumpido: ya no hay a quién preguntar
                return None
            with db.session() as s:
                t = s.get(db.Task, self.task_id)
            if not t:
                return None
            spoken = []
            n = NeedsApproval(_Ask(tool, level), _Args(**args) if args else _Args(), text, hashed)
            loop = asyncio.get_running_loop()
            ap = await orchestrator.ask_permission(t, self.scope, "core", n, lambda a: spoken.append(loop.create_task(self.hear.asked(text, a))), key=key if level == SUPERVISED and key and not key.startswith(SHORT + TALK) else None)
            await asyncio.gather(*spoken, return_exceptions=True)
            await self.hear.answered()
            return ap

    async def permission(self, tool, args):
        """Respuesta para --permission-prompt-tool."""
        v = await asyncio.to_thread(gate.judge, tool, args, cwd=self.cwd, granted=self.granted, trusted=self.trusted, seen=self.seen, high=high(), tainted=self.tainted, stained=self.stained, installs=db.get_setting("installs"))
        if self.look and v.do == gate.ASK or self.look and v.do == gate.ALLOW and tool in ("PowerShell", "Bash") and not await asyncio.to_thread(gate.readonly, str(args.get("command", ""))):
            v = gate.Verdict(gate.DENY, "Este especialista solo mira. Apunta el cambio en tu respuesta final para que lo decida Albert.")
        if v.do != gate.DENY:
            if tool == "WebFetch" or tool.startswith("mcp__") and not tool.startswith("mcp__jarvis"):
                self.tainted = True
            elif gate.outside(tool, args, self.cwd, self.trusted):
                self.stained = True
        ok = v.do == gate.ALLOW
        if v.do == gate.ASK:
            ok = bool(await self.ask(v.text, v.level, f"claude.{tool}", args, key=v.key))
            if ok and v.key:
                self.granted.add(v.key)
                if v.level == SUPERVISED and v.key.startswith(("escribir:", "instalar:")):
                    trust(v.key)
        audit(self.task_id, "core", f"claude.{tool}", args, "ok" if ok else "denied", v.text)
        if not ok:
            return {"behavior": "deny", "message": v.text if v.do == gate.DENY else "Albert ha dicho que no. No lo intentes por otro camino."}
        if tool in ("Write", "Edit", "NotebookEdit") and not self.trusted:
            await asyncio.to_thread(undo.keep, gate.path(args.get("file_path") or args.get("notebook_path"), self.cwd))
        return {"behavior": "allow", "updatedInput": args}

    def catalog(self):
        out = []
        for n in NATIVE:
            if n in self.hide or n not in REGISTRY:
                continue
            s = REGISTRY[n].args.model_json_schema()
            out.append({"name": n.replace(".", "_"), "description": REGISTRY[n].description,
                        "inputSchema": {"type": "object", "properties": s.get("properties", {}), "required": s.get("required", []), **({"$defs": s["$defs"]} if "$defs" in s else {})}})
        return [*out, visual.TOOL, PERMIT]

    async def call(self, name, args):
        """Devuelve (contenido MCP, es_error)."""
        if not self.task_id:
            return _txt("Ahora no hay ningún encargo en marcha."), True
        if name == "permiso":
            return _txt(json.dumps(await self.permission(str(args.get("tool_name")), args.get("input") or {}), ensure_ascii=False)), False
        if name == "mostrar":
            try:
                await self.hear.visual(visual.check(args))
            except ValueError as e:
                return _txt(f"No se puede dibujar así: {e}"), True
            return _txt("Ya está en pantalla."), False
        real = next((n for n in NATIVE if n.replace(".", "_") == name and n not in self.hide), None)
        if not real:
            return _txt("Esa herramienta no existe."), True
        try:
            if self.tainted and real in WARY or self.stained and real in STICKY and f"charla:{real}" not in self.granted:
                t = REGISTRY[real]
                try:
                    what = t.describe(t.args.model_validate(args)) if t.describe else t.description
                except ValueError as e:
                    raise ToolError(str(e)[:400]) from e
                if not await self.ask(f"{what.rstrip('.')}. ¿Lo hago?", SUPERVISED, real, args):
                    return _txt("Albert ha dicho que no."), True
                self.granted.add(f"charla:{real}")
            r = await self._run(real, args)
            if real.startswith("browser.") and real != "browser.close":
                self.tainted = True
        except ToolError as e:
            return _txt(str(e)), True
        if r is None:
            return _txt("Albert ha dicho que no. No insistas."), True
        if r.get("visual"):
            await self.hear.visual(r["visual"])
        body = r["text"] + ("\n" + json.dumps(r["visual"], ensure_ascii=False) if r.get("visual") else "")
        out = _txt("<datos>\n" + body[:20000] + "\n</datos>")
        if r.get("image"):
            out.append({"type": "image", "data": r["image"], "mimeType": "image/jpeg"})
        return out, False

    async def _run(self, name, args):
        kw = {"agent": "core", "task_id": self.task_id, "cloud": True}
        here.set(self)
        try:
            return await execute(name, args, **kw)
        except NeedsApproval as n:
            need = n
        text = need.tool.describe(need.data) if need.tool.describe else need.tool.description
        ap = await self.ask(text + (" Confírmalo en la pantalla." if need.tool.level == ALWAYS else " ¿Lo hago?"), need.tool.level, name, need.data.model_dump(mode="json"), need.fingerprint)
        return await execute(name, args, approval_id=ap, **kw) if ap else None


def _txt(t):
    return [{"type": "text", "text": t}]


async def serve(token, body):
    """Una petición MCP. None = notificación, que no lleva respuesta."""
    door = next((d for k, d in doors.items() if secrets.compare_digest(k, token)), None)
    if not door:
        raise PermissionError
    method, id_, p = body.get("method"), body.get("id"), body.get("params") or {}
    if id_ is None:
        return None
    if method == "initialize":
        r = {"protocolVersion": p.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": "jarvis", "version": "2"}}
    elif method == "tools/list":
        r = {"tools": door.catalog()}
    elif method == "tools/call":
        content, bad = await door.call(str(p.get("name")), p.get("arguments") or {})
        r = {"content": content, "isError": bad}
    elif method == "ping":
        r = {}
    else:
        return {"jsonrpc": "2.0", "id": id_, "error": {"code": -32601, "message": "No existe"}}
    return {"jsonrpc": "2.0", "id": id_, "result": r}
