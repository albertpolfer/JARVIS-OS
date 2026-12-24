"""Cuánto se usa de Claude, por días: lo que cuenta el propio Claude Code en cada respuesta. No es dinero (el plan es fijo) ni dice cuánto queda."""
from datetime import datetime, timedelta

from sqlalchemy import select

from . import db

FIELDS = {"fresh": ("input_tokens", "cache_creation_input_tokens"), "cached": ("cache_read_input_tokens",), "out": ("output_tokens",)}


def note(kind, events):
    """Suma los `usage` de un turno. `events`: {id de respuesta: usage}. `kind`: charla | trabajo."""
    add = {k: sum(int(u.get(f) or 0) for u in events.values() for f in fs) for k, fs in FIELDS.items()}
    if not any(add.values()):
        return
    day = datetime.now().strftime("%Y-%m-%d")
    with db.session() as s:
        r = s.get(db.Usage, (day, kind)) or db.Usage(day=day, kind=kind, turns=0, fresh=0, cached=0, out=0)
        r.turns += 1
        for k, v in add.items():
            setattr(r, k, getattr(r, k) + v)
        s.add(r)


def days(n=14, now=None):
    """[{day, charla, trabajo, turns}] de los últimos n días, con los vacíos a cero. Cuenta lo nuevo leído y lo escrito; lo repetido de caché, aparte."""
    now = now or datetime.now()
    keys = [(now - timedelta(days=n - 1 - i)).strftime("%Y-%m-%d") for i in range(n)]
    out = {k: {"day": k, "charla": 0, "trabajo": 0, "turns": 0, "cached": 0} for k in keys}
    with db.session() as s:
        for r in s.scalars(select(db.Usage).where(db.Usage.day >= keys[0])):
            if d := out.get(r.day):
                d[r.kind] = d.get(r.kind, 0) + r.fresh + r.out
                d["turns"] += r.turns
                d["cached"] += r.cached
    return list(out.values())
