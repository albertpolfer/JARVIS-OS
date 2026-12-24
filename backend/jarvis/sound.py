"""Tratamiento del audio de la voz, trozo a trozo: volumen parejo, velocidad sin cambiar el tono y la frecuencia que pide el altavoz.
Todo guarda su estado entre trozos: una frase que llega a pedazos suena igual que entera."""
import io
import threading
import time
import wave

import numpy as np

TARGET = 10 ** (-19 / 20)       # volumen medio de la voz, igual para todas
_usual: dict = {}               # nivel habitual de cada voz, en dB


class Level:
    """Mantiene la voz al mismo volumen. Cada voz tiene su nivel habitual, que se aprende: las frases empiezan con él, sin esperar,
    y lo que se va oyendo de la frase pesa cada vez más. Fiarse solo del principio engaña: una palabra fuerte hundía el resto. Nunca satura."""
    TRUST, WINDOW, SPEED, AHEAD = .7, 3.0, 8, .3       # segundos que vale lo aprendido, memoria de la frase, dB por segundo y espera si la voz es nueva

    def __init__(self, voice, rate, whole=False):
        self.voice, self.rate, self.whole, self.gain, self.held = voice, rate, whole, None, []
        self.sure = False           # ya se conoce la frase entera: se va a su volumen exacto
        self.usual, self.power, self.mean, self.heard = None if whole else _usual.get(voice), 0.0, 0.0, 0.0

    def hear(self, x):
        n = max(1, self.rate // 25)
        for i in range(0, len(x), n):
            p, s = float(np.mean(x[i:i + n] ** 2)), len(x[i:i + n]) / self.rate
            if p > max(self.power * .02, 1e-6):         # solo cuenta la voz: los silencios no suben el volumen
                self.heard += s
                self.power += (p - self.power) * min(1.0, s / min(self.WINDOW, self.heard))
                self.mean += (p - self.mean) * s / self.heard

    def _want(self):
        db = _db(self.mean if self.sure else self.power)
        if self.usual is not None and not self.sure:
            # Si la frase se sale mucho de lo normal en esta voz, lo aprendido deja de mandar; con menos de un segundo oído aún no se sabe.
            h, odd = min(self.heard, self.WINDOW), max(0.0, abs(db - self.usual) - 3) if self.heard > .8 else 0.0
            trust = self.TRUST / (1 + (odd / 2) ** 2)
            db = (trust * self.usual + h * db) / (trust + h)
        return float(np.clip(TARGET / 10 ** (db / 20), .25, 6))

    def __call__(self, x, last=False, heard=False):
        if not heard:
            self.hear(x)
        if self.gain is None:
            self.held.append(x)
            if not last and (self.whole or self.usual is None and self.heard < self.AHEAD and sum(map(len, self.held)) < self.rate):
                return np.zeros(0, np.float32)
            x, self.held = np.concatenate(self.held), []
            self.gain = TARGET / max(self.mean, 1e-9) ** .5 if self.whole else self._want()
            self.gain = float(np.clip(self.gain, .25, 6))
        if last and self.heard > .4:
            now, was = _db(self.mean), _usual.get(self.voice)
            _usual[self.voice] = now if was is None else was + (now - was) * min(.4, self.heard / 8)
        if not len(x) or self.whole:
            return soft(x * self.gain)
        old, room = self.gain, 10 ** (len(x) / self.rate * self.SPEED / 20)
        self.gain = min(max(self._want(), old / room), old * room)
        return soft(x * np.linspace(old, self.gain, len(x), dtype=np.float32))


def _db(power):
    return 10 * float(np.log10(max(power, 1e-9)))


class Rate:
    """Cambia la frecuencia de muestreo con un filtro sinc que continúa de un trozo a otro."""
    HALF = 24

    def __init__(self, a, b):
        self.a, self.b, self.keep, self.at = a, b, np.zeros(self.HALF, np.float32), float(self.HALF)

    def __call__(self, x, last=False):
        if self.a == self.b:
            return x
        x = np.concatenate([self.keep, x, np.zeros(self.HALF if last else 0, np.float32)])
        end = len(x) - self.HALF
        n = max(0, int(np.ceil((end - self.at) * self.b / self.a)))
        if not n:
            self.keep = x
            return np.zeros(0, np.float32)
        t = self.at + np.arange(n) * self.a / self.b
        i = np.floor(t).astype(int)
        k, cut = np.arange(1 - self.HALF, self.HALF + 1), min(1.0, self.b / self.a) * .96
        d = (t - i)[:, None] - k[None]
        w = cut * np.sinc(d * cut) * np.cos(np.pi * d / (2 * self.HALF + 2)) ** 2
        y = (x[np.clip(i[:, None] + k[None], 0, len(x) - 1)] * w).sum(1)
        drop = max(0, int(t[-1] + self.a / self.b) - self.HALF)
        self.at, self.keep = t[-1] + self.a / self.b - drop, x[drop:]
        return y.astype(np.float32)


class Pace:
    """Más deprisa o más despacio sin cambiar el tono: solapa trozos buscando dónde encajan (WSOLA)."""

    def __init__(self, speed, rate):
        self.speed, self.n, self.seek = speed, int(rate * .02), int(rate * .008)
        self.buf, self.tail, self.at = np.zeros(0, np.float32), None, 0.0
        self.win = np.sin(np.arange(self.n) / self.n * np.pi / 2).astype(np.float32) ** 2

    def __call__(self, x, last=False):
        if abs(self.speed - 1) < .02:
            return x
        self.buf, out = np.concatenate([self.buf, x]), []
        while int(self.at) + self.seek + 2 * self.n <= len(self.buf):
            p = int(self.at)
            if self.tail is not None:
                lo = max(0, p - self.seek)
                c = np.correlate(self.buf[lo:p + self.seek + self.n], self.tail, "valid")
                p = lo + int(np.argmax(c))
                out.append(self.tail * (1 - self.win) + self.buf[p:p + self.n] * self.win)
            else:
                out.append(self.buf[p:p + self.n])
            self.tail = self.buf[p + self.n:p + 2 * self.n].copy()
            self.at += self.n * self.speed
        drop = max(0, int(self.at) - self.seek)
        self.buf, self.at = self.buf[drop:], self.at - drop
        if last and self.tail is not None:
            out.append(self.tail)
        return np.concatenate(out) if out else np.zeros(0, np.float32)


def soft(y):
    """Redondea los picos en vez de cortarlos."""
    a = np.abs(y)
    return np.where(a > .7, np.sign(y) * (.7 + .28 * np.tanh((a - .7) / .28)), y).astype(np.float32)


def ahead(chunks, rate, level, stop=None, lead=.5):
    """Genera en otro hilo y suelta cada trozo solo cuando hace falta que suene. Como se genera más deprisa de lo que se habla, cuando le
    toca a un trozo ya se ha oído lo que viene detrás, y el volumen se decide sabiéndolo. El primero sale en cuanto existe."""
    made, wake, state = [], threading.Condition(), {"end": False, "gone": False, "bad": None}

    def make():
        try:
            for c in chunks:
                with wake:
                    if state["gone"]:
                        break
                    if len(c):
                        made.append(c)
                        level.hear(c)
                    wake.notify()
        except Exception as e:  # noqa: BLE001 - se entrega a quien escucha
            state["bad"] = e
        finally:
            chunks.close()
            with wake:
                state["end"] = True
                level.sure = not state["bad"] and level.heard > .4
                wake.notify()
    threading.Thread(target=make, daemon=True, name="voz").start()
    i, sent, t0 = 0, 0.0, None
    try:
        while True:
            with wake:
                while not state["end"] and (i >= len(made) or t0 and sent - (time.monotonic() - t0) > lead):
                    wake.wait(.05)
                if i >= len(made) or stop and stop.is_set():
                    break
                c, y = made[i], level(made[i], heard=True)
            i, sent, t0 = i + 1, sent + len(c) / rate, t0 or time.monotonic()
            yield y
        if state["bad"]:
            raise state["bad"]
    finally:
        with wake:
            state["gone"] = True


def flow(chunks, voice, rate, to, speed=1.0, gain=1.0, whole=False, early=False, stop=None):
    """Pasa una voz por el tratamiento completo. Entra en trozos float32 y sale en trozos float32 a la frecuencia pedida. «whole»: nadie espera, y el volumen se calcula con la frase entera. «early»: mira por delante, ver ahead."""
    pace, level, res = Pace(speed, rate), Level(voice, rate, whole), Rate(rate, to)

    def ready():
        started = False
        for c in chunks:
            c = np.asarray(c, np.float32).reshape(-1)
            if not started:         # el silencio del principio solo retrasa la respuesta
                loud = np.flatnonzero(np.abs(c) > .004)
                if not len(loud):
                    continue
                c, started = c[max(0, loud[0] - rate // 50):], True
            yield pace(c)
        yield pace(np.zeros(rate // 50, np.float32), True)
    for x in ahead(ready(), rate, level, stop) if early and not whole else map(level, ready()):
        y = res(x)
        if len(y):
            yield soft(y * gain)
    y = res(level(np.zeros(0, np.float32), True), True)
    for i in range(0, len(y), to // 4):      # entera sale de golpe: a trozos, para no atascar la conexión
        yield soft(y[i:i + to // 4] * gain)


def length(data):
    """Segundos de un WAV; 0 si es otra cosa."""
    return (len(data) - 44) / max(1, int.from_bytes(data[28:32], "little")) if data[:4] == b"RIFF" else 0.0


def pcm(x):
    return (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()


def wav(x, rate):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm(x))
    return buf.getvalue()
