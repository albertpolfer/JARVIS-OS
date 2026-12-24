"""Tratamiento del audio de la voz, trozo a trozo: volumen parejo, velocidad sin cambiar el tono y la frecuencia que pide el altavoz.
Todo guarda su estado entre trozos: una frase que llega a pedazos suena igual que entera."""
import io
import wave

import numpy as np

TARGET = 10 ** (-19 / 20)       # volumen medio de la voz, igual para todas
_gains: dict = {}               # lo aprendido de cada voz: la primera frase ya sale a su volumen


class Level:
    """Mantiene la voz al mismo volumen. Corrige despacio para no aplastar la entonación, y nunca satura."""

    def __init__(self, voice, rate):
        self.voice, self.rate, self.gain = voice, rate, _gains.get(voice, 1.0)
        self.power, self.heard = (TARGET / self.gain) ** 2, .8 if voice in _gains else 0.0

    def __call__(self, x):
        if not len(x):
            return x
        n = max(1, self.rate // 25)
        for i in range(0, len(x), n):
            p = float(np.mean(x[i:i + n] ** 2))
            if p > max(self.power * .02, 1e-6):         # solo cuenta la voz: los silencios no suben el volumen
                self.heard += len(x[i:i + n]) / self.rate
                self.power += (p - self.power) * min(1.0, len(x[i:i + n]) / self.rate / min(1.1, max(.04, self.heard)))
        want, old = float(np.clip(TARGET / max(self.power, 1e-9) ** .5, .25, 6)), self.gain
        room = 10 ** (len(x) / self.rate * (30 if self.heard < .5 else 8) / 20)       # como mucho, 8 dB por segundo
        self.gain = min(max(want, old / room), old * room)
        if self.heard > .5:
            _gains[self.voice] = self.gain
        return soft(x * np.linspace(old, self.gain, len(x), dtype=np.float32))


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


def flow(chunks, voice, rate, to, speed=1.0, gain=1.0):
    """Pasa una voz por el tratamiento completo. Entra en trozos float32 y sale en trozos float32 a la frecuencia pedida."""
    pace, level, res, started = Pace(speed, rate), Level(voice, rate), Rate(rate, to), False
    for c in chunks:
        c = np.asarray(c, np.float32).reshape(-1)
        if not started:         # el silencio del principio solo retrasa la respuesta
            loud = np.flatnonzero(np.abs(c) > .004)
            if not len(loud):
                continue
            c, started = c[max(0, loud[0] - rate // 50):], True
        y = res(level(pace(c)))
        if len(y):
            yield soft(y * gain)
    y = res(level(pace(np.zeros(rate // 50, np.float32), True)), True)
    if len(y):
        yield soft(y * gain)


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
