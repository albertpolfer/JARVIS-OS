"""Recordatorios, encargos programados y vigilancia del equipo."""
import asyncio
import re
import sqlite3
from datetime import datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from sqlalchemy import select

from . import config, db, events, initiative, memory, notify, vault_sync

_s: AsyncIOScheduler | None = None
_loop = None
NAMES = ["sun", "mon", "tue", "wed", "thu", "fri", "sat", "sun"]
ES = dict(zip(NAMES[1:], ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]))


def trigger(cron=None, run_at=None):
    if cron:
        p = cron.split()
        if len(p) != 5:
            raise ValueError("El horario periódico necesita cinco campos.")
        # En APScheduler 0 es lunes; en cron normal, domingo. Con nombres no hay duda.
        p[4] = re.sub(r"(?<![/\d])\d(?!\d)", lambda m: NAMES[int(m[0])] if int(m[0]) < 8 else m[0], p[4].lower())
        return CronTrigger.from_crontab(" ".join(p))
    if run_at:
        return DateTrigger(datetime.fromisoformat(run_at).astimezone())
    raise ValueError("Falta la fecha o la periodicidad.")


def create(**f):
    if bool(f.get("cron")) == bool(f.get("run_at")):
        raise ValueError("Indica una fecha o una periodicidad, solo una de las dos.")
    trigger(f.get("cron"), f.get("run_at"))
    if f.get("run_at") and datetime.fromisoformat(f["run_at"]).astimezone() < datetime.now().astimezone() - timedelta(minutes=1):
        raise ValueError("Esa hora ya ha pasado.")
    with db.session() as s:
        r = db.Schedule(**f)
        s.add(r)
        s.flush()
    _arm(r)
    events.emit("schedule", r.dict())
    return r.dict()


def set_enabled(id_, on):
    with db.session() as s:
        r = s.get(db.Schedule, id_)
        if not r:
            return None
        r.enabled = on
    _arm(r)
    events.emit("schedule", r.dict())
    return r.dict()


def delete(id_):
    with db.session() as s:
        n = s.query(db.Schedule).filter(db.Schedule.id == id_).delete()
    if _s and _s.get_job(id_):
        _s.remove_job(id_)
    events.emit("schedule.deleted", {"id": id_})
    return bool(n)


def human(s):
    if s.get("run_at"):
        return f"{datetime.fromisoformat(s['run_at']):%d/%m a las %H:%M}"
    m, h, dom, mon, dow = s["cron"].split()
    if m.isdigit() and h.isdigit() and dom == mon == "*":
        d = {"*": "cada día", "mon-fri": "de lunes a viernes"}.get(dow) or ("cada " + ES[dow] if dow in ES else dow)
        return f"{d} a las {h}:{int(m):02d}"
    return s["cron"]


def _arm(r):
    """Puede llamarse desde otro hilo: el planificador solo se toca en su bucle."""
    if not _s:
        return

    def go():
        if _s.get_job(r.id):
            _s.remove_job(r.id)
        if r.enabled:
            _s.add_job(fire, trigger(r.cron, r.run_at), args=[r.id], id=r.id, misfire_grace_time=43200, coalesce=True)
    _loop.call_soon_threadsafe(go)


async def fire(id_, late=False):
    from . import work
    with db.session() as s:
        r = s.get(db.Schedule, id_)
        if not r or not r.enabled:
            return
        r.last_run = db.now()
        if r.run_at:
            r.enabled = False
    events.emit("schedule", r.dict())
    if r.kind == "reminder":
        notify.send(r.title, "Recordatorio atrasado: el PC estaba apagado." if late else "Recordatorio", "reminder")
    else:
        work.launch(r.prompt, origin="Programado", title=r.title)


async def _guardian():
    from .tools.system import metrics
    g = db.get_setting("guardian")
    if not g["enabled"]:
        return
    m = await asyncio.to_thread(metrics)
    alerts = [(f"disk{d['device']}", f"Queda poco espacio en {d['device'][:2]}", f"{d['free']} GB libres de {d['total']}.") for d in m["disks"] if d["total"] and 100 - d["pct"] < g["disk_free_pct"]]
    if m["ram"] > g["ram_pct"]:
        alerts.append(("ram", "La memoria RAM está casi llena", f"Al {m['ram']:.0f} %. Pregúntame qué la consume."))
    for key, title, body in alerts:
        if initiative.once(key):
            notify.send(title, body, "warning")


async def _look():
    await asyncio.to_thread(initiative.look)
    await initiative.agenda()


def _backup():
    """Una copia al día sin que Albert se acuerde. Si falla, lo dice."""
    if not initiative.once("copia", 22):
        return
    from .__main__ import backup
    try:
        backup(config.DATA / "backups", work=False)
    except (OSError, sqlite3.Error, SystemExit) as e:
        notify.send("No he podido hacer la copia de seguridad", str(e)[:300], "warning")


async def _vault():
    await asyncio.to_thread(vault_sync.sync)
    events.emit("vault.sync", vault_sync.last, persist=False)


def start():
    global _s, _loop
    _loop = asyncio.get_running_loop()
    _s = AsyncIOScheduler()
    _s.start()
    _s.add_job(_guardian, "interval", minutes=5, id="guardian", next_run_time=datetime.now().astimezone() + timedelta(seconds=30))
    _s.add_job(_backup, "interval", hours=1, id="backup", next_run_time=datetime.now().astimezone() + timedelta(minutes=4))
    _s.add_job(_look, "interval", minutes=5, id="initiative", next_run_time=datetime.now().astimezone() + timedelta(seconds=75))
    _s.add_job(_vault, "interval", minutes=10, id="vault", next_run_time=datetime.now().astimezone() + timedelta(seconds=20))
    _s.add_job(lambda: memory.purge(), "interval", hours=12, id="purge", next_run_time=datetime.now().astimezone() + timedelta(minutes=2))
    now = datetime.now().astimezone()
    with db.session() as s:
        rows = s.scalars(select(db.Schedule).where(db.Schedule.enabled.is_(True))).all()
    for r in rows:
        if r.run_at and datetime.fromisoformat(r.run_at).astimezone() <= now:
            _loop.create_task(fire(r.id, late=True))
            continue
        if r.cron:      # si tocaba en las últimas 12 horas y el PC estaba apagado, se hace una vez
            last = max(datetime.fromisoformat(r.last_run or r.created), now - timedelta(hours=12)).astimezone()
            due = trigger(r.cron).get_next_fire_time(None, last + timedelta(seconds=1))
            if due and due < now:
                _loop.create_task(fire(r.id, late=True))
        _arm(r)


def stop():
    global _s
    if _s:
        _s.shutdown(wait=False)
        _s = None
