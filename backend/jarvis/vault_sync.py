"""Mantiene el vault de notas (megamind) al día con GitHub: guarda lo que cambia, trae lo nuevo y lo sube.

Cada 10 minutos y al arrancar. Nunca fuerza nada: si hay un conflicto lo deja como estaba y avisa.
No sube archivos que parezcan credenciales (las mismas reglas que usa el portero).
"""
import os
import subprocess
import time
from pathlib import Path

from . import db, gate, notify, proc

_warned: dict[str, float] = {}
GAP = 6 * 3600      # el mismo aviso no se repite en 6 horas


def _warn(key, title, body):
    if time.time() - _warned.get(key, 0) > GAP:
        _warned[key] = time.time()
        notify.send(title, body, "warning")


def sync(vault=None):
    """Devuelve un texto corto con lo que ha pasado. Pensado para un hilo aparte: tarda lo que tarde la red."""
    v = Path(vault or db.get_setting("vault") or "")
    if db.get_setting("vault_sync") is False:
        return "desactivado"
    if not v.is_dir() or not (v / ".git").exists():
        return "el vault no es un repositorio de Git"

    def g(*a, t=90):
        return subprocess.run(["git", "-c", "core.quotepath=false", "-C", str(v), *a], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=t, creationflags=proc.NO_WINDOW, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    try:
        if not g("remote").stdout.strip():
            return "el vault no tiene remoto"
        did = []
        status = g("status", "--porcelain").stdout
        if status.strip():
            g("add", "-A")
            for line in status.splitlines():
                path = line[3:].strip().strip('"').split(" -> ")[-1]
                if gate.SECRET.search(path):
                    g("reset", "-q", "--", path)
            if g("diff", "--cached", "--quiet").returncode:
                n = len(g("diff", "--cached", "--name-only").stdout.split())
                c = g("-c", "user.name=JARVIS", "-c", "user.email=jarvis@localhost", "commit", "-q", "-m", f"Notas de JARVIS: {n} {'archivo' if n == 1 else 'archivos'}")
                if c.returncode:
                    return "no he podido guardar los cambios: " + c.stderr.strip()[:200]
                did.append(f"guardado {n}")
        p = g("pull", "--rebase", "--autostash", "-q")
        if p.returncode:
            g("rebase", "--abort")
            _warn("conflicto", "Las notas tienen un conflicto", "Hay cambios distintos aquí y en GitHub. No he tocado nada; hay que resolverlo a mano en el vault.")
            return "conflicto al traer cambios; no se ha tocado nada"
        ahead = g("rev-list", "--count", "@{u}..HEAD").stdout.strip()
        if ahead and ahead != "0":
            s = g("push", "-q")
            if s.returncode:
                _warn("subida", "No he podido subir las notas", s.stderr.strip()[:200] or "Comprueba la conexión y los permisos de Git.")
                return "no he podido subir: " + s.stderr.strip()[:200]
            did.append(f"subido {ahead}")
        return ", ".join(did) or "al día"
    except (subprocess.TimeoutExpired, OSError) as e:
        return f"no he podido sincronizar: {e}"
