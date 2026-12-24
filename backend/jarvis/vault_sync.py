"""Mantiene el vault de notas (megamind) al día con GitHub: guarda lo que cambia, trae lo nuevo y lo sube.

Cada 10 minutos y al arrancar. Nunca fuerza nada: si hay un conflicto lo deja como estaba y avisa.
No sube archivos que parezcan credenciales (las mismas reglas que usa el portero).
"""
import os
import subprocess
import time
from pathlib import Path

from . import db, gate, memory, notify, proc

_warned: dict[str, float] = {}
last = {"text": "", "at": 0.0, "ok": True}      # cómo fue la última vez, para enseñarlo
FOLDER = "12 - Memoria JARVIS"
TITLES = {"personal": "Personal", "project": "Proyectos", "knowledge": "Conocimiento", "preferencia": "Preferencias", "broma": "Bromas y complicidad", "operativa": "Cómo se hacen las cosas"}
GAP = 6 * 3600      # el mismo aviso no se repite en 6 horas


def _warn(key, title, body):
    if time.time() - _warned.get(key, 0) > GAP:
        _warned[key] = time.time()
        notify.send(title, body, "warning")


def export(v):
    """Copia los recuerdos al vault, una nota por tipo. Solo los confirmados que Albert deja compartir; nunca los temporales.
    El original sigue en el PC: si esta carpeta se borra o GitHub no responde, no se pierde nada."""
    with db.session() as s:
        rows = [m.dict() for m in s.query(db.Memory).filter(db.Memory.status == "confirmed", db.Memory.kind != "working").order_by(db.Memory.created)]
        names = dict(s.query(db.Project.id, db.Project.name).all())
    if not db.get_setting("cloud_private"):
        rows = [m for m in rows if m["share"]]
    rows = [m for m in rows if not memory.SECRET.search(f"{m['title']} {m['body']}")]
    d = Path(v) / FOLDER
    for kind, title in TITLES.items():
        mine, f = [m for m in rows if m["kind"] == kind], d / f"{title}.md"
        if not mine:
            f.unlink(missing_ok=True)
            continue
        text = f"---\ntipo: memoria\ntags: [jarvis, memoria]\nactualizado: {max(m['updated'] for m in mine)[:10]}\n---\n\n# {title}\n\n> Copia de la memoria de JARVIS. Se cambia hablando con él o en su panel; lo que se escriba aquí se sobrescribe.\n"
        for m in mine:
            text += f"\n## {m['title']}\n{m['body'].strip()}\n\n*{m['updated'][:10]}{' · ' + names[m['project_id']] if m['project_id'] in names else ''}*\n"
        if not f.is_file() or f.read_text(encoding="utf-8") != text:
            d.mkdir(exist_ok=True)
            f.write_text(text, encoding="utf-8", newline="\n")


def sync(vault=None):
    """Devuelve un texto corto con lo que ha pasado. Pensado para un hilo aparte: tarda lo que tarde la red."""
    text = _sync(vault)
    last.update(text=text, at=time.time(), ok="no he podido" not in text and "conflicto" not in text)
    return text


def _sync(vault):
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
        if db.get_setting("vault_memory"):
            export(v)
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
