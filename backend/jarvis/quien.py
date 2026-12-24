"""Quién habla: que JARVIS haga caso a Albert y no a la tele ni a quien esté en la habitación.

Solo si Albert lo enseña en Ajustes. La huella de su voz se calcula y se queda en este PC (data/voz.npy): no va en las copias
de seguridad, ni a GitHub, ni a Claude, y se borra con un clic. Es una ayuda, no una cerradura: una voz parecida puede pasar,
así que nunca sirve para dar permisos. Apagar el micrófono o callarlo lo puede hacer cualquiera.
"""
import threading

from . import config, db

FILE, MODEL = config.DATA / "voz.npy", config.MODELS / "quien" / "model.onnx"
RATE, SHORT = 16000, 1.9        # «Jarvis, abre Chrome» dura uno y medio: con tan poco se rechazaba 1 de cada 9 órdenes suyas, así que se da por bueno
_m: dict = {}
_lock = threading.Lock()


def ready():
    from .voice import _has
    return _has("sherpa_onnx") and MODEL.is_file()


def known():
    return FILE.is_file()


def on():
    return bool(db.get_setting("voice").get("only_me")) and known() and ready()


def _vec(x):
    import numpy as np
    import sherpa_onnx as so
    with _lock:
        if "net" not in _m:
            _m["net"] = so.SpeakerEmbeddingExtractor(so.SpeakerEmbeddingExtractorConfig(model=str(MODEL), num_threads=2))
        f = np.asarray(x, np.float32) / 32768
        f = f * (.1 / max(float(np.sqrt(np.mean(f * f))), 1e-4))       # lejos o cerca, la misma voz
        s = _m["net"].create_stream()
        s.accept_waveform(RATE, f)
        s.input_finished()
        v = np.array(_m["net"].compute(s), np.float32)
    return v / (np.linalg.norm(v) + 1e-9)


def speech(x):
    """Las partes con voz: el silencio alrededor no dice quién es."""
    import numpy as np
    x = np.asarray(x)
    n = RATE // 50
    f = x[:len(x) // n * n].reshape(-1, n).astype(np.float32)
    if not len(f):
        return x[:0]
    e = np.sqrt((f * f).mean(1))
    keep = e > max(np.percentile(e, 95) * .12, np.percentile(e, 5) * 1.6)
    keep = np.convolve(keep, np.ones(9), "same") > 0        # sin cortar entre palabras
    return f[keep].reshape(-1).astype(np.int16)


def learn(takes):
    """Aprende la voz de varias frases. Devuelve cuánto se parecen entre sí; si es poco, no la guarda."""
    import numpy as np
    parts = [speech(t) for t in takes]
    if len(parts) < 3 or any(len(p) < RATE * 1.5 for p in parts):
        raise ValueError("Necesito tres frases de al menos dos segundos. Acércate un poco y léelas con calma.")
    vs = np.stack([_vec(p) for p in parts])
    alike = min(float(vs[i] @ vs[j]) for i in range(len(vs)) for j in range(i))
    if alike < .4:
        raise ValueError("Las frases no parecen de la misma persona o hay mucho ruido. Prueba otra vez en silencio.")
    mean = vs.mean(0) / np.linalg.norm(vs.mean(0))
    # El listón sale de lo que varía su propia voz: exigente si es muy regular, y siempre con margen para un mal día.
    bar = float(np.clip(min(vs @ mean) - .36, .28, .48))
    np.save(FILE, np.append(mean, bar).astype(np.float32))
    _m.pop("who", None)
    return round(alike, 2)


def forget():
    FILE.unlink(missing_ok=True)
    _m.pop("who", None)
    db.set_setting("voice", {**db.get_setting("voice"), "only_me": False})


def his(x):
    """¿Es la voz de Albert? True también cuando no se sabe: antes atender de más que dejarlo hablando solo."""
    import numpy as np
    if not on():
        return True
    try:
        s = speech(x)
        if len(s) < RATE * SHORT:
            return True
        if "who" not in _m:
            _m["who"] = np.load(FILE)
        return float(_vec(s) @ _m["who"][:-1]) >= float(_m["who"][-1])
    except Exception as e:  # noqa: BLE001 - si falla, JARVIS sigue oyendo a todos y se dice en Sistemas
        _m["bad"] = f"{type(e).__name__}: {e}"[:200]
        return True
