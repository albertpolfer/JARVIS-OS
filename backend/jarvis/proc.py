"""Ejecuta programas sin shell, con límite de tiempo y matando a todo el árbol si se cancela."""
import asyncio
import os
import subprocess

import psutil

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def kill_tree(pid):
    try:
        p = psutil.Process(pid)
        procs = [*p.children(recursive=True), p]
    except psutil.Error:
        return
    for x in procs:
        try:
            x.kill()
        except psutil.Error:
            pass


async def run(argv, *, timeout=30, cwd=None, stdin=None, env=None, drop=()):
    """env se añade al entorno actual; drop quita variables (por ejemplo, claves de API)."""
    full = {k: v for k, v in {**os.environ, **(env or {})}.items() if k.upper() not in drop}
    p = await asyncio.create_subprocess_exec(
        *map(str, argv), cwd=cwd, env=full,
        stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, creationflags=NO_WINDOW)
    try:
        out, err = await asyncio.wait_for(p.communicate(stdin.encode("utf-8") if stdin is not None else None), timeout)
    except asyncio.CancelledError:
        kill_tree(p.pid)
        raise
    except asyncio.TimeoutError:
        kill_tree(p.pid)
        raise TimeoutError(f"Ha superado el límite de {timeout} segundos.") from None
    return p.returncode, _dec(out), _dec(err)


def _dec(b):
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp850" if os.name == "nt" else "latin-1", "replace")
