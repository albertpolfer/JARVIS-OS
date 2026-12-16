import csv
import os
import re
import shutil
import statistics
import time
from datetime import datetime
from pathlib import Path

from pydantic import Field

from .. import config, db
from . import ALWAYS, SUPERVISED, Args, ToolError, table, tool

BLOCKED = re.compile(r"(^\.env|^\.ssh$|^\.aws$|^\.azure$|^\.gnupg$|^\.git$|^\.claude$|^id_(rsa|ed25519|ecdsa)|\.(pem|pfx|p12|key|kdbx|ppk)$"
                     r"|recovery[-_ ]?phrase|credenc|credential|contrase|password|secret)", re.I)
SKIP = {"node_modules", ".venv", "venv", "__pycache__", "dist", "target"}
TEXT = {".md", ".txt", ".py", ".ps1", ".ts", ".tsx", ".js", ".json", ".yml", ".yaml", ".csv", ".html", ".css", ".sql", ".log"}


def roots():
    return [config.WORKSPACE.resolve()] + [Path(r).resolve() for r in db.get_setting("roots")]


def check_root(raw: str) -> Path:
    p = Path(raw)
    if not p.is_absolute() or not p.is_dir():
        raise ValueError("Tiene que ser una carpeta que exista, con la ruta completa.")
    p = p.resolve()
    home = Path.home().resolve()
    system = [Path(os.environ[k]).resolve() for k in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "APPDATA", "LOCALAPPDATA") if os.environ.get(k)]
    if config.DATA == p or config.DATA in p.parents or p in config.DATA.parents:
        raise ValueError("Esa carpeta contiene los datos internos de JARVIS.")
    if p == Path(p.anchor) or p == home or p in home.parents or any(p == b or b in p.parents for b in system):
        raise ValueError("Esa carpeta es demasiado amplia o del sistema. Elige una carpeta de proyecto.")
    return p


def safe(raw: str) -> Path:
    """Resuelve enlaces y comprueba que la ruta real está dentro de una carpeta autorizada."""
    rs = roots()
    p = Path(raw or ".")
    p = (p if p.is_absolute() else rs[0] / p).resolve()
    root = next((r for r in rs if p == r or r in p.parents), None)
    if not root:
        raise ToolError("Esa ruta está fuera de las carpetas autorizadas. Puedes añadirla en Ajustes.")
    for part in p.relative_to(root).parts:
        if BLOCKED.search(part) or ":" in part:
            raise ToolError("Ese archivo puede contener credenciales y está bloqueado.")
    return p


class PathArg(Args):
    path: str = Field(".", max_length=500)


@tool("fs.list", "Listar una carpeta autorizada", PathArg, private=True)
def ls(a):
    p = safe(a.path)
    if not p.is_dir():
        raise ToolError("No es una carpeta.")
    es = sorted(p.iterdir(), key=lambda e: (e.is_file(), e.name.lower()))
    rows = []
    for e in es[:200]:
        st = e.stat()
        rows.append((e.name if e.is_file() else e.name + "\\", f"{st.st_size / 1024:.0f} KB" if e.is_file() else "", f"{datetime.fromtimestamp(st.st_mtime):%d/%m/%Y}"))
    return {"text": f"{len(es)} elementos en {p}.", "visual": table(["Nombre", "Tamaño", "Cambiado"], rows) if rows else None}


@tool("fs.read", "Leer un archivo de texto autorizado", PathArg, private=True)
def read(a):
    p = safe(a.path)
    if not p.is_file():
        raise ToolError("No encuentro ese archivo.")
    with p.open("rb") as f:
        raw = f.read(60_001)
    if b"\0" in raw[:2000]:
        raise ToolError("No es un archivo de texto.")
    return {"text": raw[:60_000].decode("utf-8", "replace") + ("\n[…recortado]" if len(raw) > 60_000 else "")}


class Search(Args):
    query: str = Field(min_length=2, max_length=120)
    path: str = Field("", max_length=500)


def _walk(starts):
    for root in starts:
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if x not in SKIP and not BLOCKED.search(x)]
            for f in files:
                if not BLOCKED.search(f):
                    yield root, Path(d, f)


def _match(p, q):
    if q in p.name.lower():
        return "Coincide el nombre"
    if p.suffix.lower() in TEXT:
        try:
            if p.stat().st_size < 2_000_000:
                t = p.read_text("utf-8", "ignore")
                i = t.lower().find(q)
                if i >= 0:
                    return re.sub(r"\s+", " ", t[max(0, i - 50):i + 90])
        except OSError:
            pass
    return None


@tool("fs.search", "Buscar por nombre o contenido en las carpetas autorizadas", Search, private=True)
def search(a):
    hits, end, cut = [], time.time() + 20, ""
    for root, p in _walk([safe(a.path)] if a.path else roots()):
        if w := _match(p, a.query.lower()):
            hits.append((str(p.relative_to(root)), w))
        if len(hits) >= 40 or time.time() > end:
            cut = " He parado al llegar al límite de búsqueda."
            break
    return {"text": f"{len(hits)} resultados para «{a.query}».{cut}", "visual": table(["Archivo", "Dónde"], hits) if hits else None}


class Write(Args):
    path: str = Field(min_length=1, max_length=500)
    content: str = Field(max_length=400_000)


def _trash(p):
    return config.TRASH / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{p.name}"


@tool("fs.write", "Crear o sustituir un archivo de texto (guarda copia del anterior)", Write, level=SUPERVISED,
      describe=lambda a: f"Voy a {'sustituir' if safe(a.path).exists() else 'crear'} {safe(a.path)} ({len(a.content)} caracteres).")
def write(a):
    p = safe(a.path)
    if p.is_dir():
        raise ToolError("Ahí ya hay una carpeta.")
    p.parent.mkdir(parents=True, exist_ok=True)
    old = p.exists()
    if old:
        shutil.copy2(p, _trash(p))
    p.write_text(a.content, encoding="utf-8", newline="\n")
    return {"text": f"He {'actualizado' if old else 'creado'} {p}." + (" La versión anterior está en la papelera de JARVIS." if old else "")}


class Del(Args):
    path: str = Field(min_length=1, max_length=500)


@tool("fs.delete", "Mover un archivo a la papelera de JARVIS", Del, level=ALWAYS, describe=lambda a: f"Voy a mover {safe(a.path)} a la papelera de JARVIS.")
def delete(a):
    p = safe(a.path)
    if not p.is_file():
        raise ToolError("Solo puedo borrar archivos sueltos, y ese no existe.")
    d = _trash(p)
    shutil.move(str(p), d)
    return {"text": f"Movido a la papelera: {d}."}


def _num(v):
    v = v.strip()
    return float(v.replace(".", "").replace(",", ".") if re.fullmatch(r"-?[\d.]*,\d+", v) else v)


@tool("data.profile", "Resumir un CSV autorizado: filas, columnas y estadísticas", PathArg, private=True)
def profile(a):
    p = safe(a.path)
    if p.suffix.lower() not in (".csv", ".tsv", ".txt") or not p.is_file():
        raise ToolError("Necesito un archivo CSV que exista.")
    with p.open(encoding="utf-8-sig", errors="replace", newline="") as f:
        head = f.read(8192)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(head, ",;\t|")
        except csv.Error:
            dialect = csv.excel
        rd = csv.DictReader(f, dialect=dialect)
        cols = {c: [] for c in rd.fieldnames or []}
        n = 0
        for n, row in enumerate(rd, 1):
            for c in cols:
                cols[c].append(row.get(c) or "")
            if n >= 200_000:
                break
    out = []
    for c, vs in cols.items():
        full = [v for v in vs if v.strip()]
        try:
            nums = [_num(v) for v in full]
        except ValueError:
            nums = []
        if nums:
            out.append((c, "número", len(vs) - len(full), f"{min(nums):g} a {max(nums):g}, media {statistics.fmean(nums):.4g}"))
        else:
            out.append((c, "texto", len(vs) - len(full), f"{len(set(full))} valores distintos"))
    return {"text": f"{p.name}: {n} filas y {len(cols)} columnas.", "visual": table(["Columna", "Tipo", "Vacíos", "Resumen"], out)}
