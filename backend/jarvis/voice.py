"""Voz en local: oído (FastConformer en español), detector de voz (Silero), habla (Supertonic) y «Hey Jarvis».

El audio se procesa en memoria y no se guarda. La escucha de «Hey Jarvis» empieza siempre apagada
y solo la activa Albert. La conversación en sí vive en live.py.
"""
import collections
import importlib.util
import io
import os
import queue
import re
import subprocess
import threading
import time
import wave
from pathlib import Path

from . import config, db, events

RATE, CHUNK = 16000, 1280       # 80 ms por trozo
ASR, SUPER = config.MODELS / "asr", config.MODELS / "supertonic"
EDGE = {"edge-alvaro": ("es-ES-AlvaroNeural", "Álvaro, España (online)"), "edge-elvira": ("es-ES-ElviraNeural", "Elvira, España (online)")}
VOICES = {**{k: v[1] for k, v in EDGE.items()}, **{f"supertonic-{i}": f"{'Mujer' if i < 5 else 'Hombre'} {i % 5 + 1} (local)" for i in (5, 6, 7, 8, 9, 0, 1, 2, 3, 4)}}
LOCAL = "supertonic-8"        # la voz de reserva cuando no hay internet o falla la online
_m: dict = {}
_locks = collections.defaultdict(threading.Lock)
_wake: threading.Thread | None = None
_stop = threading.Event()
busy = False        # hay una conversación abierta: «Hey Jarvis» descansa
called = 0.0        # cuándo se oyó «Hey Jarvis» por última vez
state = "off"       # off | waiting
error = ""


class VoiceError(Exception):
    pass


def _has(m):
    return importlib.util.find_spec(m) is not None


def _oww(name):
    return Path(importlib.util.find_spec("openwakeword").submodule_search_locations[0]) / "resources/models" / name


def status():
    base = _has("openwakeword")
    stt = _has("sherpa_onnx") and (ASR / "encoder.int8.onnx").exists() and base and _oww("silero_vad.onnx").exists()
    tts = _has("sherpa_onnx") and (SUPER / "vocoder.int8.onnx").exists()
    return {"stt": stt, "tts": tts, "wake": stt and _has("sounddevice") and _oww("hey_jarvis_v0.1.onnx").exists(),
            "state": state, "error": error, "voices": [{"id": k, "name": v} for k, v in VOICES.items()] if tts else [], "called": time.time() - called < 25}


def devices():
    if not _has("sounddevice"):
        return {"input": []}
    import sounddevice as sd
    api = sd.query_hostapis(sd.default.hostapi)["name"] if sd.default.hostapi >= 0 else None
    return {"input": [{"id": d["index"], "name": d["name"]} for d in sd.query_devices()
                      if d["max_input_channels"] and (not api or sd.query_hostapis(d["hostapi"])["name"] == api)]}


# --- Modelos: se cargan una vez y quedan listos ------------------------------------

def _load(key, make):
    with _locks[key]:
        if key not in _m:
            _m[key] = make()
        return _m[key]


def _asr():
    def make():
        import sherpa_onnx as so
        f = {k: str(ASR / f"{k}.int8.onnx") for k in ("encoder", "decoder", "joiner")}
        return so.OfflineRecognizer.from_transducer(tokens=str(ASR / "tokens.txt"), num_threads=4, model_type="nemo_transducer", **f)
    return _load("asr", make)


def hear(x):
    """Lo que se dice en un audio de 16 kHz. Una frase normal tarda una décima de segundo."""
    import numpy as np
    r = _asr()
    s = r.create_stream()
    s.accept_waveform(RATE, np.concatenate([np.zeros(RATE * 2 // 5, np.float32), np.asarray(x, np.float32) / 32768, np.zeros(RATE // 2, np.float32)]))
    with _locks["hear"]:
        r.decode_stream(s)
    return s.result.text.strip()


def _super():
    def make():
        import sherpa_onnx as so
        f = {k: str(SUPER / f"{k}.int8.onnx") for k in ("duration_predictor", "text_encoder", "vector_estimator", "vocoder")}
        c = so.OfflineTtsSupertonicModelConfig(tts_json=str(SUPER / "tts.json"), unicode_indexer=str(SUPER / "unicode_indexer.bin"), voice_style=str(SUPER / "voice.bin"), **f)
        return so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(supertonic=c, num_threads=4)))
    return _load("supertonic", make)


def warm():
    """Carga los modelos en segundo plano para que la primera conversación empiece al momento."""
    st = status()
    if st["stt"] and st["tts"]:
        try:
            Ear()
            hear([0] * RATE)
            for t in CANNED:
                canned(t)
        except Exception:  # noqa: BLE001 - si algo falla, el error saldrá al usar la voz
            pass


# --- Oído --------------------------------------------------------------------------

# Si la frase se queda en una de estas palabras, Albert está pensando: se le espera un poco más.
HANGING = re.compile(r"\b(y|e|o|u|que|de|del|a|al|el|la|los|las|un|una|en|con|por|para|porque|pero|si|mi|tu|su|como|cuando|entonces|pues|eh|em|este|sobre)[.,…]*$", re.I)


LOOK = {4, 6, 9, 13, 18, 25}      # trozos con voz a los que se mira qué está diciendo, para saber si interrumpe
LONG = 20 * RATE                   # una parrafada se entiende por partes


class Ear:
    """Recibe trozos de 80 ms y devuelve lo que va entendiendo: ('speech'|'partial'|'final', texto)."""

    def __init__(self):
        from openwakeword.vad import VAD
        _asr()
        self.vad, self.pre = VAD(), collections.deque(maxlen=6)
        self.reset()

    def reset(self):
        self.buf, self.on, self.loud, self.quiet, self.talked, self.text, self.prefix = [], False, 0, 0, 0, "", ""

    def _read(self):
        import numpy as np
        return f"{self.prefix} {hear(np.concatenate(self.buf))}".strip() if self.buf else self.prefix

    def feed(self, x):
        voiced = float(self.vad.predict(x, frame_size=640)) > (0.3 if self.on else 0.45)
        out = []
        if not self.on:
            self.pre.append(x)
            self.loud = self.loud + 1 if voiced else 0
            if self.loud < 2:
                return out
            self.on, self.quiet, self.buf = True, 0, [*self.pre]
            self.pre.clear()
            out.append(("speech", ""))
        else:
            self.buf.append(x)
        self.quiet = 0 if voiced else self.quiet + 1
        self.talked += voiced
        if voiced and self.talked in LOOK and (t := self._read()) != self.text:
            self.text = t
            out.append(("partial", t))
        # 0,3 s de silencio cierran la frase; se entiende un poco antes, para contestar sin espera.
        if self.quiet == 3:
            self.text = self._read()
        elif self.quiet == 4 and not HANGING.search(self.text):
            out.append(("final", self.text))
            self.reset()
        elif self.quiet >= 16:      # «recuérdame que…»: se le espera hasta 1,3 s
            out.append(("final", self.text))
            self.reset()
        elif len(self.buf) * CHUNK > LONG and not voiced:
            self.prefix, self.buf = self._read(), []
        return out


# --- Habla --------------------------------------------------------------------------

def plain(text):
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    for a, b in ((r"(?<=\d) ?%", " por ciento"), (r"\bGB\b", "gigas"), (r"\bMB\b", "megas"), (r"(?<=\d) ?€", " euros"), (r"(?<=\d) ?°C", " grados")):
        text = re.sub(a, b, text)
    return re.sub(r"[*_#`>|«»]+", "", text).strip()[:3000]


def _edge(text, name, speed):
    """Voz neuronal de Microsoft Edge (gratis, sin clave). El texto sale del PC hacia Microsoft. Devuelve MP3."""
    import asyncio

    import edge_tts

    async def go():
        out = bytearray()
        rate = f"{round((speed - 1) * 100):+d}%"
        async for c in edge_tts.Communicate(text, EDGE[name][0], rate=rate).stream():
            if c["type"] == "audio":
                out += c["data"]
        if not out:
            raise VoiceError("La voz online no ha devuelto audio.")
        return bytes(out)
    return asyncio.run(asyncio.wait_for(go(), 6))


def _local(text, name, speed, steps):
    import numpy as np
    if not status()["tts"]:
        raise VoiceError("Falta instalar la voz. Ejecuta scripts\\install-voice.ps1.")
    import sherpa_onnx as so
    g = so.GenerationConfig()
    name = name if name.startswith("supertonic-") and name in VOICES else LOCAL
    g.sid, g.num_steps, g.speed, g.extra = int(name[-1]), steps, speed, {"lang": "es"}
    tts, buf = _super(), io.BytesIO()
    with _locks["speak"]:
        a = tts.generate(text, g)
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(a.sample_rate)
        w.writeframes((np.array(a.samples, np.float32).clip(-1, 1) * 32767).astype(np.int16).tobytes())
    return buf.getvalue()


def migrate():
    """Una sola vez: la voz online resultó lenta y robótica; se vuelve a la local. Se puede elegir otra vez en Ajustes."""
    if db.get_setting("voice_local_v2"):
        return
    cfg = dict(db.get_setting("voice"))
    if cfg.get("voice") in EDGE:
        cfg["voice"] = LOCAL
        db.set_setting("voice", cfg)
    db.set_setting("voice_local_v2", True)


def speak(text, steps=4) -> bytes:
    """Devuelve audio (WAV o MP3; el navegador entiende los dos). Si la voz online falla, habla la local."""
    cfg, text = db.get_setting("voice"), plain(text) or "Listo."
    speed, name = max(0.5, min(2.0, float(cfg["speed"]))), cfg["voice"]
    if name in EDGE:
        try:
            return _edge(text, name, speed)
        except Exception:  # noqa: BLE001 - sin internet, servicio caído o falta la librería: se sigue con la voz local
            name = LOCAL
    return _local(text, name, speed, steps)


CANNED = ("Dime, Albert.", "Te escucho.", "Aquí estoy.", "Voy a verlo.", "Un momento, lo miro.", "A ver…", "Hasta luego, Albert.")
_canned: dict = {}


def canned(text):
    """Frases hechas, ya sintetizadas para que salgan al instante."""
    cfg = db.get_setting("voice")
    k = (cfg["voice"], cfg["speed"], text)
    if k not in _canned:
        _canned[k] = speak(text)
    return _canned[k]


# --- «Hey Jarvis» ---------------------------------------------------------------------

def _set(s, err=""):
    global state, error
    state, error = s, err
    events.emit("voice", {"state": s, "error": err}, persist=False)


def start_wake():
    global _wake
    if _wake and _wake.is_alive():
        return
    if not status()["wake"]:
        raise VoiceError("Falta instalar la voz. Ejecuta scripts\\install-voice.ps1.")
    _stop.clear()
    _wake = threading.Thread(target=_listen, daemon=True, name="wake")
    _wake.start()


def stop_wake():
    _stop.set()
    if _wake and _wake is not threading.current_thread():
        _wake.join(3)
    _set("off")


def _call():
    """Avisa a la ventana del PC para que abra la conversación; si está en la bandeja, la trae al frente."""
    global called
    called = time.time()
    events.emit("voice.wake", {}, persist=False)
    exe = config.ROOT / "app" / "JARVIS.exe"
    if exe.is_file():
        subprocess.Popen([str(exe)], close_fds=True, env={**os.environ, "JARVIS_PORT": str(config.PORT)}, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


def _listen():
    import sounddevice as sd
    from openwakeword.model import Model
    cfg, q = db.get_setting("voice"), queue.Queue(maxsize=100)

    def feed(data, *_):
        try:
            q.put_nowait(data[:, 0].copy())
        except queue.Full:
            pass
    try:
        wake = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
        with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=CHUNK, device=cfg.get("input"), callback=feed):
            _set("waiting")
            n, threshold, cool = 0, cfg["wake_threshold"], 0.0
            while not _stop.is_set():
                try:
                    x = q.get(timeout=0.5)
                except queue.Empty:
                    continue
                if busy:
                    cool = time.time() + 1.5
                    continue
                n += 1
                if n % 25 == 0:         # cada dos segundos, por si Albert cambia la sensibilidad
                    threshold = db.get_setting("voice")["wake_threshold"]
                if max(wake.predict(x).values()) >= threshold and time.time() > cool:
                    wake.reset()
                    cool = time.time() + 4
                    _call()
    except Exception as e:  # noqa: BLE001 - micrófono ocupado o desconectado
        _set("off", f"No puedo usar el micrófono: {e}"[:200])
