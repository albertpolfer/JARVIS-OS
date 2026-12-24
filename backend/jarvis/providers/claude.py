"""Claude Code como proveedor: usa el programa oficial, con la sesión que Albert ya tiene.

- Nunca lee ni copia credenciales: solo lanza `claude -p`.
- Quita del entorno toda variable ANTHROPIC_*/CLAUDE*: una clave de API tendría prioridad y generaría cobros.
- No usa --bare, que ignora la suscripción, ni modos que salten permisos.
"""
import asyncio
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

from .. import config, db, proc, usage
from . import ProviderError

name = "Claude Code"
execution = "cloud"
_status = {"at": 0.0, "value": None}
_one = asyncio.Lock()
_limited = {"until": 0.0, "message": ""}


def executable():
    names = [config.ROOT / ".tools/claude/node_modules/@anthropic-ai/claude-code/bin/claude.exe", Path.home() / ".local/bin/claude.exe"]
    found = next((p for p in names if p.is_file()), None) or shutil.which("claude.exe") or shutil.which("claude")
    return None if not found or str(found).lower().endswith((".cmd", ".bat", ".ps1")) else str(found)


def _drop():
    return {k.upper() for k in os.environ if k.upper().startswith(("ANTHROPIC", "CLAUDE"))}


async def status(refresh=False):
    """Estado sin gastar uso del plan."""
    if not db.get_setting("claude_enabled"):
        return {"ready": False, "state": "off", "text": "Claude está desactivado en Ajustes."}
    async with _one:        # recién encendido el PC tarda: que no se lancen varias comprobaciones a la vez
        v = await _look(refresh)
    if v["ready"] and _limited["until"] > time.time():
        return {"ready": False, "state": "limited", "text": _limited["message"], "until": _limited["until"]}
    return v


async def _look(refresh):
    # Un fallo se vuelve a mirar enseguida: con el PC recién encendido, Claude Code puede tardar más de medio minuto en contestar.
    if not refresh and _status["value"] and time.time() - _status["at"] < (10 if _status["value"]["state"] == "error" else 300):
        v = _status["value"]
    else:
        exe = executable()
        if not exe:
            v = {"ready": False, "state": "missing", "text": "Falta instalar Claude Code."}
        else:
            try:
                _, o, _ = await proc.run([exe, "auth", "status"], drop=_drop(), timeout=75)
                d = json.loads(o)
                if d.get("loggedIn") and d.get("authMethod") == "claude.ai":
                    v = {"ready": True, "state": "ready", "text": f"Claude conectado con tu plan {str(d.get('subscriptionType') or '').capitalize()}.".replace("plan .", "plan.")}
                elif d.get("loggedIn"):
                    v = {"ready": False, "state": "api", "text": "Claude Code usa una clave de API. JARVIS no la usa para evitar cobros."}
                else:
                    v = {"ready": False, "state": "login", "text": "Falta iniciar sesión en Claude Code."}
            except (ValueError, OSError, TimeoutError):
                v = {"ready": False, "state": "error", "text": "Claude Code no responde. Sigo probando solo."}
        _status.update(at=time.time(), value=v)
    return v


def _fail(msg, api_status):
    if api_status == 429 or re.search(r"usage limit|limit reached|rate.?limit|hit your .*limit", msg, re.I):
        m = re.search(r"\|(\d{10})", msg)
        _limited.update(until=float(m.group(1)) if m else time.time() + 900,
                        message="Has llegado al límite de uso de Claude. Lo local sigue funcionando.")
        raise ProviderError(_limited["message"], "limited")
    if api_status == 401 or re.search(r"login|logged|authenticat|oauth", msg, re.I):
        _status["at"] = 0
        raise ProviderError("Claude Code necesita que vuelvas a iniciar sesión.", "login")
    raise ProviderError(f"Claude no ha podido responder: {msg}")


TOOLS = "Read,Glob,Grep,Write,Edit,PowerShell,WebSearch,WebFetch,ToolSearch,Task"
CLOSED = ("Read(**/.env),Read(**/.env.*),Read(**/*.pem),Read(**/*.pfx),Read(**/*.p12),Read(**/*.key),Read(**/*.kdbx),Read(**/.ssh/**),Read(**/.aws/**),Read(**/.azure/**),"
          "Read(**/.credentials.json),Read(**/*recovery-phrase*)")


class Live:
    """Una sesión del Claude Code oficial, abierta y con todo su poder: archivos, PowerShell, web y los conectores de la cuenta.

    Todo lo que no es inocuo pasa antes por JARVIS (--permission-prompt-tool): decide gate.py y, si hace falta, Albert.
    """

    def __init__(self, system, token, *, cwd=None, model=None, effort="low", append=False, keep=False, resume=None, tools=TOOLS):
        self.system, self.token, self.cwd, self.model, self.effort = system, token, cwd, model, effort
        self.append, self.keep, self.resume, self.tools = append, keep, resume, tools
        self.p = self.q = self.reader = self.session = None
        self.lost = False       # se cerró a media conversación: mind.py abre otra con lo hablado
        self.lock, self.pending, self.cfg = asyncio.Lock(), False, None
        self.used = time.time()

    async def start(self):
        async with self.lock:
            if self.p and self.p.returncode is None:
                return
            st = await status()
            if not st["ready"]:
                raise ProviderError(st["text"], st["state"])
            cwd = Path(self.cwd or config.DATA / "claude-cwd")
            cwd.mkdir(exist_ok=True)
            keys = config.DATA / "claude-mcp"       # la clave va en un archivo y no en la línea de órdenes, que otros programas pueden ver
            keys.mkdir(exist_ok=True)
            self.cfg = keys / f"{os.urandom(6).hex()}.json"
            self.cfg.write_text(json.dumps({"mcpServers": {"jarvis": {"type": "http", "url": f"http://127.0.0.1:{config.PORT}/mcp", "alwaysLoad": True, "headers": {"Authorization": f"Bearer {self.token}"}}}}))
            env = {k: v for k, v in os.environ.items() if k.upper() not in _drop()} | {"MCP_TOOL_TIMEOUT": "1900000", "ENABLE_TOOL_SEARCH": "true", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
            base = Path(sys.base_prefix)      # «python» en Windows puede ser el acceso directo de la tienda: se pone delante el de verdad
            env = {k: v for k, v in env.items() if not k.upper().startswith("JARVIS_")}      # lo que pruebe no debe tocar los datos de verdad
            venv = next((v for v in (cwd / ".venv/Scripts", cwd / "backend/.venv/Scripts", *([config.ROOT / ".venv/Scripts"] if cwd.parent.name == ".mejoras" else [])) if v.is_dir()), None)
            env["PATH"] = os.pathsep.join([*([str(venv)] if venv else []), str(base), str(base / "Scripts"), env.get("PATH") or env.get("Path", "")])
            session = ["--resume", self.session or self.resume, *(["--fork-session"] if not self.session else [])] if self.session or self.resume else [] if self.keep else ["--no-session-persistence"]
            self.p = await asyncio.create_subprocess_exec(
                executable(), "-p", "--mcp-config", str(self.cfg), "--setting-sources", "", "--disable-slash-commands", *session,
                "--permission-mode", "default", "--permission-prompt-tool", "mcp__jarvis__permiso", "--disallowedTools", CLOSED,
                "--model", self.model or db.get_setting("voice")["model"], "--effort", self.effort, "--tools", self.tools, "--allowedTools", "WebSearch,ToolSearch,Task,mcp__jarvis",
                "--input-format", "stream-json", "--output-format", "stream-json", "--include-partial-messages", "--verbose",
                "--append-system-prompt" if self.append else "--system-prompt", self.system,
                cwd=cwd, env=env, limit=2 ** 25, creationflags=proc.NO_WINDOW,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
            self.q, self.pending = asyncio.Queue(), False
            self.reader = asyncio.create_task(self._read(self.p, self.q))

    @staticmethod
    async def _read(p, q):
        async for line in p.stdout:
            try:
                q.put_nowait(json.loads(line))
            except ValueError:
                pass
        q.put_nowait(None)

    def _send(self, obj):
        self.p.stdin.write((json.dumps(obj) + "\n").encode())

    async def _settle(self):
        """Tras una interrupción, espera a que Claude cierre el turno anterior. Si no lo hace, se empieza de nuevo."""
        if not self.pending:
            return
        try:
            async with asyncio.timeout(4):
                while (d := await self.q.get()) is not None and d.get("type") != "result":
                    pass
            self.pending = False
        except TimeoutError:
            await self.close()

    async def ask(self, text):
        """Genera ('text', trozo), ('tool', nombre, datos) y ('links', direcciones) según llegan."""
        self.used = time.time()
        if self.p:
            await self._settle()
        if self.lost and (not self.p or self.p.returncode is not None):
            raise ProviderError("Se ha cerrado la sesión con Claude.", "lost")
        await self.start()
        self.lost = not self.keep
        self._send({"type": "user", "message": {"role": "user", "content": text}})
        await self.p.stdin.drain()
        self.pending, searches, spent, now = True, set(), {}, {}
        try:
            while True:
                d = await self.q.get()
                if d is None:
                    self.pending = False
                    raise ProviderError("Se ha cortado la conexión con Claude. ¿Lo repites?")
                self.session = (d.get("session_id") or self.session) if self.keep else None
                if d["type"] == "stream_event" and d["event"]["type"] in ("message_start", "message_delta"):
                    e, who = d["event"], d.get("parent_tool_use_id")
                    if e["type"] == "message_start":
                        now[who] = e["message"].get("id") or os.urandom(4).hex()
                    if u := e.get("usage") or (e.get("message") or {}).get("usage"):
                        spent[now.get(who)] = {**spent.get(now.get(who), {}), **{k: v for k, v in u.items() if v}}
                elif d["type"] == "stream_event" and not d.get("parent_tool_use_id"):
                    e = d["event"]
                    if e["type"] == "content_block_delta" and e["delta"].get("type") == "text_delta":
                        yield "text", e["delta"]["text"]
                    elif e["type"] == "content_block_start" and e["content_block"]["type"] in ("tool_use", "server_tool_use"):
                        yield "tool", e["content_block"]["name"], None
                elif d["type"] in ("assistant", "user") and isinstance(d["message"].get("content"), list):
                    if d["type"] == "assistant" and d.get("parent_tool_use_id") and d["message"].get("usage"):       # los ayudantes no siempre mandan sus trozos
                        spent.setdefault(d["message"].get("id"), d["message"]["usage"])
                    for b in d["message"]["content"]:
                        if b.get("type") == "tool_use":
                            if b["name"] == "WebSearch":
                                searches.add(b["id"])
                            if not d.get("parent_tool_use_id"):
                                yield "tool", b["name"], b.get("input") or {}
                        elif b.get("type") == "tool_result" and b.get("tool_use_id") in searches:
                            yield "links", set(re.findall(r"https?://[^\s\"'<>)\]\\]+", json.dumps(b.get("content"), ensure_ascii=False)))
                elif d["type"] == "result":
                    self.pending, self.used = False, time.time()
                    if d.get("is_error"):
                        _fail(str(d.get("result") or "")[:300], d.get("api_error_status"))
                    return
        finally:
            usage.note("trabajo" if self.keep else "charla", spent)
            if self.pending and self.p and self.p.returncode is None:       # Albert ha interrumpido
                self._send({"type": "control_request", "request_id": os.urandom(6).hex(), "request": {"subtype": "interrupt"}})

    async def close(self):
        p, self.p, self.pending = self.p, None, False
        if self.reader:
            self.reader.cancel()
        if p and p.returncode is None:
            await asyncio.to_thread(proc.kill_tree, p.pid)
        if self.cfg:
            self.cfg.unlink(missing_ok=True)
