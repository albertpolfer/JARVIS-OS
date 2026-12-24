"""Iniciativa: cuándo habla JARVIS sin que nadie le pregunte, y cuánto.

Sale de lo que ya está guardado en este PC, sin gastar del plan de Claude. Cada aviso se da una vez: lo dicho queda apuntado
aunque se reinicie. El nivel, las horas de silencio y si lo dice en voz alta se eligen en Ajustes.
"""
import ctypes
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from . import db

LEVELS = ("silencio", "discreto", "normal", "iniciativa")
AWAY, STRETCH = 5 * 60, 150 * 60        # sin tocar el PC cuenta como ausente; seguido sin parar, merece una pausa
MAIL = "Resumen de Outlook"
AGENDA = ("Mira, SOLO EN LECTURA, mi correo y mi calendario de Outlook y mis chats de Teams, con los conectores que tengas. No envíes, borres, muevas ni respondas nada. "
          "Responde ÚNICAMENTE con un JSON, sin texto antes ni después: "
          '{"sin_leer": número o null, "correos": [{"de": "...", "asunto": "..."}] (máximo 5, los más recientes sin leer), '
          '"reuniones_hoy": [{"hora": "HH:MM", "titulo": "..."}], "teams_sin_leer": número o null}. '
          "Si no puedes consultar algo, pon null en ese dato y no inventes nada.")
_since = None                           # desde cuándo lleva Albert delante sin una pausa


def rank():
    lv = db.get_setting("proactive")["level"]
    return LEVELS.index(lv) if lv in LEVELS else 2


def asleep(now=None):
    """¿Son las horas en las que no se molesta?"""
    c, h = db.get_setting("proactive"), (now or datetime.now()).hour
    a, b = c["from"], c["to"]
    return a != b and (a <= h < b if a < b else h >= a or h < b)


def loud(level, now=None):
    """¿Este aviso interrumpe (ventana, móvil, voz) o solo queda anotado en el panel?"""
    if level in ("approval", "reminder"):       # lo que Albert ha pedido o tiene que contestar llega siempre
        return True
    return not asleep(now) and rank() >= {"warning": 1, "info": 2}.get(level, 2)


def spoken(level):
    return level != "approval" and db.get_setting("proactive")["aloud"] and loud(level) and not asleep()


def once(key, hours=24, now=None):
    """True la primera vez, y no más hasta que pasen esas horas. Se recuerda entre reinicios."""
    now = now or datetime.now()
    said = db.get_setting("told") or {}
    if key in said and now - datetime.fromisoformat(said[key]) < timedelta(hours=hours):
        return False
    keep = {k: v for k, v in said.items() if now - datetime.fromisoformat(v) < timedelta(days=40)}
    db.set_setting("told", {**keep, key: now.isoformat(timespec="seconds")})
    return True


def idle():
    """Segundos sin tocar teclado ni ratón. None si no se puede saber."""
    if os.name != "nt":
        return None

    class Last(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("tick", ctypes.c_uint)]
    v = Last(ctypes.sizeof(Last), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(v)):
        return None
    return ((ctypes.windll.kernel32.GetTickCount() - v.tick) & 0xFFFFFFFF) / 1000


def _n(n, one, many):
    return f"{n} {one if n == 1 else many}"


def _join(parts):
    return ", ".join(parts[:-1]) + " y " + parts[-1] if len(parts) > 1 else "".join(parts)


def _due(now):
    """Pendientes vencidos y de hoy."""
    day = now.strftime("%Y-%m-%d")
    with db.session() as s:
        rows = s.scalars(select(db.Todo).where(db.Todo.done.is_(False), db.Todo.due.is_not(None))).all()
    return [t.title for t in rows if t.due[:10] < day], [t.title for t in rows if t.due[:10] == day]


def _coming(now, day):
    """Recordatorios de una fecha: (hora, título)."""
    from . import scheduler
    a = datetime.combine(day, datetime.min.time()).astimezone()
    start, end, out = max(a, now.astimezone()), a + timedelta(days=1), []
    with db.session() as s:
        rows = s.scalars(select(db.Schedule).where(db.Schedule.enabled.is_(True), db.Schedule.kind == "reminder")).all()
    for r in rows:
        try:
            at = datetime.fromisoformat(r.run_at).astimezone() if r.run_at else scheduler.trigger(r.cron).get_next_fire_time(None, start)
        except ValueError:
            continue
        if at and start <= at < end:
            out.append((at.astimezone(), r.title))
    return sorted(out)


def _utc(t):
    return t.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def _done(since, status):
    with db.session() as s:
        return s.scalar(select(func.count()).select_from(db.Task).join(db.Job, db.Job.task_id == db.Task.id).where(db.Task.finished >= _utc(since), db.Task.status == status)) or 0


def morning(now):
    """El parte de la mañana. Vacío si no hay nada que contar: un «buenos días» sin contenido es ruido."""
    late, today = _due(now)
    parts = []
    if today:
        parts.append(f"para hoy tienes {today[0]}" if len(today) == 1 else f"tienes {len(today)} pendientes para hoy, el primero {today[0]}")
    if late:
        parts.append(f"se te ha pasado {late[0]}" if len(late) == 1 else f"arrastras {_n(len(late), 'pendiente', 'pendientes')} de otros días")
    if r := _coming(now, now.date()):
        parts.append(f"a las {r[0][0]:%H:%M} toca {r[0][1]}" + (f", y {_n(len(r) - 1, 'aviso', 'avisos')} más" if len(r) > 1 else ""))
    night = now - timedelta(hours=14)
    if ok := _done(night, "completed"):
        parts.append(f"{_n(ok, 'encargo terminó', 'encargos terminaron')} mientras no estabas")
    if bad := _done(night, "failed"):
        parts.append(f"{_n(bad, 'encargo falló', 'encargos fallaron')}")
    text = _join(parts)
    return text[:1].upper() + text[1:] + "." if text else ""


def evening(now):
    """El cierre del día."""
    done, first = _done(now.replace(hour=0, minute=0), "completed"), _coming(now, now.date() + timedelta(days=1))
    parts = ([f"hoy he cerrado {_n(done, 'encargo', 'encargos')}"] if done else []) + ([f"mañana a las {first[0][0]:%H:%M} toca {first[0][1]}"] if first else [])
    text = _join(parts)
    return text[:1].upper() + text[1:] + "." if text else ""


def stuck(now):
    """Permisos que llevan rato esperando a Albert."""
    old = _utc(now - timedelta(hours=2))
    with db.session() as s:
        return s.scalars(select(db.Approval.id).where(db.Approval.status == "pending", db.Approval.created < old)).all()


OURS = ("Programado", "JARVIS")         # encargos que no ha pedido Albert en persona
FILLER = re.compile(r"\b(?:jarvis|por favor|oye|hola|vale|anda|venga|gracias|me|puedes|podrias)\b|[^\w ]")


def _gist(text):
    """Lo que pide una frase, sin cortesías: «Jarvis, ¿me revisas el correo, por favor?» y «revisas el correo» son lo mismo."""
    from .router import norm
    return " ".join(FILLER.sub(" ", norm(text)).split())


def habit(now):
    """Algo que Albert pide a mano varios días distintos y podría hacerse solo. (texto, días)"""
    from . import router
    days, says = {}, {}
    with db.session() as s:
        rows = s.execute(select(db.Task.prompt, db.Task.created).where(db.Task.created >= _utc(now - timedelta(days=14)), db.Task.origin.not_in(OURS), db.Task.status == "completed")).all()
        known = {_gist(p) for p in s.scalars(select(db.Schedule.prompt).where(db.Schedule.prompt.is_not(None))).all()}
    for text, at in rows:
        g = _gist(text)
        if 3 <= len(g.split()) <= 25 and g not in known:
            days.setdefault(g, set()).add(datetime.fromisoformat(at).astimezone().date())
            says[g] = text
    best = max((g for g, d in days.items() if len(d) >= 3 and not router.match(says[g])), key=lambda g: len(days[g]), default=None)
    return (says[best].strip(" .¿?¡!"), len(days[best])) if best else None


def failing(now):
    """El mismo fallo tres veces en un día ya no es mala suerte. (fallo, veces)"""
    seen = {}
    with db.session() as s:
        for e in s.scalars(select(db.Task.error).where(db.Task.status == "failed", db.Task.finished >= _utc(now - timedelta(days=1)), db.Task.error.is_not(None))):
            k = re.sub(r"\d+", "0", e.strip().split("\n")[0])[:120]
            n, first = seen.get(k, (0, e.strip().split("\n")[0][:160]))
            seen[k] = n + 1, first
    n, text = max(seen.values(), default=(0, ""))
    return (text, n) if n >= 3 else None


def halfway(now):
    """Un trabajo en pausa desde hace más de un día."""
    with db.session() as s:
        return s.scalar(select(db.Task.title).join(db.Job, db.Job.task_id == db.Task.id).where(db.Task.status == "paused", db.Task.created < _utc(now - timedelta(days=1))).order_by(db.Task.created.desc()).limit(1))


def meetings(now):
    """Las reuniones de hoy según la última consulta a Outlook: [(hora, título)]. Sin consulta de hoy, ninguna."""
    with db.session() as s:
        text = s.scalar(select(db.Task.result).where(db.Task.title == MAIL, db.Task.status == "completed", db.Task.finished >= _utc(now.replace(hour=0, minute=0, second=0, microsecond=0))).order_by(db.Task.finished.desc()).limit(1))
    out = []
    try:
        for r in json.loads(text[text.index("{"):text.rindex("}") + 1])["reuniones_hoy"] if text else ():
            if m := re.search(r"(\d{1,2}):(\d{2})", str(r.get("hora"))):
                out.append((now.replace(hour=int(m[1]), minute=int(m[2]), second=0, microsecond=0), " ".join(str(r.get("titulo") or "Reunión").split())[:120]))
    except (ValueError, KeyError, TypeError, AttributeError):
        return []
    return sorted(out)


def soon(now):
    """La reunión que empieza dentro de nada, con lo que JARVIS recuerda del tema. (título, cuerpo, clave)"""
    from . import memory
    from .router import norm
    for at, title in meetings(now):
        left = round((at - now).total_seconds() / 60)
        if 1 <= left <= 12:
            words = {w for w in re.findall(r"\w{5,}", norm(title))} - {"reunion", "seguimiento", "semanal", "equipo", "llamada", "revision"}
            know = [m["title"] for m in memory.search(title, limit=6) if words & set(re.findall(r"\w{5,}", norm(m["title"] + " " + m["body"])))][:2] if words else []
            return f"En {_n(left, 'minuto', 'minutos')}: {title}", f"Recuerdo de esto: {_join(know)}." if know else "", f"reunion:{at:%Y-%m-%d %H:%M}"
    return None


async def agenda(now=None, away=None):
    """Con el nivel más alto, consulta Outlook una vez por la mañana (solo lectura) para poder avisar de las reuniones. Gasta un poco del plan."""
    from . import providers, work
    now, away = now or datetime.now(), idle() if away is None else away
    if rank() < 3 or asleep(now) or now.weekday() > 4 or not 7 <= now.hour < 11 or (away or 0) >= AWAY or not (await providers.status())["ready"] or not once(f"agenda:{now:%Y-%m-%d}", now=now):
        return None
    return work.launch(AGENDA, origin="JARVIS", title=MAIL)


def said(minutes=45, skip=()):
    """Lo último que JARVIS ha dicho por iniciativa propia, para que entienda «sí, hazlo». Solo avisos suyos, nunca texto de webs ni correos."""
    with db.session() as s:
        rows = s.scalars(select(db.Notification).where(db.Notification.level.in_(("brief", "reminder", "idea")), db.Notification.created >= _utc(datetime.now() - timedelta(minutes=minutes))).order_by(db.Notification.created.desc()).limit(3)).all()
        return [(n.id, f"{n.title}. {n.body}"[:400]) for n in rows[::-1] if n.id not in skip]


def look(now=None, away=None):
    """Mira si hay algo que merezca decirse ahora. Una cosa cada vez, como mucho."""
    from . import notify
    global _since
    now, away = now or datetime.now(), idle() if away is None else away
    here = away is None or away < AWAY
    _since = (_since or time.monotonic()) if here and away is not None else None
    if not here or asleep(now) or rank() < 2:
        return None
    day = now.strftime("%Y-%m-%d")
    if (m := soon(now)) and once(m[2], now=now):
        return notify.send(m[0], m[1], "meeting")
    if 6 <= now.hour < 13 and (t := morning(now)) and once("parte:" + day, now=now):
        return notify.send("Buenos días, Albert", t, "brief")
    if (f := failing(now)) and once("fallo:" + f[0][:60], now=now):
        return notify.send("Algo falla una y otra vez", f"{f[1]} veces desde ayer: {f[0]}", "warning")
    if rank() < 3:
        return None
    if (h := habit(now)) and once("habito:" + _gist(h[0])[:80], 24 * 30, now):
        return notify.send("Esto podría hacerlo yo solo", f"Me has pedido «{h[0][:120]}» {h[1]} días distintos. Dime a qué hora y me encargo sin que lo pidas.", "idea")
    if (w := halfway(now)) and once("pausado:" + w[:60], 48, now):
        return notify.send("Dejamos algo a medias", f"«{w[:120]}» sigue en pausa. Dime «sigue con eso» y lo retomo, o «cancélalo».", "idea")
    if (l := stuck(now)) and once("permisos:" + day, 6, now):
        return notify.send("Tengo algo parado esperándote", f"{_n(len(l), 'permiso lleva', 'permisos llevan')} más de dos horas sin respuesta.", "info")
    if _since and time.monotonic() - _since > STRETCH and once("pausa", 3, now):
        return notify.send("Llevas dos horas y media sin levantarte", "El teclado no se va a escapar. Estira las piernas cinco minutos.", "info")
    if 19 <= now.hour < 22 and (t := evening(now)) and once("cierre:" + day, now=now):
        return notify.send("Cierre del día", t, "brief")
    return None
