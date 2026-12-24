"""SQLite con SQLAlchemy. Es la fuente de verdad; FTS5 da la búsqueda de memoria."""
import copy
import json
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, LargeBinary, String, Text, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from . import config


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def new_id() -> str:
    return uuid.uuid4().hex[:16]


class Base(DeclarativeBase):
    def dict(self):
        return {c.name: getattr(self, c.name) for c in self.__table__.columns}


def pk():
    return mapped_column(String, primary_key=True, default=new_id)


def ts():
    return mapped_column(String, default=now)


class Device(Base):
    __tablename__ = "devices"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String, default="web")
    token_hash: Mapped[str] = mapped_column(String, unique=True)
    created: Mapped[str] = ts()
    last_seen: Mapped[str] = ts()
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class PairCode(Base):
    __tablename__ = "pair_codes"
    code_hash: Mapped[str] = mapped_column(String, primary_key=True)
    expires: Mapped[float] = mapped_column(Float)


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = pk()
    title: Mapped[str] = mapped_column(String, default="Conversación nueva")
    summary: Mapped[str] = mapped_column(Text, default="")              # de qué se habló, para seguir otro día
    digested: Mapped[int] = mapped_column(Integer, default=0)           # mensajes ya resumidos
    created: Mapped[str] = ts()
    updated: Mapped[str] = ts()


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[str] = pk()
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String)
    text: Mapped[str] = mapped_column(Text)
    data: Mapped[dict | None] = mapped_column(JSON, nullable=True)      # visual estructurado
    private: Mapped[bool] = mapped_column(Boolean, default=False)       # no se envía a Claude
    task_id: Mapped[str | None] = mapped_column(String, nullable=True)
    created: Mapped[str] = ts()


class Task(Base):
    """Ejecución del asistente. Los pendientes personales de Albert son Todo."""
    __tablename__ = "tasks"
    id: Mapped[str] = pk()
    title: Mapped[str] = mapped_column(String)
    prompt: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String, default="pending", index=True)
    agent: Mapped[str] = mapped_column(String, default="core")
    execution: Mapped[str] = mapped_column(String, default="local")     # local | cloud
    origin: Mapped[str] = mapped_column(String, default="")             # dispositivo que la pidió
    conversation_id: Mapped[str | None] = mapped_column(String, nullable=True)
    project_id: Mapped[str | None] = mapped_column(String, nullable=True)
    result: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    timeout: Mapped[int] = mapped_column(Integer, default=900)
    created: Mapped[str] = ts()
    started: Mapped[str | None] = mapped_column(String, nullable=True)
    finished: Mapped[str | None] = mapped_column(String, nullable=True)


class Job(Base):
    """Trabajo en segundo plano con su propia sesión de Claude: dónde trabaja y cómo volver atrás."""
    __tablename__ = "jobs"
    task_id: Mapped[str] = mapped_column(String, primary_key=True)
    kind: Mapped[str] = mapped_column(String, default="work")           # work | improve
    cwd: Mapped[str] = mapped_column(String)
    project: Mapped[bool] = mapped_column(Boolean, default=False)
    resume: Mapped[str | None] = mapped_column(String, nullable=True)   # chat de Claude Code que continúa
    session: Mapped[str | None] = mapped_column(String, nullable=True)
    before: Mapped[str | None] = mapped_column(String, nullable=True)
    after: Mapped[str | None] = mapped_column(String, nullable=True)
    undone: Mapped[bool] = mapped_column(Boolean, default=False)
    role: Mapped[str] = mapped_column(String, default="developer")      # especialista que lo hace (crew.ROLES)
    priority: Mapped[int] = mapped_column(Integer, default=2)           # 3 urgente, 2 normal, 1 cuando se pueda
    plan: Mapped[str | None] = mapped_column(String, nullable=True)     # encargos que se pidieron juntos
    needs: Mapped[list] = mapped_column(JSON, default=list)             # encargos que tienen que terminar antes
    progress: Mapped[int] = mapped_column(Integer, default=0)
    step: Mapped[str] = mapped_column(String, default="")
    parent: Mapped[str | None] = mapped_column(String, nullable=True)   # conversación a la que se cuenta el resultado
    tries: Mapped[int] = mapped_column(Integer, default=0)              # veces que un reinicio lo ha cortado


class TaskLog(Base):
    __tablename__ = "task_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    at: Mapped[str] = ts()
    agent: Mapped[str] = mapped_column(String, default="core")
    text: Mapped[str] = mapped_column(Text)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[str] = pk()
    task_id: Mapped[str] = mapped_column(String, index=True)
    tool: Mapped[str] = mapped_column(String)
    args: Mapped[dict] = mapped_column(JSON)
    args_hash: Mapped[str] = mapped_column(String)
    reason: Mapped[str] = mapped_column(Text)
    level: Mapped[str] = mapped_column(String)
    key: Mapped[str | None] = mapped_column(String, nullable=True)      # si la tiene, se puede contestar «no preguntes más»
    status: Mapped[str] = mapped_column(String, default="pending")      # pending approved rejected expired used
    created: Mapped[str] = ts()
    decided: Mapped[str | None] = mapped_column(String, nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String, nullable=True)


class Memory(Base):
    __tablename__ = "memories"
    id: Mapped[str] = pk()
    kind: Mapped[str] = mapped_column(String, default="personal")       # personal project knowledge working
    title: Mapped[str] = mapped_column(String)
    body: Mapped[str] = mapped_column(Text)
    importance: Mapped[int] = mapped_column(Integer, default=3)
    project_id: Mapped[str | None] = mapped_column(String, nullable=True)
    source: Mapped[str] = mapped_column(String, default="manual")
    status: Mapped[str] = mapped_column(String, default="confirmed")    # proposed confirmed
    share: Mapped[bool] = mapped_column(Boolean, default=False)         # puede ir a Claude
    expires: Mapped[str | None] = mapped_column(String, nullable=True)
    created: Mapped[str] = ts()
    updated: Mapped[str] = ts()


class MemoryVersion(Base):
    """Cómo era un recuerdo antes de cada cambio. Permite volver atrás y recuperar lo borrado."""
    __tablename__ = "memory_versions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    memory_id: Mapped[str] = mapped_column(String, index=True)
    at: Mapped[str] = ts()
    action: Mapped[str] = mapped_column(String)                         # update | delete
    data: Mapped[dict] = mapped_column(JSON)


class MemoryVector(Base):
    """El significado de cada recuerdo en números, para encontrarlo aunque se pregunte con otras palabras."""
    __tablename__ = "memory_vectors"
    memory_id: Mapped[str] = mapped_column(String, primary_key=True)
    stamp: Mapped[str] = mapped_column(String)                          # modelo y versión del recuerdo
    vec: Mapped[bytes] = mapped_column(LargeBinary)


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String)
    path: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="active")
    next_step: Mapped[str] = mapped_column(Text, default="")
    due: Mapped[str | None] = mapped_column(String, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    milestones: Mapped[list] = mapped_column(JSON, default=list)
    decisions: Mapped[list] = mapped_column(JSON, default=list)
    created: Mapped[str] = ts()
    updated: Mapped[str] = ts()


class Todo(Base):
    __tablename__ = "todos"
    id: Mapped[str] = pk()
    title: Mapped[str] = mapped_column(String)
    due: Mapped[str | None] = mapped_column(String, nullable=True)
    project_id: Mapped[str | None] = mapped_column(String, nullable=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    created: Mapped[str] = ts()
    updated: Mapped[str] = ts()


class Schedule(Base):
    __tablename__ = "schedules"
    id: Mapped[str] = pk()
    title: Mapped[str] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String, default="reminder")       # reminder | prompt
    prompt: Mapped[str] = mapped_column(Text, default="")
    cron: Mapped[str | None] = mapped_column(String, nullable=True)
    run_at: Mapped[str | None] = mapped_column(String, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_run: Mapped[str | None] = mapped_column(String, nullable=True)
    created: Mapped[str] = ts()


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[str] = pk()
    title: Mapped[str] = mapped_column(String)
    body: Mapped[str] = mapped_column(Text, default="")
    level: Mapped[str] = mapped_column(String, default="info")
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created: Mapped[str] = ts()


class PushSub(Base):
    __tablename__ = "push_subs"
    endpoint: Mapped[str] = mapped_column(String, primary_key=True)
    device_id: Mapped[str] = mapped_column(String)
    info: Mapped[dict] = mapped_column(JSON)


class Event(Base):
    """Diario ordenado: un cliente que vuelve pide todo lo posterior a su último seq."""
    __tablename__ = "events"
    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[str] = ts()
    type: Mapped[str] = mapped_column(String)
    data: Mapped[dict] = mapped_column(JSON)
    __table_args__ = {"sqlite_autoincrement": True}


class Audit(Base):
    __tablename__ = "audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    at: Mapped[str] = ts()
    task_id: Mapped[str | None] = mapped_column(String, nullable=True)
    agent: Mapped[str] = mapped_column(String)
    tool: Mapped[str] = mapped_column(String)
    args: Mapped[dict] = mapped_column(JSON)
    outcome: Mapped[str] = mapped_column(String)        # ok error denied
    detail: Mapped[str] = mapped_column(Text, default="")
    ms: Mapped[int] = mapped_column(Integer, default=0)


class Usage(Base):
    """Uso de Claude por día y por clase de trabajo (usage.py)."""
    __tablename__ = "usage"
    day: Mapped[str] = mapped_column(String, primary_key=True)
    kind: Mapped[str] = mapped_column(String, primary_key=True)
    turns: Mapped[int] = mapped_column(Integer, default=0)
    fresh: Mapped[int] = mapped_column(Integer, default=0)
    cached: Mapped[int] = mapped_column(Integer, default=0)
    out: Mapped[int] = mapped_column(Integer, default=0)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)


engine = None
_Session = None

FTS = [
    "CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(title, body, content='memories', tokenize='unicode61 remove_diacritics 2')",
    "CREATE TRIGGER IF NOT EXISTS mem_ai AFTER INSERT ON memories BEGIN INSERT INTO memories_fts(rowid,title,body) VALUES (new.rowid,new.title,new.body); END",
    "CREATE TRIGGER IF NOT EXISTS mem_ad AFTER DELETE ON memories BEGIN INSERT INTO memories_fts(memories_fts,rowid,title,body) VALUES('delete',old.rowid,old.title,old.body); END",
    "CREATE TRIGGER IF NOT EXISTS mem_au AFTER UPDATE ON memories BEGIN INSERT INTO memories_fts(memories_fts,rowid,title,body) VALUES('delete',old.rowid,old.title,old.body); INSERT INTO memories_fts(rowid,title,body) VALUES (new.rowid,new.title,new.body); END",
]


def _grow(c):
    """Una base de datos de una versión anterior gana las columnas nuevas sin tocar lo que ya tiene."""
    for t in Base.metadata.sorted_tables:
        have = {r[1] for r in c.execute(text(f"PRAGMA table_info({t.name})"))}
        for col in t.columns:
            if col.name in have:
                continue
            d = col.default.arg if col.default is not None else None
            d = [] if callable(d) and isinstance(col.type, JSON) else "" if callable(d) else d
            value = "NULL" if d is None else str(int(d)) if isinstance(d, (bool, int)) else "'" + (json.dumps(d) if isinstance(d, (list, dict)) else str(d)).replace("'", "''") + "'"
            c.execute(text(f"ALTER TABLE {t.name} ADD COLUMN {col.name} {col.type.compile(engine.dialect)} DEFAULT {value}"))


def init(path=None):
    global engine, _Session
    config.ensure_dirs()
    engine = create_engine(f"sqlite:///{path or config.DATA / 'jarvis.db'}", connect_args={"check_same_thread": False, "timeout": 15})

    @event.listens_for(engine, "connect")
    def pragmas(con, _):
        for p in ("journal_mode=WAL", "foreign_keys=ON", "secure_delete=ON", "synchronous=NORMAL"):
            con.execute("PRAGMA " + p)

    Base.metadata.create_all(engine)
    with engine.begin() as c:
        _grow(c)
        for s in FTS:
            c.execute(text(s))
        c.execute(text("PRAGMA user_version=2"))
    _Session = sessionmaker(engine, expire_on_commit=False)


@contextmanager
def session():
    s = _Session()
    try:
        yield s
        s.commit()
    except BaseException:
        s.rollback()
        raise
    finally:
        s.close()


def get_setting(key):
    with session() as s:
        r = s.get(Setting, key)
    default = copy.deepcopy(config.DEFAULTS.get(key))
    if r is None:
        return default
    return {**default, **r.value} if isinstance(default, dict) and key != "apps" else r.value


def set_setting(key, value):
    with session() as s:
        s.merge(Setting(key=key, value=value))
