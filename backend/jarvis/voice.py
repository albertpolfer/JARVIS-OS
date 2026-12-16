"""Voz en local: faster-whisper entiende, Piper habla y openWakeWord espera «Hey Jarvis».

El audio se procesa en memoria y no se guarda. La escucha continua empieza siempre apagada
y solo la activa Albert; al reiniciar JARVIS vuelve a estar apagada.
"""
import asyncio
import collections
import importlib.util
import io
import queue
import re
import threading
import time
import wave

from . import config, db, events

RATE, CHUNK = 16000, 1280
_stt = {"name": None, "model": None}
_tts = {"name": None, "model": None}
_lock_stt, _lock_tts = threading.Lock(), threading.Lock()
_wake: threading.Thread | None = None
_stop = threading.Event()
_mute = threading.Event()
_loop = None
state = "off"       # off | waiting | listening | thinking | speaking
error = ""


class VoiceError(Exception):
    pass


def bind(loop):
    global _loop
    _loop = loop


def voice_path(name=None):
    return config.MODELS / "piper" / f"{name or db.get_setting('voice')['voice']}.onnx"


def stt_ready():
    return (config.MODELS / "whisper" / f"models--Systran--faster-whisper-{db.get_setting('voice')['stt']}").is_dir()


def _has(m):
    return importlib.util.find_spec(m) is not None


def status():
    wake = False
    if _has("openwakeword"):
        base = importlib.util.find_spec("openwakeword").submodule_search_locations[0]
        from pathlib import Path
        wake = (Path(base) / "resources/models/hey_jarvis_v0.1.onnx").exists()
    return {"stt": _has("faster_whisper") and stt_ready(), "tts": _has("piper") and voice_path().exists(), "wake": wake and _has("sounddevice"),
            "state": state, "error": error, "voices": sorted(p.stem for p in (config.MODELS / "piper").glob("*.onnx")),
            "models": sorted(p.name.rsplit("-", 1)[1] for p in (config.MODELS / "whisper").glob("models--Systran--faster-whisper-*"))}


def devices():
    if not _has("sounddevice"):
        return {"input": [], "output": []}
    import sounddevice as sd
    api = sd.query_hostapis(sd.default.hostapi)["name"] if sd.default.hostapi >= 0 else None
    out = {"input": [], "output": []}
    for d in sd.query_devices():
        if api and sd.query_hostapis(d["hostapi"])["name"] != api:
            continue
        for k in out:
            if d[f"max_{k}_channels"]:
                out[k].append({"id": d["index"], "name": d["name"]})
    return out


def transcribe(audio) -> str:
    """`audio`: bytes de un archivo (webm, mp4, wav) o muestras float32 a 16 kHz."""
    if not _has("faster_whisper") or not stt_ready():
        raise VoiceError("Falta instalar el reconocimiento de voz. Ejecuta scripts\\install-voice.ps1.")
    from faster_whisper import WhisperModel
    name = db.get_setting("voice")["stt"]
    with _lock_stt:
        if _stt["name"] != name:
            _stt.update(model=WhisperModel(name, device="cpu", compute_type="int8", download_root=str(config.MODELS / "whisper"), local_files_only=True), name=name)
        try:
            seg, _ = _stt["model"].transcribe(io.BytesIO(audio) if isinstance(audio, bytes) else audio, language="es", beam_size=3, vad_filter=True,
                                              condition_on_previous_text=False, initial_prompt="Jarvis, Azure, Intune, Entra, Docker, reportAuto, Ferrer.")
            return " ".join(s.text.strip() for s in seg if s.no_speech_prob < 0.7).strip()
        except Exception as e:
            raise VoiceError("No he podido leer el audio.") from e


def plain(text):
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    return re.sub(r"[*_#`>|]+", "", text).strip()[:3000]


def speak(text) -> bytes:
    """Devuelve un WAV."""
    if not _has("piper") or not voice_path().exists():
        raise VoiceError("Falta instalar la voz. Ejecuta scripts\\install-voice.ps1.")
    from piper import PiperVoice, SynthesisConfig
    cfg = db.get_setting("voice")
    with _lock_tts:
        if _tts["name"] != cfg["voice"]:
            _tts.update(model=PiperVoice.load(str(voice_path())), name=cfg["voice"])
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            _tts["model"].synthesize_wav(plain(text) or "Listo.", w, syn_config=SynthesisConfig(length_scale=1 / max(0.5, min(2, float(cfg["speed"])))))
    return buf.getvalue()


def _set(s, err=""):
    global state, error
    state, error = s, err
    events.emit("voice", {"state": s, "error": err}, persist=False)


def stop_speaking():
    _mute.set()


def start_wake():
    global _wake
    if _wake and _wake.is_alive():
        return
    st = status()
    if not (st["wake"] and st["stt"]):
        raise VoiceError("Falta instalar la voz. Ejecuta scripts\\install-voice.ps1.")
    _stop.clear()
    _wake = threading.Thread(target=_listen, daemon=True, name="wake")
    _wake.start()


def stop_wake():
    _stop.set()
    _mute.set()
    if _wake and _wake is not threading.current_thread():
        _wake.join(3)
    _set("off")


def _play(wav):
    import numpy as np
    import sounddevice as sd
    _mute.clear()
    with wave.open(io.BytesIO(wav)) as w:
        rate, data = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    _set("speaking")
    with sd.OutputStream(samplerate=rate, channels=1, dtype="int16", device=db.get_setting("voice").get("output")) as out:
        for i in range(0, len(data), rate // 10):
            if _mute.is_set() or _stop.is_set():
                break
            out.write(data[i:i + rate // 10].reshape(-1, 1))


def _answer(text):
    """Envía lo dicho al orquestador y lee la respuesta en alto."""
    from . import orchestrator

    async def go():
        return orchestrator.submit(text, origin="Voz")
    try:
        id_ = asyncio.run_coroutine_threadsafe(go(), _loop).result(10)["id"]
        warned = False
        while not _stop.is_set():
            time.sleep(0.25)
            with db.session() as s:
                t = s.get(db.Task, id_)
            if t.status == "awaiting_approval" and not warned:
                warned = True
                _play(speak("Necesito tu permiso. Lo tienes en la pantalla."))
            if t.status in ("completed", "failed", "cancelled"):
                _play(speak(t.result or "Listo."))
                break
    except Exception as e:  # noqa: BLE001
        _set("waiting", str(e)[:200])
        return
    if not _stop.is_set():
        _set("waiting")


def _listen():
    import numpy as np
    import sounddevice as sd
    from openwakeword.model import Model
    cfg, q = db.get_setting("voice"), queue.Queue(maxsize=200)

    def feed(data, *_):
        try:
            q.put_nowait(data[:, 0].copy())
        except queue.Full:
            pass
    try:
        wake = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
        with sd.InputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=CHUNK, device=cfg.get("input"), callback=feed):
            _set("waiting")
            noise, cool, n, threshold = collections.deque(maxlen=60), 0.0, 0, cfg["wake_threshold"]
            while not _stop.is_set():
                try:
                    x = q.get(timeout=0.5)
                except queue.Empty:
                    continue
                noise.append(float(np.sqrt(np.mean(x.astype(np.float32) ** 2))))
                score = max(wake.predict(x).values())
                n += 1
                if n % 25 == 0:         # cada dos segundos, por si Albert cambia la sensibilidad
                    threshold = db.get_setting("voice")["wake_threshold"]
                if score < threshold or time.time() < cool:
                    continue
                _mute.set()             # «Hey Jarvis» también interrumpe la respuesta en curso
                _set("listening")
                said = _record(q, float(np.median(noise)), np)
                wake.reset()
                cool = time.time() + 1
                if said is None:
                    _set("waiting")
                    continue
                _set("thinking")
                text = transcribe(said)
                if text:
                    threading.Thread(target=_answer, args=(text,), daemon=True).start()
                else:
                    _set("waiting")
    except Exception as e:  # noqa: BLE001 - micrófono ocupado o desconectado
        _set("off", f"No puedo usar el micrófono: {e}"[:200])


def _record(q, noise, np):
    """Graba hasta un segundo de silencio; como mucho, 15 segundos."""
    limit, buf, spoke, quiet = max(250.0, noise * 2.5), [], False, 0
    for i in range(int(15 * RATE / CHUNK)):
        if _stop.is_set():
            return None
        try:
            x = q.get(timeout=1)
        except queue.Empty:
            break
        buf.append(x)
        loud = float(np.sqrt(np.mean(x.astype(np.float32) ** 2))) > limit
        spoke, quiet = spoke or loud, 0 if loud else quiet + 1
        if (spoke and quiet > 12) or (not spoke and i > 50):
            break
    return np.concatenate(buf).astype(np.float32) / 32768 if spoke else None
