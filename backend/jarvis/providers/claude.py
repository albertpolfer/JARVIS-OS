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
import time
from pathlib import Path

from .. import config, db, proc
from . import ProviderError

name = "Claude Code"
execution = "cloud"
_status = {"at": 0.0, "value": None}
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
    if not refresh and _status["value"] and time.time() - _status["at"] < 300:
        v = _status["value"]
    else:
        exe = executable()
        if not exe:
            v = {"ready": False, "state": "missing", "text": "Falta instalar Claude Code."}
        else:
            try:
                _, o, _ = await proc.run([exe, "auth", "status"], drop=_drop(), timeout=25)
                d = json.loads(o)
                if d.get("loggedIn") and d.get("authMethod") == "claude.ai":
                    v = {"ready": True, "state": "ready", "text": f"Claude conectado con tu plan {str(d.get('subscriptionType') or '').capitalize()}.".replace("plan .", "plan.")}
                elif d.get("loggedIn"):
                    v = {"ready": False, "state": "api", "text": "Claude Code usa una clave de API. JARVIS no la usa para evitar cobros."}
                else:
                    v = {"ready": False, "state": "login", "text": "Falta iniciar sesión en Claude Code."}
            except (ValueError, OSError, TimeoutError):
                v = {"ready": False, "state": "error", "text": "Claude Code no responde."}
        _status.update(at=time.time(), value=v)
    if v["ready"] and _limited["until"] > time.time():
        return {"ready": False, "state": "limited", "text": _limited["message"], "until": _limited["until"]}
    return v


async def ask(prompt, *, system, schema=None, tools=None, cwd=None, edit=False, timeout=180):
    st = await status()
    if not st["ready"]:
        raise ProviderError(st["text"], st["state"])
    if cwd is None:
        cwd = config.DATA / "claude-cwd"
        cwd.mkdir(exist_ok=True)
    argv = [executable(), "-p", "--restricted", "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
            "--no-session-persistence", "--permission-prompts", "none", "--permission-mode", "acceptEdits" if edit else "dontAsk",
            "--model", db.get_setting("claude_model"), "--output-format", "json", "--system-prompt", system, "--tools", ",".join(tools or [])]
    if tools:
        argv += ["--allowedTools", ",".join(tools)]
    if edit:
        argv += ["--disallowedTools", "Read(**/.env*),Read(**/*.pem),Read(**/*.pfx),Read(**/*.key),Read(**/*secret*),Read(**/*credential*)"]
    if schema:
        argv += ["--json-schema", json.dumps(schema)]
    try:
        code, out, err = await proc.run(argv, stdin=prompt, cwd=cwd, drop=_drop(), timeout=timeout)
    except TimeoutError as e:
        raise ProviderError("Claude ha tardado demasiado.", "timeout") from e
    try:
        d = json.loads(out)
    except ValueError:
        d = {"is_error": True, "result": (out or err).strip()[:300]}
    if code or d.get("is_error"):
        _fail(str(d.get("result") or err or "Claude Code ha fallado.")[:300], d.get("api_error_status"))
    if schema and not isinstance(d.get("structured_output"), dict):
        raise ProviderError("Claude no ha dado una respuesta válida.", "format")
    return {"text": str(d.get("result") or ""), "data": d.get("structured_output")}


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


class Live:
    """Una sesión de Claude Code abierta mientras dura una conversación de voz.

    Usa la entrada en directo del programa oficial (--input-format stream-json), así no hay que arrancarlo en cada frase.
    Solo tiene búsqueda web y las herramientas de JARVIS; no WebFetch, que permitiría sacar datos hacia una dirección cualquiera.
    """

    def __init__(self, system, token):
        self.system, self.token, self.p, self.q, self.reader = system, token, None, None, None
        self.lock, self.pending = asyncio.Lock(), False

    async def start(self):
        async with self.lock:
            if self.p and self.p.returncode is None:
                return
            st = await status()
            if not st["ready"]:
                raise ProviderError(st["text"], st["state"])
            cwd = config.DATA / "claude-cwd"
            cwd.mkdir(exist_ok=True)
            cfg = cwd / "mcp.json"      # la clave va en un archivo y no en la línea de órdenes, que otros programas pueden ver
            cfg.write_text(json.dumps({"mcpServers": {"jarvis": {"type": "http", "url": f"http://127.0.0.1:{config.PORT}/mcp", "headers": {"Authorization": f"Bearer {self.token}"}}}}))
            env = {k: v for k, v in os.environ.items() if k.upper() not in _drop()} | {"MCP_TOOL_TIMEOUT": "1800000", "ENABLE_TOOL_SEARCH": "false"}
            self.p = await asyncio.create_subprocess_exec(
                executable(), "-p", "--restricted", "--mcp-config", str(cfg), "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence",
                "--permission-prompts", "none", "--permission-mode", "dontAsk", "--model", db.get_setting("voice")["model"],
                "--input-format", "stream-json", "--output-format", "stream-json", "--include-partial-messages", "--verbose",
                "--tools", "WebSearch", "--allowedTools", "WebSearch,mcp__jarvis", "--system-prompt", self.system,
                cwd=cwd, env=env, limit=2 ** 24, creationflags=proc.NO_WINDOW,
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
        """Genera ('text', trozo) y ('tool', nombre) según llegan."""
        if self.p:
            await self._settle()
        await self.start()
        self._send({"type": "user", "message": {"role": "user", "content": text}})
        await self.p.stdin.drain()
        self.pending = True
        try:
            while True:
                d = await asyncio.wait_for(self.q.get(), 1900)
                if d is None:
                    self.pending = False
                    raise ProviderError("Se ha cortado la conexión con Claude. ¿Lo repites?")
                if d["type"] == "stream_event" and not d.get("parent_tool_use_id"):
                    e = d["event"]
                    if e["type"] == "content_block_delta" and e["delta"].get("type") == "text_delta":
                        yield "text", e["delta"]["text"]
                    elif e["type"] == "content_block_start" and e["content_block"]["type"] in ("tool_use", "server_tool_use"):
                        yield "tool", e["content_block"]["name"]
                elif d["type"] == "result":
                    self.pending = False
                    if d.get("is_error"):
                        _fail(str(d.get("result") or "")[:300], d.get("api_error_status"))
                    return
        finally:
            if self.pending and self.p and self.p.returncode is None:       # Albert ha interrumpido
                self._send({"type": "control_request", "request_id": os.urandom(6).hex(), "request": {"subtype": "interrupt"}})

    async def close(self):
        p, self.p, self.pending = self.p, None, False
        if self.reader:
            self.reader.cancel()
        if p and p.returncode is None:
            await asyncio.to_thread(proc.kill_tree, p.pid)
        (config.DATA / "claude-cwd" / "mcp.json").unlink(missing_ok=True)
