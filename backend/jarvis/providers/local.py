"""Un modelo que corre en este PC (LM Studio, Ollama o cualquiera que hable el formato de OpenAI). Sin coste y sin que nada salga del equipo.

Cumple el mismo contrato que Claude: misma personalidad, mismas herramientas y mismos permisos, porque todo pasa por la puerta (door.py).
Las manos que Claude trae de serie (PowerShell, leer y escribir archivos) se las da este archivo.
"""
import asyncio
import json
import os
import re
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .. import db, gate, proc
from . import ProviderError

name = "Modelo local"
execution = "local"
PORTS = ("http://127.0.0.1:1234/v1", "http://127.0.0.1:11434/v1")       # LM Studio y Ollama
ROUNDS, KEEP = 24, 60000            # vueltas de herramientas por turno y caracteres de conversación que se conservan
_status = {"at": 0.0, "value": None, "url": "", "model": ""}


def _fn(name, about, required, /, **props):
    return {"type": "function", "function": {"name": name, "description": about, "parameters": {"type": "object", "required": required, "properties": {k: {"type": "string", "description": v} for k, v in props.items()}}}}


HANDS = [
    _fn("PowerShell", "Ejecutar una orden de PowerShell en el PC", ["command", "description"], command="La orden", description="Qué hace, en castellano llano"),
    _fn("Read", "Leer un archivo de texto", ["file_path"], file_path="Ruta completa"),
    _fn("Write", "Crear o sustituir un archivo de texto", ["file_path", "content"], file_path="Ruta completa", content="Texto completo"),
]


def loopback(url):
    """Solo este equipo: el modelo «local» no puede ser una máquina de fuera."""
    u = urlsplit(url or "")
    return u.scheme in ("http", "https") and u.hostname in ("127.0.0.1", "localhost", "::1")


def client(**kw):
    return httpx.AsyncClient(trust_env=False, **kw)      # nunca a través de un proxy


async def status(refresh=False):
    cfg = db.get_setting("local")
    if not refresh and _status["value"] and time.time() - _status["at"] < (120 if _status["value"]["ready"] else 30):
        return _status["value"]
    v = {"ready": False, "state": "missing", "text": "No hay ningún modelo local en marcha. Abre LM Studio u Ollama y carga uno."}
    for url in ([cfg["url"]] if cfg["url"] else PORTS):
        if not loopback(url):
            v = {"ready": False, "state": "error", "text": "El modelo local tiene que estar en este equipo."}
            break
        try:
            async with client(timeout=1.5) as c:
                ids = [m["id"] for m in (await c.get(url.rstrip("/") + "/models")).json()["data"]]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            continue
        ids = [i for i in ids if not re.search(r"embed|whisper|rerank", i, re.I)]
        if ids:
            model = cfg["model"] if cfg["model"] in ids else ids[0]
            _status.update(url=url.rstrip("/"), model=model)
            v = {"ready": True, "state": "ready", "text": f"Pienso con {model}, en este PC.", "models": ids}
            break
    _status.update(at=time.time(), value=v)
    return v


class Live:
    """Conversación con el modelo local. `system` y `token` significan lo mismo que en Claude."""

    def __init__(self, system, token, *, cwd=None, resume=None, **_):
        self.system, self.token, self.cwd = system, token, str(cwd or Path.home())
        self.past, self.session, self.used = [], None, time.time()

    async def start(self):
        st = await status()
        if not st["ready"]:
            raise ProviderError(st["text"], st["state"])

    async def close(self): ...

    def _trim(self):
        size = 0
        for i in range(len(self.past) - 1, -1, -1):
            size += len(json.dumps(self.past[i], ensure_ascii=False))
            if size > KEEP and self.past[i]["role"] == "user":
                self.past = self.past[i:]
                return

    async def ask(self, text):
        from ..door import doors
        await self.start()
        door = doors[self.token]
        tools = HANDS + [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["inputSchema"]}} for t in door.catalog() if t["name"] != "permiso"]
        self.used, mark = time.time(), len(self.past)
        self.past.append({"role": "user", "content": text})
        self._trim()
        done = False
        try:
            for _ in range(ROUNDS):
                said, calls = "", {}
                async for kind, v in self._stream(tools):
                    if kind == "text":
                        said += v
                        yield "text", v
                    else:
                        c = calls.setdefault(v.get("index", 0), {"id": "", "name": "", "arguments": ""})
                        c["id"] = v.get("id") or c["id"]
                        f = v.get("function") or {}
                        c["name"] += f.get("name") or ""
                        c["arguments"] += f.get("arguments") or ""
                m = {"role": "assistant", "content": said}
                if calls:
                    for c in calls.values():
                        c["id"] = c["id"] or uuid.uuid4().hex[:12]
                    m["tool_calls"] = [{"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}} for c in calls.values()]
                self.past.append(m)
                if not calls:
                    done = True
                    return
                for c in calls.values():
                    own = c["name"] in ("PowerShell", "Read", "Write")
                    full = c["name"] if own else "mcp__jarvis__" + c["name"]
                    try:
                        args = json.loads(c["arguments"] or "{}")
                        if not isinstance(args, dict):
                            raise ValueError
                    except ValueError:
                        self.past.append({"role": "tool", "tool_call_id": c["id"], "content": "Los datos no son un JSON válido. Repite la llamada."})
                        continue
                    yield "tool", full, None
                    yield "tool", full, args
                    out = await self._hand(door, c["name"], args) if own else "\n".join(x.get("text", "[imagen: este modelo no puede verla]") for x in (await door.call(c["name"], args))[0])
                    self.past.append({"role": "tool", "tool_call_id": c["id"], "content": out[:16000]})
            yield "text", " Me he enredado con tantos pasos. Dime si sigo."
            done = True
        finally:
            self.used = time.time()
            if not done:        # interrumpido: sin llamadas a medias, que el modelo no sabría cerrar
                self.past = self.past[:mark + 1] + [{"role": "assistant", "content": "(interrumpido)"}]

    async def _stream(self, tools):
        body = {"model": _status["model"], "messages": [{"role": "system", "content": self.system}, *self.past], "tools": tools, "stream": True, "temperature": 0.7}
        try:
            async with client(timeout=httpx.Timeout(600, connect=3)) as c, c.stream("POST", _status["url"] + "/chat/completions", json=body) as r:
                if r.status_code >= 400:
                    raise ProviderError("El modelo local ha dado un error: " + (await r.aread()).decode("utf-8", "replace")[:200])
                think = False
                async for line in r.aiter_lines():
                    if not line.startswith("data:") or line.strip() == "data: [DONE]":
                        continue
                    ch = (json.loads(line[5:]).get("choices") or [{}])[0].get("delta") or {}
                    for t in ch.get("tool_calls") or []:
                        yield "call", t
                    if t := ch.get("content"):      # algunos modelos piensan en voz alta entre <think>…</think>
                        if "<think>" in t:
                            think = True
                        if not think:
                            yield "text", t
                        if "</think>" in t:
                            think = False
                            if rest := t.split("</think>", 1)[1]:
                                yield "text", rest
        except (httpx.HTTPError, ValueError) as e:
            _status["at"] = 0
            raise ProviderError("El modelo local ha dejado de responder.", "missing") from e

    async def _hand(self, door, name, args):
        """Las manos de serie de Claude, con el mismo portero."""
        p = await door.permission(name, args)
        if p["behavior"] != "allow":
            return p["message"]
        try:
            if name == "Read":
                return gate.path(args.get("file_path"), self.cwd).read_text("utf-8", "replace")[:16000]
            if name == "Write":
                f = gate.path(args.get("file_path"), self.cwd)
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(str(args.get("content", "")), "utf-8")
                return f"Guardado: {f}"
            c, o, e = await proc.run(["powershell.exe" if os.name == "nt" else "pwsh", "-NoProfile", "-NonInteractive", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + str(args.get("command"))], timeout=180, cwd=self.cwd)
            return (o + ("\n" + e if e.strip() else ""))[:16000].strip() or ("Hecho." if not c else f"Ha terminado con el código {c}.")
        except (OSError, TimeoutError, asyncio.LimitOverrunError) as e:
            return f"No ha podido ser: {e}"
