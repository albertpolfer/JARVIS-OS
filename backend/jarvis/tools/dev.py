import hashlib
import json
import re
import shutil
from typing import Literal

from pydantic import Field

from .. import config, proc
from . import ALWAYS, SUPERVISED, Args, ToolError, table, tool
from .files import safe

GIT = ["git", "--no-pager", "-c", "core.fsmonitor=false"]


class Repo(Args):
    path: str = Field(max_length=500)


async def git(path, *args, timeout=30):
    p = safe(path)
    if not p.is_dir():
        raise ToolError("No encuentro esa carpeta.")
    c, o, e = await proc.run([*GIT, "-C", p, *args], timeout=timeout, env={"GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"})
    if c:
        raise ToolError(e.strip()[:300] or "Git ha fallado.")
    return o


@tool("git.status", "Rama y cambios pendientes de un repositorio autorizado", Repo)
async def status(a):
    ls = (await git(a.path, "status", "--porcelain=v1", "-b")).splitlines()
    ch = ls[1:]
    return {"text": f"Rama {ls[0][3:]}. " + (f"{len(ch)} archivos con cambios." if ch else "Sin cambios pendientes."),
            "visual": table(["Estado", "Archivo"], [(x[:2].strip(), x[3:]) for x in ch[:60]]) if ch else None}


@tool("git.log", "Últimos commits de un repositorio autorizado", Repo)
async def log(a):
    r = [x.split("\x1f") for x in (await git(a.path, "log", "-15", "--date=format:%d/%m/%Y", "--pretty=%h%x1f%ad%x1f%s")).splitlines()]
    return {"text": f"Último commit: {r[0][2]} ({r[0][1]})." if r else "Sin commits.", "visual": table(["Commit", "Fecha", "Mensaje"], r)}


@tool("git.diff", "Cambios sin confirmar de un repositorio autorizado", Repo, private=True)
async def diff(a):
    return {"text": (await git(a.path, "diff", "--no-ext-diff", "--no-textconv", "HEAD"))[:40_000] or "Sin cambios."}


class Commit(Args):
    path: str = Field(max_length=500)
    message: str = Field(min_length=3, max_length=500)
    files: list[str] = Field(min_length=1, max_length=100)


@tool("git.commit", "Guardar en un commit los archivos indicados", Commit, level=SUPERVISED,
      describe=lambda a: f"Voy a hacer un commit en {a.path} con {', '.join(a.files[:8])}: «{a.message}».")
async def commit(a):
    root = safe(a.path)
    fs = [str(safe(str(root / f))) for f in a.files]
    await git(a.path, "add", "--", *fs)
    await git(a.path, "commit", "-m", a.message, "--", *fs, timeout=120)
    return {"text": "Commit hecho: " + (await git(a.path, "log", "-1", "--pretty=%h %s")).strip()}


@tool("git.push", "Subir la rama actual a su remoto", Repo, level=ALWAYS, describe=lambda a: f"Voy a subir a su remoto la rama actual de {a.path}.")
async def push(a):
    await git(a.path, "push", timeout=120)
    return {"text": "Rama subida."}


async def docker(*args, timeout=20):
    if not shutil.which("docker"):
        raise ToolError("Docker no está instalado en este equipo.")
    c, o, e = await proc.run(["docker", *args], timeout=timeout)
    if c:
        raise ToolError("Docker no está en marcha." if re.search("connect|daemon|pipe", e) else e.strip()[:300])
    return o + (e if args[0] == "logs" else "")


async def containers():
    return [json.loads(x) for x in (await docker("ps", "-a", "--format", "{{json .}}")).splitlines() if x.strip()]


@tool("docker.list", "Contenedores de Docker y su estado")
async def dlist(a):
    r = await containers()
    return {"text": f"{len(r)} contenedores, {sum(x['State'] == 'running' for x in r)} en marcha.",
            "visual": table(["Nombre", "Imagen", "Estado"], [(x["Names"], x["Image"], x["Status"]) for x in r]) if r else None}


class Ctr(Args):
    name: str = Field(pattern=r"^[A-Za-z0-9][\w.-]{0,100}$")


@tool("docker.logs", "Últimas líneas del registro de un contenedor", Ctr, private=True)
async def dlogs(a):
    return {"text": (await docker("logs", "--tail", "100", a.name))[-20_000:] or "Registro vacío."}


class CtrAct(Ctr):
    action: Literal["start", "stop", "restart"]


@tool("docker.control", "Iniciar, parar o reiniciar un contenedor", CtrAct, level=SUPERVISED,
      describe=lambda a: f"Voy a hacer «{a.action}» sobre el contenedor {a.name}.")
async def dctl(a):
    await docker(a.action, a.name, timeout=90)
    return {"text": f"Contenedor {a.name}: {a.action} completado."}


class Script(Args):
    name: str = Field(pattern=r"^[\w-]{1,60}\.ps1$")
    args: list[str] = Field(default_factory=list, max_length=10)


def _script(n):
    p = (config.SCRIPTS / n).resolve()
    if p.parent != config.SCRIPTS.resolve() or not p.is_file():
        raise ToolError(f"No encuentro {n} en la carpeta de scripts autorizados.")
    return p


@tool("script.list", "Scripts propios autorizados")
def scripts(a):
    r = [p.name for p in config.SCRIPTS.glob("*.ps1")]
    return {"text": f"{len(r)} scripts disponibles: {', '.join(r)}." if r else f"No hay scripts. Se guardan en {config.SCRIPTS}."}


@tool("script.run", "Ejecutar un script autorizado de PowerShell", Script, level=SUPERVISED,
      describe=lambda a: " ".join(["Voy a ejecutar", a.name, *a.args]) + ".",
      fingerprint=lambda a: hashlib.sha256(_script(a.name).read_bytes()).hexdigest())
async def script(a):
    c, o, e = await proc.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-File", _script(a.name), *a.args], timeout=600, cwd=config.WORKSPACE)
    if c:
        raise ToolError(f"El script ha terminado con código {c}. {e.strip()[:400]}")
    return {"text": o.strip()[-10_000:] or "Script terminado sin mensajes."}
