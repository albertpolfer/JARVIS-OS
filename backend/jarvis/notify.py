"""Avisos: siempre quedan en el panel; si hay dispositivos suscritos, también por Web Push cifrado."""
import base64
import json
import threading
from urllib.parse import urlsplit

from . import config, db, events, initiative

PUSH_HOSTS = (".push.apple.com", "fcm.googleapis.com", ".push.services.mozilla.com", ".notify.windows.com")


def _keyfile():
    return config.DATA / "vapid.pem"


def public_key():
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    from py_vapid import Vapid01
    f = _keyfile()
    if f.exists():
        v = Vapid01.from_file(str(f))
    else:
        v = Vapid01()
        v.generate_keys()
        v.save_key(str(f))
    raw = v.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def endpoint_ok(url):
    u = urlsplit(url)
    return u.scheme == "https" and any(u.hostname == h or (h[0] == "." and (u.hostname or "").endswith(h)) for h in PUSH_HOSTS)


def send(title, body="", level="info"):
    with db.session() as s:
        n = db.Notification(title=title, body=body[:1000], level=level)
        s.add(n)
        s.flush()
        subs = [(p.endpoint, p.info) for p in s.query(db.PushSub)]
    loud = initiative.loud(level)
    events.emit("notification", {**n.dict(), "quiet": not loud, "say": aloud(title, body, level) if initiative.spoken(level) else ""})
    if subs and loud:
        threading.Thread(target=_push, args=(subs, title, level), daemon=True).start()
    return n.dict()


def aloud(title, body, level):
    """Cómo lo diría una persona. Solo recordatorios, el parte del día y las ideas: leer en voz alta cada aviso cansa."""
    if level == "reminder":
        return f"Albert, un recordatorio: {title}."
    if level == "meeting":      # el título lo ha escrito quien convoca: se dice, pero no entra en la charla como si fuera de JARVIS
        return f"Albert, {title[0].lower() + title[1:]}."
    return f"{title}. {body}" if level in ("brief", "idea") else ""


def _push(subs, title, level):
    from pywebpush import WebPushException, webpush
    for endpoint, info in subs:
        try:    # solo el título: el contenido se lee dentro de JARVIS
            webpush(info, json.dumps({"title": title, "level": level}), vapid_private_key=str(_keyfile()),
                    vapid_claims={"sub": "mailto:jarvis@localhost.invalid"}, ttl=3600, timeout=10)
        except WebPushException as e:
            if e.response is not None and e.response.status_code in (404, 410):
                with db.session() as s:
                    s.query(db.PushSub).filter(db.PushSub.endpoint == endpoint).delete()
        except Exception:  # noqa: BLE001, S112 - sin red no hay push, pero el aviso ya está guardado
            continue
