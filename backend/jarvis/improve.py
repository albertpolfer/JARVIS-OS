"""JARVIS se mejora a sí mismo, con red.

Trabaja en una copia aparte del código, la pone a prueba por su cuenta y pide el sí de Albert antes de instalarla.
Si la versión nueva no arranca bien, vuelve sola a la anterior.
"""
import asyncio
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from . import config, proc
from .tools import ALWAYS, SUPERVISED, ToolError

ROOT = config.ROOT
BENCH = ROOT / ".mejoras"
STATE = config.DATA / "mejora.json"
FRICTION = config.DATA / "fricciones.jsonl"
# De esto dependen los permisos y la marcha atrás: si cambia, el sí tiene que ser en la pantalla.
GUARDED = re.compile(r"^backend/jarvis/(?:gate|door|auth|improve|undo|orchestrator|main|config|proc)\.py$|^backend/jarvis/tools/(?:__init__|desktop|files)\.py$|^backend/jarvis/providers/|^scripts/|^desktop/|requirements|package\.json$")


def friction(kind, text):
    """Apunta lo que no ha ido bien, para la próxima mejora. Se queda en el PC."""
    from .recall import clean
    rows = FRICTION.read_text("utf-8").splitlines()[-199:] if FRICTION.is_file() else []
    rows.append(json.dumps({"cuando": time.strftime("%Y-%m-%d %H:%M"), "que": kind, "detalle": clean(str(text))[:300]}, ensure_ascii=False))
    FRICTION.write_text("\n".join(rows) + "\n", "utf-8")


def frictions(n=25):
    rows = [json.loads(x) for x in FRICTION.read_text("utf-8").splitlines()[-n:]] if FRICTION.is_file() else []
    return "\n".join(f"- {r['cuando']} · {r['que']}: {r['detalle']}" for r in rows) or "- Nada apuntado."


def git(*a, cwd=ROOT, ok=True):
    r = subprocess.run(["git", "-c", "core.quotepath=false", *a], cwd=cwd, capture_output=True, creationflags=proc.NO_WINDOW, timeout=120)
    if ok and r.returncode:
        raise ToolError("Git: " + r.stderr.decode("utf-8", "replace").strip()[:300])
    return r.stdout.decode("utf-8", "replace").strip()


def python():
    return str(ROOT / ".venv/Scripts/python.exe") if (ROOT / ".venv/Scripts/python.exe").is_file() else sys.executable


def _sh(argv, cwd, timeout=600, env=None):
    r = subprocess.run(argv, cwd=cwd, capture_output=True, timeout=timeout, creationflags=proc.NO_WINDOW, env={**os.environ, "PYTHONUTF8": "1", **(env or {})})
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


def checks(where, base_tests=0):
    """Pone a prueba una copia del código. Devuelve (bien, explicación, nº de pruebas)."""
    c, o = _sh([python(), "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"], where / "backend")
    n = int(m[1]) if (m := re.search(r"(\d+) passed", o)) else 0
    if c:
        return False, "Las pruebas fallan:\n" + o[-2500:], n
    if n < base_tests:
        return False, f"Hay menos pruebas que antes ({n} frente a {base_tests}). No se pueden quitar.", n
    c, o = _sh(["cmd", "/c", "npm", "run", "build"], where / "frontend")
    if c:
        return False, "La interfaz no compila:\n" + o[-2500:], n
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="jarvis-mejora-", ignore_cleanup_errors=True) as data:
        p = subprocess.Popen([python(), "-m", "jarvis", "serve"], cwd=where / "backend", creationflags=proc.NO_WINDOW, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             env={**os.environ, "PYTHONUTF8": "1", "JARVIS_PORT": str(port), "JARVIS_DATA": data})
        try:
            good = healthy(port, 60)
        finally:
            proc.kill_tree(p.pid)
            p.wait(10)
    return (True, f"{n} pruebas pasadas, interfaz compilada y servicio arrancado.", n) if good else (False, "El servicio no arranca con estos cambios.", n)


def healthy(port, seconds):
    end = time.time() + seconds
    while time.time() < end:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:  # noqa: S310
                if b'"app":"jarvis"' in r.read():
                    return True
        except OSError:
            time.sleep(0.5)
    return False


def bench(id_):
    """Copia de trabajo con su propia rama."""
    if git("status", "--porcelain"):
        raise ToolError("Mi código tiene cambios sin guardar en Git. No empiezo hasta que estén guardados.")
    d = BENCH / id_
    git("worktree", "add", "-q", "-b", f"mejora/{id_}", str(d))
    _sh(["cmd", "/c", "mklink", "/J", str(d / "frontend/node_modules"), str(ROOT / "frontend/node_modules")], ROOT)
    return d


def clear(id_):
    d = BENCH / id_
    link = d / "frontend/node_modules"
    if link.exists():
        os.rmdir(link)      # es un enlace: se quita sin tocar lo enlazado
    git("worktree", "remove", "--force", str(d), ok=False)


async def run(t, scope, j):
    from . import orchestrator, work
    from .door import Door
    log = lambda x: orchestrator.log(t.id, x)  # noqa: E731
    orchestrator._set(t.id, status="running", execution="cloud", agent="analyst")
    start = git("rev-parse", "HEAD")
    d = await asyncio.to_thread(bench, t.id)
    log("Trabajo en una copia de mi código.")
    try:
        base = int(m[1]) if (m := re.search(r"(\d+) tests? collected", (await asyncio.to_thread(_sh, [python(), "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"], d / "backend"))[1])) else 0
        text = (ROOT / "docs/PROMPT-MEJORA.md").read_text("utf-8").split("---", 1)[-1]
        prompt = (text.replace("{OBJETIVO}", t.prompt).replace("{FRICCIONES}", await asyncio.to_thread(frictions))
                  + "\n\nEstás en la copia de trabajo. Comprueba todo con `.\\scripts\\check.ps1` desde la raíz: pasa las pruebas y compila la interfaz. No arranques el servicio en el puerto 8787. `python` ya es el del proyecto. Crea y edita archivos con Write y Edit; para probar algo suelto, escribe un archivo .py en la copia, ejecútalo con `python` y bórralo al final. Los textos de description, en castellano.")
        sid, why = None, ""
        for attempt in range(3):
            said, _, sid = await work.session(t, scope, prompt, cwd=d, trusted=d, system=work.BRIEF, resume=sid, hide=("self.improve", "work.start", "work.undo", "screen.act", "pc.open"), effort="high")
            if not git("status", "--porcelain", cwd=d) and git("rev-parse", "HEAD", cwd=d) == start:
                return {"text": said or "No he encontrado nada que cambiar."}
            log("Lo pongo a prueba por mi cuenta.")
            good, why, n = await asyncio.to_thread(checks, d, base)
            if good:
                break
            log("No ha pasado las pruebas. Lo corrijo." if attempt < 2 else "Sigue sin pasar las pruebas.")
            prompt = "La comprobación independiente ha fallado. Corrige la causa, sin quitar ni debilitar pruebas:\n\n" + why
        else:
            friction("mejora fallida", t.title)
            return {"text": f"Lo he intentado tres veces y no pasa mis pruebas, así que no lo instalo. {said}"}
        git("add", "-A", cwd=d)
        if git("status", "--porcelain", cwd=d):
            git("-c", "user.name=JARVIS", "-c", "user.email=jarvis@localhost", "commit", "-q", "-m", f"Mejora: {t.title.removeprefix('Mejorarme: ')}", cwd=d)
        files = git("diff", "--name-only", start, "HEAD", cwd=d).splitlines()
        # Añadir pruebas es bueno; quitar o cambiar las que había tiene que verlo Albert.
        fewer = {r.split("\t")[2] for r in git("diff", "--numstat", start, "HEAD", "--", "backend/tests", cwd=d).splitlines() if r.split("\t")[1] != "0"}
        touchy = [f for f in files if GUARDED.search(f) or f in fewer]
        door = Door(d)
        door.turn(t.id, scope=scope)
        ap = await door.ask(f"Tengo lista una mejora: {said[:500]} {why} " + (f"Cambia partes delicadas ({', '.join(Path(f).name for f in touchy[:4])}), así que confírmalo en la pantalla." if touchy else "¿La instalo? Me reinicio en unos segundos."),
                            ALWAYS if touchy else SUPERVISED, "self.improve", {"content": git("diff", "--stat", start, "HEAD", cwd=d) + "\n\n" + git("diff", start, "HEAD", cwd=d)[:60000]})
        door.close()
        if not ap:
            return {"text": f"De acuerdo, no la instalo. La dejo guardada en la rama mejora/{t.id}."}
        if git("rev-parse", "HEAD") != start or git("status", "--porcelain"):
            raise ToolError("Mi código ha cambiado mientras trabajaba. No la instalo para no pisar nada.")
        git("merge", "-q", "--ff-only", f"mejora/{t.id}")
        STATE.write_text(json.dumps({"from": start, "to": git("rev-parse", "HEAD"), "title": t.title, "state": "installing"}), "utf-8")
        asyncio.get_running_loop().call_later(4, relaunch)
        return {"text": f"Instalada. Me reinicio y vuelvo en unos segundos. {said}"}
    finally:
        await asyncio.to_thread(clear, t.id)


def relaunch(undo=False):
    """Un proceso aparte para este servicio, pone en marcha el nuevo y comprueba que responde."""
    subprocess.Popen([python(), "-m", "jarvis", "relaunch", *(["--undo"] if undo else [])], cwd=ROOT / "backend", env={**os.environ, "PYTHONUTF8": "1"}, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=proc.NO_WINDOW | 0x200 | 0x01000000)


def _stop():
    import psutil
    f = config.DATA / "jarvis.pid"
    pid = int(f.read_text()) if f.is_file() else 0
    try:
        p = psutil.Process(pid)
        if "jarvis" in " ".join(p.cmdline()):
            proc.kill_tree(pid, spare_me=True)
            p.wait(15)
    except psutil.Error:
        pass
    f.unlink(missing_ok=True)


def _start():
    subprocess.Popen([python(), "-m", "jarvis", "serve"], cwd=ROOT / "backend", env={**os.environ, "PYTHONUTF8": "1"}, close_fds=True, stdin=subprocess.DEVNULL,
                     stdout=(config.DATA / "jarvis.log").open("ab"), stderr=subprocess.STDOUT, creationflags=proc.NO_WINDOW | 0x200 | 0x01000000)
    return healthy(config.PORT, 90)


def _build(old, new):
    changed = git("diff", "--name-only", old, new)
    if "requirements" in changed:
        _sh([python(), "-m", "pip", "install", "-q", "-r", str(ROOT / "backend/requirements.txt")], ROOT)
    if "frontend/" in changed:
        if "package-lock" in changed:
            _sh(["cmd", "/c", "npm", "ci"], ROOT / "frontend")
        _sh(["cmd", "/c", "npm", "run", "build"], ROOT / "frontend")


def _back(s):
    """Deshace la mejora con commits nuevos: el historial no se toca."""
    git("-c", "user.name=JARVIS", "-c", "user.email=jarvis@localhost", "revert", "--no-edit", f"{s['from']}..{s['to']}")
    _build(s["to"], "HEAD")


def relaunch_main(undo):
    """Lo ejecuta el proceso aparte (python -m jarvis relaunch)."""
    s = json.loads(STATE.read_text("utf-8"))
    _stop()
    if undo:
        _back(s)
        s["state"] = "undone"
        _start()
    else:
        _build(s["from"], s["to"])
        if _start():
            s["state"] = "installed"
        else:
            _stop()
            _back(s)
            s["state"] = "failed"
            _start()
    s["told"] = False
    STATE.write_text(json.dumps(s), "utf-8")


async def announce():
    """Tras reiniciarse, cuenta cómo ha ido."""
    from . import notify
    for _ in range(60):
        s = json.loads(STATE.read_text("utf-8")) if STATE.is_file() else {}
        if s.get("told") is False:
            title = s["title"].removeprefix("Mejorarme: ")
            notify.send({"installed": "Mejora instalada", "undone": "He vuelto a la versión anterior", "failed": "La mejora no arrancaba: he vuelto atrás"}[s["state"]], title, "info" if s["state"] != "failed" else "warning")
            STATE.write_text(json.dumps({**s, "told": True}), "utf-8")
            return
        if not s or s.get("told"):
            return
        await asyncio.sleep(2)


def rollback():
    s = json.loads(STATE.read_text("utf-8")) if STATE.is_file() else {}
    if s.get("state") != "installed":
        raise ToolError("No hay ninguna mejora instalada que quitar.")
    if git("status", "--porcelain"):
        raise ToolError("Mi código tiene cambios sin guardar. No lo toco.")
    relaunch(undo=True)
    return f"Quito «{s['title'].removeprefix('Mejorarme: ')}» y me reinicio."
