"""Cómo está JARVIS por dentro, pieza a pieza y sin adornos: qué funciona, qué va a medias y cómo se arregla."""
import asyncio
import time
from datetime import datetime

from . import config, db, meaning, providers, quien, vault_sync, voice

OK, HALF, BAD = "ok", "half", "bad"


def _voice():
    st, want = voice.status(), db.get_setting("voice")["voice"]
    if not st["tts"]:
        return BAD, "Falta instalarla con scripts\\install-voice.ps1"
    if want in voice.NATURAL and not voice.natural():
        return HALF, "Uso la de reserva: falta la voz natural (scripts\\install-voice.ps1)"
    if want in voice.NATURAL and time.time() < voice._m.get("rest", 0):
        return HALF, "La voz natural ha fallado hace un momento; sigo con la de reserva"
    return OK, voice.VOICES.get(want, want)


def _ear():
    st = voice.status()
    if not st["stt"]:
        return BAD, "Falta instalar el reconocimiento de voz"
    if st["error"]:
        return BAD, st["error"]
    if db.get_setting("voice").get("only_me") and quien._m.get("bad"):
        return HALF, f"Oigo a cualquiera: no puedo distinguir tu voz. {quien._m['bad']}"
    return OK, "Micrófono apagado, como lo dejaste" if st["state"] == "off" else "Atento a «Jarvis»"


def _meaning():
    if not meaning.ready():
        return HALF, "Busco solo por palabras: falta el modelo de significado"
    with db.session() as s:
        n = s.query(db.Memory).count()
    if n:
        meaning.near("comprobación", 1)
    if meaning._m.get("bad"):
        return BAD, f"Busco solo por palabras. {meaning._m['bad']}"
    return OK, f"{n} {'recuerdo' if n == 1 else 'recuerdos'}, por palabras y por significado"


def _backup():
    last = max((f.stat().st_mtime for f in (config.DATA / "backups").glob("jarvis-*.zip")), default=0)
    if not last:
        return HALF, "Todavía no hay ninguna"
    return OK if time.time() - last < 3 * 86400 else HALF, f"La última, el {datetime.fromtimestamp(last):%d/%m a las %H:%M}"


def _vault():
    v = vault_sync.last
    if not db.get_setting("vault"):
        return HALF, "No hay carpeta elegida en Ajustes"
    return OK if v["ok"] else BAD, (v["text"] or "Aún no se ha sincronizado").capitalize()


def _push():
    with db.session() as s:
        n = s.query(db.PushSub).count()
    return OK, f"{n} {'dispositivo los recibe' if n == 1 else 'dispositivos los reciben'}" if n else "Solo en este PC"


def look():
    """[{name, state, text}]. Una comprobación que falla se cuenta como fallo, no se esconde."""
    out = []
    for name, f in (("Voz", _voice), ("Oído", _ear), ("Memoria", _meaning), ("MegaMind", _vault), ("Copia de seguridad", _backup), ("Avisos en el móvil", _push)):
        try:
            state, text = f()
        except Exception as e:  # noqa: BLE001
            state, text = BAD, f"{type(e).__name__}: {e}"[:200]
        out.append({"name": name, "state": state, "text": text})
    return out


async def report():
    p, rest = await asyncio.gather(providers.status(), asyncio.to_thread(look))
    return [{"name": "Cerebro", "state": OK if p["ready"] else BAD, "text": p["text"]}, *rest]
