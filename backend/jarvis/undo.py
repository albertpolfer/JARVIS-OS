"""Marcha atrás. Antes de que JARVIS toque algo, guarda cómo estaba.

Para una carpeta entera usa un repositorio Git aparte, en data/undo: no toca el Git del proyecto ni su historial.
"""
import hashlib
import json
import shutil
import subprocess
import threading
import time
from pathlib import Path

from . import config, proc

DIR = config.DATA / "undo"
SKIP = ["node_modules/", ".venv/", "venv/", "__pycache__/", "dist/", "target/", "bin/Debug/", "obj/", ".next/", "*.env", ".env*", "*.pem", "*.pfx", "*.key", "*.kdbx", "*.mp4", "*.iso", "*.vhdx", "*.zip"]
MAX_FILES, MAX_BYTES = 30000, 800_000_000
_lock = threading.Lock()


class UndoError(Exception):
    pass


def _git(folder, *args, ok=(0,)):
    d = DIR / (hashlib.sha256(str(Path(folder).resolve()).lower().encode()).hexdigest()[:16] + ".git")
    if not d.exists():
        d.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "-q", "--bare", str(d)], check=True, creationflags=proc.NO_WINDOW, capture_output=True)
        (d / "info" / "exclude").write_text("\n".join(SKIP), "utf-8")
    r = subprocess.run(["git", f"--git-dir={d}", f"--work-tree={folder}", "-c", "core.autocrlf=false", "-c", "core.longpaths=true", "-c", "core.quotepath=false", "-c", "core.safecrlf=false",
                        "-c", "core.hooksPath=NUL", "-c", "core.fsmonitor=false", "-c", "user.name=JARVIS", "-c", "user.email=jarvis@localhost", "-c", "gc.auto=0", "-c", "commit.gpgsign=false", *args],
                       cwd=folder, capture_output=True, creationflags=proc.NO_WINDOW, timeout=180)
    if r.returncode not in ok:
        raise UndoError(r.stderr.decode("utf-8", "replace")[:300] or "Git no ha podido hacer la copia.")
    return r.stdout.decode("utf-8", "replace")


def snap(folder):
    """Foto de la carpeta. Devuelve su identificador."""
    with _lock:
        n = size = 0
        for f in Path(folder).rglob("*"):
            if any(x in f.parts for x in ("node_modules", ".git", ".venv", "venv", "dist", "target")):
                continue
            try:
                if f.is_file():
                    n, size = n + 1, size + f.stat().st_size
            except OSError:
                continue
            if n > MAX_FILES or size > MAX_BYTES:
                raise UndoError("La carpeta es demasiado grande para guardarle una copia entera.")
        _git(folder, "add", "-A", "--ignore-errors", ok=(0, 1, 128))
        _git(folder, "commit", "-q", "--allow-empty", "--no-verify", "-m", time.strftime("%Y-%m-%d %H:%M:%S"))
        return _git(folder, "rev-parse", "HEAD").strip()


def changes(folder, before, after):
    """[(A|M|D, archivo)]"""
    out = _git(folder, "diff", "--name-status", "--no-renames", "-z", before, after).split("\0")
    return [(out[i][0], out[i + 1]) for i in range(0, len(out) - 1, 2)]


def back(folder, before, after):
    """Deja como estaban los archivos que cambió el trabajo. Lo que Albert haya tocado después no se pisa."""
    now, done, kept = snap(folder), [], []
    touched = {f for _, f in changes(folder, after, now)}
    for st, f in changes(folder, before, after):
        if f in touched:
            kept.append(f)
            continue
        if st == "A":
            p = Path(folder) / f
            if p.is_file():
                config.TRASH.mkdir(exist_ok=True)
                shutil.move(p, config.TRASH / f"{time.strftime('%Y%m%d-%H%M%S')}-{p.name}")
        else:
            _git(folder, "checkout", before, "--", f)
        done.append(f)
    return done, kept


# --- Archivos sueltos, fuera de un trabajo ---

def keep(path):
    p, copy = Path(path), None
    DIR.mkdir(parents=True, exist_ok=True)
    if p.is_file() and p.stat().st_size < 50_000_000:
        copy = config.TRASH / f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 10 ** 6}-{p.name}"
        copy.parent.mkdir(exist_ok=True)
        shutil.copy2(p, copy)
    with (DIR / "files.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.time(), "path": str(p), "copy": str(copy) if copy else None}, ensure_ascii=False) + "\n")


def note(moves):
    """Apunta un lote de archivos movidos para poder deshacerlo: [(qué, desde, hasta)]."""
    DIR.mkdir(parents=True, exist_ok=True)
    with (DIR / "files.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.time(), "path": "", "copy": None, "batch": moves}, ensure_ascii=False) + "\n")


def _unbatch(moves):
    n = kept = 0
    for do, a, b in reversed(moves):
        src, dst = Path(a) if a else None, Path(b)
        try:
            if do == "mkdir":
                dst.rmdir()         # solo si ha quedado vacía
                continue
            if not dst.exists() or src and do == "move" and src.exists():
                kept += 1
                continue
            if do == "copy":
                shutil.move(str(dst), config.TRASH / f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 10 ** 6}-{dst.name}")
            else:
                src.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dst), str(src))
            n += 1
        except OSError:
            kept += do != "mkdir"
    return f"He devuelto {n} {'elemento' if n == 1 else 'elementos'} a su sitio." + (f" {kept} no he podido, porque han cambiado después." if kept else "")


def last_file():
    """Deshace el último cambio en un archivo suelto. Devuelve qué ha hecho."""
    log = DIR / "files.jsonl"
    lines = log.read_text("utf-8").splitlines() if log.is_file() else []
    if not lines:
        return None
    d, p = json.loads(lines[-1]), Path(json.loads(lines[-1])["path"])
    if d.get("batch"):
        out = _unbatch(d["batch"])
        log.write_text("\n".join(lines[:-1]) + ("\n" if lines[:-1] else ""), "utf-8")
        return out
    if p.is_file():
        shutil.copy2(p, config.TRASH / f"{time.strftime('%Y%m%d-%H%M%S')}-deshecho-{p.name}")
    if d["copy"]:
        shutil.copy2(d["copy"], p)
    elif p.is_file():
        p.unlink()
    log.write_text("\n".join(lines[:-1]) + ("\n" if lines[:-1] else ""), "utf-8")
    return f"{p.name} vuelve a estar como antes." if d["copy"] else f"He quitado {p.name}, que había creado yo. Queda una copia en la papelera de JARVIS."


def last_file_at():
    log = DIR / "files.jsonl"
    lines = log.read_text("utf-8").splitlines() if log.is_file() else []
    return json.loads(lines[-1])["at"] if lines else 0
