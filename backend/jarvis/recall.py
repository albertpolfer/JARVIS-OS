"""Lo que Albert ya ha hablado o escrito: chats de Claude Code, notas del vault y memoria de JARVIS, en una sola búsqueda local.

El índice (data/recall.db) se rehace solo con lo que cambia. No sale del PC; a Claude le llegan solo los trozos que pide.
"""
import json
import re
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path

from . import config, db, memory

CHATS = Path.home() / ".claude" / "projects"
SKIP = {".git", ".obsidian", ".claude", ".claude-code", ".panel", "node_modules", "99 - Adjuntos", "12 - Memoria JARVIS"}      # la última es copia de la memoria, que ya se busca aparte
STOP = set("que de la el en mi sobre los las un una con por para del es y a lo se me te al como más mas pero si no ya qué cómo cuál cual cuando donde hablamos hablado dijimos chat chats conversación nota notas tenía tengo hay era fue".split())
_lock = threading.Lock()
_fresh = 0.0


def _open():
    c = sqlite3.connect(config.DATA / "recall.db", timeout=20)
    c.executescript("""PRAGMA journal_mode=WAL; PRAGMA secure_delete=ON;
      CREATE TABLE IF NOT EXISTS src(path TEXT PRIMARY KEY, kind TEXT, stamp REAL, size INT, session TEXT, cwd TEXT, title TEXT, at TEXT);
      CREATE VIRTUAL TABLE IF NOT EXISTS txt USING fts5(body, title, path UNINDEXED, role UNINDEXED, at UNINDEXED, tokenize='unicode61 remove_diacritics 2');""")
    return c


def clean(t):
    t = re.sub(r"<(system-reminder|command-\w+|local-command-\w+|ide_\w+)[^>]*>.*?</\1>", "", t, flags=re.S)
    return memory.SECRET.sub("[dato reservado]", t).strip()


def _chat(p):
    """Una conversación de Claude Code: quién, qué dijo y cuándo. Sin herramientas ni razonamientos."""
    cwd = title = first = ""
    at, out = "", []
    with p.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"type":"user"' not in line and '"type":"assistant"' not in line and "itle" not in line and "summary" not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            title = d.get("customTitle") or d.get("aiTitle") or (d.get("summary") if d.get("type") == "summary" else "") or title
            if d.get("type") not in ("user", "assistant") or d.get("isMeta") or d.get("isSidechain") or d.get("isCompactSummary"):
                continue
            cwd, at = cwd or d.get("cwd") or "", d.get("timestamp") or at
            c = (d.get("message") or {}).get("content")
            t = c if isinstance(c, str) else "\n".join(b.get("text", "") for b in c or [] if isinstance(b, dict) and b.get("type") == "text")
            t = clean(t)
            if len(t) > 3:
                if d["type"] == "user" and not first:
                    first = t
                out += [(t[i:i + 1800], d["type"], at) for i in range(0, min(len(t), 9000), 1800)]
    return cwd, " ".join((title or first).split())[:120], at, out


def _note(p):
    t = clean(p.read_text("utf-8", "replace"))
    at = m[1] if (m := re.search(r"^actualizado:\s*[\"']?(\d{4}-\d\d-\d\d)", t, re.M)) else datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d")
    parts, buf = [], ""
    for s in re.split(r"(?m)^(?=#)", t):
        if len(buf) + len(s) > 1500 and buf:
            parts.append(buf)
            buf = ""
        buf += s
    return "", p.stem, at, [(x[i:i + 2500], "nota", at) for x in [*parts, buf] if x.strip() for i in range(0, len(x), 2500)]


def _sources():
    vault = db.get_setting("vault")
    if vault and Path(vault).is_dir():
        for p in Path(vault).rglob("*.md"):
            if not SKIP & set(p.relative_to(vault).parts):
                yield p, "nota"
    if CHATS.is_dir():
        for p in CHATS.glob("*/*.jsonl"):
            if "JARVIS" not in p.parent.name and "scratchpad" not in p.parent.name:
                yield p, "chat"


def refresh(force=False):
    """Pone el índice al día. Solo lee lo nuevo o cambiado."""
    global _fresh
    if not force and time.time() - _fresh < 60:
        return 0
    with _lock:
        c, n, alive = _open(), 0, set()
        try:
            known = {r[0]: (r[1], r[2]) for r in c.execute("SELECT path, stamp, size FROM src")}
            for p, kind in _sources():
                k = str(p)
                alive.add(k)
                try:
                    st = p.stat()
                    if known.get(k) == (st.st_mtime, st.st_size):
                        continue
                    cwd, title, at, rows = (_chat if kind == "chat" else _note)(p)
                except OSError:
                    continue
                c.execute("DELETE FROM txt WHERE path=?", (k,))
                c.executemany("INSERT INTO txt(body,title,path,role,at) VALUES(?,?,?,?,?)", [(b, title, k, r, a) for b, r, a in rows])
                c.execute("REPLACE INTO src VALUES(?,?,?,?,?,?,?,?)", (k, kind, st.st_mtime, st.st_size, p.stem if kind == "chat" else "", cwd, title, at))
                c.commit()
                n += 1
            for k in known.keys() - alive:
                c.execute("DELETE FROM txt WHERE path=?", (k,))
                c.execute("DELETE FROM src WHERE path=?", (k,))
            c.commit()
        finally:
            c.close()
        _fresh = time.time()
        return n


_seen: dict[str, tuple] = {}        # ruta: (fecha, tamaño, ficha), para no releer 200 notas cada vez que se abre la pantalla


def _vault():
    v = db.get_setting("vault")
    return Path(v) if v and Path(v).is_dir() else None


def notes():
    """Las notas de MegaMind y cómo se enlazan entre sí, para verlas en la memoria. Sin el texto, que se pide aparte."""
    v, out, by = _vault(), [], {}
    if not v:
        return {"notes": [], "links": []}
    for p in sorted(v.rglob("*.md")):
        rel = p.relative_to(v)
        if SKIP & set(rel.parts):
            continue
        k = str(p)
        try:
            st = p.stat()
            if not (old := _seen.get(k)) or old[:2] != (st.st_mtime, st.st_size):
                t = p.read_text("utf-8", "replace")
                at = m[1] if (m := re.search(r"^actualizado:\s*[\"']?(\d{4}-\d\d-\d\d)", t, re.M)) else datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d")
                old = _seen[k] = (st.st_mtime, st.st_size, at, [x.strip().rstrip("\\").split("/")[-1].removesuffix(".md").lower() for x in re.findall(r"\[\[([^\]|#]+)", t)])
        except OSError:
            continue
        n = {"id": rel.as_posix(), "title": p.stem, "folder": re.sub(r"^\d+ - ", "", rel.parts[0]) if len(rel.parts) > 1 else "MegaMind", "updated": old[2], "to": old[3]}
        out.append(n)
        by.setdefault(p.stem.lower(), n["id"])
    links = {tuple(sorted((n["id"], by[x]))) for n in out for x in n.pop("to") if x in by and by[x] != n["id"]}
    return {"notes": out, "links": sorted(links)}


def note(rel):
    """Una nota entera. Solo de las que salen en la lista: ni otras carpetas del PC ni las que no se enseñan."""
    v = _vault() if "\0" not in rel else None
    p = (v / rel).resolve() if v else None
    if not p or p.suffix.lower() != ".md" or not p.is_relative_to(v.resolve()) or SKIP & set(p.relative_to(v.resolve()).parts) or not p.is_file():
        return None
    return {"id": rel, "title": p.stem, "text": re.sub(r"\A---\n.*?\n---\n", "", clean(p.read_text("utf-8", "replace")), count=1, flags=re.S).strip()}


def find_notes(q):
    v, out = _vault(), {}
    for r in search(q, "nota", limit=40) if v else []:
        if Path(r["ruta"]).is_relative_to(v):
            out.setdefault(Path(r["ruta"]).relative_to(v).as_posix(), re.sub(r"\A…?---\n.*?\n---\n", "", r["texto"], flags=re.S).strip()[:240])
    return [{"id": k, "text": t} for k, t in out.items()]


def words(q):
    return [w for w in re.findall(r"\w+", q.lower()) if w not in STOP and len(w) > 1][:12]


def search(query, kind=None, project=None, limit=8):
    """Los trozos más cercanos, con como mucho dos por documento. Más coincidencias y más reciente, primero."""
    threading.Thread(target=refresh, daemon=True).start() if _fresh else refresh()
    ws = words(query)
    if not ws:
        return []
    c = _open()
    try:
        rows = c.execute("SELECT t.body, t.title, t.path, t.role, t.at, s.kind, s.cwd, s.session, bm25(txt,1.0,2.5) FROM txt t JOIN src s ON s.path=t.path WHERE txt MATCH ? "
                         + ("AND s.kind=? " if kind else "") + "ORDER BY bm25(txt,1.0,2.5) LIMIT 150", (" OR ".join(f'"{w}"*' for w in ws), *([kind] if kind else []))).fetchall()
    finally:
        c.close()
    out, per, stems = [], {}, [db_norm(w)[:5] for w in ws]
    for body, title, path, role, at, k, cwd, session, score in rows:
        if project and db_norm(project) not in db_norm(cwd + " " + path):
            continue
        hits = sum(s in db_norm(title + " " + body) for s in stems) / len(stems)
        try:
            age = max(0, (datetime.now() - datetime.fromisoformat(at[:10])).days)
        except ValueError:
            age = 365
        out.append(((hits ** 2) * -score * (1.25 if k == "nota" else 1) * (1.1 if role == "user" else 1) / (1 + age / 500),
                    {"tipo": k, "titulo": title, "proyecto": Path(cwd).name if cwd else "", "fecha": at[:10], "quien": {"user": "Albert", "assistant": "Claude"}.get(role, ""), "texto": _around(body, stems), "ruta": path, "chat": session}))
    final = []
    for _, r in sorted(out, key=lambda x: -x[0]):
        if per.setdefault(r["ruta"], 0) < 2:
            per[r["ruta"]] += 1
            final.append(r)
        if len(final) == limit:
            break
    return final


def db_norm(t):
    from .router import norm
    return norm(t)


def _around(body, stems, size=700):
    """El trozo del texto donde más se concentran las palabras buscadas."""
    if len(body) <= size:
        return body
    n = db_norm(body)
    at = [m.start() for s in stems for m in re.finditer(re.escape(s), n)]
    best = max(at, key=lambda a: sum(a <= b < a + size for b in at), default=0)
    i = max(0, min(best - 60, len(body) - size))
    return ("…" if i else "") + body[i:i + size] + "…"


def chats(project=None, limit=15):
    refresh()
    c = _open()
    try:
        rows = c.execute("SELECT session, cwd, title, at FROM src WHERE kind='chat' ORDER BY at DESC").fetchall()
    finally:
        c.close()
    out = [{"chat": s, "proyecto": Path(w).name, "carpeta": w, "titulo": t, "fecha": a[:16].replace("T", " ")} for s, w, t, a in rows if not project or db_norm(project) in db_norm(w + " " + t)]
    return out[:limit]


def read(session, last=20):
    """Los últimos mensajes de un chat."""
    c = _open()
    try:
        r = c.execute("SELECT path, title FROM src WHERE session=?", (session,)).fetchone()
        rows = c.execute("SELECT role, body, at FROM txt WHERE path=? ORDER BY rowid DESC LIMIT ?", (r[0], last)).fetchall()[::-1] if r else []
    finally:
        c.close()
    return (r[1] if r else ""), [{"quien": "Albert" if x[0] == "user" else "Claude", "texto": x[1][:900], "fecha": x[2][:16]} for x in rows]
