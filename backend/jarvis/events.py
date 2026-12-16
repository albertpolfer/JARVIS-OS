"""Bus de eventos: guarda cada evento y lo reparte a los clientes conectados."""
import asyncio

from sqlalchemy import func, select

from . import db

_subs: dict[asyncio.Queue, str] = {}
_loop: asyncio.AbstractEventLoop | None = None
KEEP = 5000


def bind(loop):
    global _loop
    _loop = loop


def subscribe(device_id):
    q = asyncio.Queue(maxsize=1000)
    _subs[q] = device_id
    return q


def unsubscribe(q):
    _subs.pop(q, None)


def online():
    return set(_subs.values())


def _fan(ev):
    for q in list(_subs):
        try:
            q.put_nowait(ev)
        except asyncio.QueueFull:
            _subs.pop(q, None)      # cliente atascado: se reconectará y pedirá lo que falta


def emit(type_, data, persist=True):
    ev = {"type": type_, "data": data, "at": db.now(), "seq": None}
    if persist:
        with db.session() as s:
            r = db.Event(type=type_, data=data, at=ev["at"])
            s.add(r)
            s.flush()
            ev["seq"] = r.seq
            if r.seq % 500 == 0:
                s.query(db.Event).filter(db.Event.seq < r.seq - KEEP).delete()
    if _loop and _loop.is_running():
        _loop.call_soon_threadsafe(_fan, ev)
    return ev


def since(seq, limit=1000):
    """Devuelve (eventos, completo). completo=False: el cliente debe recargar todo."""
    with db.session() as s:
        first = s.scalar(select(func.min(db.Event.seq))) or 0
        last = s.scalar(select(func.max(db.Event.seq))) or 0
        rows = s.scalars(select(db.Event).where(db.Event.seq > seq).order_by(db.Event.seq).limit(limit)).all()
    ok = seq >= first - 1 and seq <= last and (not rows or rows[-1].seq == last)
    return [r.dict() for r in rows], ok, last
