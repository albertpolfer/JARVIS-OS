"""Voz en local: oído (FastConformer en español), detector de voz (Silero), habla (Pocket TTS, con Supertonic de reserva) y la espera a «Jarvis».

Tres estados, y siempre se sabe en cuál está:
- off: micrófono cerrado de verdad. No hay ningún programa de JARVIS leyéndolo.
- standby: espera a oír su nombre. Cada frase se entiende aquí, en memoria, y si no lo llama se olvida: ni se guarda ni sale del PC.
- active: hay una conversación abierta (live.py).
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

from . import config, db, decir, events, quien, sound

RATE, CHUNK = 16000, 1280       # 80 ms por trozo
ASR, SUPER = config.MODELS / "asr", config.MODELS / "supertonic"
EDGE = {"edge-alvaro": ("es-ES-AlvaroNeural", "Álvaro, España (online)"), "edge-elvira": ("es-ES-ElviraNeural", "Elvira, España (online)")}
# La voz natural: suena mientras se genera, en este PC y sin cuenta. Modelo de Kyutai (CC BY 4.0); voces CC0 (Marius, Javert) y CC BY 4.0 (VCTK).
POCKET = config.MODELS / "pocket"
NATURAL = {f"pocket-{k}": f"{v} (natural, local)" for k, v in {"marius": "Marius", "charles": "Charles", "javert": "Javert", "paul": "Paul", "george": "George", "michael": "Michael", "anna": "Anna", "vera": "Vera", "eponine": "Eponine"}.items()}
VOICES = {**NATURAL, **{k: v[1] for k, v in EDGE.items()}, **{f"supertonic-{i}": f"{'Mujer' if i < 5 else 'Hombre'} {i % 5 + 1} (local, ligera)" for i in (5, 6, 7, 8, 9, 0, 1, 2, 3, 4)}}
BEST, LOCAL = "pocket-george", "supertonic-8"        # la mejor, y la de reserva cuando algo falla
_m: dict = {}
_locks = collections.defaultdict(threading.Lock)
_wake: threading.Thread | None = None
_stop = threading.Event()
reading = threading.Event()      # corta lo que se esté leyendo en voz alta
busy = False        # hay una conversación abierta: «Hey Jarvis» descansa
state = "off"       # off | standby (con una conversación abierta, status() dice active)
call: dict = {}     # la última llamada, para una ventana que se acaba de abrir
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
            "who": {"ready": quien.ready(), "known": quien.known()}, "state": "active" if busy else state, "error": error, "voices": [{"id": k, "name": v} for k, v in VOICES.items() if k not in NATURAL or natural()] if tts else [], "call": call if time.time() - call.get("at", 0) < 20 else None}


def natural():
    """La voz natural está instalada y bajada entera."""
    return _has("pocket_tts") and (POCKET / "listo").exists()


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


def flows():
    return db.get_setting("voice")["voice"] in NATURAL and natural()


def pocket_env(offline=True):
    """Los modelos viven con los de JARVIS y, una vez bajados, no se vuelve a preguntar a internet por ellos."""
    os.environ["HF_HOME"], os.environ["HF_HUB_DISABLE_TELEMETRY"], os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = str(POCKET), "1", "1"
    if offline:
        os.environ["HF_HUB_OFFLINE"] = "1"


def _pocket(name):
    def make():
        pocket_env()
        from pocket_tts import TTSModel
        return TTSModel.load_model(language="spanish")
    m = _load("pocket", make)
    return m, _load(name, lambda: m.get_state_for_audio_prompt(name.removeprefix("pocket-")))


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
PEEK = 40                          # en espera, a los 3,2 s se mira si la frase empezaba por su nombre
LONG = 20 * RATE                   # una parrafada se entiende por partes


class Boost:
    """Ganancia automática para la espera: lo dicho desde el sofá llega muy bajo. Sube la voz hasta su sitio sin levantar el ruido de fondo."""

    def __init__(self):
        self.peak, self.floor, self.gain = 400.0, 60.0, 1.0

    def __call__(self, x):
        import numpy as np
        f = x.astype(np.float32)
        rms = float(np.sqrt(np.mean(f * f))) + 1
        self.floor = min(rms, self.floor * 1.01) if rms < self.floor * 3 else self.floor * 1.003      # baja al momento y sube despacio
        self.peak = max(rms, self.peak * .985, 60.0)
        want = max(1.0, min(10.0, 1500 / self.peak, 400 / max(self.floor, 1)))
        old, self.gain = self.gain, want if want < self.gain else self.gain + (want - self.gain) * .1
        return (f * np.linspace(old, self.gain, len(f), dtype=np.float32)).clip(-32000, 32000).astype(np.int16)


class Ear:
    """Recibe trozos de 80 ms y devuelve lo que va entendiendo: ('speech'|'partial'|'final', texto)."""

    def __init__(self, waiting=False):
        """`waiting`: en espera solo interesa si lo llaman. No se mira a media frase, y una parrafada que no empieza por su nombre se descarta."""
        from openwakeword.vad import VAD
        _asr()
        self.vad, self.pre, self.waiting = VAD(), collections.deque(maxlen=10 if waiting else 6), waiting       # en espera se guarda más: el nombre suele llegar flojo
        self.clip = []
        self.reset()

    def reset(self):
        self.buf, self.on, self.loud, self.quiet, self.talked, self.text, self.prefix = [], False, 0, 0, 0, "", ""
        self.skip = False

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
        elif not self.skip:
            self.buf.append(x)
        self.quiet = 0 if voiced else self.quiet + 1
        self.talked += voiced
        if self.waiting and not self.skip and len(self.buf) == PEEK and not (called(t := self._read())[0] or alone(t)):
            self.skip, self.buf = True, []
        if self.skip:
            if self.quiet >= 6:
                self.reset()
            return out
        if not self.waiting and voiced and self.talked in LOOK and (t := self._read()) != self.text:
            self.text = t
            out.append(("partial", t))
        # 0,3 s de silencio cierran la frase; se entiende un poco antes, para contestar sin espera.
        if self.quiet == 3:
            self.text = self._read()
        elif self.quiet == 4 and not HANGING.search(self.text):
            out.append(("final", self.text))
            self.clip = self.buf        # quien.py mira de quién es
            self.reset()
        elif self.quiet >= 16:      # «recuérdame que…»: se le espera hasta 1,3 s
            out.append(("final", self.text))
            self.clip = self.buf        # quien.py mira de quién es
            self.reset()
        elif len(self.buf) * CHUNK > LONG and not voiced:
            self.prefix, self.buf = self._read(), []
        return out


# --- Habla --------------------------------------------------------------------------

def plain(text):
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    for a, b in ((r"(?<=\d) ?%", " por ciento"), (r"(?<=\d) ?°C", " grados")):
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


def loud():
    """Volumen de su voz, aparte del de Windows."""
    return max(.2, min(1.8, float(db.get_setting("voice").get("volume", 1.0))))


def _local(text, name, speed, steps):
    import numpy as np
    if not status()["tts"]:
        raise VoiceError("Falta instalar la voz. Ejecuta scripts\\install-voice.ps1.")
    import sherpa_onnx as so
    g = so.GenerationConfig()
    name = name if name.startswith("supertonic-") and name in VOICES else LOCAL
    g.sid, g.num_steps, g.speed, g.extra = int(name[-1]), steps, speed, {"lang": "es"}
    tts = _super()
    with _locks["speak"]:
        a = tts.generate(decir.spell(text), g)
    out = list(sound.flow([np.array(a.samples, np.float32)], name, a.sample_rate, a.sample_rate, gain=loud(), whole=True))
    return sound.wav(np.concatenate(out) if out else np.zeros(a.sample_rate // 10, np.float32), a.sample_rate)


def stream(text, rate, stop=None, whole=False):
    """La voz natural, a trozos y a la frecuencia pedida: empieza a sonar en una décima. None si toca otra voz o esta no puede."""
    cfg = db.get_setting("voice")
    if cfg["voice"] not in NATURAL or not natural() or time.time() < _m.get("rest", 0):
        return None
    try:
        model, state = _pocket(cfg["voice"])
        text, stop = decir.plainly(plain(text) or "Listo."), stop or threading.Event()

        def go():
            with _locks["pocket"]:         # el modelo no admite dos frases a la vez
                t0, n = time.time(), 0
                try:
                    for c in model.generate_audio_stream(state, text, stop=stop):
                        if stop.is_set():
                            return
                        c = c.detach().cpu().numpy()
                        n += c.size
                        yield c
                    if n > model.sample_rate:
                        _m["fast"] = .7 * _m.get("fast", 2.5) + .3 * min(8.0, n / model.sample_rate / max(time.time() - t0, .05))
                except GeneratorExit:       # nadie la escucha ya: que deje de generar
                    stop.set()
                    raise
        it = sound.flow(go(), cfg["voice"], model.sample_rate, rate, max(0.5, min(2.0, float(cfg["speed"]))), loud(), whole, early=True, stop=stop)
        first = next(it, None)          # si no llega ni el primer trozo, todavía se está a tiempo de usar la otra voz
        if first is None:
            raise VoiceError("La voz natural no ha dado sonido.")
    except Exception as e:  # noqa: BLE001 - falla el modelo o falta memoria: habla la de reserva y se vuelve a probar al rato
        if not (stop and stop.is_set()):
            _m["rest"] = time.time() + 60
            print(f"Voz natural no disponible, sigo con la de reserva: {type(e).__name__}: {str(e)[:200]}", flush=True)
        return None
    import itertools
    return itertools.chain([first], it)


def takes(text):
    """Segundos que se tarda en preparar una frase entera, con margen, según lo rápido que vaya este PC ahora."""
    return len(text) / 13 / _m.get("fast", 2.5) * 1.3 + .2


def migrate():
    """Una sola vez cada paso: la voz online resultó lenta; la local de antes, robótica. Después manda lo que se elija en Ajustes."""
    cfg = dict(db.get_setting("voice"))
    if not db.get_setting("voice_local_v2"):
        if cfg.get("voice") in EDGE:
            cfg["voice"] = LOCAL
            db.set_setting("voice", cfg)
        db.set_setting("voice_local_v2", True)
    if natural() and not db.get_setting("voice_natural_v3"):
        if cfg.get("voice") not in NATURAL:
            db.set_setting("voice", {**cfg, "voice": BEST})
        db.set_setting("voice_natural_v3", True)


def speak(text, steps=8) -> bytes:
    """Devuelve audio entero (WAV o MP3; el navegador entiende los dos). Si falla la voz elegida, habla la de reserva."""
    import numpy as np
    cfg, text = db.get_setting("voice"), plain(text) or "Listo."
    speed, name = max(0.5, min(2.0, float(cfg["speed"]))), cfg["voice"]
    if name in NATURAL and (it := stream(text, 24000, whole=True)):
        return sound.wav(np.concatenate(list(it)), 24000)
    if name in EDGE:
        try:
            return _edge(text, name, speed)
        except Exception:  # noqa: BLE001 - sin internet, servicio caído o falta la librería: se sigue con la voz local
            name = LOCAL
    return _local(text, name, speed, steps)


# Para contestar al instante a su nombre. Se sintetizan al arrancar y no se repite la última.
HELLO = ("¿Sí?", "Dime.", "Aquí estoy.", "Usted dirá.", "Soy todo oídos.", "¿Qué se te ha ocurrido?", "A tu disposición.", "Presente.")
READY = ("Te escucho. Habla con calma.", "Venga, charlemos.", "Conversación abierta. Cuando quieras.", "Aquí me tienes, sin prisa.")
THINK = ("A ver…", "Déjame ver…", "Un segundo…", "Mmm…", "Voy…")
OFF = ("Dejo de escuchar. Para volver, tendrás que pulsar el micrófono.", "Micrófono apagado. Si me echas de menos, el botón sigue ahí.")
CANNED = (*HELLO, *READY, *THINK, *OFF)
_last: dict = {}


def pick(pool):
    """Una del grupo, distinta de la anterior."""
    import random
    _last[pool] = random.choice([x for x in pool if x != _last.get(pool)])
    return _last[pool]


_canned: dict = {}


def canned(text):
    """Frases hechas, ya sintetizadas para que salgan al instante."""
    cfg = db.get_setting("voice")
    k = (cfg["voice"], cfg["speed"], loud(), text)
    if k not in _canned:
        wav = speak(text)
        if k[0] in NATURAL and time.time() < _m.get("rest", 0):       # ha salido con la voz de reserva: no se guarda
            return wav
        _canned[k] = wav
    return _canned[k]


# --- Su nombre y lo que se le ordena al micrófono -----------------------------------------

# El reconocedor escribe «Jarvis» de muchas maneras: yarvis, y arvis, yar vis, jarris, darvis, karvis, ya vis…
_NAME = r"(?:(?:(?:y|j|h|g|d|k|c|q|ll|ch|sh|dj|i) ?)?[ae]r+ ?(?:[vbw]it?|ri|vy)[szc]h?|(?:y|ll|j)a ?[vb]is|(?:y|ll|j|dj|ch) ?[ae]r+ ?[dg]i[szt])"
_AT = re.compile(rf"^(?:(?:ya|que|the|te|y a|oye|hoy(?: es| a)?|hey|ey|eh|ok|okay|y|a|ah|ay|hola|vale|venga|a ver|bueno|perdona|para|espera|no|buenos dias|buenas tardes|buenas noches|buenas)[ ,.!¿?¡]+)?{_NAME}\b[ ,.:;!¿?¡]*")
_SOFT = re.compile(r"^(?:(?:oye|hey|ey|ok|vale|y|a|no|por favor)[ ,.!]+)?(?:[jy]?h?ar[bv](?:ey|i|y)s?|y? ?argy|hard[iy]s?|harry|yar[bv]i|jar[bv]i|charli[es]*|ya[bv]is?|gar[bv]is?|(?:di|cl|c|g)ar[bv]i[sc]|(?:h|j|y)er[bv]i[sc]|cha[bv]is?|ya [bv]e[sz]|carris|y? ?a?ard[iy]s?|[jy]ard[iy](?: ?s)?)\b[ ,.:;!¿?¡]*")      # «Harvey», «Hardy»: solo cuentan si detrás viene una orden
_END = re.compile(rf"[ ,.¿?¡!]+{_NAME}[ .!?]*$")
SILENCE = re.compile(r"^(?:(?:vale|ok|no|oye|jarvis|por favor|ya)[ ,.]+)*(?:silencio|calla(?:te)?|chis+t?|sh+|basta|ya (?:vale|esta)|no hables(?: mas)?|deja de hablar|suficiente)(?:[ ,.]+(?:ya|jarvis|por favor|un (?:rato|momento)))*$")
# Dejar de escuchar: se dice de mil maneras y tiene que valer cualquiera. Ante la duda, se apaga: encenderlo es un clic.
_TAIL = r"(?:[ ,.]+(?:ya|jarvis|por favor|ahora(?: mismo)?|vale|gracias|venga|anda|hombre|todo|nada|mas|a mi|conversar|de una vez|de momento|por (?:ahora|hoy|un rato)|un (?:rato|momento|poco)|hasta .{1,30}|que .{1,40}|cuando .{1,30}|y .{1,30}|si .{1,20}))*[ .]*$"
_HEAR = r"(?:e?scuch(?:ar|a|ando|es|e|as)(?:me|nos|te)?|esc?uchar(?:me)?|oir(?:me|nos)?|oyendo(?:me|nos)?|grabar(?:me|nos)?|grabando(?:me)?|des(?:pis|dich)ar(?:me)?|fijarme)"
_MIC = r"(?:micros?|microfonos?|mic|escucha|oidos?|orejas?)"
DEAF = re.compile(rf"(?:\b(?:deja(?:d|r|s|me|te|rme|rias?)?|dejes|deje|dejame|para(?:r|s)?|pares|cesa(?:r)?)(?: ya| ahora)?(?: de| tu| el)?(?: estar)? d?e?{_HEAR}{_TAIL}"
                  rf"|\b(?:ya )?no (?:quiero que )?(?:me |nos )?(?:sigas |estes |continues )?(?:escuches|escuchando(?:me)?|oigas|oyendo(?:me)?|grabes){_TAIL}"
                  rf"|\b(?:apaga|apagar|apagues|apagate|desactiva|desactivar|desactives|desactivate|cierra|cerrar|cierres|desconecta|desconectar|desconectes|corta|cortar|quita|quitar|quites|silencia|silenciar|mutea|mutear|para|parar)(?:te|me|lo)? (?:ya )?(?:(?:el|la|tu|tus|los|de|mi) )*{_MIC}{_TAIL}"
                  rf"|^(?:(?:vale|ok|oye|jarvis|por favor|y|ya|venga|bueno)[ ,.]+)*(?:(?:des|les) ?conecta(?:te)?|apagate|desactivate|duermete|vete a dormir|a dormir|modo (?:privado|privacidad|sordo)|deja la escucha|microfono (?:apagado|fuera|off)){_TAIL})")
# «No dejes de escucharme», «¿has dejado de oír?», «¿cómo apago el micrófono?»: hablan de ello, no lo piden.
_NOT_DEAF = re.compile(r"\bno (?:quiero que |hace falta que |tienes que |puedes )?(?:me )?(?:deje|para|pare|apag|desactiv|cierr|cort|quit|desconect)|\b(?:por que|como|cuando|donde|quien) |\bhas |\bhabias |\bsi (?:te )?(?:apag|dej|desactiv)|\bvolvere? a ")
TALK = re.compile(r"^(?:(?:vale|ok|oye|jarvis|por favor|y)[ ,.]+)*(?:escucha(?:me)?(?: (?:bien|un (?:rato|momento)))?|(?:activa |abre |pon )?(?:el )?modo (?:de )?conversacion(?: por voz)?|(?:activa |abre |pon )?(?:el )?modo (?:de )?voz|vuelve a (?:escuchar|oir)(?:me)?|(?:ya )?puedes (?:volver a )?escuchar(?:me)?(?: ya| otra vez)?|(?:vamos a hablar|hablemos|charlemos|quiero hablar(?: contigo)?|tenemos que hablar)(?: un rato)?)(?:[ ,.]+(?:jarvis|por favor))*$")


def called(text):
    """(¿lo llaman?, lo que dice aparte del nombre). Vale al principio o al final; «le dije a Jarvis que…» no lo es."""
    from .router import norm
    n = norm(text)
    lead = len(n) - len(n.lstrip(" ¿?¡!.,"))
    if m := _AT.match(n[lead:]):
        head = re.match(r"(para|espera|no|hola|buenos dias|buenas tardes|buenas noches|buenas)\b", n[lead:])     # «Para, Jarvis»: el verbo cuenta
        rest = text[lead + m.end():].strip(" ,.")
        return True, (rest or (text[lead:lead + head.end()] if head else "")).strip()
    if (m := _SOFT.match(n[lead:])) and order(rest := text[lead + m.end():].strip(" ,.")):
        return True, rest
    if m := _END.search(n):
        return True, text[:m.start()].strip(" ,¿¡")
    return False, text


def order(text):
    """Qué se le pide al propio oído: silence, deaf, talk o None."""
    from .router import norm
    t = norm(text).strip(" ¿?¡!.,")
    return "deaf" if len(t.split()) < 24 and DEAF.search(t) and not _NOT_DEAF.search(t) else "talk" if TALK.match(t) else "silence" if SILENCE.match(t) else None


def alone(text):
    """«Deja de escucharme» sin el nombre, que muchas veces no llega: si la frase es solo eso, vale igual. Apagar de más se arregla con un clic."""
    from .router import norm
    t = norm(text).strip(" ¿?¡!.,")
    return len(t.split()) <= 9 and bool(re.search(r"escuch\w*(?:me|nos)\b|\bmicro|^(?:quiero que |por favor,? )?(?:deja|dejes|para|pares)(?: ya)? de escuchar$", t)) and order(text) == "deaf"


# --- En espera -----------------------------------------------------------------------------

def _set(s, err=""):
    global state, error
    state, error = s, err
    tell()


def tell():
    events.emit("voice", {"who": {"ready": quien.ready(), "known": quien.known()}, "state": "active" if busy else state, "error": error}, persist=False)


def occupied(on):
    """Empieza o acaba una conversación: mientras dura, la espera descansa."""
    global busy
    busy = on
    tell()


def _want(on):
    """Se recuerda entre reinicios: si Albert lo apaga, apagado se queda."""
    cfg = db.get_setting("voice")
    if cfg["standby"] != on:
        db.set_setting("voice", {**cfg, "standby": on})


def boot():
    """Al arrancar, vuelve a la espera si así lo dejó."""
    if db.get_setting("voice")["standby"] and status()["wake"]:
        start_wake(keep=False)


def start_wake(keep=True):
    global _wake
    if keep:
        _want(True)
    if _wake and _wake.is_alive() and not _stop.is_set():
        return
    if not status()["wake"]:
        raise VoiceError("Falta instalar la voz. Ejecuta scripts\\install-voice.ps1.")
    if _wake and _wake is not threading.current_thread():
        _wake.join(3)
    _stop.clear()
    _wake = threading.Thread(target=_listen, daemon=True, name="wake")
    _wake.start()


def stop_wake(keep=True):
    """Cierra el micrófono de verdad y no vuelve hasta que esté cerrado. `keep`: que siga apagado la próxima vez."""
    if keep:
        _want(False)
    _stop.set()
    if _wake and _wake is not threading.current_thread():
        _wake.join(3)
    _set("off")


def _call(mode, text=""):
    """Avisa a la ventana del PC para que abra la conversación; si está en la bandeja, la trae al frente."""
    call.update(at=time.time(), mode=mode, text=text)
    events.emit("voice.wake", {"mode": mode, "text": text}, persist=False)
    _window()


def _window():
    exe = config.ROOT / "app" / "JARVIS.exe"
    if exe.is_file():
        subprocess.Popen([str(exe)], close_fds=True, env={**os.environ, "JARVIS_PORT": str(config.PORT)}, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


def react(text, sure=False):
    """Una frase oída en espera. Devuelve qué ha hecho: None si no iba con él."""
    yes, rest = called(text)
    if not (yes or sure or alone(text)):
        return None
    from .router import norm
    what = "silence" if norm(rest).strip(" .!¡") in ("para", "espera", "no") else order(rest)
    if what == "deaf":
        _want(False)
        _stop.set()
        events.emit("voice.off", {}, persist=False)
    elif what == "silence":
        events.emit("voice.hush", {}, persist=False)
    elif what == "talk":
        _call("talk")
    else:
        _call("attention", rest)
    return what or "attention"


def _listen():
    import numpy as np
    import sounddevice as sd
    from openwakeword.model import Model
    cfg, q = db.get_setting("voice"), queue.Queue(maxsize=100)

    def feed(data, *_):
        try:
            q.put_nowait(data[:, 0].copy())
        except queue.Full:
            pass
    fails = 0
    while not _stop.is_set():
        try:
            wake, ear = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx"), Ear(waiting=True)
            boost = Boost()
            with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=CHUNK, device=cfg.get("input"), callback=feed):
                _set("standby")
                fails, cool, best, threshold, named = 0, 0.0, 0.0, cfg["wake_threshold"], 0.0
                while not _stop.is_set():
                    try:
                        x = q.get(timeout=0.5)
                    except queue.Empty:
                        continue
                    if busy:
                        cool = time.time() + 1.2
                        if ear.on:
                            ear.reset()
                        continue
                    x = boost(x)
                    if time.time() < cool:
                        continue
                    best = max(best, *wake.predict(x).values())        # «Hey Jarvis» tiene su propio detector, por si el texto sale mal
                    for kind, text in ear.feed(x):
                        if kind == "speech":
                            best = 0.0
                        elif kind == "final":
                            hit, sure = called(text), best >= threshold
                            if not hit[0] and alone(text):
                                hit = (True, text)
                            best = 0.0
                            if (hit[0] or sure or named) and order(hit[1]) not in ("deaf", "silence") and not quien.his(np.concatenate(ear.clip)):
                                named = 0.0     # lo ha llamado otra persona, o la tele
                                continue
                            if named:       # «Jarvis…», y tras una pausa, lo que quería
                                named, text, sure = 0.0, f"Jarvis, {text}" if text and not hit[0] else text or "Jarvis", True
                            elif (hit[0] or sure) and not hit[1]:
                                named = time.time()
                                continue
                            if react(text, sure) in ("attention", "talk"):
                                cool = time.time() + 3
                    if named and not ear.on and time.time() - named > 0.5:
                        named, cool = 0.0, time.time() + 3
                        react("Jarvis")
        except Exception as e:  # noqa: BLE001 - micrófono ocupado, desconectado o cambiado: se vuelve a intentar
            fails += 1
            _set("off", f"No puedo usar el micrófono: {e}"[:200])
            if _stop.wait(min(60, 5 * fails)):
                break
    _set("off", error)
