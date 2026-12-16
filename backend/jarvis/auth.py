"""Dispositivos: código de un solo uso -> token aleatorio en cookie HttpOnly. Solo se guarda el hash."""
import hashlib
import secrets
import time

from fastapi import HTTPException, Request
from sqlalchemy import select

from . import db

COOKIE = "jarvis_session"
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_fails: list[float] = []


def _h(v: str) -> str:
    return hashlib.sha256(v.encode()).hexdigest()


def create_code(ttl=600) -> str:
    code = "".join(secrets.choice(ALPHABET) for _ in range(10))
    with db.session() as s:
        s.query(db.PairCode).filter(db.PairCode.expires < time.time()).delete()
        s.add(db.PairCode(code_hash=_h(code), expires=time.time() + ttl))
    return code


def pair(code: str, name: str, kind: str):
    t = time.time()
    _fails[:] = [f for f in _fails if f > t - 300]
    if len(_fails) >= 10:
        raise HTTPException(429, "Demasiados intentos. Espera cinco minutos.")
    norm = code.upper().replace("-", "").replace(" ", "")
    with db.session() as s:
        # El borrado atómico garantiza un solo uso aunque lleguen dos peticiones a la vez.
        n = s.query(db.PairCode).filter(db.PairCode.code_hash == _h(norm), db.PairCode.expires > t).delete()
        if n:
            token = secrets.token_urlsafe(32)
            d = db.Device(name=name[:60] or "Dispositivo", kind=kind, token_hash=_h(token))
            s.add(d)
            s.flush()
            return token, d.dict()
    _fails.append(t)
    raise HTTPException(401, "El código no vale o ha caducado.")


def device_for(token: str | None):
    if not token:
        return None
    with db.session() as s:
        d = s.scalar(select(db.Device).where(db.Device.token_hash == _h(token), db.Device.revoked.is_(False)))
        if d and d.last_seen[:16] != db.now()[:16]:
            d.last_seen = db.now()
        return d


def require(request: Request) -> db.Device:
    d = device_for(request.cookies.get(COOKIE))
    if not d:
        raise HTTPException(401, "Este dispositivo no está vinculado.")
    return d


def is_local_host(host: str | None) -> bool:
    return (host or "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")


def host_allowed(host: str | None) -> bool:
    """Bloquea DNS rebinding: solo localhost y los nombres de Tailscale configurados."""
    return is_local_host(host) or (host or "").rsplit(":", 1)[0].lower() in [h.lower() for h in db.get_setting("hosts")]


def origin_ok(origin: str | None, host: str | None) -> bool:
    return origin is None or origin.split("://", 1)[-1] == host
