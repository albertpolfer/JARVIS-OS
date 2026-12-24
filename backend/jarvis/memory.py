"""Memoria en dos formas: registro buscable en SQLite y archivo Markdown legible."""
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Protocol

from sqlalchemy import select, text

from . import config, db, events

SECRET = re.compile(
    r"(-----BEGIN [A-Z ]*PRIVATE KEY|\b(sk|ghp|gho|github_pat|xox[bap])[-_][A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|eyJ[\w-]{10,}\.[\w-]{10,}\."
    r"|AccountKey=|\b(contrase(ñ|n)a|password|passwd)\b[^.\n]{0,30}?(\bes\b|\bis\b|[:=])\s*\S{4,}"
    r"|\b(clave|api[ _-]?key|secret|token|pin)\b\s*[:=]\s*\S{4,}"
    r"|\b(clave|c(ó|o)digo)\b[^.\n]{0,30}?\bes\s+(?=\S*\d)\S{4,}|\bpin\b[^.\n]{0,30}?\b\d{4,8}\b"
    r"|\b[A-Z]{2}\d{2}([ -]?\d{4}){3,}|\b(\d{4}[ -]?){3}\d{4}\b)", re.I)
# Lo que sin duda es una clave dentro de una nota escrita a mano: esa nota no se sube a GitHub.
KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY|\b(sk|ghp|gho|github_pat|xox[bap])[-_][A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|AccountKey=\S{20,}"
                 r"|\b(contrase(ñ|n)a|password|passwd)\b[^.\n]{0,30}?(\bes\b|\bis\b|[:=])\W*(?=\S*\d)(?=\S*[a-z])[^\s`*]{6,}", re.I)


KINDS = ("personal", "project", "knowledge", "working", "preferencia", "broma", "operativa")


class MemoryIndex(Protocol):
    def search(self, query: str, limit: int) -> list[tuple[str, float]]: ...


class FtsIndex:
    """Por palabras: exacto con nombres propios, siglas y códigos."""

    def search(self, query, limit):
        stop = {"que", "de", "la", "el", "en", "mi", "sobre", "los", "las", "un", "una", "con", "por", "para", "the", "del", "es", "y"}
        words = [w for w in re.findall(r"\w+", query.lower()) if w not in stop][:12]
        if not words:
            return []
        q = " OR ".join(f'"{w}"*' for w in words)
        with db.session() as s:
            rows = s.execute(text(
                "SELECT m.id, -bm25(memories_fts, 3.0, 1.0) FROM memories_fts JOIN memories m ON m.rowid=memories_fts.rowid "
                "WHERE memories_fts MATCH :q ORDER BY bm25(memories_fts, 3.0, 1.0) LIMIT :n"), {"q": q, "n": limit}).all()
        return [(r[0], r[1]) for r in rows]


class HybridIndex:
    """Palabras y significado a la vez. Sin el modelo de significado, funciona solo con palabras."""

    def __init__(self):
        self.words = FtsIndex()

    def search(self, query, limit):
        from . import meaning
        found = [self.words.search(query, limit), meaning.near(query, limit)]
        score = {}
        for hits in found:      # se mezclan por puesto, no por nota: las dos escalas no se parecen
            for i, (id_, _) in enumerate(hits):
                score[id_] = score.get(id_, 0) + 1 / (20 + i)
        return sorted(score.items(), key=lambda x: -x[1])[:limit]


index: MemoryIndex = HybridIndex()


def _file(m):
    s = unicodedata.normalize("NFKD", m.title).encode("ascii", "ignore").decode().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:50] or "nota"
    return config.MEMORY_DIR / m.kind / f"{slug}-{m.id[:6]}.md"


def _drop(m):
    for f in config.MEMORY_DIR.glob(f"*/*-{m.id[:6]}.md"):
        f.unlink()


def _write(m):
    _drop(m)
    if m.status != "confirmed" or m.kind == "working":
        return
    f = _file(m)
    f.parent.mkdir(parents=True, exist_ok=True)
    title = m.title.replace("\n", " ")
    f.write_text(f"---\nid: {m.id}\ntipo: {m.kind}\nimportancia: {m.importance}\norigen: {m.source}\n"
                 f"compartir_con_claude: {str(m.share).lower()}\ncreado: {m.created}\nactualizado: {m.updated}\n---\n\n# {title}\n\n{m.body}\n", encoding="utf-8")


def _keep(s, m, action):
    s.add(db.MemoryVersion(memory_id=m.id, action=action, data=m.dict()))


def versions(id_=None, limit=50):
    """Versiones anteriores de un recuerdo, o lo último cambiado y borrado."""
    with db.session() as s:
        q = select(db.MemoryVersion).order_by(db.MemoryVersion.id.desc()).limit(limit)
        return [v.dict() for v in s.scalars(q.where(db.MemoryVersion.memory_id == id_) if id_ else q)]


def restore(version_id):
    """Devuelve un recuerdo a como estaba. Lo que hay ahora también queda guardado."""
    with db.session() as s:
        v = s.get(db.MemoryVersion, version_id)
        if not v:
            return None
        m = s.get(db.Memory, v.memory_id)
        if m:
            _keep(s, m, "update")
            for k, x in v.data.items():
                if k not in ("id", "created"):
                    setattr(m, k, x)
        else:
            m = db.Memory(**v.data)
            s.add(m)
        m.updated = db.now()
        s.flush()
        _write(m)
    events.emit("memory", m.dict())
    return m.dict()


def save(**f):
    if SECRET.search(f"{f.get('title', '')} {f.get('body', '')}"):
        raise ValueError("Parece una contraseña o una clave. No la guardo en la memoria; usa un gestor de contraseñas.")
    if f.get("kind") == "working" and not f.get("expires"):
        f["expires"] = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(timespec="milliseconds")
    with db.session() as s:
        m = db.Memory(**f)
        s.add(m)
        s.flush()
        _write(m)
    events.emit("memory", m.dict())
    return m.dict()


def update(id_, **f):
    with db.session() as s:
        m = s.get(db.Memory, id_)
        if not m:
            return None
        if SECRET.search(f"{f.get('title', m.title)} {f.get('body', m.body)}"):
            raise ValueError("Parece una contraseña o una clave. No la guardo en la memoria.")
        if any(getattr(m, k) != v for k, v in f.items()):
            _keep(s, m, "update")
        for k, v in f.items():
            setattr(m, k, v)
        m.updated = db.now()
        _write(m)
    events.emit("memory", m.dict())
    return m.dict()


def delete(id_):
    with db.session() as s:
        m = s.get(db.Memory, id_)
        if not m:
            return False
        _drop(m)
        _keep(s, m, "delete")
        s.query(db.MemoryVector).filter(db.MemoryVector.memory_id == id_).delete()
        s.delete(m)
    events.emit("memory.deleted", {"id": id_})
    return True


def search(query="", kind=None, project_id=None, limit=20, shared_only=False, confirmed_only=True):
    score = dict(index.search(query, limit * 4)) if query else None
    with db.session() as s:
        q = select(db.Memory).where((db.Memory.expires.is_(None)) | (db.Memory.expires > db.now()))
        if score is not None:
            q = q.where(db.Memory.id.in_(score))
        if kind:
            q = q.where(db.Memory.kind == kind)
        if project_id:
            q = q.where(db.Memory.project_id == project_id)
        if shared_only:
            q = q.where(db.Memory.share.is_(True))
        if confirmed_only:
            q = q.where(db.Memory.status == "confirmed")
        rows = [m.dict() for m in s.scalars(q.order_by(db.Memory.updated.desc()).limit(500))]
    if score is not None:
        rows.sort(key=lambda m: score[m["id"]] * (1 + 0.03 * m["importance"]), reverse=True)
    return rows[:limit]


def forget_conversations(ids):
    """Borra conversaciones y todo rastro de su texto: encargos, permisos, avisos y diario de sincronización.

    De la auditoría queda qué herramienta se usó y cuándo, sin los datos. Las copias de seguridad ya hechas no cambian.
    """
    ids = set(ids)
    if not ids:
        return 0
    with db.session() as s:
        n = s.query(db.Conversation).filter(db.Conversation.id.in_(ids)).delete()
        ts = s.query(db.Task).filter(db.Task.conversation_id.in_(ids)).all()
        tids = {t.id for t in ts}
        s.query(db.Job).filter(db.Job.task_id.in_(tids)).delete()
        aps = s.query(db.Approval).filter(db.Approval.task_id.in_(tids)).all()
        texts = {t.title for t in ts} | {a.reason for a in aps}
        s.query(db.Notification).filter(db.Notification.body.in_(texts)).delete()
        s.query(db.Audit).filter(db.Audit.task_id.in_(tids)).update({"args": {}, "detail": ""})
        for e in s.query(db.Event).all():
            d = e.data or {}
            if d.get("id") in ids | tids or d.get("conversation_id") in ids or d.get("task_id") in tids or d.get("body") in texts:
                s.delete(e)
        for x in (*aps, *ts):
            s.delete(x)
    for i in ids:
        events.emit("conversation.deleted", {"id": i})
    return n


def purge():
    """Borra memoria de trabajo caducada y conversaciones fuera del plazo elegido."""
    with db.session() as s:
        s.query(db.Memory).filter(db.Memory.expires.is_not(None), db.Memory.expires < db.now()).delete()
        s.query(db.MemoryVersion).filter(db.MemoryVersion.at < (datetime.now(timezone.utc) - timedelta(days=180)).isoformat(timespec="milliseconds")).delete()
        days = db.get_setting("retention_days")
        if days:
            cut = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="milliseconds")
            busy = s.query(db.Task.conversation_id).filter(db.Task.status.in_(("pending", "planning", "running", "awaiting_approval")), db.Task.conversation_id.is_not(None))
            old = [i for (i,) in s.query(db.Conversation.id).filter(db.Conversation.updated < cut, db.Conversation.id.not_in(busy))]
            s.commit()
            forget_conversations(old)
