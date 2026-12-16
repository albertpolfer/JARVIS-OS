"""Claude Code como proveedor: usa el programa oficial, con la sesión que Albert ya tiene.

- Nunca lee ni copia credenciales: solo lanza `claude -p`.
- Quita del entorno toda variable ANTHROPIC_*/CLAUDE*: una clave de API tendría prioridad y generaría cobros.
- No usa --bare, que ignora la suscripción, ni modos que salten permisos.
"""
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
